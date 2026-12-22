from cota.modules.findings.public import validate_region
from cota.modules.inspections.public import access
from cota.modules.tenancy.public import authorize
from cota.shared.ports import require


class Evidence:
    def __init__(self, db, roles):
        access(roles)
        self.db, self.roles = db, roles

    def quality(self, id):
        require(self.db.one("visits", id=id), 404, "Visita no encontrada.")
        return self.db.all("quality", visit_id=id)

    def coverage(self, id):
        results = {r["media_id"]: r["result"] for r in self.quality(id)}
        items = self.db.all("media", visit_id=id, limit=None)
        output = []
        for sector in self.db.all("visit_sectors", visit_id=id):
            recorded = [m for m in items if m["sector_id"] == sector["sector_id"]]
            usable = sum(results[m["id"]]["usable"] for m in recorded if m["id"] in results)
            output.append(
                dict(
                    sector_id=sector["sector_id"],
                    files=len(recorded),
                    usable_frames=usable,
                    expected_area=None,
                    classes={k: "unknown" if recorded else "no_media" for k in ["crack", "surface"]},
                )
            )
        return output

    def marks(self, id):
        require(self.db.one("visits", id=id), 404, "Inspección no encontrada.")
        return self.db.all("annotations", visit_id=id, limit=None)

    def annotate(self, id, media_id, pts, box, label):
        authorize(self.roles, "inspector")
        visit = self.db.one("visits", id=id, lock=True)
        require(visit, 404, "Inspección no encontrada.")
        require(
            visit["state"] not in ("approved", "partial", "archived"),
            409,
            "Reabre la inspección para añadir evidencias.",
        )
        info = self.db.one("quality", visit_id=id, media_id=media_id)
        require(info, 404, "No existe evidencia de este archivo en la visita.")
        result = info["result"]
        require(any(f["pts"] == pts for f in result["frames"]), 422, "Instante desconocido.")
        row = self.db.insert(
            "annotations",
            visit_id=id,
            media_id=media_id,
            author=self.db.actor,
            pts=pts,
            box=validate_region(box, result["width"], result["height"]),
            label=label,
        )
        self.db.audit("annotation.manual", row["id"])
        self.db.update("visits", id)
        return row
