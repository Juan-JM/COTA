"""Voz local del tutor con Piper. El texto no sale del equipo."""

import json
import os
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

from cota.shared.ports import require

VOICE = "es_MX-claude-high.onnx"
WORKER = Path(__file__).with_name("piper_worker.py")
lock = threading.Lock()
process = None


def folder():
    default = Path(__file__).resolve().parents[5].parent / "Cota3D-data" / "voice"
    return Path(os.environ.get("COTA_VOICE_DIR") or default)


def start():
    global process
    if process is None or process.poll() is not None:
        require((folder() / VOICE).is_file(), 503, "La voz local no está instalada.")
        # Sus dependencias viven junto a la voz para no mezclarse con las de la API.
        process = subprocess.Popen(
            [sys.executable, "-u", str(WORKER), str(folder() / VOICE)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "PYTHONPATH": str(folder() / "lib")},
        )
    return process


@lru_cache(maxsize=128)
def synthesize(text):
    """Bytes WAV de la frase. Las del recorrido se repiten y quedan en memoria."""
    with lock:
        worker = start()
        watchdog = threading.Timer(30, worker.kill)
        watchdog.start()
        try:
            worker.stdin.write(json.dumps(text).encode() + b"\n")
            worker.stdin.flush()
            size = int.from_bytes(worker.stdout.read(4), "big")
            data = worker.stdout.read(size)
        except OSError:
            size, data = 0, b""
        finally:
            watchdog.cancel()
        require(size and len(data) == size, 503, "La voz local no responde.")
    return data
