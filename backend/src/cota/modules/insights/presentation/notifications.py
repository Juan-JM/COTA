from uuid import UUID

from fastapi import APIRouter

from cota.shared.context import Roles
from cota.shared.http import Body, Repo

from ..application.notifications import Notifications

router = APIRouter()


class Read(Body):
    read: bool


@router.get("/notifications")
def notifications(repo: Repo, roles: Roles):
    return Notifications(repo, roles).get()


@router.patch("/notifications/{id}")
def mark_read(id: UUID, body: Read, repo: Repo, roles: Roles):
    return Notifications(repo, roles).set_read(id, body.read)
