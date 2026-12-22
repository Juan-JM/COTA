"""Verifica pares y crea los índices antes de muestrear parches."""

import json, re, random
from collections import Counter, defaultdict
import numpy as np
import cv2
from PIL import Image

if __package__:
    from .fetch import DATA, digest
else:
    from fetch import DATA, digest


def inspect(image, mask, allowed):
    with Image.open(image) as rgb, Image.open(mask) as label:
        if (
            rgb.size != label.size
            or rgb.getexif().get(274, 1) != 1
            or label.getexif().get(274, 1) != 1
        ):
            raise ValueError("Orientación o dimensiones")
        if rgb.mode != "RGB" or label.mode not in ("P", "L"):
            raise ValueError("Canales incorrectos")
        pixels = np.asarray(label)
        counts = np.bincount(pixels.ravel())
        classes = {int(i): int(n) for i, n in enumerate(counts) if n}
        if set(classes) - allowed:
            raise ValueError(f"Índice desconocido: {classes}")
        gray = cv2.resize(
            np.asarray(rgb.convert("L")), (9, 8), interpolation=cv2.INTER_AREA
        )
        dhash = int.from_bytes(np.packbits(gray[:, 1:] > gray[:, :-1]).tobytes())
        return dict(
            size=rgb.size,
            classes=classes,
            image_sha256=digest(image),
            mask_sha256=digest(mask),
            dhash=dhash,
        )


def pairs(key, base):
    if key == "fcd":
        for img in sorted(base.glob("*/*.jpg")):
            group = re.search(r"(cr\d+)_v", img.name)[1]
            yield img, img.with_name(img.stem + "_mask.png"), group, img.parent.name
    else:
        samples = set()
        for split in ("train", "test"):
            for name in (base / f"{split}.txt").read_text().split():
                if not re.fullmatch(r"DJI_\d{14}_\d{4}", name) or name in samples:
                    raise ValueError(name)
                samples.add(name)
                yield (
                    base / f"RGB/{name}.JPG",
                    base / f"Label/{name}.png",
                    name[:12],
                    split,
                )


def previews(key, base, rows):
    # Selección de desarrollo. No abrir imágenes de prueba para elegir el modelo.
    values = [1] if key == "fcd" else list(range(1, 6))
    grid = []
    for value in values:
        eligible = [
            r
            for r in rows
            if r["split"] == "train" and r["classes"].get(value, 0) > 120
        ]
        pics = []
        for r in random.Random(41).sample(eligible, min(len(eligible), 4)):
            im = cv2.imread(str(base / r["image"]))
            y = np.asarray(Image.open(base / r["mask"])) == value
            contours, _ = cv2.findContours(
                y.astype("uint8"), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
            )
            cv2.drawContours(im, contours, -1, (0, 255, 255), 1)
            cv2.putText(
                im, str(value), (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2
            )
            pics.append(cv2.resize(im, (320, 256)))
        if len(pics) == 4:
            grid.append(np.hstack(pics))
    if grid:
        cv2.imwrite(str(DATA / f"{key}-review.jpg"), np.vstack(grid))


def prepare(key):
    path = DATA / ("datasets/fcd108/v1" if key == "fcd" else "datasets/bfdd-v1/1")
    base = path if key == "fcd" else path / "Dataset_1x"
    origin = json.loads((path / "origin.json").read_text())
    if origin.get("license") != "CC BY 4.0":
        raise ValueError("Licencia por verificar")
    rows = []
    duplicates = []
    seen = {}
    groups = defaultdict(set)
    similar = []
    for img, mask, group, official in pairs(key, base):
        r = inspect(img, mask, {0, 1, 2} if key == "fcd" else set(range(6)))
        r.update(
            image=img.relative_to(base).as_posix(),
            mask=mask.relative_to(base).as_posix(),
            group=group,
            official=official,
        )
        for prev in rows:
            if (r["dhash"] ^ prev["dhash"]).bit_count() <= 3 and prev["group"] != group:
                similar.append([prev["image"], r["image"]])
        signature = (group, r["mask_sha256"])
        if r["image_sha256"] in seen:
            if seen[r["image_sha256"]] != signature:
                raise ValueError("Duplicado incompatible")
            duplicates.append(r["image"])
            continue
        seen[r["image_sha256"]] = signature
        groups[group].add(official)
        rows.append(r)
    if len(rows) + len(duplicates) != len(
        list(base.glob("*/*_mask.png" if key == "fcd" else "Label/*.png"))
    ) or len(rows) + len(duplicates) != (281 if key == "fcd" else 838):
        raise ValueError("Pares incompletos")
    order = sorted(groups)
    random.Random(41).shuffle(order)
    for r in rows:
        if key == "fcd":
            idx = order.index(r["group"])
            r["split"] = "test" if idx < 6 else "valid" if idx < 12 else "train"
        else:
            # Mantener prueba oficial. Aislar una jornada completa para validar.
            r["split"] = "excluded"
            if r["official"] == "test":
                if r["group"] == "DJI_20250624":
                    r["split"] = "test"
            elif r["group"] != "DJI_20250624":
                r["split"] = "valid" if r["group"] == "DJI_20250626" else "train"
    counts = Counter(r["split"] for r in rows)
    index = dict(
        duplicates=duplicates,
        source=origin["id"],
        license=origin["license"],
        revision=origin["revision"],
        author=origin["author"],
        url=origin["page"],
        groups=len(groups),
        official_overlap=sum(len(x) > 1 for x in groups.values()),
        near_duplicates=similar,
        counts=counts,
        rows=rows,
    )
    target = DATA / f"{key}.json"
    target.write_text(json.dumps(index, indent=2))
    print(
        key,
        counts,
        len(groups),
        index["official_overlap"],
        len(similar),
        digest(target),
    )
    for part in counts:
        print(
            part, Counter(c for r in rows if r["split"] == part for c in r["classes"])
        )
    previews(key, base, rows)


if __name__ == "__main__":
    import sys

    for name in sys.argv[1:]:
        prepare(name)
