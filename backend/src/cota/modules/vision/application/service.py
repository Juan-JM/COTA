from hashlib import sha256
from uuid import UUID

from ml.datasets.fetch import DATA
from ml.inference.registry import published

from cota.modules.inspections.public import access
from cota.modules.jobs.public import Queue
from cota.modules.tenancy.public import authorize
from cota.shared.ports import require


class Analyses:
    def __init__(self, db, roles):
        access(roles)
        self.db, self.roles = db, roles

    def version(self, task, version):
        try:
            return published(DATA, task, version)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            require(False, 409, "La versión del modelo no está publicada o no es apta.")

    def enqueue(self, visit_id, media, spec, pts, key, *, parent=None, label=None, component=None, count=1):
        visit = self.db.one("visits", id=visit_id, lock=True)
        require(visit, 404, "Inspección no encontrada.")
        fingerprint = sha256(
            f"analysis.v1:{visit_id}:{media['id']}:{media['sha256']}:{spec.task}:{spec.version}:{spec.digest}:{pts}:{parent}:{label}:{component}:{count}".encode()
        ).hexdigest()
        existing = self.db.one("jobs", kind="analysis", request_key=key)
        if existing:
            require(existing["fingerprint"] == fingerprint, 409, "La clave identifica otro análisis.")
            return self.detail(self.db.one("analysis_runs", job_id=existing["id"])["id"])
        require(visit["state"] == "reviewable", 409, "La inspección debe estar en revisión.")
        job = Queue.enqueue(self.db.c, "analysis", key, fingerprint, visit_id)
        run = self.db.insert(
            "analysis_runs",
            visit_id=visit_id,
            media_id=media["id"],
            job_id=job.id,
            actor=self.db.actor,
            task=spec.task,
            model_version=spec.version,
            model_sha256=spec.digest,
            source_sha256=media["sha256"],
            pts=pts,
            parent_id=parent,
            track_class=label,
            component=component,
            frame_count=count,
        )
        self.db.audit("analysis.queued", run["id"])
        return dict(**run, state=job.state)

    def start(self, visit_id, media_id, task, version, pts, key):
        authorize(self.roles, "inspector")
        media = self.db.one("media", id=media_id, visit_id=visit_id)
        require(media, 404, "Original no encontrado en la inspección.")
        quality = self.db.one("quality", media_id=media_id, visit_id=visit_id)
        require(
            quality
            and any(f["pts"] == pts and f["reason"] == "usable" for f in quality["result"]["frames"]),
            422,
            "Se requiere un fotograma apto para revisión.",
        )
        return self.enqueue(visit_id, media, self.version(task, version), pts, key)

    def track(self, run_id, label, component, count, key):
        authorize(self.roles, "inspector")
        parent = self.detail(run_id)
        require(
            parent["state"] == "completed" and parent["parent_id"] is None,
            409,
            "El candidato todavía no está disponible.",
        )
        media = self.db.one("media", id=parent["media_id"], visit_id=parent["visit_id"])
        require(media and media["mime"].startswith("video/"), 422, "El seguimiento requiere un video.")
        output = next((row for row in parent["result"]["outputs"] if row["class"] == label), None)
        require(
            output and any(row["component"] == component for row in output["regions"]),
            422,
            "Componente de candidato desconocido.",
        )
        spec = self.version(parent["task"], parent["model_version"])
        require(spec.digest == parent["model_sha256"], 409, "Cambió la versión del modelo.")
        return self.enqueue(
            parent["visit_id"],
            media,
            spec,
            parent["pts"],
            key,
            parent=run_id,
            label=label,
            component=component,
            count=count,
        )

    def detail(self, id):
        run = self.db.one("analysis_runs", id=id)
        require(run, 404, "Análisis no encontrado.")
        return dict(**run, state=self.db.one("jobs", id=run["job_id"])["state"])

    def samples(self, id):
        row = self.detail(id)
        require(row["parent_id"], 404, "Trayectoria no encontrada.")
        return row

    def confirm(self, run_id, name, component, description):
        authorize(self.roles, "inspector")
        run = self.detail(run_id)
        require(run["state"] == "completed" and run["parent_id"] is None, 409, "Candidato no disponible.")
        visit = self.db.one("visits", id=run["visit_id"], lock=True)
        require(visit and visit["state"] == "reviewable", 409, "La inspección debe estar en revisión.")
        output = next((row for row in run["result"]["outputs"] if row["class"] == name), None)
        require(output, 422, "Clase de candidato desconocida.")
        region = next((row for row in output["regions"] if row["component"] == component), None)
        require(region, 422, "Región de candidato desconocida.")
        content = self.mask(run_id, UUID(output["mask_id"]))
        require(
            sha256(content).hexdigest() == output["mask_sha256"], 409, "Cambió la máscara del candidato."
        )
        existing = self.db.one(
            "annotations", analysis_run_id=run_id, analysis_class=name, analysis_component=component
        )
        if existing:
            return existing
        provenance = {
            "run_id": str(run_id),
            "model_task": run["task"],
            "model_version": run["model_version"],
            "weights_sha256": run["model_sha256"],
            "class": name,
            "threshold": output["threshold"],
            "mask_id": output["mask_id"],
            "mask_sha256": output["mask_sha256"],
            "component": component,
            "mean_probability": region["mean_probability"],
        }
        mark = self.db.insert(
            "annotations",
            visit_id=run["visit_id"],
            media_id=run["media_id"],
            author=self.db.actor,
            pts=run["pts"],
            box=region["bbox"],
            label=description,
            analysis_run_id=run_id,
            analysis_class=name,
            analysis_component=component,
            analysis_origin=provenance,
        )
        self.db.audit("annotation.model_confirmed", mark["id"])
        self.db.update("visits", visit["id"])
        return mark

    def observations(self, visit_id):
        require(self.db.one("visits", id=visit_id), 404, "Inspección no encontrada.")
        return [
            dict(**run, state=self.db.one("jobs", id=run["job_id"])["state"])
            for run in self.db.all("analysis_runs", visit_id=visit_id, limit=None)
        ]

    def mask(self, run_id, id):
        row = self.db.one("analysis_masks", id=id, run_id=run_id)
        require(row, 404, "Máscara no encontrada.")
        content = bytes(row["png"])
        require(
            sha256(content).hexdigest() == row["sha256"],
            409,
            "La máscara no supera la verificación de integridad.",
        )
        return content
