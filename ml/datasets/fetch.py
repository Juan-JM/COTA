"""Adquisición reproducible. Los binarios se guardan fuera del código."""

import hashlib, json, os, shutil, sys
import requests
from pathlib import Path
from datetime import datetime, UTC

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT.parent / "Cota3D-data"
# Resolver el laboratorio entero mantiene los pesos y manifiestos bajo la misma raíz.
LAB = LOCAL / "laboratorio"
DATA = Path(os.getenv("COTA_LAB_DIR", LAB if LAB.is_dir() else LOCAL)).resolve()
SOURCES = {
    x["id"]: x
    for x in json.loads(
        (ROOT / "docs/referencias/fuentes.json").read_text(encoding="utf8")
    )
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(url, path, size, signature, checksum=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        if shutil.disk_usage(path.parent).free < size * 3:
            raise OSError("Espacio insuficiente")
        partial = path.with_suffix(path.suffix + ".part")
        with requests.get(url, stream=True, timeout=(15, 90)) as response:
            response.raise_for_status()
            if not response.url.startswith(
                "https://"
            ) or "html" in response.headers.get("Content-Type", ""):
                raise ValueError("Se esperaba un binario HTTPS")
            with partial.open("wb") as out:
                for chunk in response.iter_content(1024**2):
                    if out.tell() + len(chunk) > size:
                        raise ValueError("Tamaño excesivo")
                    out.write(chunk)
    else:
        partial = path
    with partial.open("rb") as stream:
        if partial.stat().st_size != size or stream.read(len(signature)) != signature:
            raise ValueError(f"Formato o longitud incorrectos: {partial}")
    actual = digest(partial)
    if checksum and actual != checksum:
        raise ValueError(f"Hash incorrecto: {partial}")
    if path != partial:
        partial.rename(path)
    path.chmod(0o444)
    return actual


def fetch(key):
    meta = SOURCES[key].copy()
    source = DATA / "datasets" / key / meta["revision"]
    name, magic = {
        "bfdd-v1": ("bfdd.tar.gz", b"\x1f\x8b"),
        "fcd108": ("dataset.zip", b"PK\x03\x04"),
    }[key]
    path = source / name
    sha = download(meta["direct"], path, meta["bytes"], magic, meta.get("sha256"))
    meta.update(
        sha256=sha,
        acquired=datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(),
        status="downloaded",
    )
    (source / "origin.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    print(key, sha, flush=True)


if __name__ == "__main__":
    for source in sys.argv[1:] or ["bfdd-v1"]:
        fetch(source)
