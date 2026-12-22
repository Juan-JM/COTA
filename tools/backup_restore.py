"""Respaldo verificable del clúster de desarrollo y su almacén de archivos."""

import argparse
import hashlib
import json
import ntpath
import os
import re
import shutil
import stat
import subprocess
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("MIGRATION_URL", "DATABASE_URL", "WORKER_URL")
DUMP = "database.dump"
ARCHIVE = "tenants.zip"
MANIFEST = "manifest.json"
MARKER = ".cota_restore.json"
CHUNK = 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def settings():
    values = dotenv_values(ROOT / ".env")
    urls = {key: make_url(values[key]) for key in KEYS}
    require(
        all(
            (u.host, u.port, u.database) == ("127.0.0.1", 55439, "cota")
            for u in urls.values()
        ),
        "Se requiere el clúster local de desarrollo.",
    )
    storage = Path(values["COTA_DATA_DIR"]).resolve()
    require(
        storage == (ROOT.parent / "Cota3D-data" / "local").resolve(),
        "Almacén local inesperado.",
    )
    return urls, storage


def connect(url, name, *, autocommit=False):
    return psycopg.connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        dbname=name,
        autocommit=autocommit,
    )


def postgres(command, url, database, *args):
    env = {**os.environ, "PGPASSWORD": url.password or ""}
    subprocess.run(
        [
            command,
            "--host",
            url.host,
            "--port",
            str(url.port),
            "--username",
            url.username,
            "--dbname",
            database,
            "--no-password",
            *map(str, args),
        ],
        check=True,
        env=env,
    )


def safe_name(name):
    path = PurePosixPath(name)
    require(
        isinstance(name, str)
        and name == path.as_posix()
        and path.parts
        and path.parts[0] == "tenants"
        and not path.is_absolute()
        and all(
            part not in (".", "..")
            and not part.endswith((".", " "))
            and not ntpath.isreserved(part)
            and not re.search(r'[<>:"\\|?*\x00-\x1f]', part)
            for part in path.parts
        ),
        f"Ruta de almacén no válida: {name!r}",
    )
    return name


def stamp(path):
    info = path.lstat()
    require(
        not stat.S_ISLNK(info.st_mode)
        and not getattr(info, "st_file_attributes", 0) & 0x400,
        f"Enlace no admitido: {path.name}",
    )
    require(
        stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode),
        f"Archivo no regular: {path.name}",
    )
    return info.st_mode, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino


def copy_digest(source, destination=None):
    digest = hashlib.sha256()
    size = 0
    while data := source.read(CHUNK):
        size += len(data)
        digest.update(data)
        if destination is not None:
            destination.write(data)
    return {"sha256": digest.hexdigest(), "bytes": size}


def fingerprint(path):
    before = stamp(path)
    require(stat.S_ISREG(before[0]), f"Archivo esperado: {path.name}")
    with path.open("rb") as stream:
        value = copy_digest(stream)
    require(
        stamp(path) == before and value["bytes"] == before[1],
        f"Archivo cambió: {path.name}",
    )
    return value


def remove_restore_tree(root):
    """Reintenta archivos de solo lectura creados por la aplicación en Windows."""
    root = root.resolve()

    def retry(function, name, error):
        path = Path(name)
        require(
            path.resolve().is_relative_to(root),
            "No se puede limpiar fuera de la restauración.",
        )
        info = stamp(path)
        if not isinstance(error[1], PermissionError):
            raise error[1]
        path.chmod(info[0] | stat.S_IWRITE)
        function(name)

    shutil.rmtree(root, onerror=retry)


def inventory(root):
    tenants = root / "tenants"
    if not tenants.exists():
        return {}
    found = {}

    def visit(path):
        name = safe_name(path.relative_to(root).as_posix())
        info = found[name] = stamp(path)
        if stat.S_ISDIR(info[0]):
            for child in sorted(path.iterdir()):
                visit(child)

    visit(tenants)
    return found


def database_summary(conn):
    tables = [
        row[0]
        for row in conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
        )
    ]
    counts = {
        name: conn.execute(
            sql.SQL("SELECT count(*) FROM public.{}").format(sql.Identifier(name))
        ).fetchone()[0]
        for name in tables
    }
    revisions = [
        row[0]
        for row in conn.execute(
            "SELECT version_num FROM alembic_version ORDER BY version_num"
        )
    ]
    references = {}

    def add(path, digest, size):
        name = safe_name(path)
        value = {"sha256": digest, "bytes": size}
        require(
            name not in references or references[name] == value,
            f"Referencia ambigua: {name}",
        )
        references[name] = value

    for org, visit, upload, digest, size in conn.execute(
        "SELECT org_id,visit_id,upload_id,sha256,size FROM media"
    ):
        add(f"tenants/{org}/visits/{visit}/raw/{upload}", digest, size)
    for org, order, upload, digest, size in conn.execute(
        "SELECT org_id,order_id,id,sha256,size FROM order_uploads WHERE state='complete'"
    ):
        add(f"tenants/{org}/orders/{order}/raw/{upload}", digest, size)
    for org, visit, report, pdf, pdf_size, csv, csv_size in conn.execute(
        "SELECT org_id,visit_id,id,pdf_sha256,pdf_size,csv_sha256,csv_size FROM reports"
    ):
        add(f"tenants/{org}/visits/{visit}/reports/{report}/report.pdf", pdf, pdf_size)
        add(f"tenants/{org}/visits/{visit}/reports/{report}/report.csv", csv, csv_size)
    for org, visit, attempt, manifest in conn.execute(
        "SELECT org_id,visit_id,attempt_id,manifest FROM scenes WHERE manifest IS NOT NULL"
    ):
        state = manifest.get("state")
        if state in ("sparse", "mesh", "simulation"):
            require(attempt, "Geometría publicada sin intento.")
            directory = f"tenants/{org}/visits/{visit}/reconstructions/{attempt}"
            filename = "model.glb" if state == "simulation" else "sparse.glb"
            add(
                f"{directory}/{filename}",
                manifest["artifact"]["sha256"],
                manifest["artifact"]["bytes"],
            )
            if state == "mesh":
                add(
                    f"{directory}/mesh.glb",
                    manifest["mesh"]["sha256"],
                    manifest["mesh"]["bytes"],
                )
    return {"alembic": revisions, "counts": counts, "references": references}


def check_references(database, files):
    for name, expected in database["references"].items():
        require(
            files.get(name) == expected,
            f"Falta un archivo referenciado o su huella no coincide: {name}",
        )


def backup(destination: Path) -> dict:
    urls, storage = settings()
    destination = destination.resolve()
    require(
        not destination.is_relative_to(storage),
        "El respaldo debe estar fuera del almacén original.",
    )
    destination.mkdir(parents=True, exist_ok=False)
    try:
        with connect(urls["MIGRATION_URL"], "cota") as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            snapshot = conn.execute("SELECT pg_export_snapshot()").fetchone()[0]
            database = database_summary(conn)
            before = inventory(storage)
            postgres(
                "pg_dump",
                urls["MIGRATION_URL"],
                "cota",
                "--format=custom",
                "--snapshot",
                snapshot,
                "--file",
                destination / DUMP,
            )
            files, directories = {}, []
            with ZipFile(
                destination / ARCHIVE, "x", compression=ZIP_DEFLATED, compresslevel=3
            ) as archive:
                for name, info in before.items():
                    if stat.S_ISDIR(info[0]):
                        directories.append(name)
                        continue
                    path = storage / name
                    require(stamp(path) == info, f"Archivo cambió: {name}")
                    with (
                        path.open("rb") as source,
                        archive.open(name, "w", force_zip64=True) as target,
                    ):
                        files[name] = copy_digest(source, target)
                    require(
                        stamp(path) == info and files[name]["bytes"] == info[1],
                        f"Archivo cambió: {name}",
                    )
            require(
                inventory(storage) == before, "El almacén cambió durante el respaldo."
            )
            check_references(database, files)
        manifest = {
            "format": 1,
            "database": database,
            "files": files,
            "directories": directories,
            "dump": fingerprint(destination / DUMP),
            "archive": fingerprint(destination / ARCHIVE),
        }
        (destination / MANIFEST).write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        verify(destination)
        return manifest
    except BaseException:
        shutil.rmtree(destination)
        raise


def verify(backup_dir: Path) -> dict:
    manifest = json.loads((backup_dir / MANIFEST).read_text(encoding="utf-8"))
    require(manifest["format"] == 1, "Versión de respaldo desconocida.")
    require(fingerprint(backup_dir / DUMP) == manifest["dump"], "Volcado alterado.")
    with (backup_dir / DUMP).open("rb") as stream:
        require(stream.read(5) == b"PGDMP", "Formato de volcado inválido.")
    require(fingerprint(backup_dir / ARCHIVE) == manifest["archive"], "ZIP alterado.")
    files, directories = manifest["files"], manifest["directories"]
    names = [safe_name(name) for name in (*files, *directories)]
    require(len(names) == len({name.casefold() for name in names}), "Rutas duplicadas.")
    require(
        all(
            str(PurePosixPath(name).parent) in directories
            for name in names
            if name != "tenants"
        ),
        "Jerarquía de directorios incompleta.",
    )
    require("tenants" not in files, "Raíz de archivos inválida.")
    with ZipFile(backup_dir / ARCHIVE) as archive:
        members = archive.infolist()
        require(
            len(members) == len(files)
            and {entry.filename for entry in members} == set(files),
            "Contenido ZIP distinto del manifiesto.",
        )
        for entry in members:
            name = safe_name(entry.filename)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            require(
                not entry.is_dir() and mode in (0, stat.S_IFREG),
                f"Entrada ZIP no regular: {name}",
            )
            with archive.open(entry) as source:
                require(
                    copy_digest(source) == files[name], f"Archivo ZIP alterado: {name}"
                )
    check_references(manifest["database"], files)
    return manifest


def restore_target(target_db, target_storage):
    require(
        re.fullmatch(r"cota_restore_[a-z0-9_]{1,45}", target_db),
        "Nombre de restauración inválido.",
    )
    temp = (ROOT / "tmp").resolve()
    target_storage = target_storage.resolve()
    require(
        target_storage.is_relative_to(temp) and target_storage != temp,
        "La restauración debe estar dentro de cota/tmp.",
    )
    return target_storage


def drop_database(url, target_db):
    with connect(url, "postgres", autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(target_db)
            )
        )


def restore(backup_dir: Path, target_db: str, target_storage: Path) -> dict:
    urls, _ = settings()
    target_storage = restore_target(target_db, target_storage)
    manifest = verify(backup_dir)
    require(not target_storage.exists(), "El almacén de restauración ya existe.")
    target_storage.mkdir(parents=True, exist_ok=False)
    created_db = False
    try:
        with connect(urls["MIGRATION_URL"], "postgres", autocommit=True) as conn:
            conn.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                    sql.Identifier(target_db)
                )
            )
            created_db = True
        for name in sorted(
            manifest["directories"], key=lambda name: len(PurePosixPath(name).parts)
        ):
            (target_storage / safe_name(name)).mkdir(exist_ok=False)
        with ZipFile(backup_dir / ARCHIVE) as archive:
            for name, expected in manifest["files"].items():
                path = target_storage / safe_name(name)
                with archive.open(name) as source, path.open("xb") as target:
                    require(
                        copy_digest(source, target) == expected,
                        f"Archivo alterado durante restauración: {name}",
                    )
        (target_storage / "tenants").mkdir(exist_ok=True)
        (target_storage / "mail").mkdir()
        dump = target_storage / DUMP
        with (backup_dir / DUMP).open("rb") as source, dump.open("xb") as target:
            require(
                copy_digest(source, target) == manifest["dump"],
                "Volcado alterado durante restauración.",
            )
        postgres(
            "pg_restore",
            urls["MIGRATION_URL"],
            target_db,
            "--exit-on-error",
            "--no-owner",
            dump,
        )
        dump.unlink()
        with connect(urls["MIGRATION_URL"], target_db) as conn:
            require(
                database_summary(conn) == manifest["database"],
                "El inventario de la base restaurada no coincide.",
            )
        restored = inventory(target_storage)
        files = {
            name: fingerprint(target_storage / name)
            for name, info in restored.items()
            if stat.S_ISREG(info[0])
        }
        require(
            files == manifest["files"],
            "El inventario de archivos restaurados no coincide.",
        )
        (target_storage / MARKER).write_text(
            json.dumps({"database": target_db}), encoding="utf-8"
        )
        return {
            **{
                key: url.set(database=target_db).render_as_string(hide_password=False)
                for key, url in urls.items()
            },
            "COTA_DATA_DIR": str(target_storage),
        }
    except BaseException:
        try:
            if created_db:
                drop_database(urls["MIGRATION_URL"], target_db)
        finally:
            remove_restore_tree(target_storage)
        raise


def cleanup_restore(target_db: str, target_storage: Path):
    target_storage = restore_target(target_db, target_storage)
    marker = target_storage / MARKER
    require(
        marker.is_file()
        and json.loads(marker.read_text(encoding="utf-8")) == {"database": target_db},
        "El almacén no pertenece a esta restauración.",
    )
    urls, _ = settings()
    drop_database(urls["MIGRATION_URL"], target_db)
    remove_restore_tree(target_storage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "verify"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = (
        backup(args.directory) if args.action == "backup" else verify(args.directory)
    )
    print(
        json.dumps(
            {
                "alembic": result["database"]["alembic"],
                "counts": result["database"]["counts"],
                "files": len(result["files"]),
                "references": len(result["database"]["references"]),
            },
            indent=2,
        )
    )
