import csv
import io
from datetime import date
from typing import Annotated, Literal
from uuid import UUID
from cota.bootstrap import database
from cota.modules.push.public import send
from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from pydantic import EmailStr, Field
from cota.shared.http import Body, Repo, Auth, Me, Version
from cota.shared.context import Roles
from ..public import Tenancy, PLANS

from cota.modules.assets.public import total
from cota.modules.inspections.public import usage

router = APIRouter()


def tenancy(repo: Repo, auth: Auth, me: Me):
    return Tenancy(repo, auth, me)


Service = Annotated[Tenancy, Depends(tenancy)]


class Organization(Body):
    name: str = Field(min_length=2, max_length=120)
    timezone: str = Field(default="America/La_Paz", max_length=80)
    inspector: bool = False


class Selection(Body):
    org_id: UUID


class Invite(Body):
    email: EmailStr
    roles: list[str] = Field(min_length=1, max_length=5)


class Accept(Body):
    token: str = Field(min_length=10, max_length=160)


class Member(Body):
    roles: list[str] = Field(min_length=1, max_length=5)
    active: bool


class Plan(Body):
    plan: str


class Settings(Body):
    name: str = Field(min_length=2, max_length=120)
    timezone: str = Field(min_length=2, max_length=80)


@router.get("/organizations")
def organizations(s: Service):
    return s.organizations()


@router.post("/organizations", status_code=201)
def create_org(body: Organization, s: Service):
    return s.create(**body.model_dump())


@router.post("/session/organization")
def choose_org(body: Selection, s: Service):
    return s.switch(body.org_id)


@router.get("/members")
def members(s: Service, roles: Roles):
    return s.members(roles)


@router.post("/invites", status_code=201)
def invite(body: Invite, s: Service, roles: Roles, tasks: BackgroundTasks):
    email = str(body.email).lower()
    result = s.invite(roles, email, body.roles)
    invited = s.db.one("users", email=email)
    if invited:
        # Se envía tras confirmar la transacción, ya con la invitación visible.
        company = s.db.one("organizations", id=s.db.org)["name"]
        tasks.add_task(
            send,
            database(),
            invited["id"],
            "Nueva invitación",
            f"{company} te invitó a su equipo en COTA.",
            {"type": "invite", "id": result["id"]},
        )
    return result


@router.get("/invites/mine")
def my_invites(s: Service):
    return s.pending_invites()


@router.post("/invites/{id}/accept")
def accept_pending(id: UUID, s: Service):
    return s.accept_pending(id)


@router.post("/invites/accept")
def accept(body: Accept, s: Service):
    return s.accept(body.token)


@router.patch("/members/{id}")
def edit_member(id: UUID, body: Member, s: Service, roles: Roles, version: Version):
    return s.change(roles, id, version, body.roles, body.active)


@router.get("/plans")
def plans(roles: Roles):
    return [dict(code=k, name=v[0], buildings=v[1], members=v[2], gb=v[3]) for k, v in PLANS.items()]


@router.get("/subscription")
def subscription(s: Service, roles: Roles):
    return s.subscription()


@router.post("/subscription/simulations")
def simulate(body: Plan, s: Service, roles: Roles):
    return s.simulate(roles, body.plan)


@router.get("/usage")
def consumption(s: Service, repo: Repo, roles: Roles):
    return s.usage(total(repo), usage(repo))


@router.get("/audit")
def audit(
    s: Service,
    roles: Roles,
    category: Literal["all", "roles", "access", "exports", "settings", "technical"] = "all",
    from_date: date | None = None,
    to_date: date | None = None,
    actor: UUID | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=250),
):
    return s.audit(roles, category, from_date, to_date, actor)[offset : offset + limit]


@router.get("/audit/export")
def export_audit(
    s: Service,
    roles: Roles,
    category: Literal["all", "roles", "access", "exports", "settings", "technical"] = "all",
    from_date: date | None = None,
    to_date: date | None = None,
    actor: UUID | None = None,
):
    rows = s.export_audit(roles, category, from_date, to_date, actor)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["fecha", "actor", "categoría", "acción", "recurso"])
    for row in rows:
        writer.writerow([row["created_at"], row["actor"], row["category"], row["action"], row["resource"]])
    return Response(
        buffer.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="auditoria.csv"'},
    )


@router.get("/settings/organization")
def settings(s: Service, roles: Roles):
    return s.settings()


@router.patch("/settings/organization")
def edit_settings(s: Service, roles: Roles, body: Settings, version: Version):
    return s.edit_settings(roles, version, body)
