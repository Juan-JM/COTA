from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import text

from cota.shared.http import Body, Me, Repo

router = APIRouter()


class Device(Body):
    token: str = Field(min_length=20, max_length=4096)


@router.post("/devices")
def register(body: Device, repo: Repo, me: Me):
    # Un teléfono pertenece a la última cuenta que entró en él.
    repo.c.execute(
        text("""INSERT INTO device_tokens(token,user_id) VALUES(:token,:user)
                ON CONFLICT(token) DO UPDATE SET user_id=:user, updated_at=now()"""),
        {"token": body.token, "user": me["id"]},
    )
    return {"registered": True}


@router.post("/devices/remove")
def remove(body: Device, repo: Repo, me: Me):
    repo.c.execute(
        text("DELETE FROM device_tokens WHERE token=:token AND user_id=:user"),
        {"token": body.token, "user": me["id"]},
    )
    return {"registered": False}
