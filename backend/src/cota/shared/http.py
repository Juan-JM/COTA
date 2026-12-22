from typing import Annotated
from fastapi import Depends, Request, Header
from pydantic import BaseModel, ConfigDict
from cota.bootstrap import database, storage
from cota.modules.identity.public import identity
from cota.shared.postgres import Postgres


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def transaction():
    with database().begin() as c:
        yield Postgres(c)


Repo = Annotated[Postgres, Depends(transaction, scope="function")]


def auth(repo: Repo):
    return identity(repo, storage())


Auth = Annotated[object, Depends(auth)]


def current_session(request: Request, service: Auth):
    return service.session(request.cookies.get("sid", ""), request.method not in ("GET", "HEAD"))


Me = Annotated[dict, Depends(current_session)]
Version = Annotated[int, Header(alias="If-Match", ge=1)]
