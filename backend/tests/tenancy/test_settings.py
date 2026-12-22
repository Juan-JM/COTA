import csv
import io

from conftest import Browser
from maintenance.test_orders import invite

from cota.api import app, prefix


def test_settings_sessions_and_audit_filters(user):
    user.company()
    settings = user.call("/settings/organization")
    profile = user.call("/me")
    body = {"name": "Empresa de privacidad", "timezone": "UTC"}
    user.call(
        "/settings/organization",
        {**body, "timezone": "Invalid/Zone"},
        422,
        method="PATCH",
        **{"If-Match": str(settings["version"])},
    )
    edited = user.call(
        "/settings/organization", body, method="PATCH", **{"If-Match": str(settings["version"])}
    )
    assert edited["name"] == body["name"] and edited["timezone"] == "UTC"
    user.call("/settings/organization", body, 412, method="PATCH", **{"If-Match": str(settings["version"])})
    reader = invite(user, ["reader"])
    assert reader.call("/settings/organization")["name"] == body["name"]
    reader.call("/settings/organization", body, 403, method="PATCH", **{"If-Match": str(edited["version"])})
    reader.call("/audit", status=403)
    assert (
        reader.client.get(prefix + "/audit/export", headers={"X-Organization": reader.org}).status_code
        == 403
    )

    session = Browser()
    session.email, session.password = user.email, user.password
    session.login()
    sessions = user.call("/auth/sessions")
    assert len(sessions) == 2 and all(set(row) == {"id", "expires", "current"} for row in sessions)
    current = next(row["id"] for row in sessions if row["current"])
    other = next(row["id"] for row in sessions if not row["current"])
    user.call(f"/auth/sessions/{current}/revoke", {}, 409)
    foreign = reader.call("/auth/sessions")[0]["id"]
    user.call(f"/auth/sessions/{foreign}/revoke", {}, 404)
    assert user.call(f"/auth/sessions/{other}/revoke", {}) == {"revoked": True}
    assert user.call(f"/auth/sessions/{other}/revoke", {}) == {"revoked": True}
    session.call("/me", status=401)
    assert len(user.call("/auth/sessions")) == 1

    roles = user.call("/audit?category=roles")
    assert roles and all(row["category"] == "roles" for row in roles)
    access = user.call("/audit?category=access")
    assert any(row["action"] == "session.revoked" and row["resource"] == other for row in access)
    assert all(row["category"] == "access" for row in access)
    assert all(row["actor"] == profile["id"] for row in user.call("/audit?actor=" + profile["id"]))
    assert len(user.call("/audit?limit=1")) == 1
    user.call("/audit?from_date=2026-02-02&to_date=2026-02-01", status=422)
    response = user.client.get(
        prefix + "/audit/export?category=access", headers={"X-Organization": user.org}
    )
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows and all(row["categoría"] == "access" for row in rows)
    assert all(
        user.email not in value and user.password not in value for row in rows for value in row.values()
    )
    exports = user.call("/audit?category=exports")
    assert [row["action"] for row in exports] == ["audit.exported"]
    user.company("Otra empresa")
    assert user.call("/audit?category=exports") == []


def test_unhandled_errors_do_not_log_private_details(user, caplog):
    path = prefix + "/_test_error_privacy"
    secret = "token-privado-que-no-debe-aparecer"

    async def broken():
        raise RuntimeError(secret + " C:/privado/archivo.jpg")

    app.add_api_route(path, broken, methods=["GET"])
    route = app.router.routes[-1]
    try:
        response = user.client.get(path)
        assert response.status_code == 500 and response.json()["code"] == "internal"
        assert secret not in response.text and secret not in caplog.text
        assert "archivo.jpg" not in caplog.text and "RuntimeError" in caplog.text
    finally:
        app.router.routes.remove(route)
