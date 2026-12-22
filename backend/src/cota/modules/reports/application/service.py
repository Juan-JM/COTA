import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

from ..infrastructure.render import crop, inside, render


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


class Reports:
    def __init__(self, db, roles, files):
        authorize(roles, "owner", "admin", "analyst", "inspector", "maintenance", "reader")
        self.db, self.roles, self.files = db, roles, files

    def visit(self, id, lock=False):
        row = self.db.one("visits", id=id, lock=lock)
        require(row, 404, "Inspección no encontrada.")
        return row

    def latest(self, visit):
        require(
            visit["state"] in ("approved", "partial"), 409, "La visita debe tener una aprobación vigente."
        )
        rows = self.db.all("visit_approvals", visit_id=visit["id"], limit=None)
        approval = max(rows, key=lambda row: row["revision"], default=None)
        require(approval and approval["action"] == visit["state"], 409, "No hay una aprobación vigente.")
        require(
            digest(approval["snapshot"]) == approval["snapshot_digest"],
            409,
            "La aprobación no coincide con su huella.",
        )
        return approval

    def rows(self, visit_id):
        return sorted(
            self.db.all("reports", visit_id=visit_id, limit=None),
            key=lambda row: row["revision"],
            reverse=True,
        )

    def list(self, id):
        visit = self.visit(id)
        rows = self.rows(id)
        visible = [row for row in rows if row["state"] == "published" or "inspector" in self.roles]
        return {
            "can_create": visit["state"] in ("approved", "partial") and "inspector" in self.roles,
            "reports": [self.metadata(row) for row in visible],
        }

    def published_visits(self):
        groups = {}
        for row in self.db.all("reports", limit=None):
            if row["state"] == "published" or "inspector" in self.roles:
                groups.setdefault(row["visit_id"], []).append(row)
        result = []
        for id, reports in groups.items():
            visit = self.visit(id)
            building = self.db.one("buildings", id=visit["building_id"])
            latest = max(reports, key=lambda row: row["revision"])
            result.append(
                {
                    "visit_id": id,
                    "scope": visit["scope"],
                    "building_name": building["name"],
                    "count": len(reports),
                    "latest": self.metadata(latest),
                }
            )
        return result

    @staticmethod
    def metadata(row):
        return {key: value for key, value in row.items() if key != "snapshot"}

    def snapshot(self, approval):
        scope = approval["snapshot"]
        visit_id = approval["visit_id"]
        building = self.db.one("buildings", id=UUID(scope["visit"]["building_id"]))
        sectors = self.db.all("sectors", building_id=UUID(scope["visit"]["building_id"]), limit=None)
        names = {str(row["id"]): row["name"] for row in sectors}
        media = {str(row["id"]): row for row in self.db.all("media", visit_id=visit_id, limit=None)}
        photos = {}
        for case in scope["groups"]:
            for mark in case["evidences"]:
                original = media.get(mark["media_id"])
                require(
                    original and original["sha256"] == mark["media_sha256"],
                    409,
                    "La evidencia no coincide con un original de esta visita.",
                )
                upload = self.db.one("uploads", id=original["upload_id"], visit_id=visit_id)
                photos[mark["media_id"]] = {
                    **original,
                    **{key: upload[key] for key in ("source", "attribution", "license")},
                }
        verifications = []
        for order in self.db.all("work_orders", limit=None):
            for event in self.db.all("order_verifications", order_id=order["id"], limit=None):
                if order["approval_id"] == approval["id"] or event["after_approval_id"] == approval["id"]:
                    verifications.append(
                        {
                            "event": event,
                            "group_id": order["group_id"],
                            "origin_approval_id": order["approval_id"],
                        }
                    )
        verifications.sort(key=lambda item: (str(item["event"]["order_id"]), item["event"]["revision"]))
        return json.loads(
            canonical(
                {
                    "approval": approval,
                    "organization": (self.db.one("organizations", id=self.db.org) or {}).get("name"),
                    "people": {
                        str(row["user_id"]): row["email"]
                        for row in self.db.all("memberships", limit=None)
                    },
                    "building": {
                        "id": building["id"],
                        "name": building["name"],
                        "code": building["code"],
                        "address": building["address"],
                    },
                    "sectors": names,
                    "originals": photos,
                    "masks": self.masks(visit_id, scope),
                    "verifications": verifications,
                    "analysis": self.db.one("report_notes", approval_id=approval["id"]),
                    "template_version": 4,
                    "limits": "Revisión visual sobre fotografías. No incluye mediciones, "
                    "diagnóstico de la causa ni garantiza que no existan otros daños.",
                }
            )
        )

    def masks(self, visit_id, scope):
        """Contorno de la IA de cada evidencia anotada sobre una zona sugerida."""
        quality = self.db.all("quality", visit_id=visit_id, limit=None)
        found = {}
        for case in scope["groups"]:
            label = (case.get("review") or {}).get("classification")
            for mark in case["evidences"]:
                matches = []
                for row in quality:
                    if str(row["media_id"]) != mark["media_id"]:
                        continue
                    result = row["result"]
                    for region in result.get("preview", {}).get("regions", []):
                        for sample in region["samples"]:
                            if sample["pts"] != mark["pts"]:
                                continue
                            seen = inside(sample["box"], result.get("width"), result.get("height"))
                            if all(abs(a - b) <= 2 for a, b in zip(seen, mark["box"], strict=True)):
                                matches.append((region, sample["box"], seen))
                                break
                if matches:
                    region, box, seen = next((m for m in matches if m[0]["label"] == label), matches[0])
                    found[mark["id"]] = region["png"] if box == seen else crop(region["png"], box, seen)
        return found

    def create(self, id):
        authorize(self.roles, "inspector")
        approval = self.latest(self.visit(id, lock=True))
        rows = self.rows(id)
        revision = rows[0]["revision"] + 1 if rows else 1
        snapshot = self.snapshot(approval)
        report = {
            "id": uuid4(),
            "visit_id": id,
            "approval_id": approval["id"],
            "revision": revision,
            "snapshot": snapshot,
            "snapshot_digest": digest(snapshot),
            "created_by": self.db.actor,
        }
        hashes = self.files.write(report, lambda directory: render(directory, report, self.files))
        row = self.db.insert("reports", **report, **hashes)
        self.db.audit("report.created", row["id"])
        return self.metadata(row)

    def approve(self, id, version):
        authorize(self.roles, "inspector")
        report = self.db.one("reports", id=id)
        require(report, 404, "Informe no encontrado.")
        approval = self.latest(self.visit(report["visit_id"], lock=True))
        report = self.db.one("reports", id=id, lock=True)
        current(report, version)
        require(
            report["state"] == "draft"
            and report["approval_id"] == approval["id"]
            and self.rows(report["visit_id"])[0]["id"] == id,
            409,
            "El borrador ya no está vigente.",
        )
        self.files.download(report, "pdf")
        self.files.download(report, "csv")
        result = self.db.update(
            "reports",
            id,
            state="published",
            approved_by=self.db.actor,
            published_at=datetime.now(UTC),
        )
        self.db.audit("report.published", id)
        return self.metadata(result)

    def download(self, id, format):
        row = self.db.one("reports", id=id)
        require(
            row and (row["state"] == "published" or "inspector" in self.roles),
            404,
            "Informe no encontrado.",
        )
        path = self.files.download(row, format)
        self.db.audit("report.download." + format, id)
        return path
