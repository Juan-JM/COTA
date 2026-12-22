from datetime import datetime
from uuid import UUID

from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

from ..domain.comparability import validate_comparison
from .orders import MANAGERS, Orders


class Comparison(Orders):
    def _approval(self, visit_id, approval_id):
        return self.db.one("visit_approvals", id=approval_id, visit_id=visit_id)

    def _originals(self, approval, groups):
        # Quality is a property of the original still used for comparison, not a diagnosis.
        quality = {}
        for item in self.db.all("quality", visit_id=approval["visit_id"], limit=None):
            quality.setdefault(str(item["media_id"]), item["result"])
        result = []
        sectors = {
            str(row["id"]): row["name"]
            for row in self.db.all(
                "sectors", building_id=UUID(approval["snapshot"]["visit"]["building_id"]), limit=None
            )
        }
        for group in groups:
            for row in group["evidences"]:
                data = quality.get(str(row["media_id"]), {})
                frame = next(
                    (frame for frame in data.get("frames", []) if frame["pts"] == row["pts"]), None
                )
                if data.get("time_base"):
                    num, den = data["time_base"]
                    seconds = (row["pts"] - data["frames"][0]["pts"]) * num / den
                else:
                    seconds = None
                result.append(
                    {
                        **row,
                        "group_id": group["id"],
                        "decision": group["review"]["decision"] if group["review"] else None,
                        "contour": group["review"]["contours"].get(row["id"]) if group["review"] else None,
                        "sector_name": sectors.get(str(row["sector_id"])),
                        "quality": frame["reason"] if frame else "unknown",
                        "seconds": seconds,
                    }
                )
        return result

    def _before(self, order):
        require(order["group_id"], 409, "Esta orden se aprueba hallazgo por hallazgo.")
        approval = self._approval(order["visit_id"], order["approval_id"])
        group = self._case(approval, order["group_id"])
        return approval, self._originals(approval, [group])

    def _after_options(self, origin, executed_at=None):
        visit = origin["snapshot"]["visit"]
        captured = datetime.fromisoformat(visit["captured_at"])
        candidates = []
        for row in self.db.all("visits", building_id=UUID(visit["building_id"]), limit=None):
            if row["captured_at"] <= captured or row["state"] not in ("approved", "partial"):
                continue
            if executed_at and row["captured_at"] <= executed_at:
                continue
            approvals = self.db.all("visit_approvals", visit_id=row["id"], limit=None)
            if not approvals:
                continue
            latest = max(approvals, key=lambda a: a["revision"])
            candidates.append((row, latest))
        return sorted(candidates, key=lambda pair: pair[0]["captured_at"])

    def get(self, id):
        authorize(self.roles, *MANAGERS)
        order = self._order(id)
        origin, before = self._before(order)
        interventions = self.db.all("interventions", order_id=id, limit=None)
        executed_at = interventions[0]["occurred_at"] if interventions else None
        later = [
            {
                "visit_id": row["id"],
                "approval_id": approval["id"],
                "scope": row["scope"],
                "captured_at": row["captured_at"],
                "state": row["state"],
                "evidences": self._originals(approval, approval["snapshot"]["groups"]),
            }
            for row, approval in self._after_options(origin, executed_at)
        ]
        history = sorted(
            self.db.all("order_verifications", order_id=id, limit=None),
            key=lambda row: row["revision"],
            reverse=True,
        )
        return {
            "before": before,
            "before_visit": origin["snapshot"]["visit"],
            "later": later,
            "history": history,
            "version": order["version"],
            "state": order["state"],
        }

    def verify(self, id, version, body):
        authorize(self.roles, "inspector")
        order = self._order(id, True)
        current(order, version)
        require(
            order["state"] in ("submitted", "closed"),
            409,
            "Primero registra una intervención de ejecución.",
        )
        interventions = self.db.all("interventions", order_id=id, limit=None)
        require(
            interventions and interventions[0]["id"] == body.intervention_id,
            404,
            "Selecciona la última intervención de esta orden.",
        )
        origin, before_evidence = self._before(order)
        # Lock the selected later visit so a concurrent reopen cannot invalidate this verification.
        later_visit = self.db.one("visits", id=body.after_visit_id, lock=True)
        require(later_visit, 404, "Visita posterior no encontrada.")
        candidates = self._after_options(origin, interventions[0]["occurred_at"])
        later = next(
            (
                approval
                for visit, approval in candidates
                if visit["id"] == body.after_visit_id and approval["id"] == body.after_approval_id
            ),
            None,
        )
        require(
            later,
            422,
            "Selecciona la aprobación vigente de una visita posterior a la ejecución en el mismo inmueble.",
        )
        before = next((row for row in before_evidence if row["id"] == str(body.before_annotation_id)), None)
        require(before, 404, "Evidencia de origen fuera del caso.")
        after = None
        if body.after_annotation_id:
            after = next(
                (
                    row
                    for row in self._originals(later, later["snapshot"]["groups"])
                    if row["id"] == str(body.after_annotation_id)
                ),
                None,
            )
            require(after, 404, "Evidencia posterior fuera de la visita.")
        validate_comparison(before, after, body.visibility, body.outcome, body.action, order["state"])
        evidence = {
            "before": before,
            "after": after,
            "before_approval_id": str(origin["id"]),
            "before_digest": origin["snapshot_digest"],
            "after_digest": later["snapshot_digest"],
            "metric_scale_verified": False,
        }
        result = self.db.insert(
            "order_verifications",
            order_id=id,
            author=self.db.actor,
            revision=version + 1,
            intervention_id=body.intervention_id,
            after_visit_id=body.after_visit_id,
            after_approval_id=body.after_approval_id,
            visibility=body.visibility,
            outcome=body.outcome,
            action=body.action,
            reason=body.reason,
            uncertainty=body.uncertainty,
            evidence=evidence,
        )
        state = {"close": "closed", "reopen": "reopened", "record": order["state"]}[body.action]
        self.db.update("work_orders", id, state=state)
        self.db.audit("order.verification." + body.action, result["id"])
        return self.get(id)
