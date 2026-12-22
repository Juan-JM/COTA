from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from pydantic import Field

from cota.shared.context import Roles
from cota.shared.http import Body, Repo

from ..application.motion import motion, reference_layer
from ..application.service import Analyses

router = APIRouter()


def service(repo: Repo, roles: Roles):
    return Analyses(repo, roles)


Service = Annotated[Analyses, Depends(service)]
RequestKey = Annotated[str, Header(min_length=1, max_length=128, alias="Idempotency-Key")]


class AnalysisRequest(Body):
    media_id: UUID
    task: Literal["fcd", "bfdd"]
    version: str = Field(min_length=1, max_length=64)
    pts: int


class TrackRequest(Body):
    label: Literal["crack", "surface_loss", "stain", "mold", "paint"]
    component: int = Field(gt=0)
    count: int = Field(default=12, ge=2, le=12)


class Confirmation(Body):
    label: Literal["crack", "surface_loss", "stain", "mold", "paint"]
    component: int = Field(gt=0)
    description: str = Field(min_length=2, max_length=120)


@router.post("/visits/{id}/analyses", status_code=202)
def create_analysis(id: UUID, body: AnalysisRequest, key: RequestKey, s: Service):
    return s.start(id, body.media_id, body.task, body.version, body.pts, key)


@router.get("/visits/{id}/observations")
def observations(id: UUID, s: Service):
    return s.observations(id)


@router.get("/media/{id}/reference-layer")
def reference(id: UUID, response: Response, s: Service):
    response.headers["Cache-Control"] = "private, no-store"
    return reference_layer(s.db, id)


@router.get("/annotations/{id}/motion")
def annotation_motion(id: UUID, response: Response, s: Service):
    response.headers["Cache-Control"] = "private, no-store"
    return motion(s.db, id)


@router.get("/analyses/{id}")
def analysis(id: UUID, s: Service):
    return s.detail(id)


@router.post("/analyses/{id}/tracks", status_code=202)
def create_track(id: UUID, body: TrackRequest, key: RequestKey, s: Service):
    return s.track(id, body.label, body.component, body.count, key)


@router.get("/tracks/{id}/samples")
def samples(id: UUID, s: Service):
    return s.samples(id)


@router.post("/analyses/{id}/confirm", status_code=201)
def confirm(id: UUID, body: Confirmation, s: Service):
    return s.confirm(id, body.label, body.component, body.description)


@router.get("/analyses/{run_id}/masks/{id}")
def mask(run_id: UUID, id: UUID, s: Service):
    return Response(
        s.mask(run_id, id), media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )
