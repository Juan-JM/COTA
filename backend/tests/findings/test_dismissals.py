import hashlib
import io
import os

from conftest import Browser
from PIL import Image, ImageDraw

from cota.api import prefix
from cota.worker import Queue, database, once

REGIONS = [
    {"group": i, "label": label, "png": "", "samples": [{"pts": 0, "box": box}]}
    for i, (label, box) in enumerate([("crack", [10, 40, 30, 20]), ("stain", [60, 40, 30, 20])])
]


def test_dismissal_is_shared_audited_and_isolated(user, monkeypatch):
    # Synthetic suggestions: the detector is not part of this contract.
    monkeypatch.setenv("COTA_VIDEO_PREVIEW", "1")
    monkeypatch.setattr(
        "ml.inference.preview.scan", lambda *a, **k: {"seconds": 1, "regions": REGIONS}
    )
    org = user.company()
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Fachada", "code": "A", "kind": "Sector"}, 201
    )
    visit = user.call(
        "/visits",
        {
            "building_id": building["id"],
            "sector_ids": [sector["id"]],
            "scope": "Prueba sintética de descartes",
            "captured_at": "2026-12-22T12:00:00Z",
        },
        201,
    )
    endpoint = f"/visits/{visit['id']}"
    image = Image.new("RGB", (480, 270), (160, 160, 160))
    draw = ImageDraw.Draw(image)
    for x in range(0, 480, 4):
        draw.line((x, 30, x, 269), fill=(60, 60, 60), width=2)
    data = io.BytesIO()
    image.save(data, "PNG")
    blob = data.getvalue()
    digest = hashlib.sha256(blob).hexdigest()
    upload = user.call(
        endpoint + "/uploads",
        {
            "name": "muro.png",
            "source": "Prueba sintética",
            "attribution": "COTA",
            "license": "Interna",
            "size": len(blob),
            "sha256": digest,
            "sector_id": sector["id"],
        },
        201,
    )
    url = f"/uploads/{upload['id']}"
    response = user.client.patch(
        prefix + url,
        content=blob,
        headers={
            "Origin": os.environ["APP_ORIGIN"],
            "X-Organization": org,
            "Upload-Offset": "0",
            "Upload-Checksum": digest,
            "X-CSRF-Token": user.client.get(prefix + "/auth/csrf").json()["token"],
        },
    )
    assert response.status_code == 200
    media = user.call(url + "/complete", {})["id"]
    job = user.call(endpoint + "/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "dismiss"})
    assert once(Queue(database(True)))
    assert user.call("/jobs/" + job["job_id"])["state"] == "completed"

    path = endpoint + "/dismissals"
    zone = "0:crack:0:10:40:30:20"

    def change(who, dismissed, status=200, key=zone, source=media):
        body = {"media_id": source, "zone_key": key, "dismissed": dismissed}
        return who.call(path, body, status, method="PATCH")

    def member(role):
        other = Browser().signup()
        user.call("/invites", {"email": other.email, "roles": [role]}, 201)
        other.org = other.call("/invites/accept", {"token": other.mail("invite")})["active_org"]
        return other

    assert user.call(path) == []
    change(user, True, 404, key="0:crack:0:1:1:1:1")
    change(user, True, 404, source=visit["id"])
    version = user.call(endpoint + "/review")["version"]
    saved = change(user, True)
    assert len(saved) == 1 and saved[0]["author"] and saved[0]["created_at"]
    assert saved[0]["restored_at"] is None and saved[0]["zone_key"] == zone
    assert user.call(endpoint + "/review")["version"] == version + 1
    # Repeating keeps the original author and date.
    reviewer = member("inspector")
    assert change(reviewer, True) == saved

    # A different session of a different member sees the same dismissal.
    assert reviewer.call(path) == saved
    restored = change(reviewer, False)[0]
    assert restored["restored_at"] and restored["restored_by"] != restored["author"]
    assert change(reviewer, False) == [restored]
    history = change(user, True)
    assert len(history) == 2 and sum(row["restored_at"] is None for row in history) == 1

    mark = user.call(
        endpoint + "/annotations",
        {"media_id": media, "pts": 0, "box": [0, 0, 8, 8], "label": "Ventana rota"},
        201,
    )
    change(user, True, 404, key="mark:" + visit["id"])
    assert any(row["zone_key"] == "mark:" + mark["id"] for row in change(user, True, key="mark:" + mark["id"]))
    change(user, False, key="mark:" + mark["id"])

    analyst = member("analyst")
    assert len(analyst.call(path)) == 3
    change(analyst, False, 403)

    closing = {
        "mode": "partial",
        "reason": "Cierre",
        "coverage_confirmed": False,
        "pending": ["Falta revisar"],
    }
    current = user.call(endpoint + "/review")["version"]
    user.call(endpoint + "/review/approve", closing, method="PATCH", **{"If-Match": str(current)})
    change(user, False, 409)

    user.company("Segunda organización")
    user.call(path, status=404)
    change(user, False, 404)
