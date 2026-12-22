"""Clúster privado para desarrollo. Solo escucha en 127.0.0.1."""

import secrets, subprocess, sys, tempfile
from pathlib import Path
from dotenv import dotenv_values
import psycopg
from psycopg import sql

root = Path(__file__).resolve().parents[1]
config = root / ".env"
storage = root.parent / "Cota3D-data" / "local"
db = storage / "pg17"
port = 55439


def pg(*args):
    subprocess.run(list(map(str, args)), check=True)


def start():
    if not config.exists():
        if db.exists():
            raise RuntimeError("Falta .env del clúster existente")
        storage.mkdir(parents=True, exist_ok=True)
        with config.open("x", encoding="utf8") as f:
            for k, user in [
                ("MIGRATION_URL", "cota_migrate"),
                ("DATABASE_URL", "cota_app"),
                ("WORKER_URL", "cota_worker"),
            ]:
                f.write(
                    f"{k}=postgresql+psycopg://{user}:{secrets.token_hex(24)}@127.0.0.1:{port}/cota\n"
                )
            f.write(
                f"COTA_DATA_DIR={storage.as_posix()}\nAPP_ORIGIN=http://127.0.0.1:5173\nSESSION_SECRET={secrets.token_hex(32)}\nWORKER_PROFILE=cpu\n"
            )
    env = dotenv_values(config)
    if Path(env["COTA_DATA_DIR"]) != storage:
        raise RuntimeError("Se requiere configuración local")
    url = env["MIGRATION_URL"].replace("+psycopg", "")
    if f"@127.0.0.1:{port}/cota" not in url:
        raise RuntimeError("Solo se admite la instancia local")
    if not (db / "PG_VERSION").exists():
        with tempfile.NamedTemporaryFile(mode="w", dir=storage, delete=False) as pw:
            pw.write(psycopg.conninfo.conninfo_to_dict(url)["password"] + "\n")
        try:
            pg(
                "initdb",
                "-D",
                db,
                "-U",
                "cota_migrate",
                "--pwfile",
                pw.name,
                "--auth=scram-sha-256",
                "--encoding=UTF8",
                "--locale=C",
            )
        finally:
            Path(pw.name).unlink()
    if subprocess.run(
        ["pg_ctl", "status", "-D", str(db)], capture_output=True
    ).returncode:
        pg(
            "pg_ctl",
            "start",
            "-D",
            db,
            "-l",
            storage / "postgres.log",
            "-o",
            f"-h 127.0.0.1 -p {port}",
            "-w",
        )
    with psycopg.connect(url.rsplit("/", 1)[0] + "/postgres", autocommit=True) as c:
        for key in ("DATABASE_URL", "WORKER_URL"):
            info = psycopg.conninfo.conninfo_to_dict(env[key].replace("+psycopg", ""))
            if not c.execute(
                "select 1 from pg_roles where rolname=%s", (info["user"],)
            ).fetchone():
                c.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD {}"
                    ).format(
                        sql.Identifier(info["user"]), sql.Literal(info["password"])
                    )
                )
        if not c.execute("select 1 from pg_database where datname='cota'").fetchone():
            c.execute("CREATE DATABASE cota")
    print("PostgreSQL listo en bucle local", port)


if __name__ == "__main__":
    if sys.argv[1:] == ["stop"]:
        pg("pg_ctl", "stop", "-D", db, "-m", "fast")
    else:
        start()
