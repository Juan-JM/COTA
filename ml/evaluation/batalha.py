"""Reserva externa de eflorescencia del monasterio de Batalha, una sola clase e inmueble."""

import argparse
import hashlib
import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageOps

from ml.datasets.fetch import DATA, digest

FOLDER = DATA / "datasets/batalha-efflorescence-v1"
ARCHIVE_SHA = "51bca5ec6fb40c778d4fcc84bb6951a570f36efe7188da627277af4d67939abd"


def prepare(folder=FOLDER):
    archive = folder / "Efflorescence_Limesstone.zip"
    if digest(archive) != ARCHIVE_SHA:
        raise ValueError("Huella del ZIP Batalha distinta.")
    rows = []
    with ZipFile(archive) as source:
        photos = {
            Path(n).stem.casefold(): n
            for n in source.namelist()
            if n.startswith("Efflorescence_imagens/")
            and Path(n).suffix.lower() in (".jpg", ".jpeg")
        }
        masks = {
            Path(n).stem.casefold(): n
            for n in source.namelist()
            if n.startswith("Efflorescence_masks/") and Path(n).suffix.lower() == ".png"
        }
        for name in sorted(photos.keys() & masks.keys()):
            image_bytes, mask_bytes = (
                source.read(photos[name]),
                source.read(masks[name]),
            )
            with (
                Image.open(BytesIO(image_bytes)) as image,
                Image.open(BytesIO(mask_bytes)) as mask,
            ):
                size = image.size
                if image.getexif().get(274, 1) in (5, 6, 7, 8):
                    size = size[::-1]
                if mask.mode != "L" or mask.size != size:
                    raise ValueError(f"Dimensiones de reserva incorrectas: {name}")
                pixels = np.asarray(mask)
                if (
                    any(value not in (0, 255) for value in mask.getextrema())
                    or not np.isin(pixels, [0, 255]).all()
                ):
                    raise ValueError(f"Máscara no binaria: {name}")
                positive = int((pixels == 255).sum())
            rows.append(
                {
                    "image": photos[name],
                    "mask": masks[name],
                    "size": size,
                    "positive_pixels": positive,
                    "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
                    "mask_sha256": hashlib.sha256(mask_bytes).hexdigest(),
                }
            )
    if len(rows) != 99:
        raise ValueError("Número de pares distinto del inventario.")
    index = {
        "license": "CC BY 4.0",
        "building": "monasterio-de-batalha-portugal",
        "class": 5,
        "scope": "eflorescencia visible, subconjunto de manchas",
        "archive_sha256": ARCHIVE_SHA,
        "source": "https://zenodo.org/records/21453438",
        "annotation": "10.1016/j.jobe.2026.116924",
        "unpaired": sorted(photos.keys() - masks.keys()),
        "rows": rows,
        "eligible": False,
    }
    (folder / "index.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return {
        "pairs": len(rows),
        "positive_images": sum(row["positive_pixels"] > 0 for row in rows),
        "unpaired": index["unpaired"],
        "groups": 1,
        "eligible": False,
    }


def evaluate(version, output, count=6, folder=FOLDER):
    import torch

    from ml.evaluation.evaluate import metrics
    from ml.inference.registry import candidate
    from ml.inference.tiled import load, probabilities

    index_file = folder / "index.json"
    index = json.loads(index_file.read_bytes())
    archive = folder / "Efflorescence_Limesstone.zip"
    if digest(archive) != index["archive_sha256"]:
        raise ValueError("Cambió el archivo de reserva.")
    if not 1 <= count <= len(index["rows"]):
        raise ValueError("Tamaño de muestra incorrecto.")
    rows = sorted(
        index["rows"], key=lambda r: hashlib.sha256(r["image"].encode()).digest()
    )[:count]
    spec = candidate(DATA, "bfdd", version)
    channel = spec.labels.index(5)
    threshold = spec.thresholds[channel]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = load(spec, device)
    hit = found = real = 0
    results = []
    with ZipFile(archive) as source:
        for row in rows:
            image_bytes, mask_bytes = (
                source.read(row["image"]),
                source.read(row["mask"]),
            )
            if (
                hashlib.sha256(image_bytes).hexdigest() != row["image_sha256"]
                or hashlib.sha256(mask_bytes).hexdigest() != row["mask_sha256"]
            ):
                raise ValueError("Cambió un par de reserva.")
            with (
                Image.open(BytesIO(image_bytes)) as image,
                Image.open(BytesIO(mask_bytes)) as mask,
            ):
                rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
                positive = np.asarray(mask) == 255
            predicted = (
                probabilities(model, rgb, len(spec.labels), device)[channel]
                >= threshold
            )
            counts = (
                int((predicted & positive).sum()),
                int(predicted.sum()),
                int(positive.sum()),
            )
            hit += counts[0]
            found += counts[1]
            real += counts[2]
            results.append({"image": row["image"], **metrics(*counts)})
    report = {
        "experimental": True,
        "eligible": False,
        "scope": index["scope"],
        "building": index["building"],
        "selection": "SHA-256 del nombre, sin selección por resultado",
        "images": results,
        "index_sha256": digest(index_file),
        "model_version": version,
        "weights_sha256": spec.digest,
        "threshold": threshold,
        "device": device,
        "aggregate": metrics(hit, found, real),
    }
    with output.open("x", encoding="utf8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    return {
        "sample": len(rows),
        "version": version,
        **report["aggregate"],
        "eligible": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", type=Path)
    parser.add_argument("--version", default="pilot01")
    parser.add_argument("--count", type=int, default=6)
    args = parser.parse_args()
    print(
        json.dumps(
            evaluate(args.version, args.evaluate, args.count)
            if args.evaluate
            else prepare()
        )
    )
