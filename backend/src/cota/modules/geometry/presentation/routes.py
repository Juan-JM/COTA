from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import FileResponse

from cota.bootstrap import storage
from cota.modules.jobs.public import Queue
from cota.shared.context import Roles
from cota.shared.http import Body, Repo
from cota.shared.ports import require

from ..application.service import Scenes
from ..public import directory

router = APIRouter()


class Reconstruction(Body):
    media_id: UUID
    shot: int


def service(repo: Repo, roles: Roles):
    return Scenes(repo, roles, Queue)


Service = Annotated[Scenes, Depends(service)]


@router.post("/visits/{id}/reconstructions", status_code=202)
def start_scene(
    s: Service, id: UUID, body: Reconstruction, idempotency_key: str = Header(min_length=1, max_length=128)
):
    return s.create(id, body.media_id, body.shot, idempotency_key)


@router.get("/visits/{id}/reconstructions")
def scenes(s: Service, id: UUID):
    return s.list(id)


@router.get("/reconstructions/{id}/manifest")
def manifest(s: Service, id: UUID):
    return s.scene(id)["manifest"]


@router.get("/artifacts/{id}/content")
def content(s: Service, id: UUID, variant: Literal["default", "mesh"] = "default"):
    row = s.scene(id)
    state = row["manifest"]["state"]
    if variant == "mesh":
        require(state == "mesh" and row["manifest"].get("mesh"), 404, "Sin superficie.")
        name = "mesh.glb"
    else:
        name = {"sparse": "sparse.glb", "mesh": "sparse.glb", "simulation": "model.glb"}.get(state)
    require(name and row["attempt_id"], 404, "Sin geometría.")
    path = directory(storage(), row["org_id"], row["visit_id"], row["attempt_id"]) / name
    require(path.is_file(), 404, "Modelo no disponible.")
    return FileResponse(path, media_type="model/gltf-binary", headers={"Cache-Control": "private, no-store"})
