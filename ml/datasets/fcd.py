"""Copia limitada a imágenes, máscaras y metadatos del enlace público de FCD-108."""

import json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import sleep
import requests
from PIL import Image
from fetch import DATA, SOURCES, digest

source = SOURCES["fcd108"]
dest = DATA / "datasets" / "fcd108"


def copy(item):
    name = item["path"]
    if not re.fullmatch(r"v1/(?:(train|valid)/)?[\w.-]+\.(jpg|png|csv|txt)", name):
        raise ValueError(name)
    file = dest / name
    file.parent.mkdir(parents=True, exist_ok=True)
    if not file.exists():
        key = re.fullmatch(r"https://drive\.google\.com/uc\?id=([\w-]+)", item["url"])[
            1
        ]
        tmp = file.with_suffix(file.suffix + ".part")
        for attempt in range(4):
            try:
                with requests.get(
                    "https://drive.google.com/uc",
                    params={"export": "download", "id": key},
                    stream=True,
                    timeout=35,
                ) as r:
                    r.raise_for_status()
                    if not r.url.startswith("https://") or "html" in r.headers.get(
                        "Content-Type", ""
                    ):
                        raise ValueError("Respuesta no válida")
                    with tmp.open("wb") as out:
                        for chunk in r.iter_content(65536):
                            out.write(chunk)
                            if out.tell() > 8_000_000:
                                raise ValueError("Exceso de tamaño")
                    if (
                        "Content-Length" in r.headers
                        and not r.headers.get("Content-Encoding")
                        and tmp.stat().st_size != int(r.headers["Content-Length"])
                    ):
                        raise ValueError("Longitud incorrecta")
                if file.suffix in (".jpg", ".png"):
                    with Image.open(tmp) as img:
                        if img.format not in ("JPEG", "PNG") or max(img.size) > 4096:
                            raise ValueError(name)
                        img.verify()
                tmp.rename(file)
                break
            except (requests.RequestException, ValueError, OSError):
                if attempt == 3:
                    raise
                sleep(2**attempt)
    file.chmod(0o444)
    return dict(item, bytes=file.stat().st_size, sha256=digest(file))


if __name__ == "__main__":
    catalog = dest / "index.json"
    dest.mkdir(parents=True, exist_ok=True)
    if not catalog.exists():
        catalog.write_bytes(
            subprocess.check_output(
                [
                    sys.executable,
                    "-m",
                    "gdown",
                    "--json",
                    "--no-cookies",
                    source["folder"],
                ]
            )
        )
    entries = json.loads(catalog.read_text("utf-8-sig"))
    if not 216 <= len(entries) <= 600 or len(
        {r["path"].lower() for r in entries}
    ) != len(entries):
        raise ValueError("Revisar índice")
    print(copy(entries[0]), flush=True)
    with ThreadPoolExecutor(4) as pool:
        files = list(pool.map(copy, entries))
    origin = dict(
        source, acquired=datetime.now(UTC).isoformat(), files=files, status="downloaded"
    )
    (dest / "v1/origin.json").write_text(json.dumps(origin, indent=2), encoding="utf8")
    print(len(files), "archivos")
