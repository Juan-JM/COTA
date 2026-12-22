from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import FileResponse
from pydantic import Field

from cota.bootstrap import storage
from cota.shared.context import Roles
from cota.shared.http import Body, Repo, Version
from cota.shared.ports import require

from ..application.notes import ReportNotes
from ..application.service import Reports
from ..application.text_drafts import TextDrafts
from ..infrastructure.object_store import ReportFiles

router = APIRouter()


def service(repo: Repo, roles: Roles):
    return Reports(repo, roles, ReportFiles(storage(), repo.org))


Service = Annotated[Reports, Depends(service)]


def text_service(repo: Repo, roles: Roles):
    return TextDrafts(repo, roles)


TextService = Annotated[TextDrafts, Depends(text_service)]


def notes_service(repo: Repo, roles: Roles):
    return ReportNotes(repo, roles, ReportFiles(storage(), repo.org))


NotesService = Annotated[ReportNotes, Depends(notes_service)]


class Action(Body):
    tipo: str = Field(min_length=2, max_length=80)
    recomendacion: str = Field(min_length=2, max_length=600)


class Notes(Body):
    summary: str = Field(max_length=2000)
    actions: list[Action] = Field(max_length=20)
    observations: str = Field(max_length=4000)


@router.get("/visits/{id}/report-notes")
def notes(id: UUID, s: NotesService):
    return s.get(id)


@router.post("/visits/{id}/report-notes/generate")
def generate_notes(id: UUID, s: NotesService):
    return s.generate(id)


@router.put("/visits/{id}/report-notes")
def save_notes(id: UUID, body: Notes, s: NotesService, version: int = Header(0, alias="If-Match")):
    return s.edit(id, version, body.model_dump())


class DraftRequest(Body):
    provider: Literal["template", "local", "api"] = "template"


class TextPreferences(Body):
    local_enabled: bool | None = None
    api_enabled: bool | None = None


@router.get("/text-preferences")
def preferences(s: TextService):
    return s.preferences()


@router.patch("/text-preferences")
def update_preferences(body: TextPreferences, version: Version, s: TextService):
    values = body.model_dump(exclude_unset=True)
    require(values and None not in values.values(), 422, "Selecciona una preferencia válida.")
    return s.update_preferences(version, values)


@router.post("/reports/{id}/draft-text", status_code=201)
def create_text(id: UUID, s: TextService, body: DraftRequest | None = None):
    return s.create(id, body.provider if body else "template")


@router.get("/reports/{id}/draft-text")
def text_history(id: UUID, s: TextService):
    return s.history(id)


@router.get("/reports")
def published_visits(s: Service):
    return s.published_visits()


@router.get("/visits/{id}/reports")
def reports(id: UUID, s: Service):
    return s.list(id)


@router.post("/visits/{id}/reports", status_code=201)
def create(id: UUID, s: Service):
    return s.create(id)


@router.post("/reports/{id}/approve")
def approve(id: UUID, version: Version, s: Service):
    return s.approve(id, version)


@router.get("/reports/{id}/download")
def download(id: UUID, format: Literal["pdf", "csv"], s: Service):
    media_type = "application/pdf" if format == "pdf" else "text/csv; charset=utf-8"
    return FileResponse(
        s.download(id, format),
        media_type=media_type,
        filename=f"informe-{id}.{format}",
        headers={"Cache-Control": "private, no-store"},
    )
