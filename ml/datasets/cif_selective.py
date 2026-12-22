"""Adquisición acotada de recortes CiF con grupos de sitio y polígonos originales."""

import argparse
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from itertools import combinations
from pathlib import Path
from threading import local

import requests
from PIL import Image, ImageDraw

from .fetch import DATA, digest

SOURCE = "ibm-research/cif-dataset"
API = "https://datasets-server.huggingface.co/parquet"
ROOT = DATA / "datasets/cif-selective-v1"
CLASSES = {
    1: "algae",
    2: "crack",
    3: "net_crack",
    4: "crack_with_precipitation",
    5: "rust",
    6: "spalling",
}
THREAD = local()
SHARDS = {"train_tiled": (0, 20, 40, 60, 79), "test_tiled": (0, 12, 23)}


def request(url, **kwargs):
    if not hasattr(THREAD, "session"):
        THREAD.session = requests.Session()
        THREAD.session.headers["User-Agent"] = (
            "Cota3D/1.0 (selective public dataset research)"
        )
    for attempt in range(3):
        response = THREAD.session.get(url, timeout=(15, 60), **kwargs)
        if response.status_code in (429, 502, 503, 504):
            delay = response.headers.get("Retry-After", "")
            if delay.isdigit() and int(delay) > 60:
                response.raise_for_status()
            response.close()
            time.sleep(int(delay) if delay.isdigit() else 4 * (attempt + 1))
            continue
        response.raise_for_status()
        return response
    raise RuntimeError("API CiF temporalmente no disponible.")


def valid_row(config, shard, index, row):
    if not row.get("site") or row["width"] != 1024 or row["height"] != 1024:
        return None
    parent = (
        row.get("file_name_original")
        or row.get("source_parent_image_id")
        or row.get("parent_image_id")
    )
    if parent is None:
        return None
    objects = row["objects"]
    categories = objects["category_id"]
    polygons = objects["segmentation"]
    if len(categories) != len(polygons) or any(c not in CLASSES for c in categories):
        return None
    for instance in polygons:
        if not instance or any(len(poly) < 6 or len(poly) % 2 for poly in instance):
            return None
        if any(not 0 <= coord <= 1024 for poly in instance for coord in poly):
            return None
    site = row["site"].strip()
    if not site:
        return None
    return {
        "config": config,
        "shard": shard,
        "row_idx": index,
        "image_id": row["image_id"],
        "file_name": row["file_name"],
        "site": site,
        "group": site.casefold(),
        "structure": row.get("structure"),
        "source_collection": row.get("source_collection"),
        "parent": str(parent),
        "source_parent_image_id": row.get("source_parent_image_id"),
        "tile_row": row.get("tile_row"),
        "tile_col": row.get("tile_col"),
        "material": row.get("material"),
        "objects": objects,
        "categories": sorted(set(categories)),
    }


def download_shard(file):
    config, filename, size = file["config"], file["filename"], file["size"]
    folder = ROOT / "shards" / config
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / filename
    meta = target.with_suffix(".json")
    if target.exists() and meta.exists():
        record = json.loads(meta.read_bytes())
        if target.stat().st_size != size or digest(target) != record["sha256"]:
            raise ValueError("Fragmento local modificado.")
        return record
    partial = target.with_suffix(".part")
    offset = partial.stat().st_size if partial.exists() else 0
    if offset > size:
        raise ValueError("Fragmento parcial excede longitud publicada.")
    if offset < size:
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        with request(file["url"], headers=headers, stream=True) as response:
            if offset and (
                response.status_code != 206
                or response.headers.get("Content-Range")
                != f"bytes {offset}-{size - 1}/{size}"
            ):
                if response.status_code != 200:
                    raise ValueError("Rango del fragmento incoherente.")
                offset = 0
            with partial.open("ab" if offset else "wb") as stream:
                for data in response.iter_content(1024**2):
                    if stream.tell() + len(data) > size:
                        raise ValueError("Fragmento excede longitud publicada.")
                    stream.write(data)
        if partial.stat().st_size != size:
            raise ValueError("Fragmento incompleto.")
    partial.rename(target)
    record = {
        "config": config,
        "file": target.relative_to(ROOT).as_posix(),
        "size": size,
        "source_url": file["url"],
        "sha256": digest(target),
    }
    meta.write_text(json.dumps(record, indent=2), encoding="utf8")
    print(
        f"Fragmento {config}/{filename}: {size // 1024**2} MiB verificado", flush=True
    )
    return record


def acquire_shards():
    available = request(API, params={"dataset": SOURCE}).json()["parquet_files"]
    selected = []
    for config, indices in SHARDS.items():
        files = sorted(
            (f for f in available if f["config"] == config), key=lambda f: f["filename"]
        )
        selected.extend(files[i] for i in indices)
    if sum(file["size"] for file in selected) > 1450 * 1024**2:
        raise ValueError("La selección de fragmentos excede el presupuesto.")
    with ThreadPoolExecutor(max_workers=2) as pool:
        return list(pool.map(download_shard, selected))


def metadata(shards):
    import pyarrow.parquet as pq

    rows = []
    for record in shards:
        file = pq.ParquetFile(ROOT / record["file"])
        columns = [name for name in file.schema_arrow.names if name != "image"]
        values = file.read(columns=columns).to_pylist()
        rows.extend(
            row
            for i, value in enumerate(values)
            if (row := valid_row(record["config"], record["file"], i, value))
            is not None
        )
    return rows


def rank(row):
    return sha256(f"{row['shard']}:{row['row_idx']}".encode()).hexdigest()


def balanced(rows, count, *, per_parent=3):
    rows = sorted(rows, key=rank)
    parent_counts = Counter()
    site_counts = Counter()
    class_counts = Counter()
    # The source categories remain distinct; no mapping to façade pathology is assumed here.
    selected = []
    while rows and len(selected) < count:
        available = [
            row
            for row in rows
            if parent_counts[(row["group"], row["parent"])] < per_parent
        ]
        if not available:
            break
        row = min(
            available,
            key=lambda item: (
                min(
                    (class_counts[c] for c in item["categories"]),
                    default=class_counts[0],
                ),
                site_counts[item["group"]],
                rank(item),
            ),
        )
        selected.append(row)
        rows.remove(row)
        parent_counts[(row["group"], row["parent"])] += 1
        site_counts[row["group"]] += 1
        class_counts.update(row["categories"] or [0])
    return selected


def plan(shards, count=1000):
    candidates = metadata(shards)
    unique = {(row["shard"], row["row_idx"]): row for row in candidates}
    train = [row for row in unique.values() if row["config"] == "train_tiled"]
    test = [row for row in unique.values() if row["config"] == "test_tiled"]
    training_sites = {row["group"] for row in train}
    choices = []
    for groups in combinations(sorted({row["group"] for row in test}), 2):
        holdout = set(groups)
        if len(training_sites - holdout) < 2:
            continue
        candidate = [row for row in test if row["group"] in holdout]
        counts = Counter(
            category for row in candidate for category in row["categories"]
        )
        score = (
            min(counts[c] for c in (2, 3, 4, 5, 6)),
            len({(row["group"], row["parent"]) for row in candidate}),
        )
        choices.append((score, groups, candidate))
    if not choices:
        raise ValueError(
            "No hay suficientes sitios identificables y mutuamente separados."
        )
    _, groups, candidate = max(choices, key=lambda value: value[:2])
    holdout = set(groups)
    reserve = balanced(candidate, count // 4)
    train = balanced(
        [row for row in train if row["group"] not in holdout], count - len(reserve)
    )
    if (
        len({row["group"] for row in reserve}) < 2
        or len({row["group"] for row in train}) < 2
    ):
        raise ValueError(
            "No hay suficientes sitios identificables y mutuamente separados."
        )
    for row in train:
        row["split"] = "train"
    for row in reserve:
        row["split"] = "reserve"
    return train + reserve


def mask_images(objects):
    images = {}
    for category, instance in zip(
        objects["category_id"], objects["segmentation"], strict=True
    ):
        mask = images.setdefault(category, Image.new("L", (1024, 1024)))
        draw = ImageDraw.Draw(mask)
        for polygon in instance:
            coordinates = [
                (min(1023, round(x)), min(1023, round(y)))
                for x, y in zip(polygon[::2], polygon[1::2], strict=True)
            ]
            draw.polygon(coordinates, fill=255)
    return images


def acquire_row(row, content):
    name = f"{row['config']}-{Path(row['shard']).stem}-{row['row_idx']:06d}"
    directory = ROOT / row["split"] / name
    directory.mkdir(parents=True, exist_ok=True)
    manifest = directory / "record.json"
    if manifest.exists():
        record = json.loads(manifest.read_bytes())
        if digest(directory / record["image"]) != record["sha256"] or any(
            digest(directory / mask["file"]) != mask["sha256"]
            for mask in record["masks"].values()
        ):
            raise ValueError(f"Archivo local modificado: {name}")
        return record
    if len(content) > 1024 * 1024:
        raise ValueError("Recorte superior al presupuesto individual.")
    with Image.open(BytesIO(content)) as image:
        if image.size != (1024, 1024) or image.format not in ("JPEG", "PNG"):
            raise ValueError("Recorte distinto de la imagen declarada.")
        image_path = directory / (
            "image.jpg" if image.format == "JPEG" else "image.png"
        )
        image.verify()
    image_path.write_bytes(content)
    masks = {}
    for category, mask in mask_images(row["objects"]).items():
        filename = f"class-{category}.png"
        mask.save(directory / filename)
        masks[str(category)] = {
            "file": filename,
            "sha256": digest(directory / filename),
        }
    record = dict(row)
    record.update(
        image=image_path.name,
        sha256=sha256(content).hexdigest(),
        bytes=len(content),
        masks=masks,
        folder=directory.relative_to(ROOT).as_posix(),
    )
    manifest.write_text(
        json.dumps(record, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    return record


def extract(rows):
    import pyarrow.parquet as pq

    by_file = defaultdict(list)
    for row in rows:
        by_file[row["shard"]].append(row)
    records = []
    for name, selected in by_file.items():
        table = pq.read_table(ROOT / name, columns=["image"])
        contents = (
            table.take([row["row_idx"] for row in selected]).column("image").to_pylist()
        )
        for row, image in zip(selected, contents, strict=True):
            records.append(acquire_row(row, image["bytes"]))
        print(f"{len(records)}/{len(rows)} recortes verificados", flush=True)
    return records


def prepare(count=1000, *, plan_only=False):
    if not 200 <= count <= 1000:
        raise ValueError("Seleccionar entre 200 y 1000 recortes.")
    ROOT.mkdir(parents=True, exist_ok=True)
    plan_file = ROOT / "selection.json"
    if plan_file.exists():
        saved = json.loads(plan_file.read_bytes())
        rows, shards = saved["rows"], saved["shards"]
        if len(rows) > count:
            raise ValueError("El plan existente excede el límite pedido.")
    else:
        shards = acquire_shards()
        rows = plan(shards, count)
        plan_file.write_text(
            json.dumps(
                {"source": SOURCE, "shards": shards, "rows": rows},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf8",
        )
    statistics = {
        "selected": len(rows),
        "splits": Counter(row["split"] for row in rows),
        "groups": {
            split: len({r["group"] for r in rows if r["split"] == split})
            for split in ("train", "reserve")
        },
        "classes": Counter(c for row in rows for c in row["categories"]),
    }
    if plan_only:
        return statistics
    print(json.dumps(statistics), flush=True)
    records = extract(rows)
    summary = {
        "source": "https://huggingface.co/datasets/ibm-research/cif-dataset",
        "license": "CDLA Permissive 2.0",
        "annotation": "https://arxiv.org/abs/2605.18413",
        "classes": CLASSES,
        "sampling": "ocho fragmentos distribuidos, SHA estable, equilibrio de clases y sitios, máximo tres recortes por padre y separación entre sitios",
        "scope": "infraestructura, predominantemente puentes; clases originales, no equivalencia automática de manchas",
        "shards": shards,
        "rows": records,
        "bytes_images": sum(row["bytes"] for row in records),
        "eligible": False,
    }
    (ROOT / "manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    return {
        "downloaded": len(records),
        "image_bytes": summary["bytes_images"],
        "mask_count": sum(len(row["masks"]) for row in records),
        "manifest_sha256": digest(ROOT / "manifest.json"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare(args.count, plan_only=args.plan_only), ensure_ascii=False))
