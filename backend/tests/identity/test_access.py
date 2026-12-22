import pytest
from conftest import Browser
from sqlalchemy.engine import make_url

import cota.modules.identity.public as identity_public
from cota.api import attempts, prefix
from cota.bootstrap import database
from cota.modules.identity.public import identity
from cota.shared.postgres import Postgres


@pytest.fixture
def local_database_policy(monkeypatch):
    # La capa de persistencia permanece en cota_test_*; solo se comprueba la
    # política del nombre de la base que usa el lanzador local.
    monkeypatch.setattr(identity_public, "make_url", lambda value: make_url(value).set(database="cota"))


def test_company_profile_register_once_and_automatic_session():
    browser = Browser()
    credentials = {"email": browser.email, "password": browser.password}
    browser.call("/auth/register", dict(credentials, company="Mirador del Valle"), 202)
    browser.call("/auth/verify", {"token": browser.mail("verify")})
    browser.call("/auth/register", dict(credentials, company="Otra empresa"), 202)
    browser.login()
    (company,) = browser.call("/organizations")
    assert company["name"] == "Mirador del Valle"
    assert set(company["roles"]) == {"owner", "inspector"}
    assert browser.call("/me")["active_org"] == company["id"]


def test_reset_and_logout(user):
    assert user.call("/me")["email"] == user.email
    assert user.client.post(prefix + "/auth/logout").status_code == 403
    assert user.call("/auth/recover", {"email": "unknown@example.org"}, 202) == user.call(
        "/auth/recover", {"email": user.email}, 202
    )
    token = user.mail("reset")
    updated = {"token": token, "password": user.password + "new"}
    user.call("/auth/reset", updated)
    user.call("/me", status=401)
    user.call("/auth/reset", updated, 422)
    user.call("/auth/login", {"email": user.email, "password": user.password}, 401)
    user.password = updated["password"]
    user.login()
    user.call("/auth/logout", {})
    user.call("/me", status=401)


def test_local_registration_without_mail_keeps_password_recovery(monkeypatch, local_database_policy):
    monkeypatch.setenv("COTA_LOCAL_REGISTRATION", "1")
    browser = Browser()
    credentials = {"email": browser.email, "password": browser.password}
    browser.call("/auth/register", credentials, 202)

    with database().begin() as connection:
        db = Postgres(connection)
        user = db.one("users", email=browser.email)
        assert db.count("tokens", user_id=user["id"], purpose="verify") == 0
    with pytest.raises(AssertionError, match="Correo no generado"):
        browser.mail("verify")

    browser.login()
    browser.call("/auth/recover", {"email": browser.email}, 202)
    password = browser.password + "new"
    browser.call("/auth/reset", {"token": browser.mail("reset"), "password": password})
    browser.call("/me", status=401)
    browser.call("/auth/login", credentials, 401)
    browser.password = password
    browser.login()


def test_local_login_for_existing_unverified_account_requires_original_password(
    monkeypatch, local_database_policy
):
    monkeypatch.delenv("COTA_LOCAL_REGISTRATION", raising=False)
    browser = Browser()
    credentials = {"email": browser.email, "password": browser.password}
    browser.call("/auth/register", credentials, 202)
    browser.mail("verify")
    browser.call("/auth/login", credentials, 401)

    monkeypatch.setenv("COTA_LOCAL_REGISTRATION", "1")
    different_credentials = {**credentials, "password": browser.password + "different"}
    browser.call("/auth/register", different_credentials, 202)
    browser.call("/auth/login", different_credentials, 401)
    browser.login()

    monkeypatch.delenv("COTA_LOCAL_REGISTRATION")
    browser.call("/auth/logout", {})
    browser.call("/auth/login", credentials, 401)


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("APP_ORIGIN", "https://cota.example.org"),
        ("DATABASE_URL", "postgresql+psycopg://db.example.org:55439/cota"),
        ("DATABASE_URL", "postgresql+psycopg://127.0.0.1:55439/cota?host=db.example.org"),
        ("PGHOSTADDR", "192.0.2.1"),
        ("PGSERVICE", "overridden-address"),
    ],
)
def test_local_registration_flag_requires_local_configuration(monkeypatch, tmp_path, setting, value):
    monkeypatch.setenv("COTA_LOCAL_REGISTRATION", "1")
    monkeypatch.setenv("APP_ORIGIN", "http://127.0.0.1:5173")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://127.0.0.1:55439/cota")
    monkeypatch.delenv("PGHOSTADDR", raising=False)
    monkeypatch.delenv("PGSERVICE", raising=False)
    monkeypatch.setenv(setting, value)
    assert not identity(None, tmp_path).local_registration


def test_limit():
    attempts.cache_clear()
    x = Browser()
    for _ in range(20):
        x.call("/auth/recover", {"email": x.email}, 202)
    x.call("/auth/recover", {"email": x.email}, 429)
    attempts.cache_clear()
