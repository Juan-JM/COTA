from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import Field

from cota.shared.context import Roles
from cota.shared.http import Body, Repo, Version

from ..application.consolidations import Consolidations
from ..application.dismissals import Dismissals
from ..application.review import Review

router = APIRouter()


def service(repo: Repo, roles: Roles):
    return Consolidations(repo, roles)


Service = Annotated[Consolidations, Depends(service)]


def review_service(repo: Repo, roles: Roles):
    return Review(repo, roles)


ReviewService = Annotated[Review, Depends(review_service)]


def dismissal_service(repo: Repo, roles: Roles):
    return Dismissals(repo, roles)


DismissalService = Annotated[Dismissals, Depends(dismissal_service)]


class ZoneState(Body):
    media_id: UUID
    zone_key: str = Field(min_length=1, max_length=200)
    dismissed: bool


class Change(Body):
    reason: str = Field(min_length=2, max_length=500)


class Merge(Change):
    action: Literal["merge"]
    group_ids: list[UUID] = Field(min_length=2)


class Split(Change):
    action: Literal["split"]
    group_id: UUID
    annotation_ids: list[UUID] = Field(min_length=1)


class Undo(Change):
    action: Literal["undo"]


@router.get("/visits/{id}/consolidation")
def consolidation(id: UUID, s: Service):
    return s.get(id)


@router.get("/visits/{id}/consolidation/history")
def history(id: UUID, s: Service):
    return s.history(id)


@router.patch("/visits/{id}/consolidation")
def edit(
    id: UUID,
    body: Annotated[Merge | Split | Undo, Field(discriminator="action")],
    s: Service,
    version: Version,
):
    return s.edit(id, version, body)


class Contour(Body):
    annotation_id: UUID
    points: list[tuple[int, int]] = Field(min_length=3, max_length=128)


class CaseReview(Change):
    decision: Literal["confirmed", "discarded", "needs_evidence"]
    classification: Literal["crack", "stain", "surface_loss", "mold", "paint", "glass", "corrosion", "loose", "vegetation", "other"] | None = None
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    contours: list[Contour] = Field(default_factory=list)


class Approval(Change):
    mode: Literal["approved", "partial"]
    coverage_confirmed: bool
    pending: list[Annotated[str, Field(min_length=2, max_length=500)]] = Field(
        default_factory=list, max_length=100
    )


@router.get("/visits/{id}/review")
def review(id: UUID, s: ReviewService):
    return s.get(id)


@router.get("/visits/{id}/review/history")
def review_history(id: UUID, s: ReviewService):
    return s.history(id)


@router.patch("/visits/{id}/review/cases/{group_id}")
def case_review(id: UUID, group_id: UUID, body: CaseReview, s: ReviewService, version: Version):
    return s.edit(id, group_id, version, body)


@router.patch("/visits/{id}/review/approve")
def approve(id: UUID, body: Approval, s: ReviewService, version: Version):
    return s.approve(id, version, body)


@router.patch("/visits/{id}/review/reopen")
def reopen(id: UUID, body: Change, s: ReviewService, version: Version):
    return s.reopen(id, version, body.reason)


@router.get("/visits/{id}/dismissals")
def dismissals(id: UUID, s: DismissalService):
    return s.list(id)


@router.patch("/visits/{id}/dismissals")
def dismiss_zone(id: UUID, body: ZoneState, s: DismissalService):
    return s.set(id, body.media_id, body.zone_key, body.dismissed)
