"""Aviso a quien pidió un análisis, cuando el trabajador lo termina."""

import logging

from cota.shared.postgres import Postgres

from .public import send

KINDS = ("quality", "analysis")


def finished(queue, job):
    if job.kind not in KINDS:
        return
    try:
        with queue.engine.begin() as c:
            db = Postgres(c)
            db.context(org=job.org_id)
            state = db.one("jobs", id=job.id)["state"]
            if state not in ("completed", "failed"):
                return
            if job.kind == "analysis":
                run = db.one("analysis_runs", job_id=job.id)
                actor = run and run["actor"]
            else:
                asked = [
                    a
                    for a in db.all("audit", resource=str(job.id), limit=None)
                    if a["action"] in ("quality.queued", "quality.retried")
                ]
                actor = asked[0]["actor"] if asked else None
            visit = db.one("visits", id=job.visit_id)
            building = visit and db.one("buildings", id=visit["building_id"])
        if not actor or not building:
            return
        done = state == "completed"
        send(
            queue.engine,
            actor,
            "Inspección analizada" if done else "El análisis no terminó",
            f"{building['name']} · {visit['scope']}",
            {"type": "visit", "id": job.visit_id, "org": job.org_id},
        )
    except Exception as error:
        logging.getLogger("cota.push").warning("Aviso de análisis omitido (%s)", type(error).__name__)
