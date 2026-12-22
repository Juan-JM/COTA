from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy import text
from functools import lru_cache
from collections import deque
from uuid import uuid4
import os, secrets, hmac, time
import logging
from cota.bootstrap import database, storage
from cota.shared.ports import Error
from cota.modules.identity.presentation.routes import router as identity
from cota.modules.tenancy.presentation.routes import router as tenancy

from cota.modules.assets.presentation.routes import router as assets
from cota.modules.inspections.presentation.routes import router as inspections
from cota.modules.jobs.presentation.routes import router as jobs
from cota.modules.media.presentation.routes import router as media
from cota.modules.geometry.presentation.routes import router as geometry
from cota.modules.findings.presentation.routes import router as findings
from cota.modules.maintenance.presentation.routes import router as maintenance
from cota.modules.insights.presentation.routes import router as insights
from cota.modules.insights.presentation.notifications import router as notifications
from cota.modules.reports.presentation.routes import router as reports
from cota.modules.learning.presentation.routes import router as learning
from cota.modules.vision.presentation.routes import router as vision
from cota.modules.help.presentation.routes import router as help_router
from cota.modules.push.routes import router as push

app = FastAPI(title="COTA", version="0.1.0", docs_url=None, redoc_url=None)
prefix = "/api/v1"
for router in (identity, tenancy, assets, inspections, jobs, media, geometry, findings, maintenance, insights, reports, notifications, learning, vision, help_router, push):
    app.include_router(router, prefix=prefix)


def failure(request, status, code, message, fields=None):
    return JSONResponse(
        dict(
            code=code,
            message=message,
            fields=fields or {},
            trace_id=request.state.trace,
            retryable=status in (429, 503),
        ),
        status_code=status,
    )


@app.exception_handler(Error)
async def domain_error(request, exc):
    return failure(request, exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return failure(
        request,
        422,
        "invalid",
        "Revisa los campos indicados.",
        {str(e["loc"][-1]): e["type"] for e in exc.errors()},
    )


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return failure(request, 409, "conflict", "El registro ya existe o tiene referencias incompatibles.")


@app.exception_handler(OperationalError)
async def unavailable(request, exc):
    return failure(request, 503, "unavailable", "Servicio temporalmente no disponible.")


def signature(nonce, sid):
    return hmac.digest(os.environ["SESSION_SECRET"].encode(), (nonce + "." + sid).encode(), "sha256").hex()


@lru_cache(maxsize=4096)
def attempts(ip, path):
    return deque()


@app.middleware("http")
async def protection(request: Request, call_next):
    request.state.trace = str(uuid4())
    path = request.url.path
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        nonce = request.cookies.get("csrf", "")
        supplied = request.headers.get("x-csrf-token", "")
        if (
            origin != os.environ["APP_ORIGIN"]
            or not nonce
            or not hmac.compare_digest(
                supplied.encode(), signature(nonce, request.cookies.get("sid", "")).encode()
            )
        ):
            return failure(request, 403, "csrf", "Sesión de formulario vencida. Vuelve a intentarlo.")
        if path.startswith(prefix + "/auth/") and not path.endswith("/logout"):
            bucket = attempts(request.client.host, path)
            t = time.monotonic()
            while bucket and bucket[0] < t - 60:
                bucket.popleft()
            if len(bucket) >= 20:
                return failure(request, 429, "rate", "Demasiados intentos. Espera un minuto.")
            bucket.append(t)
    try:
        result = await call_next(request)
    except Exception as error:
        logging.getLogger("cota").error("Error de API %s (%s)", request.state.trace, type(error).__name__)
        result = failure(request, 500, "internal", "No se pudo completar la operación.")
    result.headers["Cache-Control"] = "private, no-store"
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["X-Request-ID"] = request.state.trace
    return result


@app.get(prefix + "/auth/csrf")
def csrf(request: Request, response: Response):
    nonce = request.cookies.get("csrf") or secrets.token_urlsafe(24)
    response.set_cookie(
        "csrf",
        nonce,
        httponly=True,
        secure=os.environ["APP_ORIGIN"].startswith("https:"),
        samesite="strict",
    )
    return {"token": signature(nonce, request.cookies.get("sid", ""))}


@app.get(prefix + "/health/live")
def live():
    return {"live": True}


@app.get(prefix + "/health/web")
def web_open():
    # El trabajador mira la fecha de este archivo para saber si la web sigue abierta.
    (storage() / "web.alive").touch()
    return {"open": True}


@app.get(prefix + "/health/ready")
def ready():
    with database().connect() as c:
        c.execute(text("select 1"))
    if not storage().is_dir() or not os.access(storage(), os.W_OK):
        raise Error(503, "Almacén no disponible.")
    return {"ready": True}
