from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field

from cota.shared.context import Roles
from cota.shared.http import Body, Repo

from ..application.analytics import Analytics
from ..application.dashboard import Dashboard
from ..application.risk import Risk
from ..application.trends import Trends

router = APIRouter()


@router.get("/dashboard")
def dashboard(
    repo: Repo,
    roles: Roles,
    building_id: UUID | None = None,
    sector_id: UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    classification: Literal["crack", "stain", "surface_loss", "mold", "paint", "glass", "corrosion", "loose", "vegetation", "other"] | None = None,
    priority: Literal["low", "medium", "high", "urgent"] | None = None,
    include_synthetic: bool = False,
):
    return Dashboard(repo, roles).get(
        building_id, sector_id, from_date, to_date, classification, priority, include_synthetic
    )


@router.get("/trends")
def trends(
    repo: Repo,
    roles: Roles,
    building_id: UUID | None = None,
    sector_id: UUID | None = None,
    priority: Literal["low", "medium", "high", "urgent"] | None = None,
    include_synthetic: bool = False,
):
    return Trends(repo, roles).get(building_id, sector_id, priority, include_synthetic)


Material = Literal[
    "masonry", "natural_stone", "terra_cotta", "cast_stone", "concrete", "stucco", "metal", "glass", "other"
]


class FacadeProfile(Body):
    version: int = Field(ge=0)
    year_built: int | None = Field(default=None, ge=1600, le=2100)
    floors: int | None = Field(default=None, ge=1, le=200)
    materials: list[Material] = Field(default_factory=list, max_length=9)
    previous_result: Literal["safe", "swarmp", "unsafe"] | None = None


@router.post("/buildings/{id}/facade-profile")
def save_facade_profile(repo: Repo, roles: Roles, id: UUID, body: FacadeProfile):
    return Risk(repo, roles).save(id, body.model_dump())


@router.get("/buildings/{id}/risk")
def risk(repo: Repo, roles: Roles, id: UUID):
    return Risk(repo, roles).forecast(id)


@router.get("/analytics")
def analytics(repo: Repo, roles: Roles, building_id: UUID | None = None):
    return Analytics(repo, roles).get(building_id)
