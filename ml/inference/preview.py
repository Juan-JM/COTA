"""Sugerencias locales de ensayo. No publica modelos ni crea hallazgos."""

import base64
import os
import subprocess
from functools import lru_cache
from time import monotonic

import cv2
import numpy as np

from ml.datasets.fetch import DATA

from .registry import candidate, sha256

VERSION = "pilot02-multi"


@lru_cache(maxsize=1)
def models(device):
    from .tiled import load

    specs = [candidate(DATA, task, VERSION) for task in ("fcd", "bfdd")]
    return [(spec, load(spec, device)) for spec in specs]


def proposals(prob, threshold, label):
    mask = (prob >= threshold).astype(np.uint8)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    candidates = []
    for i in np.argsort(-stats[1:, 4])[:30] + 1:
        x, y, w, h, area = map(int, stats[i])
        if (
            area < 32
            or max(w, h) < 14
            or area > mask.size * 0.2
            or (
                label != "crack"
                and (w > mask.shape[1] * 0.85 or h > mask.shape[0] * 0.85)
            )
        ):
            continue
        pixels = labels[y : y + h, x : x + w] == i
        values = prob[y : y + h, x : x + w][pixels]
        if float(values.max()) < max(0.8, threshold):
            continue
        candidates.append((float(values.mean()) * area**0.5, (x, y, w, h), pixels))
    for _, box, pixels in sorted(candidates, key=lambda x: x[0], reverse=True)[:1]:
        yield (
            box,
            base64.b64encode(
                cv2.imencode(".png", pixels.astype(np.uint8) * 255)[1]
            ).decode(),
        )


def encode(pixels):
    return base64.b64encode(cv2.imencode(".png", pixels.astype(np.uint8) * 255)[1]).decode()


def unet_detector(device):
    from .tiled import probabilities

    engines = models(device)
    for spec, _ in engines:
        if sha256(spec.weights) != spec.digest:
            raise ValueError("Los pesos cambiaron")

    def detect(rgb, tick, step=None):
        for spec, network in engines:
            probs = probabilities(network, rgb, len(spec.names), device)
            for name, threshold, prob in zip(spec.names, spec.thresholds, probs, strict=True):
                threshold = max(0.65, threshold)
                for box, png in proposals(prob, threshold, name):
                    yield box, png, {"label": name, "threshold": threshold, "task": spec.task}

    return detect, {"version": VERSION, "weights": {spec.task: spec.digest for spec, _ in engines}}


def vision_detector():
    from . import vlm

    vlm.ensure_model()

    def detect(rgb, tick, step=None):
        for item in vlm.detect(rgb, tick):
            extra = {
                "label": item["label"],
                "severity": item["severity"],
                "note": item["note"],
                "task": "vlm",
            }
            yield item["box"], encode(item["pixels"]), extra

    return detect, {"version": vlm.MODEL + " + SAM 2.1", "weights": {}}


def sam3_detector():
    from . import sam3

    sam3.load()

    def detect(rgb, tick, step=lambda fraction: None):
        for item in sam3.detect(rgb, tick, step):
            extra = {key: item[key] for key in ("label", "severity", "note")}
            yield item["box"], encode(item["pixels"]), {**extra, "task": "sam3"}

    return detect, {"version": "SAM 3", "weights": {}}


def decode(path, width, height, pixels):
    channels = 3 if pixels == "rgb24" else 1
    size = width * height * channels
    cmd = [
        "ffmpeg", "-v", "error", "-nostdin", "-threads", "2", "-protocol_whitelist", "file",
        "-i", str(path), "-map", "0:v:0", "-an",
        "-vf", f"scale={width}:{height}:flags=area,format={pixels}",
        "-fps_mode", "passthrough", "-f", "rawvideo", "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        try:
            while True:
                raw = p.stdout.read(size)
                if len(raw) != size:
                    break
                shape = (height, width, 3) if channels == 3 else (height, width)
                yield np.frombuffer(raw, np.uint8).reshape(shape)
        finally:
            if p.poll() is None:
                p.kill()


def link(camera, found):
    """Une en un mismo hallazgo lo detectado en distintos cuadros sobre el mismo sitio.

    De cada detección posterior solo se conserva lo que no estaba ya señalado,
    así las zonas no se superponen.
    """
    groups = []
    width, height = camera.size
    for index, label, box, png, extra in found:
        x, y, w, h = box
        left, top = round(x * camera.scale[0, 0]), round(y * camera.scale[1, 1])
        right = max(left + 1, min(width, round((x + w) * camera.scale[0, 0])))
        bottom = max(top + 1, min(height, round((y + h) * camera.scale[1, 1])))
        mask = cv2.imdecode(np.frombuffer(base64.b64decode(png), np.uint8), cv2.IMREAD_GRAYSCALE) > 0
        best, shared, covered = None, 0, np.zeros((height, width), np.uint8)
        for group in groups:
            first = group["seen"][0][0]
            if group["label"] != label or first == index or camera.segments[first] != camera.segments[index]:
                continue
            motion = camera.matrices[index] @ np.linalg.inv(camera.matrices[first])
            moved = cv2.warpPerspective(
                group["canvas"], camera.scale @ motion @ np.linalg.inv(camera.scale), (width, height)
            )
            common = int(np.count_nonzero(moved[top:bottom, left:right]))
            covered |= moved
            if common > shared:
                best, shared = group, common
        if best:
            seen = cv2.resize(
                cv2.dilate(covered, np.ones((7, 7), np.uint8))[top:bottom, left:right],
                (mask.shape[1], mask.shape[0]),
                interpolation=cv2.INTER_NEAREST,
            )
            fresh = mask & (seen == 0)
            if fresh.sum() < 0.35 * mask.sum():
                best["seen"].append((index, box))
                continue
            # Parte nueva de la pared: es su propio hallazgo, sin repetir lo anterior.
            ys, xs = np.nonzero(fresh)
            u, v, r, b = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
            sx, sy = w / mask.shape[1], h / mask.shape[0]
            box = [round(x + u * sx), round(y + v * sy), max(1, round((r - u) * sx)), max(1, round((b - v) * sy))]
            mask = fresh[v:b, u:r]
            png = encode(mask)
        canvas = np.zeros((height, width), np.uint8)
        x, y, w, h = box
        left, top = round(x * camera.scale[0, 0]), round(y * camera.scale[1, 1])
        size = (
            max(1, min(width - left, round(w * camera.scale[0, 0]))),
            max(1, min(height - top, round(h * camera.scale[1, 1]))),
        )
        small = cv2.resize(mask.astype(np.uint8) * 255, size, interpolation=cv2.INTER_NEAREST)
        canvas[top : top + size[1], left : left + size[0]] = small[: height - top, : width - left]
        groups.append({"label": label, "png": png, "extra": extra, "canvas": canvas, "seen": [(index, box)]})
    return groups


def follow(camera, group, frames):
    """Posición del hallazgo en cada cuadro donde su zona sigue a la vista."""
    first_index, first_box = group["seen"][0]
    samples = [{"pts": frames[first_index]["pts"], "box": first_box}]
    # La máscara corresponde a la primera vista: siempre se proyecta desde ella.
    for i, frame in enumerate(frames):
        if i == first_index:
            continue
        moved = camera.warp(first_box, first_index, i)
        if moved:
            samples.append({"pts": frame["pts"], "box": moved})
    return samples


def scan(path, info, digest, tick, progress=lambda fraction: None, views=None):
    import torch

    from .camera import Camera

    start = monotonic()
    frames = info["frames"]
    if not any(f["reason"] == "usable" for f in frames):
        return {"state": "unusable", "regions": [], "evaluated": 0}
    if sha256(path) != digest:
        raise ValueError("Original modificado")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(4)
    width, height = info["width"], info["height"]
    video = len(frames) > 1
    camera = Camera(width, height)
    if video:
        for i, gray in enumerate(decode(path, *camera.size, "gray")):
            if i >= len(frames):
                break
            if i % 30 == 0:
                tick()
                progress(0.15 * i / len(frames))
            camera.add(gray, frames[i]["shot"])
        if len(camera.matrices) != len(frames):
            raise ValueError("Video incompleto")
        indices = camera.keyframes(frames, views or 8, fill=bool(views))
    else:
        camera.add(np.zeros(camera.size[::-1], np.uint8))
        indices = [0]

    detector = None
    engine_name = os.environ.get("COTA_PREVIEW_ENGINE", "sam3")
    if engine_name == "sam3":
        try:
            detector, engine = sam3_detector()
        except Exception as exc:
            print("SAM 3 no disponible, se usa el modelo de visión:", type(exc).__name__, flush=True)
            # Con la GPU remota caída no se prueba otro modelo por el mismo túnel.
            engine_name = "unet" if os.environ.get("COTA_SAM3_URL") else "vlm"
    if engine_name == "vlm":
        try:
            detector, engine = vision_detector()
        except Exception as exc:
            print("Modelo de visión no disponible, se usan las U-Net:", type(exc).__name__, flush=True)
    if detector is None:
        detector, engine = unet_detector(device)

    scale = min(1, 1920 / max(width, height))
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    found, done = [], 0
    for i, rgb in enumerate(decode(path, w, h, "rgb24")):
        if i not in indices:
            continue

        def step(fraction, done=done):
            progress(0.15 + 0.8 * (done + fraction) / len(indices))

        step(0)
        for (x, y, bw, bh), png, extra in detector(rgb, tick, step):
            box = [round(x * width / w), round(y * height / h), round(bw * width / w), round(bh * height / h)]
            box[2] = min(box[2], width - box[0])
            box[3] = min(box[3], height - box[1])
            found.append((i, extra["label"], box, png, extra))
        done += 1
        if done == len(indices):
            break
    if done != len(indices):
        raise ValueError("Video incompleto")

    regions = []
    for group in link(camera, found):
        tick()
        samples = follow(camera, group, frames) if video else [{"pts": frames[0]["pts"], "box": group["seen"][0][1]}]
        regions.append({"group": len(regions), **group["extra"], "png": group["png"], "samples": samples})
    progress(1)
    return {
        "state": "experimental",
        **engine,
        "source": digest,
        "device": device,
        "evaluated": len(indices),
        "seconds": round(monotonic() - start, 2),
        "regions": regions,
    }
