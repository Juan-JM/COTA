"""Avisos push por Firebase Cloud Messaging (HTTP v1).

Sin credenciales de servidor no se envía nada: el resto del sistema funciona igual.
"""

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

from sqlalchemy import text

log = logging.getLogger("cota.push")
ROOT = Path(__file__).resolve().parents[5]


def credentials_file():
    return Path(os.getenv("COTA_FCM_CREDENTIALS") or ROOT / "firebase-service-account.json")


@lru_cache(maxsize=1)
def _session(path):
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2 import service_account

    credentials = service_account.Credentials.from_service_account_file(
        path, scopes=["https://www.googleapis.com/auth/firebase.messaging"]
    )
    return AuthorizedSession(credentials), json.loads(Path(path).read_text("utf-8"))["project_id"]


def message(token, title, body, data):
    return {
        "message": {
            "token": token,
            "notification": {"title": title, "body": body},
            "data": {key: str(value) for key, value in data.items()},
            "android": {"priority": "HIGH", "notification": {"channel_id": "cota_avisos"}},
        }
    }


def deliver(token, title, body, data):
    """Devuelve False cuando Firebase da el dispositivo por perdido."""
    path = credentials_file()
    if not path.is_file():
        return True
    session, project = _session(str(path))
    response = session.post(
        f"https://fcm.googleapis.com/v1/projects/{project}/messages:send",
        json=message(token, title, body, data),
        timeout=10,
    )
    if response.status_code == 404:
        return False
    if response.status_code >= 400:
        log.warning("Firebase rechazó un aviso (%s)", response.status_code)
    return True


def send(engine, user_id, title, body, data):
    """Envía a todos los dispositivos de la persona. Un fallo nunca interrumpe la operación."""
    try:
        with engine.connect() as c:
            tokens = c.scalars(
                text("SELECT token FROM device_tokens WHERE user_id=:user"), {"user": user_id}
            ).all()
        for token in tokens:
            if not deliver(token, title, body, data):
                with engine.begin() as c:
                    c.execute(text("DELETE FROM device_tokens WHERE token=:token"), {"token": token})
    except Exception as error:
        log.warning("No se pudo enviar el aviso (%s)", type(error).__name__)
