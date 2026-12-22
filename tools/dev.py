"""Arranque local de COTA con una terminal y parada mediante Ctrl+C."""

import os
import shutil
import subprocess
import sys
import time

from dotenv import dotenv_values
from local_db import config, port, root, start
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

LOCAL_DATABASE_KEYS = ("MIGRATION_URL", "DATABASE_URL", "WORKER_URL")


def check_local_settings(settings):
    message = "El arranque de desarrollo requiere el origen y la base de datos locales."
    try:
        urls = [make_url(settings.get(key) or "") for key in LOCAL_DATABASE_KEYS]
    except (ArgumentError, ValueError):
        raise SystemExit(message) from None
    if settings.get("APP_ORIGIN") != "http://127.0.0.1:5173" or any(
        url.drivername != "postgresql+psycopg"
        or (url.host, url.port, url.database) != ("127.0.0.1", port, "cota")
        or url.query
        for url in urls
    ):
        raise SystemExit(message)


def launch():
    web = root / "apps/web"
    vite = web / "node_modules/vite/bin/vite.js"
    node = shutil.which("node")
    if not node or not vite.is_file():
        raise SystemExit("Instala Node.js y ejecuta npm ci en apps/web.")
    if not all(shutil.which(cmd) for cmd in ("ffprobe", "ffmpeg", "pg_ctl", "initdb")):
        raise SystemExit("Faltan PostgreSQL o FFmpeg en PATH.")
    local_settings = dotenv_values(config)
    if any(
        os.environ.get(key) or local_settings.get(key)
        for key in ("PGHOSTADDR", "PGSERVICE")
    ):
        raise SystemExit(
            "Quita PGHOSTADDR y PGSERVICE para usar la base de datos local."
        )
    if config.exists():
        check_local_settings(local_settings)
        check_local_settings({**local_settings, **os.environ})
    start()
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "backend/src") + os.pathsep + str(root),
        "PYTHONUTF8": "1",
    }
    settings = {**dotenv_values(config), **env}
    check_local_settings(settings)
    backend_env = {
        **env,
        **{key: settings[key] for key in LOCAL_DATABASE_KEYS},
        "APP_ORIGIN": settings["APP_ORIGIN"],
        "COTA_LOCAL_REGISTRATION": "1",
        "COTA_VIDEO_PREVIEW": "1",
        "COTA_RELEASE_IDLE": "1",
    }
    web_env = {**env, "VITE_COTA_LOCAL_REGISTRATION": "1", "VITE_COTA_VIDEO_PREVIEW": "1"}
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
        cwd=root,
        env=backend_env,
        check=True,
    )
    processes = []
    try:
        for cwd, cmd in [
            (
                root,
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "cota.api:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                    "--no-access-log",
                ],
            ),
            (root, [sys.executable, "-u", "-m", "cota.worker"]),
            (web, [node, str(vite), "--host", "127.0.0.1"]),
        ]:
            processes.append(
                subprocess.Popen(
                    cmd, cwd=cwd, env=web_env if cwd == web else backend_env
                )
            )
        print(
            "COTA · http://127.0.0.1:5173/login · Ctrl+C para detener web, API y trabajador."
        )
        worker = 1
        while True:
            if processes[worker].poll() == 75:  # soltó el modelo: arrancar otro limpio
                processes[worker] = subprocess.Popen(
                    processes[worker].args, cwd=root, env=backend_env
                )
            if any(p.poll() is not None for p in processes):
                break
            time.sleep(1)
        raise SystemExit("Se detuvo un proceso. Revisa el mensaje anterior.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in reversed(processes):
            if p.poll() is None:
                p.terminate()
        for p in processes:
            p.wait(timeout=15)


if __name__ == "__main__":
    launch()
