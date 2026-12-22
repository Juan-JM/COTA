import hashlib
from datetime import timedelta
from cota.modules.assets.public import validate_scope
from cota.modules.identity.public import now
from cota.modules.tenancy.public import authorize
from cota.shared.ports import require, Store


def usage(db):
    originals = sum(i["size"] for i in db.all("media", limit=None))
    attachments = sum(i["size"] for i in db.all("order_uploads", state="complete", limit=None))
    reports = sum(i["pdf_size"] + i["csv_size"] for i in db.all("reports", limit=None))
    return originals + attachments + reports


def access(roles):
    authorize(roles, "owner", "admin", "analyst", "inspector")


class Inspections:
    def __init__(self, repo: Store, roles, files):
        access(roles)
        self.db, self.files = repo, files

    def visits(self):
        extra = self.db.visit_summaries()
        return [dict(row, **extra.get(row["id"], {})) for row in self.db.all("visits")]

    def create(self, data):
        ids = data.pop("sector_ids")
        require(len(set(ids)) == len(ids), 422, "Hay sectores repetidos.")
        validate_scope(self.db, data["building_id"], ids)
        row = self.db.insert("visits", **data)
        for sector in ids:
            self.db.insert(
                "visit_sectors", visit_id=row["id"], building_id=row["building_id"], sector_id=sector
            )
        self.db.audit("visit.opened", row["id"])
        return row

    def detail(self, id):
        visit = self.db.one("visits", id=id)
        require(visit, 404, "Inspección no encontrada.")
        data = self.db.all("media", visit_id=id)
        return dict(
            visit,
            sectors=self.db.all("visit_sectors", visit_id=id),
            media=data,
            jobs=self.db.timed_jobs(id),
        )

    def start(self, visit, data):
        row = self.db.one("visits", id=visit, lock=True)
        require(row, 404, "Inspección no encontrada.")
        require(row["state"] in ("draft", "ready"), 409, "La inspección ya se está procesando.")
        if data.get("sector_id"):
            require(
                self.db.one("visit_sectors", visit_id=visit, sector_id=data["sector_id"]),
                404,
                "Sector fuera de alcance.",
            )
        prior = self.db.one("uploads", visit_id=visit, sha256=data["sha256"])
        if prior:
            require(prior["size"] == data["size"], 409, "El tamaño es distinto.")
            if prior["state"] == "open" and prior["expires"] <= now():
                return self.db.update("uploads", prior["id"], expires=now() + timedelta(days=1), received=0)
            return prior
        return self.db.insert("uploads", visit_id=visit, **data, expires=now() + timedelta(days=1))

    def upload(self, id, lock=False):
        row = self.db.one("uploads", id=id, lock=lock)
        require(row, 404, "Carga no encontrada.")
        require(
            row["state"] == "complete" or row["expires"] > now(), 409, "Carga vencida. Iníciala otra vez."
        )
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
        self.db.update("uploads", id, received=offset + len(data))
        return dict(received=offset + len(data))

    def complete(self, id):
        row = self.upload(id, True)
        if row["state"] == "complete":
            return self.db.one("media", upload_id=id)
        require(row["size"] == row["received"], 409, "La carga todavía no está completa.")
        visit = self.db.one("visits", id=row["visit_id"], lock=True)
        require(visit["state"] in ("draft", "ready"), 409, "La visita ya está en proceso.")
        mime = self.files.publish(row)
        item = self.db.insert(
            "media",
            visit_id=row["visit_id"],
            upload_id=id,
            sector_id=row["sector_id"],
            mime=mime,
            name=row["name"],
            sha256=row["sha256"],
            size=row["size"],
        )
        self.db.update("uploads", id, state="complete")
        self.db.update("visits", row["visit_id"], state="ready")
        self.db.audit("media.ready", item["id"])
        return item

    def stream(self, id):
        item = self.db.one("media", id=id)
        require(item, 404, "Archivo no encontrado.")
        path = self.files.path(item, True)
        require(path.is_file(), 404, "Original no disponible.")
        self.db.audit("media.accessed", id)
        return path, item["mime"]
