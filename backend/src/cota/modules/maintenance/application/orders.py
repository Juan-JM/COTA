import hashlib
from datetime import timedelta
from uuid import UUID

from cota.modules.identity.public import now
from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

MANAGERS = {"owner", "admin", "inspector"}
ASSIGNEES = MANAGERS | {"maintenance"}
PRIORITIES = ["low", "medium", "high", "urgent"]


class Orders:
    def __init__(self, db, roles, files, originals=None):
        authorize(roles, *ASSIGNEES)
        self.db, self.roles, self.files = db, set(roles), files
        self.originals = originals

    def _visible(self, row):
        return row and (self.roles.intersection(MANAGERS) or row["assignee_id"] == self.db.actor)

    def _order(self, id, lock=False):
        row = self.db.one("work_orders", id=id, lock=lock)
        require(self._visible(row), 404, "Orden no encontrada.")
        return row

    def assignees(self):
        authorize(self.roles, *MANAGERS)
        return [
            {"id": row["user_id"], "email": row["email"], "roles": row["roles"]}
            for row in self.db.all("memberships", active=True, limit=None)
            if set(row["roles"]).intersection(ASSIGNEES)
        ]

    def _assignee(self, id):
        member = self.db.one("memberships", user_id=id, active=True)
        require(
            member and set(member["roles"]).intersection(ASSIGNEES),
            422,
            "Selecciona un responsable activo habilitado en la empresa.",
        )

    def _case(self, approval, id):
        case = next(
            (group for group in approval["snapshot"].get("groups", []) if group["id"] == str(id)), None
        )
        require(
            case and case["review"] and case["review"]["decision"] == "confirmed",
            422,
            "La orden requiere un caso confirmado en una visita cerrada.",
        )
        return case

    def _cases(self, approval, row):
        """Una orden antigua atiende un caso; la del informe, todos los confirmados."""
        if row["group_id"]:
            return [self._case(approval, row["group_id"])]
        return [
            group
            for group in approval["snapshot"].get("groups", [])
            if group["review"] and group["review"]["decision"] == "confirmed"
        ]

    def _progress(self, order_id):
        """Última evidencia y decisión de cada hallazgo."""
        checks = {
            row["intervention_id"]: row
            for row in self.db.all("item_checks", order_id=order_id, limit=None)
        }
        progress = {}
        rows = self.db.all("interventions", order_id=order_id, limit=None)
        for item in sorted(rows, key=lambda row: row["created_at"]):
            check = checks.get(item["id"])
            state = "review" if not check else "resolved" if check["approved"] else "returned"
            progress[str(item["group_id"])] = {"state": state, "intervention": item, "check": check}
        return progress

    def _summary(self, row):
        approval = self.db.one("visit_approvals", id=row["approval_id"], visit_id=row["visit_id"])
        cases = self._cases(approval, row)
        building = self.db.one("buildings", id=approval["snapshot"]["visit"]["building_id"])
        assignee = self.db.one("memberships", user_id=row["assignee_id"])
        return {
            **row,
            "building_name": building["name"],
            "building_id": building["id"],
            "visit_scope": approval["snapshot"]["visit"]["scope"],
            "label": case["evidences"][0]["label"]
            if (case := cases[0]) and row["group_id"]
            else f"{len(cases)} hallazgo{'' if len(cases) == 1 else 's'} del informe",
            "classification": case["review"]["classification"] if row["group_id"] else None,
            "priority": max((c["review"]["priority"] for c in cases), key=PRIORITIES.index),
            "total": len(cases),
            "resolved": sum(
                p["state"] == "resolved" for p in self._progress(row["id"]).values()
            )
            if not row["group_id"]
            else int(row["state"] == "closed"),
            "assignee_email": assignee["email"],
        }

    def list(self):
        return [self._summary(row) for row in self.db.all("work_orders", limit=None) if self._visible(row)]

    def detail(self, id):
        order = self._summary(self._order(id))
        interventions = []
        for item in self.db.all("interventions", order_id=id, limit=None):
            upload = self.db.one("order_uploads", id=item["upload_id"], order_id=id)
            interventions.append({**item, "attachment": upload})
        items = [] if order["group_id"] else self._items(order)
        return {**order, "interventions": interventions, "items": items}

    def _evidences(self, approval, case):
        media = {str(m["id"]): m for m in self.db.all("media", visit_id=approval["visit_id"], limit=None)}
        sectors = {
            str(s["id"]): s["name"]
            for s in self.db.all(
                "sectors", building_id=UUID(approval["snapshot"]["visit"]["building_id"]), limit=None
            )
        }
        quality = {}
        for row in self.db.all("quality", visit_id=approval["visit_id"], limit=None):
            quality.setdefault(str(row["media_id"]), row["result"])
        result = []
        for mark in case["evidences"]:
            data = quality.get(str(mark["media_id"]), {})
            seconds = 0
            frame = next((f for f in data.get("frames", []) if f["pts"] == mark["pts"]), None)
            if data.get("time_base"):
                num, den = data["time_base"]
                seconds = (mark["pts"] - data["frames"][0]["pts"]) * num / den
            result.append(
                {
                    **mark,
                    "media_mime": media[mark["media_id"]]["mime"],
                    "contour": case["review"]["contours"].get(mark["id"]),
                    "sector_name": sectors.get(str(mark["sector_id"])),
                    "seconds": seconds,
                    "quality": frame["reason"] if frame else "unknown",
                }
            )
        return result

    def _items(self, order):
        approval = self.db.one("visit_approvals", id=order["approval_id"], visit_id=order["visit_id"])
        progress = self._progress(order["id"])
        items = []
        for case in self._cases(approval, order):
            done = progress.get(case["id"], {})
            intervention = done.get("intervention")
            if intervention:
                upload = self.db.one("order_uploads", id=intervention["upload_id"], order_id=order["id"])
                intervention = {**intervention, "attachment": upload}
            items.append(
                {
                    "group_id": case["id"],
                    "label": case["evidences"][0]["label"],
                    "classification": case["review"]["classification"],
                    "priority": case["review"]["priority"],
                    "state": done.get("state", "pending"),
                    "before": self._evidences(approval, case)[0],
                    "after": intervention,
                    "check": done.get("check"),
                }
            )
        return items

    def original(self, id, media_id):
        """Original de la inspección, solo si es evidencia de esta orden."""
        order = self._order(id)
        approval = self.db.one("visit_approvals", id=order["approval_id"], visit_id=order["visit_id"])
        require(
            any(
                mark["media_id"] == str(media_id)
                for case in self._cases(approval, order)
                for mark in case["evidences"]
            ),
            404,
            "Archivo no encontrado.",
        )
        item = self.db.one("media", id=media_id)
        path = self.originals.path(item, True)
        require(path.is_file(), 404, "Original no disponible.")
        self.db.audit("media.accessed", media_id)
        return path, item["mime"]

    def create(self, body):
        authorize(self.roles, *MANAGERS)
        visit = self.db.one("visits", id=body.visit_id, lock=True)
        require(visit, 404, "Inspección no encontrada.")
        require(
            visit["state"] in ("approved", "partial"),
            409,
            "Cierra la inspección antes de asignar una orden.",
        )
        approval = self.db.one("visit_approvals", id=body.approval_id, visit_id=visit["id"])
        require(approval, 404, "Aprobación no encontrada.")
        latest = max(
            self.db.all("visit_approvals", visit_id=visit["id"], limit=None),
            key=lambda row: row["revision"],
        )
        require(approval["id"] == latest["id"], 409, "La aprobación ya cambió.")
        require(
            self._cases(approval, {"group_id": body.group_id}),
            422,
            "La inspección cerrada no tiene hallazgos confirmados.",
        )
        self._assignee(body.assignee_id)
        if body.group_id:
            prior = self.db.one("work_orders", visit_id=visit["id"], group_id=body.group_id)
            require(not prior, 409, "Este caso ya tiene una orden.")
        else:
            prior = any(
                row["group_id"] is None
                for row in self.db.all("work_orders", approval_id=approval["id"], limit=None)
            )
            require(not prior, 409, "Este informe ya tiene una orden.")
        row = self.db.insert("work_orders", **body.model_dump(), assigned_by=self.db.actor)
        self.db.audit("order.assigned", row["id"])
        return self._summary(row)

    def edit(self, id, version, body):
        authorize(self.roles, *MANAGERS)
        order = self._order(id, True)
        current(order, version)
        require(
            order["state"] in ("assigned", "reopened"),
            409,
            "La orden está esperando verificación o cerrada.",
        )
        self._assignee(body.assignee_id)
        row = self.db.update("work_orders", id, **body.model_dump(), assigned_by=self.db.actor)
        self.db.audit("order.reassigned", row["id"])
        return self._summary(row)

    def _uploadable(self, order):
        require(
            order["state"] in ("assigned", "reopened"),
            409,
            "La orden está esperando verificación o cerrada.",
        )

    def start_upload(self, id, data):
        order = self._order(id, True)
        prior = self.db.one("order_uploads", order_id=id, author=self.db.actor, sha256=data["sha256"])
        if prior and prior["state"] == "complete":
            require(prior["size"] == data["size"], 409, "El tamaño es distinto.")
            return prior
        self._uploadable(order)
        if prior:
            require(prior["size"] == data["size"], 409, "El tamaño es distinto.")
            if prior["expires"] <= now():
                return self.db.update(
                    "order_uploads", prior["id"], expires=now() + timedelta(days=1), received=0
                )
            return prior
        return self.db.insert(
            "order_uploads", order_id=id, author=self.db.actor, **data, expires=now() + timedelta(days=1)
        )

    def upload(self, id, lock=False):
        row = self.db.one("order_uploads", id=id)
        require(row and row["author"] == self.db.actor, 404, "Carga no encontrada.")
        order = self._order(row["order_id"], lock)
        if lock:
            row = self.db.one("order_uploads", id=id, lock=True)
        if row["state"] != "complete":
            self._uploadable(order)
            require(row["expires"] > now(), 409, "Carga vencida. Iníciala otra vez.")
        return row

    def append(self, id, offset, checksum, data):
        row = self.upload(id, True)
        require(
            row["state"] == "open" and row["received"] == offset,
            409,
            "La posición cambió. Reanuda la carga.",
        )
        require(
            0 < len(data) <= min(row["size"] - offset, 4194304), 413, "Fragmento demasiado grande o vacío."
        )
        require(hashlib.sha256(data).hexdigest() == checksum, 422, "Fragmento dañado.")
        self.files.append(row, data)
        self.db.update("order_uploads", id, received=offset + len(data))
        return {"received": offset + len(data)}

    def complete(self, id):
        row = self.upload(id, True)
        if row["state"] == "complete":
            return row
        require(row["received"] == row["size"], 409, "La carga todavía no está completa.")
        mime = self.files.publish(row)
        return self.db.update("order_uploads", id, state="complete", mime=mime)

    def submit(self, id, version, body):
        order = self._order(id, True)
        prior = next(
            (
                row
                for row in self.db.all("interventions", order_id=id, upload_id=body.upload_id, limit=None)
                if row["group_id"] == body.group_id
            ),
            None,
        )
        if prior:
            require(
                prior["author"] == self.db.actor
                and prior["note"] == body.note
                and prior["occurred_at"] == body.occurred_at,
                409,
                "El adjunto ya pertenece a una intervención registrada.",
            )
            return self.detail(id)
        current(order, version)
        if order["group_id"]:
            require(body.group_id is None, 422, "Esta orden atiende un solo caso.")
            self._uploadable(order)
        else:
            require(order["state"] != "closed", 409, "La orden está cerrada.")
            item = next((i for i in self._items(order) if i["group_id"] == str(body.group_id)), None)
            require(item, 422, "Selecciona un hallazgo de esta orden.")
            require(
                item["state"] in ("pending", "returned"),
                409,
                "Este hallazgo ya tiene evidencia en revisión o está resuelto.",
            )
        upload = self.db.one(
            "order_uploads", id=body.upload_id, order_id=id, author=self.db.actor, state="complete"
        )
        require(upload, 404, "Adjunto verificado no encontrado en la orden.")
        item = self.db.insert("interventions", order_id=id, author=self.db.actor, **body.model_dump())
        self.db.update("work_orders", id, state="submitted" if order["group_id"] else self._state(order))
        self.db.audit("order.intervention", item["id"])
        return self.detail(id)

    def _state(self, order):
        states = [item["state"] for item in self._items(order)]
        if all(s == "resolved" for s in states):
            return "closed"
        if "returned" in states:
            return "reopened"
        return "assigned" if "pending" in states else "submitted"

    def check(self, id, version, body):
        authorize(self.roles, "inspector")
        order = self._order(id, True)
        current(order, version)
        require(not order["group_id"], 409, "Esta orden se verifica comparando inspecciones.")
        waiting = next(
            (
                item
                for item in self._items(order)
                if item["state"] == "review" and item["after"]["id"] == body.intervention_id
            ),
            None,
        )
        require(waiting, 409, "Esa evidencia ya no está pendiente de revisión.")
        self.db.insert("item_checks", order_id=id, author=self.db.actor, **body.model_dump())
        self.db.update("work_orders", id, state=self._state(order))
        self.db.audit("order.item.approved" if body.approved else "order.item.returned", id)
        return self.detail(id)

    def attachment(self, id):
        item = self.db.one("interventions", id=id)
        require(item, 404, "Adjunto no encontrado.")
        self._order(item["order_id"])
        upload = self.db.one(
            "order_uploads", id=item["upload_id"], order_id=item["order_id"], state="complete"
        )
        path = self.files.path(upload, True)
        require(path.is_file(), 404, "Adjunto no disponible.")
        self.db.audit("intervention.attachment.accessed", id)
        return path, upload["mime"]
