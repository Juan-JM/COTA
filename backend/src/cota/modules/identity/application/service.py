import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from cota.shared.ports import Store, require


def now():
    return datetime.now(UTC)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Identity:
    def __init__(self, repo: Store, hasher, matches, mail, *, local_registration=False):
        self.db, self.hasher, self.matches, self.mail = repo, hasher, matches, mail
        self.local_registration = local_registration

    def issue(self, user, purpose):
        token = secrets.token_urlsafe(32)
        self.db.insert(
            "tokens",
            user_id=user["id"],
            digest=digest(token),
            purpose=purpose,
            expires=now() + timedelta(minutes=30),
        )
        self.mail.send(user["email"], purpose, token)

    def register(self, email, password):
        email = email.lower()
        user = self.db.one("users", email=email)
        created = user is None
        if not user:
            user = self.db.insert(
                "users",
                email=email,
                password_hash=self.hasher.hash(password),
                verified=self.local_registration,
            )
        if not self.local_registration and not user["verified"]:
            self.issue(user, "verify")
        return user if created else None

    def recover(self, email):
        user = self.db.one("users", email=email.lower())
        if user and user["verified"]:
            self.issue(user, "reset")

    def consume(self, token, password=None):
        purpose = "reset" if password else "verify"
        row = self.db.one("tokens", digest=digest(token), purpose=purpose)
        require(row, 422, "Código vencido o no válido.")
        user = self.db.one("users", id=row["user_id"], lock=True)
        row = self.db.one("tokens", id=row["id"], lock=True)
        require(not row["used"] and row["expires"] > now(), 422, "Código vencido o no válido.")
        for item in self.db.all("tokens", user_id=user["id"], purpose=purpose, used=False, limit=None):
            self.db.update("tokens", item["id"], used=True)
        if password:
            self.db.update("users", user["id"], password_hash=self.hasher.hash(password))
            for s in self.db.all("sessions", user_id=user["id"], revoked=False, limit=None):
                self.db.update("sessions", s["id"], revoked=True)
        else:
            self.db.update("users", user["id"], verified=True)

    def login(self, email, password):
        u = self.db.one("users", email=email.lower(), lock=True)
        ok = self.matches(u["password_hash"] if u else None, password)
        require(
            ok and u and (u["verified"] or self.local_registration),
            401,
            "Revisa el correo y la contraseña."
            if self.local_registration
            else "Revisa el correo, la contraseña y la verificación.",
        )
        token = secrets.token_urlsafe(32)
        self.db.context(actor=u["id"])
        memberships = self.db.all("memberships", user_id=u["id"], active=True, limit=None)
        primary = min(
            memberships, key=lambda m: ("owner" not in m["roles"], str(m["org_id"])), default=None
        )
        self.db.insert(
            "sessions",
            user_id=u["id"],
            digest=digest(token),
            expires=now() + timedelta(hours=12),
            active_org=primary["org_id"] if primary else None,
        )
        return token

    def session(self, token, write=False):
        s = self.db.one("sessions", digest=digest(token), lock=write)
        require(s and not s["revoked"] and s["expires"] > now(), 401, "Inicia sesión de nuevo.")
        self.db.context(actor=s["user_id"])
        user = self.db.one("users", id=s["user_id"])
        return {
            "id": user["id"],
            "email": user["email"],
            "session_id": s["id"],
            "active_org": s["active_org"],
        }

    def logout(self, me):
        self._audit_session(me, "session.logged_out", me["session_id"])
        self.db.update("sessions", me["session_id"], revoked=True)

    def select(self, me, org):
        self.db.update("sessions", me["session_id"], active_org=org)

    def _audit_session(self, me, action, resource):
        org = me["active_org"]
        if org and self.db.one("memberships", org_id=org, user_id=me["id"], active=True):
            self.db.context(org=org)
            self.db.audit(action, resource)

    def sessions(self, me):
        return [
            {"id": row["id"], "expires": row["expires"], "current": row["id"] == me["session_id"]}
            for row in self.db.all("sessions", user_id=me["id"], revoked=False, limit=None)
            if row["expires"] > now()
        ]

    def revoke(self, me, id):
        require(id != me["session_id"], 409, "Usa Cerrar sesión para terminar la sesión actual.")
        row = self.db.one("sessions", id=id, user_id=me["id"], lock=True)
        require(row, 404, "Sesión no encontrada.")
        if not row["revoked"]:
            self.db.update("sessions", id, revoked=True)
            self._audit_session(me, "session.revoked", id)
        return {"revoked": True}
