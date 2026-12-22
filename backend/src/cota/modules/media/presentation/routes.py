from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends
from pydantic import Field
from cota.shared.http import Body, Repo
from cota.shared.context import Roles
from ..application.service import Evidence

router = APIRouter()


def evidence(repo: Repo, roles: Roles):
    return Evidence(repo, roles)


Service = Annotated[Evidence, Depends(evidence)]


class Mark(Body):
    media_id: UUID
    pts: int
    box: tuple[int, int, int, int]
    label: str = Field(min_length=2, max_length=120)


@router.get("/visits/{id}/quality")
def quality(id: UUID, s: Service):
    return s.quality(id)


@router.get("/visits/{id}/coverage")
def coverage(id: UUID, s: Service):
    return s.coverage(id)


@router.get("/visits/{id}/annotations")
def marks(id: UUID, s: Service):
    return s.marks(id)


@router.post("/visits/{id}/annotations", status_code=201)
def annotate(id: UUID, body: Mark, s: Service):
    return s.annotate(id, **body.model_dump())
