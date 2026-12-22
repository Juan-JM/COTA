import hashlib
import json

from cota.modules.inspections.public import access
from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

from ..domain.contours import validate_contour
from .consolidations import Consolidations


class Review:
    def __init__(self, db, roles):
        access(roles)
        self.db, self.roles = db, roles

    def _visit(self, id, *, lock=False):
        row = self.db.one("visits", id=id, lock=lock)
        require(row, 404, "Inspección no encontrada.")
        return row

    def _events(self, table, id):
        return sorted(
            self.db.all(table, visit_id=id, limit=None), key=lambda row: row["revision"], reverse=True
        )

    def _summary(self, visit):
        id = visit["id"]
        grouped = Consolidations(self.db, self.roles).get(id)["groups"]
        latest = {}
        for event in self._events("case_reviews", id):
            latest.setdefault(str(event["group_id"]), event)
        for group in grouped:
            evidence_ids = sorted(str(mark["id"]) for mark in group["evidences"])
            review = latest.get(group["id"])
            group["review"] = review if review and review["evidence_ids"] == evidence_ids else None
        approvals = self._events("visit_approvals", id)
        quality = {}
        for row in self.db.all("quality", visit_id=id, limit=None):
            quality.setdefault(row["media_id"], row["result"])
        media = self.db.all("media", visit_id=id, limit=None)
        sectors = []
        for sector in self.db.all("visit_sectors", visit_id=id, limit=None):
            sources = [m for m in media if m["sector_id"] == sector["sector_id"]]
            usable = sum(quality.get(m["id"], {}).get("usable", 0) for m in sources)
            sectors.append(
                {"sector_id": sector["sector_id"], "files": len(sources), "usable_frames": usable}
            )
        return {
            "version": visit["version"],
            "state": visit["state"],
            "groups": grouped,
            "sectors": sectors,
            "approval": approvals[0] if approvals else None,
        }

    def get(self, id):
        return self._summary(self._visit(id))

    def history(self, id):
        self._visit(id)
        return {
            "reviews": self._events("case_reviews", id),
            "approvals": self._events("visit_approvals", id),
        }

    def _editable(self, id, version):
        authorize(self.roles, "inspector")
        visit = self._visit(id, lock=True)
        current(visit, version)
        require(visit["state"] == "reviewable", 409, "La inspección debe estar abierta para revisión.")
        return visit

    def edit(self, id, group_id, version, body):
        visit = self._editable(id, version)
        group = next((g for g in self._summary(visit)["groups"] if g["id"] == str(group_id)), None)
        require(group, 404, "Caso fuera de la inspección.")
        require(
            (body.classification is not None and body.priority is not None)
            == (body.decision == "confirmed"),
            422,
            "El caso confirmado requiere clasificación y prioridad.",
        )
        require(
            body.decision == "confirmed" or (body.classification is None and body.priority is None),
            422,
            "Solo los casos confirmados tienen clasificación y prioridad definitiva.",
        )
        proposals = {str(mark["id"]): mark for mark in group["evidences"]}
        contours = {}
        for amendment in body.contours:
            key = str(amendment.annotation_id)
            require(key in proposals, 404, "Evidencia fuera del caso.")
            require(key not in contours, 422, "Contorno repetido.")
            width, height = proposals[key]["image_size"]
            contours[key] = validate_contour(amendment.points, width, height)
        row = self.db.insert(
            "case_reviews",
            visit_id=id,
            group_id=group_id,
            revision=version + 1,
            author=self.db.actor,
            evidence_ids=sorted(proposals),
            decision=body.decision,
            classification=body.classification,
            priority=body.priority,
            reason=body.reason,
            contours=contours,
        )
        self.db.update("visits", id)
        self.db.audit("case.review", row["id"])
        return row

    def _record_approval(self, visit, action, reason, snapshot):
        serialized = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, default=str)
        row = self.db.insert(
            "visit_approvals",
            visit_id=visit["id"],
            revision=visit["version"] + 1,
            author=self.db.actor,
            action=action,
            reason=reason,
            snapshot=json.loads(serialized),
            snapshot_digest=hashlib.sha256(serialized.encode("utf8")).hexdigest(),
        )
        self.db.update("visits", visit["id"], state="reviewable" if action == "reopened" else action)
        self.db.audit("visit." + action, row["id"])
        return row

    def approve(self, id, version, body):
        visit = self._editable(id, version)
        summary = self._summary(visit)
        unresolved = [
            g["id"]
            for g in summary["groups"]
            if not g["review"] or g["review"]["decision"] == "needs_evidence"
        ]
        uncovered = [s["sector_id"] for s in summary["sectors"] if s["usable_frames"] == 0]
        pending = {"cases": unresolved, "sectors": uncovered, "notes": body.pending}
        if body.mode == "approved":
            require(
                not unresolved and not uncovered and not body.pending and body.coverage_confirmed,
                422,
                "Hay pendientes o falta confirmar la cobertura. Cierra como parcial.",
            )
        else:
            require(
                unresolved or uncovered or body.pending, 422, "Indica los pendientes de la visita parcial."
            )
        snapshot = {
            "visit": visit,
            "groups": summary["groups"],
            "sectors": summary["sectors"],
            "pending": pending,
            "coverage_confirmed": body.coverage_confirmed,
        }
        return self._record_approval(visit, body.mode, body.reason, snapshot)

    def reopen(self, id, version, reason):
        authorize(self.roles, "inspector")
        visit = self._visit(id, lock=True)
        current(visit, version)
        require(visit["state"] in ("approved", "partial"), 409, "La inspección no está cerrada.")
        approval = self._events("visit_approvals", id)[0]
        return self._record_approval(visit, "reopened", reason, {"previous_approval_id": approval["id"]})
