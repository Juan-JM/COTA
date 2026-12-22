"""Adquisición selectiva de imágenes y polígonos públicos CUBIT-InSeg."""

import argparse
import json
import struct
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO, RawIOBase
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import requests
from PIL import Image, ImageDraw

from .fetch import DATA, digest

ROOT = DATA / "datasets/cubit-inseg-v1"
SOURCE = "https://github.com/BenyunZhao/CUBIT-InSeg"
FILES = {
    "train": {
        "images": ("1LEaYyASd7nHL-RryO1i-ucF2X5NAikqo", 15034071180),
        "labels": ("1KEYRaHPRZ6G3ScoOOsFjzDYDzOzVXeUg", 248950377),
    },
    "val": {
        "images": ("1lO3fmx-d1z2MMZY7IWH7qElima_tlRC9", 1853116822),
        "labels": ("18mcByc-ewyaVRmU24dI31T0t7HVsvdvm", 30763780),
    },
    "test": {
        "images": ("1tMuYgRsIwuc0JMvF3Gx3YcrAgcDLMyds", 1861617729),
        "labels": ("1_qUAxyGrJhzMpJj8HrD2x7xz2DANzJEj", 30772180),
    },
}


class DriveRange(RawIOBase):
    """Lector público de rangos, limitado a entradas individuales del ZIP."""

    def __init__(self, id, size):
        self.id, self.size, self.position = id, size, 0
        self.session = requests.Session()

    def seek(self, offset, whence=0):
        self.position = (0, self.position, self.size)[whence] + offset
        return self.position

    def tell(self):
        return self.position

    def seekable(self):
        return True

    def fetch(self, offset, size):
        size = min(size, self.size - offset)
        if size <= 0:
            return b""
        if size > 20 * 1024**2:
            raise ValueError("Rango inesperadamente grande para adquisición selectiva.")
        end = offset + size - 1
        url = "https://drive.usercontent.google.com/download"
        with self.session.get(
            url,
            params={"id": self.id, "export": "download", "confirm": "t"},
            headers={"Range": f"bytes={offset}-{end}"},
            timeout=(20, 90),
            stream=True,
        ) as response:
            response.raise_for_status()
            if (
                response.status_code != 206
                or response.headers.get("Content-Range")
                != f"bytes {offset}-{end}/{self.size}"
            ):
                raise ValueError("El proveedor no confirma el rango pedido.")
            content = response.content
        if len(content) != size:
            raise ValueError("Rango incompleto.")
        return content

    def read(self, size=-1):
        if size < 0:
            size = self.size - self.position
        content = self.fetch(self.position, size)
        self.position += len(content)
        return content

    def member(self, info):
        raw = self.fetch(
            info.header_offset,
            30 + len(info.filename.encode("utf8")) + 4096 + info.compress_size,
        )
        if raw[:4] != b"PK\x03\x04":
            raise ValueError("Cabecera ZIP inválida.")
        name_len, extra_len = struct.unpack_from("<HH", raw, 26)
        start = 30 + name_len + extra_len
        if start + info.compress_size > len(raw):
            compressed = self.fetch(info.header_offset + start, info.compress_size)
        else:
            compressed = raw[start : start + info.compress_size]
        if info.compress_type == ZIP_STORED:
            content = compressed
        elif info.compress_type == ZIP_DEFLATED:
            content = zlib.decompress(compressed, -15)
        else:
            raise ValueError("Método ZIP no admitido.")
        if len(content) != info.file_size or zlib.crc32(content) != info.CRC:
            raise ValueError("Integridad de entrada ZIP incorrecta.")
        return content

    def close(self):
        self.session.close()
        super().close()


def class_masks(label, size):
    width, height = size
    images = {}
    polygons = []
    for line in label.decode("utf8").splitlines():
        fields = line.split()
        if not fields:
            continue
        category, coordinates = int(fields[0]), [float(x) for x in fields[1:]]
        if (
            category not in (0, 1)
            or len(coordinates) < 6
            or len(coordinates) % 2
            or any(not 0 <= x <= 1 for x in coordinates)
        ):
            raise ValueError("Polígono YOLO incorrecto.")
        vertices = [
            (min(width - 1, round(x * width)), min(height - 1, round(y * height)))
            for x, y in zip(coordinates[::2], coordinates[1::2], strict=True)
        ]
        mask = images.setdefault(category, Image.new("L", size))
        ImageDraw.Draw(mask).polygon(vertices, fill=255)
        polygons.append({"source_class": category, "polygon": coordinates})
    return images, polygons


def index_pair(images, labels):
    indexed_images = {
        Path(x.filename).stem.casefold(): x
        for x in images.infolist()
        if x.filename.lower().endswith((".jpg", ".jpeg"))
    }
    indexed_labels = {
        Path(x.filename).stem.casefold(): x
        for x in labels.infolist()
        if x.filename.lower().endswith(".txt")
    }
    if indexed_images.keys() != indexed_labels.keys():
        raise ValueError("Pares de archivo incompletos.")
    return indexed_images, indexed_labels


def select(names, count):
    groups = {}
    for key in names:
        prefix = key.split("_")[0]
        groups.setdefault(prefix, []).append(key)
    for values in groups.values():
        values.sort(key=lambda key: sha256(key.encode()).hexdigest(), reverse=True)
    result = []
    while len(result) < min(count, len(names)):
        for prefix in sorted(groups):
            if groups[prefix] and len(result) < count:
                result.append(groups[prefix].pop())
    return result


def acquire_batch(split, keys, indexed_images, indexed_labels):
    image_id, image_size = FILES[split]["images"]
    label_id, label_size = FILES[split]["labels"]
    records = []
    with (
        DriveRange(image_id, image_size) as image_source,
        DriveRange(label_id, label_size) as label_source,
    ):
        for index, key in enumerate(keys):
            folder = ROOT / split / key
            folder.mkdir(parents=True, exist_ok=True)
            image_path, label_path, record_path = (
                folder / "image.jpg",
                folder / "label.txt",
                folder / "record.json",
            )
            if record_path.exists():
                record = json.loads(record_path.read_bytes())
                if (
                    digest(image_path) != record["image_sha256"]
                    or digest(label_path) != record["label_sha256"]
                    or any(
                        digest(folder / mask["file"]) != mask["sha256"]
                        for mask in record["masks"].values()
                    )
                ):
                    raise ValueError(f"Par local modificado: {key}")
                records.append(record)
                continue
            image_content = image_source.member(indexed_images[key])
            label_content = label_source.member(indexed_labels[key])
            with Image.open(BytesIO(image_content)) as image:
                size = image.size
                if image.format != "JPEG" or image.getexif().get(274, 1) != 1:
                    raise ValueError("Orientación de original pendiente de revisión.")
                image.verify()
            masks, polygons = class_masks(label_content, size)
            image_path.write_bytes(image_content)
            label_path.write_bytes(label_content)
            mask_entries = {}
            for category, mask in masks.items():
                filename = f"class-{category}.png"
                mask.save(folder / filename)
                mask_entries[str(category)] = {
                    "file": filename,
                    "sha256": digest(folder / filename),
                }
            record = {
                "source_image": indexed_images[key].filename,
                "source_label": indexed_labels[key].filename,
                "image_crc32": indexed_images[key].CRC,
                "label_crc32": indexed_labels[key].CRC,
                "image_sha256": digest(image_path),
                "label_sha256": digest(label_path),
                "size": size,
                "image_bytes": len(image_content),
                "label_bytes": len(label_content),
                "masks": mask_entries,
                "source_classes": dict(Counter(p["source_class"] for p in polygons)),
                "official_split": split,
                "folder": folder.relative_to(ROOT).as_posix(),
                "building_group": None,
            }
            record_path.write_text(
                json.dumps(record, ensure_ascii=False), encoding="utf8"
            )
            records.append(record)
            if (index + 1) % 50 == 0:
                print(f"{split}: lote {index + 1}/{len(keys)} pares", flush=True)
    return records


def acquire_split(split, count):
    image_id, image_size = FILES[split]["images"]
    label_id, label_size = FILES[split]["labels"]
    with (
        DriveRange(image_id, image_size) as image_source,
        DriveRange(label_id, label_size) as label_source,
        ZipFile(image_source) as images,
        ZipFile(label_source) as labels,
    ):
        indexed_images, indexed_labels = index_pair(images, labels)
    keys = select(indexed_images, count)
    selected_bytes = sum(
        indexed_images[key].file_size + indexed_labels[key].file_size for key in keys
    )
    print(
        json.dumps(
            {
                "split": split,
                "selected": len(keys),
                "selected_original_bytes": selected_bytes,
            }
        ),
        flush=True,
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = [keys[i::4] for i in range(4) if keys[i::4]]
        futures = [
            pool.submit(acquire_batch, split, batch, indexed_images, indexed_labels)
            for batch in batches
        ]
        return [row for future in futures for row in future.result()]


def prepare(train=700, val=150, test=150):
    if min(train, val, test) < 0 or not 1 <= train + val + test <= 1500:
        raise ValueError("La selección debe contener de 1 a 1500 pares.")
    ROOT.mkdir(parents=True, exist_ok=True)
    records = [
        record
        for split, count in (("train", train), ("val", val), ("test", test))
        if count
        for record in acquire_split(split, count)
    ]
    manifest = {
        "source": SOURCE,
        "license": "CC BY 4.0",
        "paper": "https://doi.org/10.1016/j.autcon.2026.106980",
        "archives": FILES,
        "selection": "prefijos de archivo equilibrados, orden determinista por hash, sin inferir inmuebles de los nombres",
        "rows": records,
        "eligible": False,
        "building_groups_verified": False,
    }
    path = ROOT / "manifest.json"
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
    return {
        "pairs": len(records),
        "splits": dict(Counter(r["official_split"] for r in records)),
        "bytes_images": sum(r["image_bytes"] for r in records),
        "manifest_sha256": digest(path),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=int, default=700)
    parser.add_argument("--val", type=int, default=150)
    parser.add_argument("--test", type=int, default=150)
    args = parser.parse_args()
    print(json.dumps(prepare(args.train, args.val, args.test), ensure_ascii=False))
