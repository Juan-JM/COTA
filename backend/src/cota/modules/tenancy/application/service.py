import secrets
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import uuid4
from cota.shared.ports import Store, current, require, Error
from cota.modules.identity.public import now, digest
from ..domain.policies import PLANS, ordinary, authorize
from ..domain.audit import category


def scope(db: Store, me, expected):
    org = me["active_org"]
    require(
        org and str(org) == expected,
        409,
        "La empresa activa cambió. Vuelve a elegirla.",
        "organization_changed",
    )
    membership = db.one("memberships", org_id=org, user_id=me["id"], active=True)
    require(membership, 403, "Ya no tienes acceso a esta empresa.")
    db.context(org=org)
    return membership["roles"]


class Tenancy:
    def __init__(self, db: Store, auth, me):
        self.db, self.auth, self.me = db, auth, me

    def organizations(self):
        memberships = {
            x["org_id"]: x["roles"]
            for x in self.db.all("memberships", user_id=self.me["id"], active=True, limit=None)
        }
        return [
            dict(o, roles=memberships[o["id"]])
            for o in self.db.all("organizations", limit=None)
            if o["id"] in memberships
        ]

    def switch(self, org):
        require(
            self.db.one("memberships", org_id=org, user_id=self.me["id"], active=True),
            404,
            "Empresa no disponible.",
        )
        self.db.context(org=org)
        self.auth.select(self.me, org)
        self.db.audit("session.selected", org)
        return {"active_org": org}

    def create(self, name, timezone, inspector):
        return self.switch(self.provision(name, timezone, inspector))

    def provision(self, name, timezone, inspector):
        try:
            zone = ZoneInfo(timezone)
        except (ValueError, ZoneInfoNotFoundError):
            raise Error(422, "Zona horaria desconocida.")
        org = uuid4()
        self.db.context(org=org)
        self.db.insert(
            "organizations",
            id=org,
            name=name,
            timezone=timezone,
            plan="essential",
            review_on=now().astimezone(zone).date() + timedelta(days=30),
        )
        self.db.insert(
            "memberships",
            user_id=self.me["id"],
            email=self.me["email"],
            roles=["owner", "inspector"] if inspector else ["owner"],
        )
        self.db.audit("organization.created", org)
        return org

    def invite(self, roles, email, requested):
        authorize(roles, "owner", "admin")
        token = secrets.token_urlsafe(32)
        email = email.lower()
        row = self.db.insert(
            "invites",
            email=email,
            roles=ordinary(requested),
            expires=now() + timedelta(days=3),
            digest=digest(token),
        )
        self.auth.mail.send(email, "invite", token)
        self.db.audit("member.invited", row["id"])
        return {"id": row["id"]}

    def pending_invites(self):
        rows = self.db.all("invites", email=self.me["email"], used=False, limit=None)
        mine = self.db.all("memberships", user_id=self.me["id"], active=True, limit=None)
        joined = {m["org_id"] for m in mine}
        rows = [row for row in rows if row["expires"] > now() and row["org_id"] not in joined]
        names = {o["id"]: o["name"] for o in self.db.all("organizations", limit=None)}
        return [
            {
                "id": row["id"],
                "organization": names.get(row["org_id"], ""),
                "roles": row["roles"],
                "expires": row["expires"],
            }
            for row in rows
        ]

    def accept(self, token):
        self.db.context(invite=digest(token))
        row = self.db.one("invites", digest=digest(token), email=self.me["email"])
        return self.join(row)

    def accept_pending(self, id):
        # Sin el código del correo, la cuenta debe haber demostrado que la dirección es suya.
        require(self.db.one("users", id=self.me["id"])["verified"], 403, "Verifica tu correo para aceptar la invitación.")
        return self.join(self.db.one("invites", id=id, email=self.me["email"]))

    def join(self, row):
        require(row, 404, "Invitación no disponible.")
        self.db.context(org=row["org_id"])
        row = self.db.one("invites", id=row["id"], lock=True)
        require(not row["used"] and row["expires"] > now(), 422, "Invitación vencida o utilizada.")
        prior = self.db.one("memberships", user_id=self.me["id"], lock=True)
        if prior:
            require(not prior["active"], 409, "Ya formas parte de esta empresa.")
            self.db.update("memberships", prior["id"], roles=row["roles"], active=True)
        else:
            self.db.insert("memberships", user_id=self.me["id"], email=self.me["email"], roles=row["roles"])
        self.db.update("invites", row["id"], used=True)
        self.db.audit("member.joined", self.me["id"])
        return self.switch(row["org_id"])

    def members(self, roles):
        authorize(roles, "owner", "admin")
        return self.db.all("memberships")

    def change(self, roles, id, version, requested, active):
        authorize(roles, "owner", "admin")
        row = self.db.one("memberships", id=id, lock=True)
        current(row, version)
        require("owner" not in row["roles"], 403, "No se puede retirar la propiedad.")
        updated = self.db.update("memberships", id, roles=ordinary(requested), active=active)
        self.db.audit("roles.changed" if active else "member.revoked", id)
        return updated

    def subscription(self):
        org = self.db.one("organizations", id=self.me["active_org"])
        return dict(plan=org["plan"], status="active", simulated=True, review_on=org["review_on"])

    def simulate(self, roles, plan):
        authorize(roles, "owner")
        require(plan in PLANS, 422, "Plan desconocido.")
        self.db.update("organizations", self.me["active_org"], plan=plan)
        self.db.audit("subscription.simulated", plan)
        return self.subscription()

    def usage(self, buildings, stored):
        return {
            "buildings": buildings,
            "members": self.db.count("memberships", active=True),
            "bytes": stored,
        }

    def settings(self):
        org = self.db.one("organizations", id=self.me["active_org"])
        return {key: org[key] for key in ("id", "name", "timezone", "version")}

    def edit_settings(self, roles, version, body):
        authorize(roles, "owner", "admin")
        org = self.db.one("organizations", id=self.me["active_org"], lock=True)
        current(org, version)
        try:
            ZoneInfo(body.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise Error(422, "Zona horaria no reconocida.") from None
        row = self.db.update("organizations", org["id"], name=body.name, timezone=body.timezone)
        self.db.audit("organization.settings", org["id"])
        return {key: row[key] for key in ("id", "name", "timezone", "version")}

    def audit(self, roles, selected="all", start=None, end=None, actor=None):
        authorize(roles, "owner", "admin")
        require(not start or not end or start <= end, 422, "La fecha inicial debe preceder a la final.")
        zone = ZoneInfo(self.settings()["timezone"])
        first = datetime.combine(start, time.min, zone) if start else None
        last = datetime.combine(end + timedelta(days=1), time.min, zone) if end else None
        rows = self.db.all("audit", limit=None)
        return [
            {**row, "category": category(row["action"])}
            for row in rows
            if (selected == "all" or category(row["action"]) == selected)
            and (actor is None or row["actor"] == actor)
            and (first is None or row["created_at"] >= first)
            and (last is None or row["created_at"] < last)
        ]

    def export_audit(self, roles, selected, start, end, actor):
        rows = self.audit(roles, selected, start, end, actor)
        self.db.audit("audit.exported", self.me["active_org"])
        return rows
