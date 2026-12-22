"""Procesamiento privado de originales con versiones publicadas y salida inmutable."""

from fractions import Fraction
from hashlib import sha256
from uuid import UUID, uuid4

from ml.datasets.fetch import DATA
from ml.inference.registry import published
from ml.inference.registry import sha256 as file_digest

from cota.bootstrap import storage
from cota.modules.inspections.public import Files
from cota.shared.postgres import Postgres


def process(queue, job):
    import cv2
    import numpy as np
    import torch
    from ml.inference.experiment import source_frame, video_frames
    from ml.inference.tiled import load, probabilities, regions
    from ml.inference.tracking import associate

    def tick():
        if not queue.heartbeat(job):
            raise InterruptedError()

    with queue.engine.begin() as c:
        db = Postgres(c)
        db.context(org=job.org_id)
        run = db.one("analysis_runs", job_id=job.id, visit_id=job.visit_id)
        item = db.one("media", id=run["media_id"], visit_id=job.visit_id)
        quality = db.one("quality", media_id=item["id"], visit_id=job.visit_id)["result"]
        parent = db.one("analysis_runs", id=run["parent_id"]) if run["parent_id"] else None
        initial = None
        if parent:
            output = next(row for row in parent["result"]["outputs"] if row["class"] == run["track_class"])
            initial = db.one("analysis_masks", id=UUID(output["mask_id"]), run_id=parent["id"])
    spec = published(DATA, run["task"], run["model_version"])
    if spec.experimental or spec.digest != run["model_sha256"]:
        raise ValueError("La versión publicada cambió.")
    path = Files(storage(), job.org_id).path(item, True)
    if file_digest(path) != run["source_sha256"]:
        raise ValueError("Cambió el original.")
    tick()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = load(spec, device)
    masks = []

    def encode(mask):
        ok, encoded = cv2.imencode(".png", mask.astype(np.uint8) * 255)
        if not ok:
            raise ValueError("No se pudo codificar la máscara.")
        content = encoded.tobytes()
        id = uuid4()
        digest = sha256(content).hexdigest()
        masks.append({"id": id, "run_id": run["id"], "sha256": digest, "png": content})
        return {"mask_id": str(id), "mask_sha256": digest}

    result = {
        "origin": "automatic",
        "device": device,
        "model_version": spec.version,
        "weights_sha256": spec.digest,
        "source_sha256": run["source_sha256"],
        "coordinates": "display_oriented_original_pixels",
        "tile": 512,
        "stride": 384,
    }
    if parent:
        frames, time_base = video_frames(path, run["pts"], run["frame_count"], allow_short=True)
        height, width = frames[0][1].shape[:2]
        raw = bytes(initial["png"])
        if sha256(raw).hexdigest() != initial["sha256"] or initial["sha256"] != output["mask_sha256"]:
            raise ValueError("Cambió la máscara inicial.")
        pixels = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if pixels is None or pixels.shape != (height, width):
            raise ValueError("Máscara inicial incompatible.")
        _, connected = cv2.connectedComponents((pixels != 0).astype(np.uint8), connectivity=8)
        current = connected == run["component"]
        if not current.any():
            raise ValueError("Componente inicial ausente.")
        channel = spec.names.index(run["track_class"])
        threshold = spec.thresholds[channel]
        previous = frames[0][1]
        evidence = []
        reason = "sequence_end"
        attempted = run["pts"]
        cut_pts = [
            b["pts"] for a, b in zip(quality["frames"], quality["frames"][1:]) if a["shot"] != b["shot"]
        ]
        for timestamp, frame in frames:
            tick()
            attempted = timestamp
            if timestamp != run["pts"]:
                if any(evidence[-1]["pts"] < cut <= timestamp for cut in cut_pts):
                    reason = "scene_cut"
                    break
                detected = probabilities(model, frame, len(spec.labels), device)[channel] >= threshold
                current, reason = associate(previous, frame, current, detected)
                if current is None:
                    break
                reason = "sequence_end"
            y, x = np.where(current)
            evidence.append(
                dict(
                    pts=timestamp,
                    origin="initial_candidate" if timestamp == run["pts"] else "redetected",
                    bbox=[
                        int(x.min()),
                        int(y.min()),
                        int(x.max() - x.min() + 1),
                        int(y.max() - y.min() + 1),
                    ],
                    area_pixels=int(current.sum()),
                    **encode(current),
                )
            )
            previous = frame
        result.update(
            width=width,
            height=height,
            time_base=time_base,
            label=run["track_class"],
            threshold=threshold,
            evidence=evidence,
            reason=reason,
            attempted_pts=attempted,
            last_valid_pts=evidence[-1]["pts"],
        )
    else:
        rgb, time_base = source_frame(path, None if item["mime"].startswith("image/") else run["pts"])
        maps = probabilities(model, rgb, len(spec.labels), device)
        outputs = []
        for name, threshold, probability in zip(spec.names, spec.thresholds, maps, strict=True):
            mask, components = regions(probability, threshold)
            outputs.append(
                {
                    "class": name,
                    "threshold": threshold,
                    "regions": components,
                    "positive_pixels": int(mask.sum()),
                    **encode(mask),
                }
            )
        result.update(
            width=rgb.shape[1], height=rgb.shape[0], time_base=time_base, pts=run["pts"], outputs=outputs
        )
    tick()
    if (result["width"], result["height"]) != (quality["width"], quality["height"]):
        raise ValueError("Dimensiones distintas de la evidencia de calidad.")
    if result["time_base"] is not None and Fraction(result["time_base"]) != Fraction(*quality["time_base"]):
        raise ValueError("Base temporal distinta de la evidencia de calidad.")
    if file_digest(path) != run["source_sha256"]:
        raise ValueError("Cambió el original durante el análisis.")

    def publish(c):
        db = Postgres(c)
        db.context(org=job.org_id)
        for row in masks:
            db.insert("analysis_masks", **row)
        db.update("analysis_runs", run["id"], result=result)

    queue.finish(job, publish=publish)
