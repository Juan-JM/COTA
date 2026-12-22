from pydantic import Field
from typing import Annotated, Literal
from uuid import UUID
from fastapi import APIRouter, Header, Depends, Response
import json
from cota.shared.http import Body, Repo
from cota.shared.context import Roles
from ..public import Queue
from ..application.service import Jobs

router = APIRouter()


def service(repo: Repo, roles: Roles):
    return Jobs(repo, roles, Queue)


Service = Annotated[Jobs, Depends(service)]


class Tasks(Body):
    tasks: tuple[Literal["quality"]]
    # Vistas de cada video; sin valor, las decide el movimiento de la cámara.
    views: int | None = Field(default=None, ge=2, le=8)


@router.post("/visits/{id}/jobs", status_code=202)
def enqueue(id: UUID, body: Tasks, s: Service, idempotency_key: str = Header(min_length=1, max_length=128)):
    row = s.start(id, idempotency_key, body.views)
    url = "/api/v1/jobs/" + str(row["id"])
    return dict(job_id=row["id"], state=row["state"], status_url=url, events_url=url + "/events")


@router.get("/jobs/{id}")
def get_job(id: UUID, s: Service):
    return s.job(id)


@router.post("/jobs/{id}/cancel")
def cancel_job(id: UUID, s: Service):
    return s.cancel(id)


@router.post("/jobs/{id}/retry", status_code=202)
def retry_job(id: UUID, s: Service):
    return s.retry(id)


@router.get("/jobs/{id}/events")
def events(id: UUID, s: Service, last_event_id: int = Header(default=-1)):
    messages = []
    for row in s.events(id, last_event_id):
        seq = row["sequence"]
        payload = json.dumps(
            dict(schema=1, job_id=str(id), sequence=seq, stage=row["kind"], state=row["state"])
        )
        messages.append(f"id: {seq}\ndata: {payload}\n\n")
    return Response("".join(messages), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})
