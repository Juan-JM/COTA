from uuid import uuid4

from cota import worker
from cota.bootstrap import database
from cota.modules.push import public as push
from maintenance.test_orders import chunk, metadata, photo

from conftest import Browser


def test_invitation_and_analysis_reach_the_phone(user, monkeypatch):
    sent = []

    def deliver(token, title, body, data):
        sent.append((token, title, data["type"]))
        return not token.startswith("muerto")

    monkeypatch.setattr(push, "deliver", deliver)
    org = user.company()
    guest = Browser().signup()
    phone, lost = "telefono-" + uuid4().hex, "muerto-" + uuid4().hex
    for token in (phone, lost):
        guest.call("/devices", {"token": token})

    invitation = user.call("/invites", {"email": guest.email, "roles": ["inspector"]}, 201)
    assert sorted(sent) == sorted(
        [(phone, "Nueva invitación", "invite"), (lost, "Nueva invitación", "invite")]
    )
    pending = guest.call("/invites/mine")
    assert [(p["id"], p["organization"]) for p in pending] == [(invitation["id"], "Grupo Estancia")]
    assert user.call("/invites/mine") == []
    user.call(f"/invites/{invitation['id']}/accept", {}, 404)
    guest.org = guest.call(f"/invites/{invitation['id']}/accept", {})["active_org"]
    assert guest.org == org
    guest.call(f"/invites/{invitation['id']}/accept", {}, 422)
    assert guest.call("/invites/mine") == []

    sent.clear()
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    visit = guest.call(
        "/visits",
        {
            "building_id": building["id"],
            "sector_ids": [sector["id"]],
            "captured_at": "2026-01-01T10:00:00Z",
            "scope": "Fachada",
        },
        201,
    )
    data = photo((170, 170, 170), detail=True)
    upload = guest.call(
        f"/visits/{visit['id']}/uploads", {**metadata("control.png", data), "sector_id": sector["id"]}, 201
    )
    assert chunk(guest, "/uploads/" + upload["id"], data).status_code == 200
    guest.call(f"/uploads/{upload['id']}/complete", {})
    guest.call(f"/visits/{visit['id']}/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "push-1"})

    from cota.modules.jobs.public import Queue

    assert worker.once(Queue(database(worker=True)))
    # El token perdido se eliminó con la invitación; solo queda el teléfono vigente.
    assert sent == [(phone, "Inspección analizada", "visit")]

    sent.clear()
    guest.call("/devices/remove", {"token": phone})
    push.send(database(), guest.call("/me")["id"], "x", "y", {"type": "visit"})
    assert sent == []


def test_without_server_credentials_nothing_is_sent(monkeypatch, tmp_path):
    monkeypatch.setenv("COTA_FCM_CREDENTIALS", str(tmp_path / "no-existe.json"))
    assert push.deliver("token", "t", "b", {})
