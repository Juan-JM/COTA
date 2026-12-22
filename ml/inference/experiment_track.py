"""Ensayo de trayectoria sobre cuadros consecutivos del original, sin publicación."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
import torch

from ml.datasets.fetch import DATA

from .experiment import video_frames
from .registry import candidate
from .tiled import load, probabilities, sha256
from .tracking import associate


def run(source, target, pts, count, task, name, *, version="pilot01"):
    source, target = source.resolve(), target.resolve()
    if not source.is_file() or target.exists() or count < 2:
        raise ValueError("Se requieren original, destino nuevo y dos o más cuadros.")
    spec = candidate(DATA, task, version)
    channel = spec.names.index(name)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    digest = sha256(source)
    frames, time_base = video_frames(source, pts, count)
    model = load(spec, device)
    threshold = spec.thresholds[channel]
    target.mkdir(parents=True)
    evidence = []
    last, previous = None, None
    reason = "sequence_end"
    attempted_pts = pts
    for timestamp, frame in frames:
        attempted_pts = timestamp
        detected = probabilities(model, frame, len(spec.labels), device)[channel] >= threshold
        if previous is None:
            labels, components, stats, _ = cv2.connectedComponentsWithStats(detected.astype(np.uint8))
            if labels <= 1:
                reason = "missing_initial_detection"
                break
            current = components == (1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA])))
        else:
            current, status = associate(previous, frame, last, detected)
            if current is None:
                reason = status
                break
        filename = f"{timestamp}.png"
        if not cv2.imwrite(str(target / filename), current.astype(np.uint8) * 255):
            raise OSError("No se pudo guardar la evidencia.")
        y, x = np.where(current)
        evidence.append({"pts": timestamp, "mask": filename, "mask_sha256": sha256(target / filename),
                         "area_pixels": int(current.sum()), "bbox": [int(x.min()), int(y.min()),
                         int(x.max()-x.min()+1), int(y.max()-y.min()+1)]})
        last, previous = current, frame
    if sha256(source) != digest:
        raise ValueError("Original modificado durante el ensayo.")
    report = {"schema": 1, "experimental": True, "eligible": False, "source_sha256": digest,
              "source_name": source.name, "time_base": time_base, "class": name, "version": spec.version,
              "model_sha256": spec.digest, "threshold": threshold, "device": device,
              "width": frames[0][1].shape[1], "height": frames[0][1].shape[0],
              "reason": reason, "attempted_pts": attempted_pts, "evidence": evidence,
              "last_valid_pts": evidence[-1]["pts"] if evidence else None}
    (target / "manifest.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps({key: report[key] for key in ("reason", "attempted_pts", "last_valid_pts", "class")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--pts", type=int, required=True)
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument("--task", choices=("fcd", "bfdd"), default="fcd")
    parser.add_argument("--class", dest="name", default="crack")
    parser.add_argument("--version", default="pilot01")
    args = parser.parse_args()
    run(args.source, args.target, args.pts, args.count, args.task, args.name, version=args.version)
