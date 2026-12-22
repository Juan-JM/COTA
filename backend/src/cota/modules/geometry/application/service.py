from cota.modules.inspections.public import access
from cota.shared.ports import require
from hashlib import sha256


class Scenes:
    def __init__(self, db, roles, queue):
        access(roles)
        self.db, self.queue = db, queue

    def create(self, id, media_id, shot, key):
        v = self.db.one("visits", id=id, lock=True)
        require(v, 404, "Inspección no encontrada.")
        require(v["state"] == "reviewable", 409, "Primero analiza la calidad de la visita.")
        media = self.db.one("media", id=media_id, visit_id=id)
        require(media and media["mime"].startswith("video/"), 404, "Video no disponible en esta visita.")
        data = self.db.one("quality", visit_id=id, media_id=media_id)
        require(data and 0 <= shot < data["result"]["shots"], 422, "Plano no válido.")
        previous = self.db.one("scenes", visit_id=id, media_id=media_id, shot=shot)
        fp = sha256(f"sfm.v1:{id}:{media_id}:{shot}".encode()).hexdigest()
        existing = self.db.one("jobs", kind="reconstruction", request_key=key)
        require(
            not existing or existing["fingerprint"] == fp, 409, "Clave utilizada para otra reconstrucción."
        )
        if previous:
            return previous
        job = self.queue.enqueue(self.db.c, "reconstruction", key, fp, id)
        row = self.db.insert("scenes", visit_id=id, media_id=media_id, shot=shot, job_id=job.id)
        self.db.audit("geometry.queued", row["id"])
        return row

    def list(self, id):
        require(self.db.one("visits", id=id), 404, "Inspección no encontrada.")
        return self.db.all("scenes", visit_id=id)

    def scene(self, id):
        data = self.db.one("scenes", id=id)
        require(data and data["manifest"], 404, "Modelo no disponible.")
        return data
