"""Evalúa sin ajuste de umbrales fuentes externas parciales de CUBIT y CiF."""

import argparse
import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np
import torch

from ml.datasets.combined_training import load_image
from ml.datasets.fetch import DATA, digest
from ml.evaluation.evaluate import metrics
from ml.inference.registry import candidate
from ml.inference.tiled import load, probabilities


def source_rows(source, task):
    root = (
        DATA
        / "datasets"
        / ("cubit-inseg-v1" if source == "cubit" else "cif-selective-v1")
    )
    path = root / "manifest.json"
    manifest = json.loads(path.read_bytes())
    if source == "cubit":
        key = "0" if task == "fcd" else "1"
        rows = [
            r
            for r in manifest["rows"]
            if r["official_split"] == "test" and key in r["source_classes"]
        ]
        rows = sorted(
            rows, key=lambda r: sha256(r["source_image"].encode()).hexdigest()
        )[:24]
    else:
        rows = [r for r in manifest["rows"] if r["split"] == "reserve"]
    return root, path, rows


def reviewed_masks(rgb, labels, source, task):
    empty = np.zeros(rgb.shape[:2], dtype=bool)
    if source == "cubit":
        label = 1 if task == "fcd" else 4
        return {label: (labels[0 if label == 1 else 1], np.ones_like(empty))}
    valid = rgb.max(axis=2) > 4
    valid &= ~labels.get(4, empty)
    if task == "fcd":
        return {1: (labels.get(2, empty) | labels.get(3, empty), valid)}
    output = {4: (labels.get(6, empty), valid)}
    if 5 in labels:
        output[5] = (labels[5], valid & ~labels.get(1, empty))
    return output


def evaluate(task, version, output):
    spec = candidate(DATA, task, version)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = load(spec, device)
    reports = {}
    for source in ("cubit", "cif"):
        root, path, rows = source_rows(source, task)
        totals = defaultdict(lambda: [0, 0, 0])
        groups = defaultdict(lambda: [0, 0, 0])
        records = []
        for row in rows:
            rgb, source_masks, _ = load_image(root, row, source)
            reviewed = reviewed_masks(rgb, source_masks, source, task)
            maps = probabilities(model, rgb, len(spec.labels), device)
            group = row.get("site") or "cubit-building-identity-unresolved"
            for label, (target, valid) in reviewed.items():
                channel = spec.labels.index(label)
                predicted = (maps[channel] >= spec.thresholds[channel]) & valid
                real = target & valid
                counts = (
                    int((predicted & real).sum()),
                    int(predicted.sum()),
                    int(real.sum()),
                )
                for total, value in enumerate(counts):
                    totals[label][total] += value
                    groups[(group, label)][total] += value
                records.append(
                    {
                        "folder": row["folder"],
                        "group": group,
                        "label": label,
                        **metrics(*counts),
                    }
                )
            del maps
        reports[source] = {
            "manifest_sha256": digest(path),
            "rows": len(rows),
            "groups": len({row["group"] for row in records}),
            "aggregate": {
                str(label): metrics(*counts) for label, counts in totals.items()
            },
            "by_group": {
                f"{group}:{label}": metrics(*counts)
                for (group, label), counts in groups.items()
            },
            "images": records,
        }
        print(
            json.dumps(
                {
                    "source": source,
                    "task": task,
                    "rows": len(rows),
                    "aggregate": reports[source]["aggregate"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    result = {
        "task": task,
        "version": version,
        "weights_sha256": spec.digest,
        "thresholds": dict(zip(spec.names, spec.thresholds, strict=True)),
        "eligible": False,
        "scope": {
            "cubit": "muestra de prueba oficial, identidad de inmueble no acreditada",
            "cif": "reserva de sitios disjuntos, dominio infraestructura/puentes; clase 5 solo óxido visible",
        },
        "reports": reports,
    }
    with output.open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("fcd", "bfdd"))
    parser.add_argument("version")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evaluate(args.task, args.version, args.output)
