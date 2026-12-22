"""Recoge la semilla Commons identificada en pilot01, sin etiquetas ni entrenamiento."""

import json
import time
from urllib.parse import quote

import requests
from PIL import Image

from .fetch import DATA, digest

# Tamaño, autor y licencia comprobados en los metadatos públicos de Commons.
SOURCES = [
    ("denver-brick", "Efflorescence.JPG", "9/90", "Jeffrey Beall", "3.0", 6002913),
    (
        "broadstairs-pub",
        "A water damaged public house wall in Broadstairs Kent England.jpg",
        "f/f8",
        "Acabashi",
        "4.0",
        4939854,
    ),
    (
        "arona-la-luna-4",
        "Arona-Two-Green-Doors-2024.jpg",
        "d/d1",
        "Tuxyso",
        "4.0",
        7592028,
    ),
    (
        "weimar-belvederer-allee-1",
        "Damaged plaster above the plinth, Belvederer Allee 1, Weimar, Thuringia, Germany 01.jpg",
        "c/cb",
        "Kai Kemmann",
        "4.0",
        646664,
    ),
    (
        "weimar-belvederer-allee-1",
        "Damaged plaster above the plinth, Belvederer Allee 1, Weimar, Thuringia, Germany 02.jpg",
        "1/1e",
        "Kai Kemmann",
        "4.0",
        1137828,
    ),
    (
        "buergel-st-johannis",
        "Dunkler Kalkputz-Spritzputz, Stadtkirche St. Johannis, Kirchplatz, 07616 Bürgel, Germany 02.jpg",
        "8/83",
        "Kai Kemmann",
        "4.0",
        5425291,
    ),
    (
        "buergel-st-johannis",
        "Dunkler Kalkputz-Spritzputz, Stadtkirche St. Johannis, Kirchplatz, 07616 Bürgel, Germany 03.jpg",
        "0/04",
        "Kai Kemmann",
        "4.0",
        5321561,
    ),
]


def prepare(root=DATA / "datasets/reserve-commons-v1"):
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "origin.json"
    saved = json.loads(manifest.read_bytes()) if manifest.exists() else {"rows": []}
    previous = {row["image"]: row for row in saved["rows"]}
    rows = []
    retry_after = None
    with requests.Session() as session:
        session.headers["User-Agent"] = (
            "Cota3D/1.0 (local research; Wikimedia Commons documented media)"
        )
        for index, (building, title, prefix, author, version, size) in enumerate(
            SOURCES, 1
        ):
            name = f"photo-{index:02}.jpg"
            target = root / name
            filename = quote(title.replace(" ", "_"), safe="")
            direct = (
                f"https://upload.wikimedia.org/wikipedia/commons/{prefix}/{filename}"
            )
            if not target.exists():
                with session.get(direct, timeout=(15, 60), stream=True) as response:
                    if response.status_code == 429:
                        retry_after = response.headers.get(
                            "Retry-After", "consultar en próxima sesión"
                        )
                        break
                    response.raise_for_status()
                    partial = target.with_suffix(".part")
                    with partial.open("wb") as out:
                        for chunk in response.iter_content(1024**2):
                            if out.tell() + len(chunk) > size:
                                raise ValueError("Longitud excesiva")
                            out.write(chunk)
                    if partial.stat().st_size != size:
                        raise ValueError("Longitud inesperada")
                    with Image.open(partial) as photo:
                        photo.verify()
                    partial.rename(target)
                time.sleep(5)
            with Image.open(target) as photo:
                if target.stat().st_size != size or photo.format != "JPEG":
                    raise ValueError(f"Original inválido: {name}")
                width, height = photo.size
                orientation = photo.getexif().get(274, 1)
            if orientation in (5, 6, 7, 8):
                width, height = height, width
            image_hash = digest(target)
            if name in previous and previous[name]["sha256"] != image_hash:
                raise ValueError(f"Cambió el original: {name}")
            rows.append(
                {
                    "building": building,
                    "image": name,
                    "source": "https://commons.wikimedia.org/wiki/File:" + filename,
                    "direct": direct,
                    "author": author,
                    "license": f"CC BY-SA {version}",
                    "license_url": f"https://creativecommons.org/licenses/by-sa/{version}/",
                    "sha256": image_hash,
                    "bytes": size,
                    "width": width,
                    "height": height,
                    "exif_orientation": orientation,
                    "mask": None,
                    "review_status": "pending",
                }
            )
            if name in previous:
                rows[-1] = previous[name]
            output = {
                "schema": 1,
                "purpose": "preliminary_external_reserve",
                "expected": len(SOURCES),
                "rows": rows,
                "status": "awaiting_human_annotations",
            }
            if len(rows) == len(SOURCES) and all(
                row["review_status"] == "approved" for row in rows
            ):
                output["status"] = "human_annotations_reviewed"
            temporary = manifest.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(output, ensure_ascii=False, indent=2), encoding="utf8"
            )
            temporary.replace(manifest)
    return {
        "originals": len(rows),
        "expected": len(SOURCES),
        "buildings": len({r["building"] for r in rows}),
        "retry_after": retry_after,
    }


if __name__ == "__main__":
    print(json.dumps(prepare(), ensure_ascii=False))
