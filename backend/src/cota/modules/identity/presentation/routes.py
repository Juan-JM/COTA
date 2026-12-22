import os
from uuid import UUID
from fastapi import APIRouter, Response
from pydantic import Field, EmailStr, ConfigDict
from cota.shared.http import Auth, Me, Body
from cota.modules.tenancy.public import Tenancy
from pydantic import StringConstraints
from typing import Annotated

router = APIRouter()


class Email(Body):
    email: EmailStr


class Credentials(Email):
    model_config = ConfigDict(str_strip_whitespace=False)
    password: str = Field(min_length=10, max_length=128)


class Registration(Credentials):
    company: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)] | None
    ) = None


class Code(Body):
    token: str = Field(min_length=10, max_length=160)


class Reset(Code):
    model_config = ConfigDict(str_strip_whitespace=False)
    password: str = Field(min_length=10, max_length=128)


@router.post("/auth/register", status_code=202)
def register(body: Registration, service: Auth):
    created = service.register(str(body.email), body.password)
    if created and body.company:
        service.db.context(actor=created["id"])
        Tenancy(service.db, service, created).provision(body.company, "America/La_Paz", True)
    return {"accepted": True}


@router.post("/auth/verify")
def verify(body: Code, service: Auth):
    service.consume(body.token)
    return {"verified": True}


@router.post("/auth/login")
def login(body: Credentials, service: Auth, response: Response):
    token = service.login(str(body.email), body.password)
    response.set_cookie(
        "sid",
        token,
        httponly=True,
        secure=os.environ["APP_ORIGIN"].startswith("https:"),
        samesite="lax",
        max_age=43200,
    )
    return {"authenticated": True}


@router.post("/auth/recover", status_code=202)
def recover(body: Email, service: Auth):
    service.recover(str(body.email))
    return {"accepted": True}


@router.post("/auth/reset")
def reset(body: Reset, service: Auth):
    service.consume(body.token, body.password)
    return {"updated": True}


@router.post("/auth/logout")
def logout(service: Auth, me: Me, response: Response):
    service.logout(me)
    response.delete_cookie("sid")
    return {"authenticated": False}


@router.get("/me")
def me(me: Me):
    return {k: v for k, v in me.items() if k != "session_id"}


@router.get("/auth/sessions")
def sessions(service: Auth, me: Me):
    return service.sessions(me)


@router.post("/auth/sessions/{id}/revoke")
def revoke_session(id: UUID, service: Auth, me: Me):
    return service.revoke(me, id)
