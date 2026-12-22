from fastapi import Header, Depends
from typing import Annotated
from cota.modules.tenancy.public import scope
from .http import Repo, Me


def roles(repo: Repo, me: Me, x_organization: str = Header(default=""), organization: str = ""):
    return scope(repo, me, x_organization or organization)


Roles = Annotated[list[str], Depends(roles)]
