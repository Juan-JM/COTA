"""Ensayo de recuperación en base y almacén independientes, sin tocar la instancia activa."""

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from backup_restore import backup, cleanup_restore, restore, verify

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backup-dir",
        type=Path,
        help="Reutiliza un respaldo verificado sin volver a copiar originales.",
    )
    args = parser.parse_args()
    checkpoints = ROOT.parent / "checkpoints"
    checkpoints.mkdir(exist_ok=True)
    if args.backup_dir:
        destination = args.backup_dir.resolve()
        if not destination.is_relative_to(checkpoints.resolve()):
            raise SystemExit("El respaldo del ensayo debe estar en checkpoints.")
        verify(destination)
    else:
        destination = checkpoints / f"cota-hu30-{datetime.now():%Y%m%d-%H%M%S}"
        backup(destination)
    print(f"Respaldo verificado: {destination.name}", flush=True)

    suffix = secrets.token_hex(6)
    database_name = "cota_restore_" + suffix
    target = ROOT / "tmp" / ("hu30-restore-" + suffix)
    if target.exists() or not target.resolve().is_relative_to((ROOT / "tmp").resolve()):
        raise SystemExit("El destino de restauración no es temporal o ya existe.")
    restored = False
    try:
        environment = restore(destination, database_name, target)
        restored = True
        print("Base y almacén independientes restaurados y comprobados.", flush=True)
        env = {
            **os.environ,
            **environment,
            "PYTHONPATH": str(ROOT / "backend/src"),
            "PYTHONUTF8": "1",
            "PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
            "COTA_E2E_API_PORT": "8002",
            "COTA_E2E_WEB_PORT": "5175",
            "COTA_PERF_METRICS": str(destination / "performance.json"),
        }
        env.pop("COTA_LOCAL_REGISTRATION", None)
        env.pop("COTA_COLMAP_CUDA", None)
        node = shutil.which("node")
        web = ROOT / "apps/web"
        if not node:
            raise RuntimeError("Node no está disponible.")
        with (destination / "restore-browser.log").open("w", encoding="utf8") as stream:
            result = subprocess.run(
                [
                    node,
                    str(web / "node_modules/@playwright/test/cli.js"),
                    "test",
                    "tests/journey.spec.ts",
                    "--reporter=line",
                ],
                cwd=web,
                check=False,
                env=env,
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
        if result.returncode:
            raise RuntimeError(
                "Falló el recorrido restaurado. Consulta restore-browser.log del respaldo."
            )
        performance = json.loads(
            (destination / "performance.json").read_text(encoding="utf8")
        )
        print(json.dumps(performance, ensure_ascii=False), flush=True)
        gpu = ROOT / "tmp/gpu-performance.json"
        if gpu.is_file():
            shutil.copy2(gpu, destination / "gpu-performance.json")
        print("Recorrido restaurado aprobado.", flush=True)
    finally:
        if restored:
            cleanup_restore(database_name, target)
            print(
                "Base y almacén temporales retirados. El respaldo permanece disponible.",
                flush=True,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
