from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, Field
from starlette.concurrency import run_in_threadpool

from cota.bootstrap import storage
from cota.modules.inspections.public import Files
from cota.shared.context import Roles
from cota.shared.http import Body, Repo, Version
from cota.shared.ports import require

from ..application.comparison import Comparison
from ..application.orders import Orders
from ..infrastructure.object_store import OrderFiles

router = APIRouter()


def service(repo: Repo, roles: Roles):
    return Orders(repo, roles, OrderFiles(storage(), repo.org), Files(storage(), repo.org))


Service = Annotated[Orders, Depends(service)]


def comparison_service(repo: Repo, roles: Roles):
    return Comparison(repo, roles, OrderFiles(storage(), repo.org))


ComparisonService = Annotated[Comparison, Depends(comparison_service)]


class Assignment(Body):
    assignee_id: UUID
    due_on: date
    instructions: str = Field(min_length=2, max_length=2000)


class OrderCreate(Assignment):
    visit_id: UUID
    approval_id: UUID
    group_id: UUID | None = None


class Upload(Body):
    name: str = Field(min_length=1, max_length=240)
    size: int = Field(gt=0, le=4294967296)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    source: str = Field(min_length=2, max_length=500)
    attribution: str = Field(min_length=2, max_length=160)
    license: str = Field(min_length=2, max_length=160)


class Intervention(Body):
    upload_id: UUID
    note: str = Field(min_length=2, max_length=2000)
    occurred_at: AwareDatetime
    group_id: UUID | None = None


class Check(Body):
    intervention_id: UUID
    approved: bool
    reason: str = Field(min_length=2, max_length=1000)


class Verification(Body):
    intervention_id: UUID
    after_visit_id: UUID
    after_approval_id: UUID
    before_annotation_id: UUID
    after_annotation_id: UUID | None = None
    visibility: Literal["matched", "occluded", "insufficient_detail", "different_view", "no_evidence"]
    outcome: Literal["not_comparable", "improved", "unchanged", "worsened", "resolved", "recurrence"]
    action: Literal["record", "close", "reopen"]
    reason: str = Field(min_length=2, max_length=1000)
    uncertainty: str = Field(min_length=2, max_length=1000)


@router.get("/orders")
def orders(s: Service):
    return s.list()


@router.get("/orders/assignees")
def assignees(s: Service):
    return s.assignees()


@router.post("/orders", status_code=201)
def create(body: OrderCreate, s: Service):
    return s.create(body)


@router.get("/orders/{id}")
def detail(id: UUID, s: Service):
    return s.detail(id)


@router.patch("/orders/{id}")
def edit(id: UUID, body: Assignment, s: Service, version: Version):
    return s.edit(id, version, body)


@router.post("/orders/{id}/uploads", status_code=201)
def start_upload(id: UUID, body: Upload, s: Service):
    return s.start_upload(id, body.model_dump())


@router.head("/order-uploads/{id}")
def position(id: UUID, s: Service):
    item = s.upload(id)
    return Response(headers={"Upload-Offset": str(item["received"]), "Upload-Length": str(item["size"])})


@router.patch("/order-uploads/{id}")
async def chunk(
    id: UUID, request: Request, s: Service, upload_offset: int = Header(), upload_checksum: str = Header()
):
    buf = bytearray()
    async for part in request.stream():
        require(len(buf) + len(part) <= 4194304, 413, "El máximo por fragmento es 4 MiB.")
        buf.extend(part)
    return await run_in_threadpool(s.append, id, upload_offset, upload_checksum, buf)


@router.post("/order-uploads/{id}/complete")
def complete(id: UUID, s: Service):
    return s.complete(id)


@router.post("/orders/{id}/interventions", status_code=201)
def submit(id: UUID, body: Intervention, s: Service, version: Version):
    return s.submit(id, version, body)


@router.post("/orders/{id}/checks", status_code=201)
def check(id: UUID, body: Check, s: Service, version: Version):
    return s.check(id, version, body)


@router.get("/orders/{id}/originals/{media_id}")
def original(id: UUID, media_id: UUID, s: Service):
    path, mime = s.original(id, media_id)
    return FileResponse(path, media_type=mime)


@router.get("/interventions/{id}/attachment")
def attachment(id: UUID, s: Service):
    path, mime = s.attachment(id)
    return FileResponse(path, media_type=mime)


@router.get("/orders/{id}/comparison")
def comparison(id: UUID, s: ComparisonService):
    return s.get(id)


@router.post("/orders/{id}/verify", status_code=201)
def verify(id: UUID, body: Verification, s: ComparisonService, version: Version):
    return s.verify(id, version, body)
