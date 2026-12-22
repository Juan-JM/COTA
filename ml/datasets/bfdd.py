"""Leer solo los archivos de datos esperados de BFDD v1 sin extraer rutas externas."""

import re, tarfile, shutil
from fetch import DATA, SOURCES, digest

folder = DATA / "datasets/bfdd-v1/1"


def extract():
    archive = folder / "bfdd.tar.gz"
    if digest(archive) != SOURCES["bfdd-v1"]["sha256"]:
        raise ValueError("Archivo modificado")
    if shutil.disk_usage(folder).free < 1_000_000_000:
        raise OSError("Disco insuficiente")
    with tarfile.open(archive, "r:gz") as f:
        members = f.getmembers()
        if len(members) > 4500 or sum(m.size for m in members) > 600_000_000:
            raise ValueError("Paquete excesivo")
        seen = set()
        for m in members:
            if m.isdir():
                continue
            if (
                not m.isfile()
                or m.size > 8_000_000
                or m.name.lower() in seen
                or not re.fullmatch(
                    r"Dataset_1x/(?:(?:RGB|IR|Label|Label_backup_7classes_20260125|Label_color)/[\w-]+\.(?:jpg|png)|(?:train|test)\.txt)",
                    m.name,
                    re.I,
                )
            ):
                raise ValueError(m.name)
            seen.add(m.name.lower())
        for m in members:
            if m.isdir() or "/IR/" in m.name or "Label_backup" in m.name:
                continue
            path = folder / m.name
            if not path.resolve().is_relative_to(folder.resolve()):
                raise ValueError(m.name)
            path.parent.mkdir(exist_ok=True, parents=True)
            raw = f.extractfile(m).read()
            if not path.exists():
                path.write_bytes(raw)
            if path.read_bytes() != raw:
                raise ValueError("Contenido distinto")
            path.chmod(0o444)


if __name__ == "__main__":
    extract()
