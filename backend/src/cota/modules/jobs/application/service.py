from hashlib import sha256

from cota.modules.inspections.public import access
from cota.modules.tenancy.public import authorize
from cota.shared.ports import Store, require


class Jobs:
    def __init__(self, db: Store, roles, queue):
        access(roles)
        self.db, self.queue, self.roles = db, queue, roles

    def start(self, visit_id, key, views=None):
        v = self.db.one("visits", id=visit_id, lock=True)
        require(v, 404, "Visita no encontrada.")
        items = self.db.all("media", visit_id=visit_id, limit=None)
        require(items, 409, "Carga al menos un archivo antes de analizar.")
        require(
            not self.db.count("uploads", visit_id=visit_id, state="open"), 409, "Hay una carga incompleta."
        )
        fp = sha256(
            ("quality.v1:" + str(visit_id) + ":" + ":".join(sorted(i["sha256"] for i in items))).encode()
        ).hexdigest()
        existing = self.db.one("jobs", kind="quality", request_key=key)
        if existing:
            require(existing["fingerprint"] == fp, 409, "La misma clave identifica otro trabajo.")
            return existing
        require(v["state"] == "ready", 409, "Ya hay un análisis para esa visita.")
        job = self.queue.enqueue(self.db.c, "quality", key, fp, visit_id, views)
        self.db.update("visits", visit_id, state="processing")
        self.db.audit("quality.queued", job.id)
        return job

    def job(self, id, lock=False):
        row = self.db.one("jobs", id=id, lock=lock)
        require(
            row and row["kind"] in ("quality", "reconstruction", "simulation_import", "analysis"),
            404,
            "Trabajo no encontrado.",
        )
        return row

    def cancel(self, id):
        item = self.job(id, True)
        if item["kind"] == "analysis":
            authorize(self.roles, "inspector")
        require(item["state"] in ("queued", "running"), 409, "El trabajo ya terminó.")
        self.db.audit(item["kind"] + ".cancelled", id)
        if item["kind"] == "quality":
            self.db.update("visits", item["visit_id"], state="ready")
        return self.db.update(
            "jobs", id, state="cancelled", cancel_requested=True, sequence=item["sequence"] + 1
        )

    def retry(self, id):
        item = self.job(id, True)
        if item["kind"] == "analysis":
            authorize(self.roles, "inspector")
        require(item["state"] in ("failed", "cancelled"), 409, "El trabajo no admite reintento.")
        if item["kind"] in ("reconstruction", "analysis"):
            self.db.audit("geometry.retried" if item["kind"] == "reconstruction" else "analysis.retried", id)
            return self.db.update(
                "jobs",
                id,
                state="queued",
                cancel_requested=False,
                attempts=0,
                sequence=item["sequence"] + 1,
            )
        visit = self.db.one("visits", id=item["visit_id"], lock=True)
        require(visit["state"] in ("ready", "processing"), 409, "Visita cerrada.")
        others = self.db.all("jobs", visit_id=item["visit_id"])
        require(
            not any(j["state"] in ("queued", "running", "completed") for j in others),
            409,
            "Hay otro trabajo activo o finalizado.",
        )
        self.db.update("visits", item["visit_id"], state="processing")
        self.db.audit("quality.retried", id)
        return self.db.update(
            "jobs", id, state="queued", cancel_requested=False, attempts=0, sequence=item["sequence"] + 1
        )

    def events(self, id, last):
        job = self.job(id)
        rows = self.db.all("job_events", job_id=id, limit=None)
        return [
            dict(r, kind=job["kind"])
            for r in sorted(rows, key=lambda row: row["sequence"])
            if r["sequence"] > last
        ]
