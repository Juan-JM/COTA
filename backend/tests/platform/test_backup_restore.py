import hashlib
import json
from zipfile import ZipFile

import pytest
from tools.backup_restore import ARCHIVE, DUMP, MANIFEST, fingerprint, restore_target, verify


def fixture_backup(path, name="tenants/company/file", data=b"evidencia"):
    (path / DUMP).write_bytes(b"PGDMP fixture")
    with ZipFile(path / ARCHIVE, "w") as archive:
        archive.writestr(name, data)
    entry = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    manifest = {
        "format": 1,
        "database": {"alembic": ["fixture"], "counts": {"media": 1}, "references": {name: entry}},
        "files": {name: entry},
        "directories": ["tenants", "tenants/company"],
        "dump": fingerprint(path / DUMP),
        "archive": fingerprint(path / ARCHIVE),
    }
    (path / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def test_verify_checks_dump_archive_and_file_content(tmp_path):
    manifest = fixture_backup(tmp_path)
    assert verify(tmp_path) == manifest
    with ZipFile(tmp_path / ARCHIVE, "w") as archive:
        archive.writestr("tenants/company/file", b"datos alterados")
    with pytest.raises(ValueError, match="ZIP alterado"):
        verify(tmp_path)
    manifest["archive"] = fingerprint(tmp_path / ARCHIVE)
    (tmp_path / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="Archivo ZIP alterado"):
        verify(tmp_path)
    (tmp_path / DUMP).write_bytes(b"PGDMP modified")
    with pytest.raises(ValueError, match="Volcado alterado"):
        verify(tmp_path)


@pytest.mark.parametrize(
    "name",
    [
        "tenants/company/../../outside",
        "tenants/company\\outside",
        "tenants/company/C:escape",
        "/tenants/company/outside",
    ],
)
def test_verify_rejects_unsafe_zip_paths(tmp_path, name):
    fixture_backup(tmp_path, name)
    with pytest.raises(ValueError, match="Ruta de almacén no válida"):
        verify(tmp_path)


def test_restore_rejects_primary_database_and_outside_storage(tmp_path):
    with pytest.raises(ValueError, match="Nombre de restauración inválido"):
        restore_target("cota", tmp_path)
    with pytest.raises(ValueError, match="cota/tmp"):
        restore_target("cota_restore_test", tmp_path)
