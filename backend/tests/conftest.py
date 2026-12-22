import json
import os
import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from cota.api import app, attempts, prefix
from cota.bootstrap import storage


def pytest_configure():
    names = [
        make_url(os.environ[key]).database if os.getenv(key) else ""
        for key in ("MIGRATION_URL", "DATABASE_URL", "WORKER_URL")
    ]
    if len(set(names)) != 1 or not re.fullmatch(r"cota_test_[0-9a-f]{12}", names[0] or ""):
        pytest.exit(
            "Ejecuta tools/test_isolated.py para probar sin crear usuarios en COTA.", returncode=2
        )


@pytest.fixture(autouse=True)
def isolate_rate_limit():
    """Every isolated test starts with a fresh in-memory request window."""
    attempts.cache_clear()
    yield
    attempts.cache_clear()


class Browser:
    def __init__(self):
        self.client = TestClient(app, base_url=os.environ["APP_ORIGIN"])
        self.email = f"test-{uuid4()}@example.org"
        self.password = uuid4().hex
        self.org = ""

    def mail(self, purpose):
        for f in sorted(
            (storage() / "mail").glob("*.json"), key=lambda x: x.stat().st_mtime_ns, reverse=True
        ):
            item = json.loads(f.read_text())
            if item["recipient"] == self.email and item["purpose"] == purpose:
                return item["code"]
        raise AssertionError("Correo no generado")

    def call(self, url, data=None, status=200, method=None, **headers):
        h = {"X-Organization": self.org, "Origin": os.environ["APP_ORIGIN"], **headers}
        if data is not None:
            h["X-CSRF-Token"] = self.client.get(prefix + "/auth/csrf").json()["token"]
        response = self.client.request(
            method or ("GET" if data is None else "POST"), prefix + url, json=data, headers=h
        )
        assert response.status_code == status, (url, response.status_code, response.text[:340])
        return response.json()

    def login(self):
        self.call("/auth/login", dict(email=self.email, password=self.password))

    def signup(self):
        self.call("/auth/register", dict(email=self.email, password=self.password), 202)
        token = self.mail("verify")
        self.call("/auth/verify", dict(token=token))
        self.call("/auth/verify", dict(token=token), 422)
        self.login()
        return self

    def company(self, name="Grupo Estancia"):
        self.org = self.call("/organizations", dict(name=name, inspector=True), 201)["active_org"]
        return self.org


@pytest.fixture
def user():
    return Browser().signup()
