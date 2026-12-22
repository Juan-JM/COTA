import hashlib

from test_orders import chunk, invite, later_visit, metadata, photo


def test_one_order_covers_the_report_and_each_finding_is_approved(user):
    user.company()
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    visit, annotation, approval = later_visit(
        user, building, sector, "2026-12-17T12:00:00Z", "Ventana rota", "confirmed"
    )
    technician = invite(user, ["maintenance"])
    assignee = next(p for p in user.call("/orders/assignees") if p["email"] == technician.email)
    body = {
        "visit_id": visit["id"],
        "approval_id": approval["id"],
        "assignee_id": assignee["id"],
        "due_on": "2027-01-31",
        "instructions": "Atender el informe",
    }
    order = user.call("/orders", body, 201)
    assert order["group_id"] is None and order["total"] == 1 and order["resolved"] == 0
    user.call("/orders", body, 409)
    path = "/orders/" + order["id"]
    detail = technician.call(path)
    item = detail["items"][0]
    assert item["state"] == "pending" and item["before"]["id"] == annotation["id"]
    original = technician.client.get(
        "/api/v1" + path + "/originals/" + item["before"]["media_id"],
        headers={"X-Organization": technician.org},
    )
    assert original.status_code == 200

    def evidence(color, version):
        data = photo(color)
        upload = technician.call(path + "/uploads", metadata("despues.png", data), 201)
        url = "/order-uploads/" + upload["id"]
        assert chunk(technician, url, data).status_code == 200
        technician.call(url + "/complete", {})
        sent = {
            "upload_id": upload["id"],
            "group_id": item["group_id"],
            "note": "Vidrio repuesto",
            "occurred_at": "2026-12-20T12:00:00Z",
        }
        return technician.call(path + "/interventions", sent, 201, **{"If-Match": str(version)})

    def decide(detail, approved, who=user, status=201):
        body = {
            "intervention_id": detail["items"][0]["after"]["id"],
            "approved": approved,
            "reason": "Revisado",
        }
        return who.call(path + "/checks", body, status, **{"If-Match": str(detail["version"])})

    detail = evidence((10, 10, 10), order["version"])
    assert detail["state"] == "submitted" and detail["items"][0]["state"] == "review"
    decide(detail, True, technician, 403)
    detail = decide(detail, False)
    assert detail["state"] == "reopened" and detail["items"][0]["state"] == "returned"
    detail = evidence((200, 200, 200), detail["version"])
    detail = decide(detail, True)
    assert detail["state"] == "closed" and detail["resolved"] == 1
    assert hashlib.sha256(photo((200, 200, 200))).hexdigest() == detail["items"][0]["after"]["attachment"]["sha256"]
