"""Control por cuadro. La cuadrícula auxiliar no constituye una medida de superficie."""

import cv2, numpy as np
from fractions import Fraction
from PIL import Image
from .probe import probe
import subprocess


def assess(gray, previous=None):
    sharp = round(float(cv2.Laplacian(gray, cv2.CV_32F).var()), 2)
    clipped = round(float(((gray < 6) | (gray > 249)).mean()), 4)
    thumb = cv2.resize(gray, (48, 27), interpolation=cv2.INTER_AREA)
    movement = float(cv2.absdiff(thumb, previous).mean()) if previous is not None else 0.0
    reason = "exposure" if clipped > 0.4 else "blur" if sharp < 45 else "usable"
    return dict(sharpness=sharp, clipped=clipped, change=round(movement, 2), reason=reason), thumb


def analyze(path, mime, tick, report=lambda fraction: None):
    meta = probe(path, frames=True)
    stream = meta["streams"][0]
    image = mime.startswith("image/")
    time_base = Fraction(stream["time_base"])
    times = [0] if image else [f.get("pts", f.get("best_effort_timestamp")) for f in meta["frames"]]
    if not times or None in times:
        raise ValueError("Faltan tiempos de presentación")
    rotation = next((x.get("rotation", 0) for x in stream.get("side_data_list", []) if "rotation" in x), 0)
    width, height = stream["width"], stream["height"]
    if image:
        # Las fotos de celular guardan el giro en EXIF y ffmpeg ya lo aplica al decodificar.
        with Image.open(path) as source:
            if source.getexif().get(274) in (5, 6, 7, 8):
                width, height = height, width
    elif rotation % 180:
        width, height = height, width
    samples = []
    shot = 0
    prev = None
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-threads",
        "3",
        "-protocol_whitelist",
        "file",
        "-i",
        str(path),
        "-map",
        "0:v:0",
        "-an",
        "-vf",
        "scale=480:270:flags=area,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "-",
    ]
    cv2.setNumThreads(1)
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            for i, pts in enumerate(times):
                if i % 30 == 0:
                    tick()
                    report(i / len(times))
                frame = process.stdout.read(480 * 270)
                if len(frame) != 480 * 270:
                    raise ValueError("Fotograma incompleto")
                measures, prev = assess(np.frombuffer(frame, np.uint8).reshape(270, 480), prev)
                if measures["change"] > 48:
                    shot += 1
                samples.append(dict(ordinal=i, pts=pts, shot=shot, **measures))
            if process.stdout.read(1) or process.wait(timeout=20):
                raise ValueError("Error de decodificación")
        finally:
            if process.poll() is None:
                process.kill()
    return dict(
        width=width,
        height=height,
        rotation=rotation,
        time_base=[time_base.numerator, time_base.denominator],
        frames=samples,
        shots=shot + 1,
        usable=sum(x["reason"] == "usable" for x in samples),
    )
