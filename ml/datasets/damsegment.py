"""Importa exclusivamente los pares anotados de DamSegment para entrenamiento adicional."""

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image

from .fetch import DATA, digest

ARCHIVE_SHA = "d87849a70d7a2e280e49d3687d89a5850902804554a35d779c941ea71ffcff1a"


def prepare(data=DATA):
    folder = data / "datasets/damsegment-v1"
    archive_path = folder / "Damage Segmentaion.zip"
    if digest(archive_path) != ARCHIVE_SHA:
        raise ValueError("Huella del ZIP DamSegment distinta.")
    output = folder / "indexed"
    output.mkdir(exist_ok=True)
    rows = []
    with ZipFile(archive_path) as archive:
        names = set(archive.namelist())
        for index, image_name in enumerate(
            sorted(n for n in names if "/Images/" in n and n.lower().endswith(".jpg"))
        ):
            root, name = image_name.rsplit("/Images/", 1)
            stem = Path(name).stem
            mask_name = f"{root}/Labels/Mask/{stem}_mask.png"
            original = archive.read(image_name)
            with (
                Image.open(BytesIO(original)) as image,
                Image.open(BytesIO(archive.read(mask_name))) as mask,
            ):
                if (
                    image.size != (640, 640)
                    or mask.size != image.size
                    or mask.mode != "RGB"
                ):
                    raise ValueError(f"Par incompatible: {image_name}")
                pixels = np.asarray(mask)
                crack = (pixels == [255, 0, 0]).all(2)
                spall = (pixels == [0, 0, 255]).all(2)
                background = (pixels == [0, 0, 0]).all(2)
                if not (crack | spall | background).all():
                    raise ValueError(f"Color de máscara desconocido: {mask_name}")
                indexed = np.zeros((640, 640), dtype=np.uint8)
                indexed[crack] = 1
                indexed[spall] = 4
            image_path = output / f"{index:04}.jpg"
            mask_path = output / f"{index:04}.png"
            image_path.write_bytes(original)
            Image.fromarray(indexed).save(mask_path)
            rows.append(
                {
                    "image": image_path.relative_to(data).as_posix(),
                    "mask": mask_path.relative_to(data).as_posix(),
                    "image_sha256": digest(image_path),
                    "mask_sha256": digest(mask_path),
                    "size": [640, 640],
                    "group": "damsegment-one-dam",
                    "split": "train",
                    "reviewed_classes": [1, 4],
                    "classes": {"1": int(crack.sum()), "4": int(spall.sum())},
                    "archive_image": image_name,
                }
            )
    if len(rows) != 1500 or len({row["image_sha256"] for row in rows}) != len(rows):
        raise ValueError("Número de imágenes o unicidad de DamSegment incoherentes.")
    manifest = {
        "source": "https://data.mendeley.com/datasets/z5z6gtt5t4/1",
        "license": "CC BY 4.0",
        "archive_sha256": ARCHIVE_SHA,
        "group": "damsegment-one-dam",
        "rows": rows,
    }
    target = data / "damsegment-train.json"
    target.write_text(json.dumps(manifest, indent=2), encoding="utf8")
    return {
        "pairs": len(rows),
        "crack_images": sum(r["classes"]["1"] > 0 for r in rows),
        "spalling_images": sum(r["classes"]["4"] > 0 for r in rows),
        "manifest_sha256": digest(target),
    }


if __name__ == "__main__":
    print(json.dumps(prepare()))
