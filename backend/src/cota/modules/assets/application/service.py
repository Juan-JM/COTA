from cota.modules.tenancy.public import authorize
from cota.shared.ports import require, current, Store


def active(db, building_id, lock=False):
    row = db.one("buildings", id=building_id, lock=lock)
    require(row, 404, "Edificio no encontrado.")
    require(not row["archived"], 409, "El edificio está archivado.")
    return row


def validate_scope(db, building_id, sector_ids):
    active(db, building_id, True)
    for id in sector_ids:
        row = db.one("sectors", id=id, building_id=building_id, archived=False)
        require(row, 404, "Sector no disponible para el edificio.")


def total(db):
    return db.count("buildings", archived=False)


class Inventory:
    def __init__(self, repo: Store, roles):
        self.db, self.roles = repo, roles

    def write(self):
        authorize(self.roles, "owner", "admin", "analyst")

    def list(self, q, archived):
        items = self.db.all("buildings", archived=archived, limit=None)
        return [x for x in items if q.casefold() in " ".join((x["code"], x["name"], x["kind"])).casefold()]

    def create(self, data):
        self.write()
        row = self.db.insert("buildings", **data)
        self.db.audit("building.created", row["id"])
        return row

    def detail(self, id):
        row = self.db.one("buildings", id=id)
        require(row, 404, "Edificio no encontrado.")
        sectors = self.db.all("sectors", building_id=id, limit=None)
        ids = {x["id"] for x in sectors}
        elements = [e for e in self.db.all("elements", limit=None) if e["sector_id"] in ids]
        return dict(row, sectors=sectors, elements=elements)

    def edit(self, id, version, data):
        self.write()
        current(self.db.one("buildings", id=id, lock=True), version)
        self.db.audit("building.changed", id)
        return self.db.update("buildings", id, **data)

    def sector(self, building, data, id=None, version=None):
        self.write()
        if id:
            item = self.db.one("sectors", id=id)
            require(item, 404, "Sector no encontrado.")
            building = item["building_id"]
        active(self.db, building, True)
        if id:
            current(self.db.one("sectors", id=id, lock=True), version)
        parent = data.get("parent_id")
        seen = {id}
        while parent:
            require(parent not in seen, 422, "El árbol no admite ciclos.")
            seen.add(parent)
            row = self.db.one("sectors", id=parent, building_id=building, archived=False)
            require(row, 404, "El sector superior no pertenece a este edificio.")
            parent = row["parent_id"]
        if data.get("archived"):
            require(
                not self.db.one("sectors", id=id, archived=True)
                and not self.db.count("sectors", parent_id=id, archived=False),
                409,
                "Archiva antes los sectores dependientes.",
            )
        row = (
            self.db.update("sectors", id, **data)
            if id
            else self.db.insert("sectors", building_id=building, **data)
        )
        self.db.audit("sector.saved", row["id"])
        return row

    def element(self, sector_id, data):
        self.write()
        sector = self.db.one("sectors", id=sector_id, archived=False)
        require(sector, 404, "Sector no disponible.")
        active(self.db, sector["building_id"], True)
        row = self.db.insert("elements", sector_id=sector_id, **data)
        self.db.audit("element.added", row["id"])
        return row
