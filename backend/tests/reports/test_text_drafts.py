import json

from maintenance.test_orders import invite, later_visit
from reports.test_reports import download

from cota.modules.reports.infrastructure import text_providers


def test_preferences_drafts_and_anonymous_providers(user, monkeypatch):
    user.company("Empresa privada")
    building = user.call(
        "/buildings", {"name": "Dirección reservada", "code": "E", "kind": "Oficinas"}, 201
    )
    sector = user.call(
        f"/buildings/{building['id']}/sectors",
        {"name": "Sector confidencial", "code": "S", "kind": "Sector"},
        201,
    )
    visit, annotation, _ = later_visit(
        user, building, sector, "2026-12-17T12:00:00Z", "Texto secreto", "confirmed"
    )
    report = user.call(f"/visits/{visit['id']}/reports", {}, 201)
    path = f"/reports/{report['id']}/draft-text"
    reader = invite(user, ["reader"])
    assert reader.call("/text-preferences")["local_enabled"] is False
    assert reader.call("/text-preferences")["api_enabled"] is False
    prefs = user.call("/text-preferences")
    reader.call(
        "/text-preferences",
        {"local_enabled": True},
        403,
        method="PATCH",
        **{"If-Match": str(prefs["version"])},
    )
    reader.call(path, status=404)
    reader.call(path, {}, 403)

    requests = []
    outcome = {"mode": "success"}

    def fake_post(url, payload, headers=None):
        requests.append((url, payload, headers))
        if outcome["mode"] == "down":
            raise OSError("Internal provider failure")
        prompt = (
            payload["messages"][0]["content"]
            if url.startswith("http:")
            else payload["contents"][0]["parts"][0]["text"]
        )
        catalog = json.loads(prompt.split("Facts: ")[1])
        assert all(set(item) == {"id", "code", "source_count"} for item in catalog)
        assert all(type(item["id"]) is int and type(item["source_count"]) is int for item in catalog)
        serialized = json.dumps(payload, ensure_ascii=False)
        for secret in (
            "Empresa privada",
            "Dirección reservada",
            "Sector confidencial",
            "Texto secreto",
            visit["id"],
            report["id"],
            annotation["id"],
            "control.png",
            "2026-12-17",
            "key-secret",
        ):
            assert secret not in serialized
        ids = [item["id"] for item in reversed(catalog)]
        result = {"ids": ids}
        if outcome["mode"] == "invented":
            result = {"ids": [99999]}
        elif outcome["mode"] == "text":
            result["text"] = "Unsupported assertion"
        output = json.dumps(result)
        if url.startswith("http:"):
            return {"choices": [{"message": {"content": output}}]}
        return {"candidates": [{"content": {"parts": [{"text": output}]}}]}

    monkeypatch.setattr(text_providers, "post", fake_post)
    monkeypatch.setenv("COTA_LOCAL_TEXT_MODEL", "model-local")
    monkeypatch.setenv("COTA_GEMINI_MODEL", "gemini-mock")
    monkeypatch.setenv("COTA_GEMINI_API_KEY", "key-secret")
    default = user.call(path, {}, 201)
    assert default["provider_used"] == "template" and default["fallback_reason"] is None
    assert annotation["id"] in default["source_ids"]
    assert all(item["source_ids"] for item in default["content"]["paragraphs"])
    assert any("Sector confidencial" in item["text"] for item in default["content"]["paragraphs"])
    disabled = user.call(path, {"provider": "api"}, 201)
    assert disabled["fallback_reason"] == "provider_disabled" and not requests
    assert disabled["input_digest"] == default["input_digest"]

    user.call("/text-preferences", {"local_enabled": True}, 412, method="PATCH", **{"If-Match": "999"})
    prefs = user.call(
        "/text-preferences",
        {"local_enabled": True, "api_enabled": True},
        method="PATCH",
        **{"If-Match": str(prefs["version"])},
    )
    assert prefs["local_enabled"] and prefs["api_enabled"]
    for provider in ("local", "api"):
        value = user.call(path, {"provider": provider}, 201)
        assert value["provider_used"] == provider and value["fallback_reason"] is None
        assert value["content"]["paragraphs"] == list(reversed(default["content"]["paragraphs"]))
        assert value["source_ids"] == default["source_ids"]
    assert requests[0][0] == "http://127.0.0.1:1234/v1/chat/completions"
    assert (
        requests[1][0]
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-mock:generateContent"
    )
    assert requests[1][2] == {"x-goog-api-key": "key-secret"}
    for mode, reason in (
        ("down", "provider_unavailable"),
        ("invented", "invalid_output"),
        ("text", "invalid_output"),
    ):
        outcome["mode"] = mode
        fallback = user.call(path, {"provider": "local"}, 201)
        assert fallback["fallback_reason"] == reason and fallback["provider_used"] == "template"
        assert fallback["content"] == default["content"]

    pdf = download(user, report, "pdf").content
    user.call(f"/reports/{report['id']}/approve", {}, **{"If-Match": str(report["version"])})
    assert len(reader.call(path)) == 7
    assert download(reader, report, "pdf").content == pdf
    user.company("Otra empresa")
    user.call(path, status=404)
    user.call(path, {}, 404)
    assert user.call("/text-preferences")["api_enabled"] is False
