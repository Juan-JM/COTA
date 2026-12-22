"""Seguimiento visual temporal de una región indicada por el inspector."""

import json
import subprocess
from functools import lru_cache
from threading import BoundedSemaphore, Lock

from ml.inference.camera import Camera
from ml.inference.preview import decode
from ml.inference.registry import sha256

from cota.bootstrap import storage
from cota.modules.inspections.public import Files
from cota.shared.ports import require

# Limita los decodificadores simultáneos en la API local.
_slots = BoundedSemaphore(8)
_building = Lock()
MAX_FRAMES = 6000


def reference_layer(db, media_id):
    """Capa de demostración por original. Nunca se incorpora al catálogo ni a los resultados."""
    media = db.one("media", id=media_id)
    require(media, 404, "Captura no encontrada.")
    files = Files(storage(), db.org)
    original = files.path(media, True)
    layer = original.parent.parent / "references" / f"{media_id}.json"
    if not layer.is_file():
        return None
    require(layer.stat().st_size <= 2_000_000, 422, "Capa demasiado grande.")
    data = json.loads(layer.read_bytes())
    require(
        data["sha256"] == media["sha256"] and original.is_file() and sha256(original) == media["sha256"],
        409,
        "La referencia no coincide con el original.",
    )
    mark = db.one("annotations", id=data["annotation"], media_id=media_id, visit_id=media["visit_id"])
    require(mark, 409, "La referencia ya no corresponde a una observación.")
    return data


def motion(db, annotation_id):
    mark = db.one("annotations", id=annotation_id)
    require(mark, 404, "Anotación no encontrada.")
    media = db.one("media", id=mark["media_id"], visit_id=mark["visit_id"])
    require(media and media["mime"].startswith("video/"), 422, "Selecciona un video.")
    quality = db.one("quality", media_id=media["id"], visit_id=mark["visit_id"])
    require(quality, 409, "Primero analiza la calidad del video.")
    path = Files(storage(), db.org).path(media, True)
    require(_slots.acquire(timeout=180), 429, "Hay otros seguimientos en curso. Inténtalo de nuevo.")
    try:
        require(path.is_file() and sha256(path) == media["sha256"], 409, "El original cambió.")
        return estimate(path, quality["result"], mark["pts"], mark["box"], media["sha256"])
    except (OSError, subprocess.SubprocessError) as exc:
        require(False, 422, "No se pudo leer el tramo del video.")
        raise exc
    finally:
        _slots.release()


@lru_cache(maxsize=4)
def trajectory(path, digest, width, height, shots):
    """Movimiento de cámara del video completo; se calcula una vez para todas las anotaciones."""
    camera = Camera(width, height)
    for i, gray in enumerate(decode(path, *camera.size, "gray")):
        if i >= len(shots):
            break
        camera.add(gray, shots[i])
    require(len(camera.matrices) == len(shots), 422, "El video se interrumpió durante el seguimiento.")
    return camera


def estimate(path, info, pts, box, digest=""):
    frames = info["frames"]
    start = next((i for i, f in enumerate(frames) if f["pts"] == pts), None)
    require(start is not None, 422, "El instante ya no está disponible.")
    require(len(frames) <= MAX_FRAMES, 422, "El video es demasiado largo para seguirlo.")
    with _building:
        camera = trajectory(
            path, digest, info["width"], info["height"], tuple(f["shot"] for f in frames)
        )
    samples = []
    for i, frame in enumerate(frames):
        moved = box if i == start else camera.warp(box, start, i)
        if moved:
            samples.append({"pts": frame["pts"], "box": moved})
    reason = "scene_cut" if camera.segments[-1] != camera.segments[start] else "sequence_end"
    return {"samples": samples, "last_valid_pts": samples[-1]["pts"], "reason": reason}
