import os

from sqlalchemy.engine import make_url

from .application.service import Identity, digest, now
from .infrastructure.credentials import Mailbox, hasher, matches

__all__ = ["Identity", "digest", "identity", "now"]


def identity(repo, storage):
    local_registration = False
    if (
        os.getenv("COTA_LOCAL_REGISTRATION") == "1"
        and os.getenv("APP_ORIGIN") == "http://127.0.0.1:5173"
        and not os.environ.get("PGHOSTADDR")
        and not os.environ.get("PGSERVICE")
    ):
        url = make_url(os.environ["DATABASE_URL"])
        local_registration = (
            url.drivername == "postgresql+psycopg"
            and (url.host, url.port, url.database) == ("127.0.0.1", 55439, "cota")
            and not url.query
        )
    return Identity(repo, hasher, matches, Mailbox(storage), local_registration=local_registration)
