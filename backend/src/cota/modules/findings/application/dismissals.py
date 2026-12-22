"""Zonas sugeridas que el inspector quitó; no entran al cierre ni al informe."""

from datetime import UTC, datetime

from cota.modules.inspections.public import access
from cota.modules.tenancy.public import authorize
from cota.shared.ports import require

from ..domain.zones import zone_key


class Dismissals:
    def __init__(self, db, roles):
        access(roles)
        self.db, self.roles = db, roles

    def list(self, visit_id):
        require(self.db.one("visits", id=visit_id), 404, "Inspección no encontrada.")
        return self.db.all("zone_dismissals", visit_id=visit_id, limit=None)

    def set(self, visit_id, media_id, zone, dismissed):
        authorize(self.roles, "inspector")
        # The visit lock serializes this with annotations and approval.
        visit = self.db.one("visits", id=visit_id, lock=True)
        require(visit, 404, "Inspección no encontrada.")
        require(
            visit["state"] not in ("approved", "partial", "archived"),
            409,
            "Reabre la inspección para quitar o recuperar hallazgos.",
        )
        if zone.startswith("mark:"):
            # Anotación manual desmarcada: se identifica por su propio registro.
            known = any(
                f"mark:{row['id']}" == zone
                for row in self.db.all("annotations", visit_id=visit_id, media_id=media_id, limit=None)
            )
        else:
            known = any(
                zone_key(region) == zone
                for row in self.db.all("quality", visit_id=visit_id, media_id=media_id, limit=None)
                for region in row["result"].get("preview", {}).get("regions", [])
            )
        require(known, 404, "Zona fuera de la inspección.")
        active = next(
            (
                row
                for row in self.db.all(
                    "zone_dismissals", visit_id=visit_id, media_id=media_id, zone_key=zone, limit=None
                )
                if row["restored_at"] is None
            ),
            None,
        )
        # Repeating a request keeps the original author and date.
        if dismissed == bool(active):
            return self.list(visit_id)
        if dismissed:
            row = self.db.insert(
                "zone_dismissals", visit_id=visit_id, media_id=media_id, zone_key=zone, author=self.db.actor
            )
        else:
            row = self.db.update(
                "zone_dismissals", active["id"], restored_by=self.db.actor, restored_at=datetime.now(UTC)
            )
        self.db.audit("zone.dismiss" if dismissed else "zone.restore", row["id"])
        self.db.update("visits", visit_id)
        return self.list(visit_id)
