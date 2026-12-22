"""Ejecuta pytest con una base y un almacén desechables de desarrollo."""

import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
KEYS = ("MIGRATION_URL", "DATABASE_URL", "WORKER_URL")


def main():
    settings = dotenv_values(ROOT / ".env")
    urls = {key: make_url(settings[key]) for key in KEYS}
    if any(
        (url.host, url.port, url.database) != ("127.0.0.1", 55439, "cota")
        for url in urls.values()
    ):
        raise SystemExit("Se requiere la configuración local de desarrollo.")
    name = "cota_test_" + secrets.token_hex(6)
    admin = create_engine(
        urls["MIGRATION_URL"].set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        hide_parameters=True,
    )
    tmp = ROOT / "tmp"
    tmp.mkdir(exist_ok=True)
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}" TEMPLATE template0'))
        try:
            with tempfile.TemporaryDirectory(prefix=name + "-", dir=tmp) as directory:
                env = {
                    **os.environ,
                    **{
                        key: url.set(database=name).render_as_string(
                            hide_password=False
                        )
                        for key, url in urls.items()
                    },
                    "COTA_DATA_DIR": directory,
                    "APP_ORIGIN": "http://127.0.0.1:5173",
                    "PYTHONPATH": os.pathsep.join(
                        [str(ROOT / "backend/src"), str(ROOT)]
                    ),
                    "PYTHONUTF8": "1",
                }
                env.pop("COTA_LOCAL_REGISTRATION", None)
                subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "alembic",
                        "-c",
                        "backend/alembic.ini",
                        "upgrade",
                        "head",
                    ],
                    cwd=ROOT,
                    env=env,
                    check=True,
                )
                return subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "pytest",
                        *(sys.argv[1:] or ["-q", "backend/tests"]),
                    ],
                    cwd=ROOT,
                    env=env,
                ).returncode
        finally:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))


if __name__ == "__main__":
    sys.exit(main())
