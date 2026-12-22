from collections import defaultdict
from datetime import datetime, time, timedelta
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from cota.modules.identity.public import now
from cota.modules.maintenance.application.orders import ASSIGNEES, MANAGERS
from cota.shared.ports import require

TECHNICIANS = {"owner", "admin", "analyst", "inspector"}


class Notifications:
    def __init__(self, db, roles):
        self.db, self.roles = db, set(roles)

    def _item(self, kind, event, label, when, destination):
        key = f"cota:notification:{self.db.org}:{self.db.actor}:{kind}:{event}"
        return {
            "id": uuid5(NAMESPACE_URL, key),
            "kind": kind,
            "label": label,
            "when": when,
            "destination": destination,
            "read": False,
        }

    def _order_items(self, history):
        if not self.roles.intersection(ASSIGNEES):
            return
        manager = bool(self.roles.intersection(MANAGERS))
        zone = ZoneInfo(self.db.one("organizations", id=self.db.org)["timezone"])
        today = now().astimezone(zone).date()
        for order in self.db.all("work_orders", limit=None):
            mine = order["assignee_id"] == self.db.actor
            assigner = manager and order["assigned_by"] == self.db.actor
            if not (mine or assigner):
                continue
            destination = f"/orders/{order['id']}"
            assignment = next(
                (
                    a
                    for a in history[str(order["id"])]
                    if a["action"] in ("order.assigned", "order.reassigned")
                ),
                None,
            )
            assigned_at = assignment["created_at"] if assignment else order["created_at"]
            if mine and assignment:
                yield self._item(
                    "order_assigned", assignment["id"], "Orden asignada", assigned_at, destination
                )
            if mine and order["due_on"] < today and order["state"] in ("assigned", "reopened"):
                due = datetime.combine(order["due_on"] + timedelta(days=1), time.min, zone)
                event = f"{order['id']}:{order['due_on']}:{assignment['id'] if assignment else ''}"
                yield self._item("order_overdue", event, "Orden vencida", due, destination)
            if assigner:
                for intervention in self.db.all("interventions", order_id=order["id"], limit=None):
                    if intervention["created_at"] >= assigned_at:
                        yield self._item(
                            "intervention_submitted",
                            intervention["id"],
                            "Intervención enviada para verificar",
                            intervention["created_at"],
                            destination,
                        )
            if mine:
                for verification in self.db.all("order_verifications", order_id=order["id"], limit=None):
                    if verification["created_at"] < assigned_at or verification["action"] == "record":
                        continue
                    closed = verification["action"] == "close"
                    yield self._item(
                        "order_closed" if closed else "order_reopened",
                        verification["id"],
                        "Orden cerrada por verificación" if closed else "Orden reabierta por verificación",
                        verification["created_at"],
                        destination,
                    )

    def _quality_items(self, history):
        if not self.roles.intersection(TECHNICIANS):
            return
        for job in self.db.all("jobs", kind="quality", limit=None):
            requests = [
                a for a in history[str(job["id"])] if a["action"] in ("quality.queued", "quality.retried")
            ]
            if not requests or not self.db.one("visits", id=job["visit_id"]):
                continue
            for event in self.db.all("job_events", job_id=job["id"], limit=None):
                if event["state"] not in ("completed", "failed"):
                    continue
                request = next((a for a in requests if a["created_at"] <= event["created_at"]), None)
                if not request or request["actor"] != self.db.actor:
                    continue
                completed = event["state"] == "completed"
                yield self._item(
                    "quality_completed" if completed else "quality_failed",
                    f"{job['id']}:{event['sequence']}",
                    "Análisis de calidad completado" if completed else "Análisis de calidad fallido",
                    event["created_at"],
                    f"/inspections/{job['visit_id']}",
                )

    def get(self):
        history = defaultdict(list)
        if self.roles.intersection(ASSIGNEES | TECHNICIANS):
            for audit in self.db.all("audit", limit=None):
                history[audit["resource"]].append(audit)
        items = [*self._order_items(history), *self._quality_items(history)]
        read_ids = {
            row["id"]
            for row in self.db.all("notification_reads", user_id=self.db.actor, limit=None)
            if row["read_at"] is not None
        }
        for item in items:
            item["read"] = item["id"] in read_ids
        items.sort(key=lambda item: (item["when"], item["id"]), reverse=True)
        return {"unread": sum(not item["read"] for item in items), "items": items}

    def set_read(self, id, read):
        item = next((item for item in self.get()["items"] if item["id"] == id), None)
        require(item, 404, "Aviso no encontrado.")
        table = self.db.table("notification_reads")
        stmt = insert(table).values(
            id=id, org_id=self.db.org, user_id=self.db.actor, read_at=now() if read else None
        )
        self.db.c.execute(
            stmt.on_conflict_do_update(
                index_elements=[table.c.id],
                set_={"read_at": func.coalesce(table.c.read_at, stmt.excluded.read_at) if read else None},
            )
        )
        return {**item, "read": read}
