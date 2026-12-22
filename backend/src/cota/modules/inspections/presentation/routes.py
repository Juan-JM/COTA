from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import FileResponse
from pydantic import Field, AwareDatetime
from cota.bootstrap import storage
from cota.shared.http import Body, Repo
from cota.shared.context import Roles
from cota.shared.ports import require
from ..public import Files, Inspections

router = APIRouter()


def service(repo: Repo, roles: Roles):
    return Inspections(repo, roles, Files(storage(), repo.org))


Service = Annotated[Inspections, Depends(service)]


class Visit(Body):
    building_id: UUID
    sector_ids: list[UUID] = Field(min_length=1, max_length=200)
    captured_at: AwareDatetime
    scope: str = Field(min_length=2, max_length=400)


class Upload(Body):
    sector_id: UUID | None = None
    name: str = Field(min_length=1, max_length=240)
    size: int = Field(gt=0, le=4294967296)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    source: str = Field(min_length=2, max_length=500)
    attribution: str = Field(min_length=2, max_length=160)
    license: str = Field(min_length=2, max_length=160)


@router.get("/visits")
def visits(s: Service):
    return s.visits()


@router.post("/visits", status_code=201)
def create_visit(body: Visit, s: Service):
    return s.create(body.model_dump())


@router.get("/visits/{id}")
def details(id: UUID, s: Service):
    return s.detail(id)


@router.post("/visits/{id}/uploads", status_code=201)
def start_upload(id: UUID, body: Upload, s: Service):
    return s.start(id, body.model_dump())


@router.head("/uploads/{id}")
def position(id: UUID, s: Service):
    item = s.upload(id)
    return Response(headers={"Upload-Offset": str(item["received"]), "Upload-Length": str(item["size"])})


@router.patch("/uploads/{id}")
async def chunk(
    id: UUID, request: Request, s: Service, upload_offset: int = Header(), upload_checksum: str = Header()
):
    from starlette.concurrency import run_in_threadpool

    buf = bytearray()
    async for part in request.stream():
        require(len(buf) + len(part) <= 4194304, 413, "El máximo por fragmento es 4 MiB.")
        buf.extend(part)
    return await run_in_threadpool(s.append, id, upload_offset, upload_checksum, buf)


@router.post("/uploads/{id}/complete")
def complete_upload(id: UUID, s: Service):
    return s.complete(id)


@router.get("/media/{id}/stream")
def stream(id: UUID, s: Service):
    path, mime = s.stream(id)
    return FileResponse(path, media_type=mime)
