from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Depends
from pydantic import Field
from cota.shared.http import Body, Repo, Version
from cota.shared.context import Roles
from ..public import Inventory

router = APIRouter()


class Named(Body):
    name: str = Field(min_length=1, max_length=120)


class Asset(Named):
    code: str = Field(min_length=1, max_length=40)
    kind: str = Field(min_length=1, max_length=64)


class Building(Asset):
    address: str = Field(default="", max_length=200)
    location: str = Field(default="", max_length=300)


class NewBuilding(Building):
    default_facade: bool = False


class BuildingEdit(Building):
    archived: bool


class Sector(Asset):
    parent_id: UUID | None = None


class SectorEdit(Sector):
    archived: bool


class Element(Named):
    material: str = Field(min_length=1, max_length=120)


def inventory(repo: Repo, roles: Roles):
    return Inventory(repo, roles)


Service = Annotated[Inventory, Depends(inventory)]


@router.get("/buildings")
def buildings(s: Service, q: str = "", archived: bool = False):
    return s.list(q, archived)


@router.post("/buildings", status_code=201)
def new_building(s: Service, body: NewBuilding):
    building = s.create(body.model_dump(exclude={"default_facade"}))
    if body.default_facade:
        s.sector(building["id"], {"name": "Fachada exterior", "code": "Exterior", "kind": "Fachada"})
    return building


@router.get("/buildings/{id}")
def detail(s: Service, id: UUID):
    return s.detail(id)


@router.patch("/buildings/{id}")
def edit(s: Service, id: UUID, body: BuildingEdit, version: Version):
    return s.edit(id, version, body.model_dump())


@router.post("/buildings/{id}/sectors", status_code=201)
def sector(s: Service, id: UUID, body: Sector):
    return s.sector(id, body.model_dump())


@router.patch("/sectors/{id}")
def edit_sector(s: Service, id: UUID, body: SectorEdit, version: Version):
    return s.sector(None, body.model_dump(), id, version)


@router.post("/sectors/{id}/elements", status_code=201)
def element(s: Service, id: UUID, body: Element):
    return s.element(id, body.model_dump())
