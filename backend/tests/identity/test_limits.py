from datetime import timedelta

from conftest import Browser

from cota.modules.identity.application import service


def advance_past_expiry(monkeypatch):
    after_expiry = service.now() + timedelta(minutes=31)
    monkeypatch.setattr(service, "now", lambda: after_expiry)


def test_login_requires_verified_email():
    account = Browser()
    credentials = {"email": account.email, "password": account.password}
    account.call("/auth/register", credentials, 202)
    account.call("/auth/login", credentials, 401)
    account.call("/me", status=401)
    account.call("/auth/verify", {"token": account.mail("verify")})
    account.login()
    assert account.call("/me")["email"] == account.email


def test_expired_verification_token_does_not_activate_account(monkeypatch):
    account = Browser()
    credentials = {"email": account.email, "password": account.password}
    account.call("/auth/register", credentials, 202)
    token = account.mail("verify")
    advance_past_expiry(monkeypatch)
    account.call("/auth/verify", {"token": token}, 422)
    account.call("/auth/login", credentials, 401)


def test_expired_reset_token_preserves_session_and_password(user, monkeypatch):
    user.call("/auth/recover", {"email": user.email}, 202)
    token = user.mail("reset")
    advance_past_expiry(monkeypatch)
    user.call("/auth/reset", {"token": token, "password": user.password + "new"}, 422)
    assert user.call("/me")["email"] == user.email
    user.call("/auth/logout", {})
    user.login()


def test_wrong_origin_rejected_even_with_valid_csrf_token(user):
    error = user.call("/auth/logout", {}, 403, Origin="https://other.invalid")
    assert error["code"] == "csrf"
    assert user.call("/me")["email"] == user.email
    user.call("/auth/logout", {})
    user.call("/me", status=401)
