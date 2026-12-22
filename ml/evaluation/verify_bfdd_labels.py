"""Correlaciona los índices BFDD con los recuentos de su partición oficial publicada."""

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from ml.datasets.fetch import DATA

SOURCE = "https://www.mdpi.com/2075-5309/16/19/3942#table_body_display_buildings-16-03942-t001"
# Tabla 1: cantidad de imágenes positivas y píxeles en millones, redondeados a tres decimales.
# El entrenamiento oficial reúne fitting, calibration y validation.
PUBLISHED = {
    "crack": {"train": (683, 4.128), "test": (150, 0.549)},
    "erosion": {"train": (145, 1.201), "test": (43, 0.414)},
    "hollow": {"train": (342, 2.885), "test": (41, 0.175)},
    "surface_loss": {"train": (536, 5.122), "test": (48, 0.781)},
    "stain": {"train": (405, 5.379), "test": (67, 1.454)},
}


def verify(root: Path = DATA, *, read_masks=False):
    manifest_path = root / "bfdd.json"
    raw = manifest_path.read_bytes()
    manifest = json.loads(raw)
    if manifest["license"] != "CC BY 4.0" or len(manifest["rows"]) != 838:
        raise ValueError("El manifiesto no coincide con BFDD v1.")
    measured = {split: {i: [0, 0] for i in range(1, 6)} for split in ("train", "test")}
    totals = {"train": 0, "test": 0}
    base = root / "datasets/bfdd-v1/1/Dataset_1x"
    for row in manifest["rows"]:
        split = row["official"]
        totals[split] += 1
        counts = {int(k): v for k, v in row["classes"].items()}
        if read_masks:
            path = (base / row["mask"]).resolve()
            if (
                not path.is_relative_to(base.resolve())
                or hashlib.sha256(path.read_bytes()).hexdigest() != row["mask_sha256"]
            ):
                raise ValueError("Máscara modificada o ruta inválida.")
            with Image.open(path) as mask:
                pixels = np.bincount(np.asarray(mask).ravel())
            if counts != {i: int(n) for i, n in enumerate(pixels) if n}:
                raise ValueError("Recuento de máscara no coincide con manifiesto.")
        for i, pair in measured[split].items():
            number = counts.get(i, 0)
            pair[0] += int(number > 0)
            pair[1] += number
    if totals != {"train": 686, "test": 152}:
        raise ValueError("Partición oficial distinta de la publicación.")
    mapping = {}
    for index in range(1, 6):
        matches = [
            name
            for name, source in PUBLISHED.items()
            if all(
                measured[split][index][0] == source[split][0]
                and abs(measured[split][index][1] - source[split][1] * 1_000_000)
                <= (1500 if split == "train" else 500)
                for split in ("train", "test")
            )
        ]
        if len(matches) != 1:
            raise ValueError(f"Coincidencia ambigua para índice {index}: {matches}")
        mapping[index] = matches[0]
    if len(set(mapping.values())) != 5:
        raise ValueError("La correspondencia no es biyectiva.")
    return {
        "source": SOURCE,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "mapping": mapping,
        "official_split": totals,
        "counts": measured,
        "raw_masks_verified": read_masks,
        "building_independence": False,
    }


if __name__ == "__main__":
    print(
        json.dumps(verify(read_masks=True), ensure_ascii=False, separators=(",", ":"))
    )
