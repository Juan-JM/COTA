"""Tutor de uso: elige el tema que responde una pregunta y le pone voz."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field

from cota.shared.http import Auth, Body

from ..interpreter import choose
from ..speech import synthesize

router = APIRouter()


def reader(request: Request, service: Auth):
    # Sin bloquear la sesión: el modelo puede tardar y no debe frenar otras acciones.
    return service.session(request.cookies.get("sid", ""), False)


class HelpTopic(Body):
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    title: str = Field(min_length=1, max_length=120)


class HelpQuestion(Body):
    question: str = Field(min_length=1, max_length=300)
    screen: str = Field(max_length=60)
    previous: list[Annotated[str, Field(max_length=300)]] = Field(default_factory=list, max_length=2)
    topics: list[HelpTopic] = Field(min_length=1, max_length=60)


@router.post("/help/interpret")
def interpret(body: HelpQuestion, me: Annotated[dict, Depends(reader)]):
    return {"topic": choose(body.question, body.screen, body.previous, body.topics)}


class Phrase(Body):
    text: str = Field(min_length=1, max_length=600)


# Sin sesión: el tutor también habla en las pantallas de acceso. Solo admite frases
# cortas y exige el token de formulario del propio sitio.
@router.post("/help/speech")
def speech(body: Phrase):
    return Response(synthesize(body.text), media_type="audio/wav")
