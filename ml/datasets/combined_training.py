"""Prepara recortes trazables de CUBIT/CiF y combina con DamSegment sin tocar reservas."""

import json
from collections import Counter
from hashlib import sha256

import cv2
import numpy as np
from PIL import Image

from .fetch import DATA, digest

PATCH = 640
OUTPUT = DATA / "datasets/cota-multisource-train-v1"
ALLOWED_LICENSES = {"CC BY 4.0", "CDLA Permissive 2.0"}


def load_image(root, row, source):
    folder = root / row["folder"]
    image = folder / ("image.jpg" if source == "cubit" else row["image"])
    image_sha = row["image_sha256"] if source == "cubit" else row["sha256"]
    if digest(image) != image_sha:
        raise ValueError("Cambió la foto original.")
    rgb = np.asarray(Image.open(image).convert("RGB"))
    labels = {}
    for key, info in row["masks"].items():
        path = folder / info["file"]
        if digest(path) != info["sha256"]:
            raise ValueError("Cambió una máscara original.")
        mask = np.asarray(Image.open(path))
        if mask.shape != rgb.shape[:2] or mask.dtype != np.uint8:
            raise ValueError("Máscara no corresponde al original.")
        labels[int(key)] = mask != 0
    return rgb, labels, image_sha


def indexed(rgb, labels, row, source):
    shape = rgb.shape[:2]
    empty = np.zeros(shape, dtype=bool)
    if source == "cubit":
        channels = {1: labels.get(0, empty), 4: labels.get(1, empty)}
        ignored = empty.copy()
        positive_only = []
    else:
        channels = {
            1: labels.get(2, empty) | labels.get(3, empty),
            4: labels.get(6, empty),
        }
        # CiF rust is only a subtype of visible stains; other stains aren't annotated.
        # Use concrete bridge positives, retaining harbor rusty structures as unknown.
        rust = labels.get(5, empty)
        positive_only = [5] if row["group"] == "stenungsund bridge" else []
        if positive_only:
            channels[5] = rust
        ignored = labels.get(1, empty) | labels.get(4, empty)
        if not positive_only:
            ignored |= rust
    target = np.zeros(shape, dtype=np.uint8)
    overlap = np.zeros(shape, dtype=bool)
    for label, mask in channels.items():
        overlap |= (target != 0) & mask
        target[mask] = label
    if source == "cif":
        ignored |= (rgb.max(axis=2) <= 4) & (target == 0)
    target[ignored | overlap] = 255
    return target, positive_only


def locations(target, seed):
    rng = np.random.default_rng(seed)
    height, width = target.shape
    if min(height, width) < PATCH:
        raise ValueError("Original menor que el tamaño de recorte.")
    output = []
    for label in (1, 4, 5):
        ys, xs = np.nonzero(target == label)
        if not len(xs):
            continue
        # One positive per class, and a second if a different part of the lesion is available.
        for n in range(2 if min(height, width) > 1500 else 1):
            i = rng.integers(len(xs))
            left = min(
                max(int(xs[i]) - PATCH // 2 + int(rng.integers(-90, 91)), 0),
                width - PATCH,
            )
            top = min(
                max(int(ys[i]) - PATCH // 2 + int(rng.integers(-90, 91)), 0),
                height - PATCH,
            )
            box = (left, top)
            if box not in output:
                output.append(box)
    if seed % 4 == 0 or not output:
        for _ in range(12):
            left, top = (
                int(rng.integers(width - PATCH + 1)),
                int(rng.integers(height - PATCH + 1)),
            )
            tile = target[top : top + PATCH, left : left + PATCH]
            if (
                np.count_nonzero((tile != 0) & (tile != 255)) == 0
                and np.count_nonzero(tile == 0) >= PATCH**2 // 2
            ):
                if (left, top) not in output:
                    output.append((left, top))
                break
    return output


def prepare_source(source, root, rows):
    output = []
    for number, row in enumerate(rows):
        if (
            row.get("official_split") if source == "cubit" else row.get("split")
        ) != "train":
            continue
        name = sha256(row["folder"].encode()).hexdigest()[:18]
        folder = OUTPUT / source / name
        folder.mkdir(parents=True, exist_ok=True)
        record_path = folder / "records.json"
        reviewed_classes = (
            [1, 4]
            if source == "cif"
            else [
                label
                for key, label in (("0", 1), ("1", 4))
                if key in row["source_classes"]
            ]
        )
        if record_path.exists():
            records = json.loads(record_path.read_bytes())
            if any(
                record["reviewed_classes"] != reviewed_classes for record in records
            ):
                for record in records:
                    record["reviewed_classes"] = reviewed_classes
                record_path.write_text(
                    json.dumps(records, separators=(",", ":")), encoding="utf8"
                )
            output.extend(records)
            continue
        rgb, labels, original_sha = load_image(root, row, source)
        target, positive_only = indexed(rgb, labels, row, source)
        group = (
            "cubit-inseg-unidentified-buildings"
            if source == "cubit"
            else "cif:" + row["group"]
        )
        license = "CC BY 4.0" if source == "cubit" else "CDLA Permissive 2.0"
        records = []
        for index, (left, top) in enumerate(
            locations(target, int(original_sha[:12], 16))
        ):
            image = rgb[top : top + PATCH, left : left + PATCH]
            mask = target[top : top + PATCH, left : left + PATCH]
            if np.count_nonzero(mask != 255) < PATCH**2 // 4:
                continue
            image_path, mask_path = folder / f"{index}.jpg", folder / f"{index}.png"
            if not cv2.imwrite(
                str(image_path),
                cv2.cvtColor(image, cv2.COLOR_RGB2BGR),
                [cv2.IMWRITE_JPEG_QUALITY, 95],
            ):
                raise OSError("No se pudo guardar recorte.")
            Image.fromarray(mask).save(mask_path)
            classes = {str(label): int((mask == label).sum()) for label in (1, 4, 5)}
            records.append(
                {
                    "image": image_path.relative_to(DATA).as_posix(),
                    "mask": mask_path.relative_to(DATA).as_posix(),
                    "image_sha256": digest(image_path),
                    "mask_sha256": digest(mask_path),
                    "size": [PATCH, PATCH],
                    "source_id": source,
                    "license": license,
                    "group": group,
                    "split": "train",
                    "reviewed_classes": reviewed_classes,
                    "positive_only_classes": positive_only,
                    "classes": classes,
                    "source_folder": row["folder"],
                    "source_original_sha256": original_sha,
                    "crop": [left, top, PATCH, PATCH],
                }
            )
        record_path.write_text(
            json.dumps(records, separators=(",", ":")), encoding="utf8"
        )
        output.extend(records)
        if (number + 1) % 200 == 0:
            print(f"{source}: {number + 1} originales procesados", flush=True)
    return output


def prepare():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    dam_path = DATA / "damsegment-train.json"
    dam = json.loads(dam_path.read_bytes())
    rows = [
        dict(row, source_id="damsegment", license="CC BY 4.0", positive_only_classes=[])
        for row in dam["rows"]
    ]
    sources = {
        "damsegment": {
            "manifest": dam_path.name,
            "sha256": digest(dam_path),
            "license": "CC BY 4.0",
        }
    }
    for source, name in (("cubit", "cubit-inseg-v1"), ("cif", "cif-selective-v1")):
        root = DATA / "datasets" / name
        manifest = root / "manifest.json"
        data = json.loads(manifest.read_bytes())
        if data["license"] not in ALLOWED_LICENSES:
            raise ValueError("Licencia externa no reconocida.")
        rows.extend(prepare_source(source, root, data["rows"]))
        sources[source] = {
            "manifest": manifest.relative_to(DATA).as_posix(),
            "sha256": digest(manifest),
            "license": data["license"],
        }
    seen = set()
    unique = []
    for row in rows:
        if row["image_sha256"] not in seen:
            unique.append(row)
            seen.add(row["image_sha256"])
    manifest_path = DATA / "cota-multisource-train-v1.json"
    manifest_path.write_text(
        json.dumps(
            {"licenses": sorted(ALLOWED_LICENSES), "sources": sources, "rows": unique},
            separators=(",", ":"),
        ),
        encoding="utf8",
    )
    return {
        "pairs": len(unique),
        "duplicates_removed": len(rows) - len(unique),
        "sources": Counter(r["source_id"] for r in unique),
        "positive_images": {
            label: sum(r["classes"].get(str(label), 0) > 0 for r in unique)
            for label in (1, 4, 5)
        },
        "sha256": digest(manifest_path),
    }


if __name__ == "__main__":
    print(json.dumps(prepare(), ensure_ascii=False))
