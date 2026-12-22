from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine
from functools import lru_cache
import os

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


@lru_cache
def database(worker=False):
    return create_engine(
        os.environ["WORKER_URL" if worker else "DATABASE_URL"],
        pool_size=3,
        max_overflow=3,
        pool_pre_ping=True,
        hide_parameters=True,
    )


def storage():
    return Path(os.environ["COTA_DATA_DIR"]).resolve()


def profile():
    value = os.getenv("WORKER_PROFILE", "cpu")
    if value not in {"cpu", "gpu", "local-gpu", "aws-cpu", "aws-gpu"}:
        raise ValueError("Perfil desconocido")
    return value
