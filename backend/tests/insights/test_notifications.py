from maintenance.test_orders import chunk, invite, later_visit, metadata, photo


def test_notifications_are_personal_and_follow_current_access(user):
    org = user.company()
    worker = invite(user, ["maintenance"])
    replacement = invite(user, ["maintenance"])
    reader = invite(user, ["reader"])
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    visit, case, approval = later_visit(user, building, sector, "2026-01-01T10:00:00Z", "Muro", "confirmed")
    quality = user.call("/notifications")["items"]
    assert len(quality) == 1 and quality[0]["kind"] == "quality_completed"
    assert quality[0]["destination"] == f"/inspections/{visit['id']}"
    assert reader.call("/notifications") == {"unread": 0, "items": []}
    assert worker.call("/notifications") == {"unread": 0, "items": []}
    assignees = {m["email"]: m["id"] for m in user.call("/orders/assignees")}
    assignment = {
        "assignee_id": assignees[worker.email],
        "due_on": "2020-01-01",
        "instructions": "Reparar muro",
    }
    order = user.call(
        "/orders",
        {**assignment, "visit_id": visit["id"], "approval_id": approval["id"], "group_id": case["id"]},
        201,
    )
    path = "/orders/" + order["id"]
    data = worker.call("/notifications")
    assert data["unread"] == 2
    assert {n["kind"] for n in data["items"]} == {"order_assigned", "order_overdue"}
    assert all(n["destination"] == path for n in data["items"])
    assert worker.call("/notifications") == data
    notice = next(n for n in data["items"] if n["kind"] == "order_assigned")
    endpoint = "/notifications/" + notice["id"]
    for _ in range(2):
        assert worker.call(endpoint, {"read": True}, method="PATCH")["read"]
    assert worker.call("/notifications")["unread"] == 1
    assert user.call("/notifications")["unread"] == 1
    replacement.call(endpoint, {"read": True}, status=404, method="PATCH")
    assert not worker.call(endpoint, {"read": False}, method="PATCH")["read"]
    assert worker.call("/notifications") == data
    user.call(
        path,
        {**assignment, "assignee_id": assignees[replacement.email]},
        method="PATCH",
        **{"If-Match": "1"},
    )
    assert worker.call("/notifications")["items"] == []
    worker.call(endpoint, {"read": True}, status=404, method="PATCH")
    reassigned = replacement.call("/notifications")
    assert reassigned["unread"] == 2
    assert all(n["id"] != notice["id"] for n in reassigned["items"])

    evidence = photo("green")
    upload = replacement.call(path + "/uploads", metadata("ejecucion.png", evidence), 201)
    upload_path = "/order-uploads/" + upload["id"]
    assert chunk(replacement, upload_path, evidence).status_code == 200
    replacement.call(upload_path + "/complete", {})
    replacement.call(
        path + "/interventions",
        {"upload_id": upload["id"], "note": "Reparación ejecutada", "occurred_at": "2026-02-01T10:00:00Z"},
        201,
        **{"If-Match": "2"},
    )
    assert {n["kind"] for n in user.call("/notifications")["items"]} == {
        "quality_completed",
        "intervention_submitted",
    }
    assert [n["kind"] for n in replacement.call("/notifications")["items"]] == ["order_assigned"]

    other_org = user.company("Otra empresa")
    assert other_org != org
    assert user.call("/notifications") == {"unread": 0, "items": []}
    user.call("/notifications/" + quality[0]["id"], {"read": True}, status=404, method="PATCH")
