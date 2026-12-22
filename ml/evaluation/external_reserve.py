"""Audita la reserva externa y, cuando haya máscaras revisadas, evalúa los pilotos fijos."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from ml.datasets.fetch import DATA, digest

LABELS = {0, 1, 4, 5, 255}  # Fondo, fisura, pérdida, mancha, zona no evaluable.


def local_file(base, name):
    if not isinstance(name, str) or Path(name).name != name:
        raise ValueError("Ruta de archivo fuera de la reserva.")
    return base / name


def mask_pixels(path, row):
    if digest(path) != row["mask_sha256"]:
        raise ValueError("Huella de máscara distinta.")
    with Image.open(path) as mask:
        if (
            mask.mode not in ("L", "P")
            or mask.size != (row["width"], row["height"])
            or mask.getexif().get(274, 1) != 1
        ):
            raise ValueError("Máscara fuera de las coordenadas originales orientadas.")
        pixels = np.asarray(mask)
        if not set(np.unique(pixels)).issubset(LABELS):
            raise ValueError("Etiquetas externas desconocidas.")
        return pixels.copy()


def audit(path, data=DATA, *, include_support=False):
    manifest = json.loads(path.read_bytes())
    rows = manifest["rows"]
    if not rows or manifest["expected"] < len(rows):
        raise ValueError("Tamaño de reserva incoherente.")
    seen = set()
    previous = set()
    for task in ("fcd", "bfdd"):
        old = json.loads((data / f"{task}.json").read_bytes())
        previous.update(row["image_sha256"] for row in old["rows"])
    reviewed = 0
    support = {}
    for row in rows:
        if any(
            not row.get(field)
            for field in ("building", "source", "author", "license", "license_url")
        ):
            raise ValueError("Falta identidad del inmueble o procedencia.")
        image = local_file(path.parent, row["image"])
        actual = digest(image)
        if actual != row["sha256"] or actual in seen or actual in previous:
            raise ValueError(
                "Huella de original distinta o repetida en otra partición."
            )
        seen.add(actual)
        with Image.open(image) as photo:
            size = photo.size
            if photo.getexif().get(274, 1) in (5, 6, 7, 8):
                size = size[::-1]
        if size != (row["width"], row["height"]):
            raise ValueError("Dimensiones de original distintas.")
        if row["review_status"] == "approved":
            reviewers = row.get("reviewers", [])
            if (
                any(not isinstance(v, str) or not v.strip() for v in reviewers)
                or len(set(reviewers)) < 2
            ):
                raise ValueError(
                    "Se requieren las dos revisiones humanas documentadas."
                )
            pixels = mask_pixels(local_file(path.parent, row["mask"]), row)
            if include_support:
                support[row["image"]] = {
                    "building": row["building"],
                    "evaluated_pixels": int((pixels != 255).sum()),
                    "classes": {
                        label: int((pixels == label).sum()) for label in (1, 4, 5)
                    },
                }
            reviewed += 1
        elif row["review_status"] != "pending":
            raise ValueError("Estado de revisión desconocido.")
    summary = {
        "images": len(rows),
        "expected": manifest["expected"],
        "buildings": len({r["building"] for r in rows}),
        "reviewed": reviewed,
        "ready_for_preliminary_evaluation": reviewed
        == len(rows)
        == manifest["expected"],
        "manifest_sha256": digest(path),
        "eligible": False,
    }
    if include_support:
        summary["support"] = support
    return summary


def evaluate(path, data=DATA, *, fcd_version="pilot01", bfdd_version="pilot01"):
    summary = audit(path, data)
    if not summary["ready_for_preliminary_evaluation"]:
        raise ValueError("Reserva incompleta o máscaras pendientes de revisión humana.")
    import torch

    from ml.inference.registry import candidate
    from ml.inference.tiled import load, probabilities

    from .evaluate import metrics

    rows = json.loads(path.read_bytes())["rows"]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    results = {}
    for task, version in (("fcd", fcd_version), ("bfdd", bfdd_version)):
        spec = candidate(data, task, version)
        model = load(spec, device)
        groups = {}
        images = []
        for row in rows:
            target = mask_pixels(local_file(path.parent, row["mask"]), row)
            with Image.open(local_file(path.parent, row["image"])) as photo:
                rgb = np.asarray(ImageOps.exif_transpose(photo).convert("RGB"))
            probability = probabilities(model, rgb, len(spec.labels), device)
            valid = target != 255
            counts = []
            for label, threshold, channel in zip(
                spec.labels, spec.thresholds, probability, strict=True
            ):
                real = target == label
                predicted = (channel >= threshold) & valid
                counts.append(
                    [
                        int((predicted & real).sum()),
                        int(predicted.sum()),
                        int(real.sum()),
                    ]
                )
            if row["building"] not in groups:
                groups[row["building"]] = np.zeros(
                    (len(spec.labels), 3), dtype=np.int64
                )
            groups[row["building"]] += np.asarray(counts)
            images.append(
                {
                    "image": row["image"],
                    "building": row["building"],
                    "evaluated_pixels": int(valid.sum()),
                    "classes": {
                        name: metrics(*values)
                        for name, values in zip(spec.names, counts, strict=True)
                    },
                }
            )
        totals = np.sum(list(groups.values()), axis=0)
        results[task] = {
            "version": spec.version,
            "weights_sha256": spec.digest,
            "thresholds": dict(zip(spec.names, spec.thresholds)),
            "buildings": {
                key: {
                    name: metrics(*map(int, values))
                    for name, values in zip(spec.names, counts, strict=True)
                }
                for key, counts in groups.items()
            },
            "images": images,
            "aggregate": {
                name: dict(
                    **metrics(*map(int, values)),
                    positive_buildings=int(
                        sum(group[i, 2] > 0 for group in groups.values())
                    ),
                )
                for i, (name, values) in enumerate(zip(spec.names, totals, strict=True))
            },
        }
        del model
    return dict(**summary, experimental=True, device=device, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--evaluate", type=Path, metavar="REPORT")
    parser.add_argument("--fcd-version", default="pilot01")
    parser.add_argument("--bfdd-version", default="pilot01")
    args = parser.parse_args()
    if args.evaluate:
        result = evaluate(
            args.manifest, fcd_version=args.fcd_version, bfdd_version=args.bfdd_version
        )
        with args.evaluate.open("x", encoding="utf8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
        print(
            json.dumps(
                {key: value for key, value in result.items() if key != "results"}
            )
        )
    else:
        print(json.dumps(audit(args.manifest)))
