import hashlib
import io
import os
from uuid import uuid4

from conftest import Browser
from PIL import Image, ImageDraw

from cota.api import prefix
from cota.worker import Queue, database, once


def photo(color, detail=False):
    buffer = io.BytesIO()
    image = Image.new("RGB", (480, 270) if detail else (64, 64), color)
    if detail:
        draw = ImageDraw.Draw(image)
        for x in range(0, 480, 4):
            draw.line((x, 30, x, 269), fill=(60, 60, 60), width=2)
    image.save(buffer, "PNG")
    return buffer.getvalue()


def metadata(name, data):
    return {
        "name": name,
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": "Prueba sintética",
        "attribution": "COTA",
        "license": "Interna",
    }


def chunk(browser, path, data, offset=0, checksum=None):
    return browser.client.patch(
        prefix + path,
        content=data,
        headers={
            "Origin": os.environ["APP_ORIGIN"],
            "X-Organization": browser.org,
            "Upload-Offset": str(offset),
            "Upload-Checksum": checksum or hashlib.sha256(data).hexdigest(),
            "X-CSRF-Token": browser.client.get(prefix + "/auth/csrf").json()["token"],
        },
    )


def invite(owner, roles):
    member = Browser().signup()
    owner.call("/invites", {"email": member.email, "roles": roles}, 201)
    member.org = member.call("/invites/accept", {"token": member.mail("invite")})["active_org"]
    return member


def later_visit(user, building, sector, captured_at, label, decision):
    visit = user.call(
        "/visits",
        {
            "building_id": building["id"],
            "sector_ids": [sector["id"]],
            "captured_at": captured_at,
            "scope": label,
        },
        201,
    )
    endpoint = "/visits/" + visit["id"]
    data = photo((170, 170, 170), detail=True)
    upload = user.call(
        endpoint + "/uploads", {**metadata("control.png", data), "sector_id": sector["id"]}, 201
    )
    path = "/uploads/" + upload["id"]
    assert chunk(user, path, data).status_code == 200
    original = user.call(path + "/complete", {})
    job = user.call(
        endpoint + "/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "quality-" + str(uuid4())}
    )
    assert once(Queue(database(True)))
    assert user.call("/jobs/" + job["job_id"])["state"] == "completed"
    annotation = user.call(
        endpoint + "/annotations",
        {"media_id": original["id"], "pts": 0, "box": [0, 0, 8, 8], "label": label},
        201,
    )
    review_path = endpoint + "/review"
    version = user.call(review_path)["version"]
    values = {"decision": decision, "reason": "Control visual sintético"}
    if decision == "confirmed":
        values.update(classification="other", priority="medium")
    user.call(
        review_path + "/cases/" + annotation["id"], values, method="PATCH", **{"If-Match": str(version)}
    )
    version = user.call(review_path)["version"]
    approval = user.call(
        review_path + "/approve",
        {
            "mode": "partial",
            "reason": "Cierre de ensayo",
            "coverage_confirmed": False,
            "pending": ["Prueba sintética"],
        },
        method="PATCH",
        **{"If-Match": str(version)},
    )
    return visit, annotation, approval


def test_orders_and_private_intervention(user):
    user.company()
    building = user.call("/buildings", {"name": "Torre", "code": "T", "kind": "Oficinas"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    visit = user.call(
        "/visits",
        {
            "building_id": building["id"],
            "sector_ids": [sector["id"]],
            "captured_at": "2026-12-17T12:00:00Z",
            "scope": "Prueba sintética HU22",
        },
        201,
    )
    endpoint = "/visits/" + visit["id"]
    data = photo((160, 160, 160), detail=True)
    upload = user.call(
        endpoint + "/uploads", {**metadata("muro.png", data), "sector_id": sector["id"]}, 201
    )
    path = "/uploads/" + upload["id"]
    assert chunk(user, path, data).status_code == 200
    original = user.call(path + "/complete", {})
    job = user.call(endpoint + "/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "quality-hu22"})
    assert once(Queue(database(True)))
    assert user.call("/jobs/" + job["job_id"])["state"] == "completed"
    annotation = user.call(
        endpoint + "/annotations",
        {"media_id": original["id"], "pts": 0, "box": [0, 0, 8, 8], "label": "Indicio de control"},
        201,
    )
    review_path = endpoint + "/review"
    version = user.call(review_path)["version"]
    user.call(
        review_path + "/cases/" + annotation["id"],
        {
            "decision": "confirmed",
            "classification": "other",
            "priority": "medium",
            "reason": "Caso de ensayo",
        },
        method="PATCH",
        **{"If-Match": str(version)},
    )
    version = user.call(review_path)["version"]
    approval = user.call(
        review_path + "/approve",
        {
            "mode": "partial",
            "reason": "Cierre de ensayo",
            "coverage_confirmed": False,
            "pending": ["Verificar reparación"],
        },
        method="PATCH",
        **{"If-Match": str(version)},
    )

    maintainer = invite(user, ["maintenance"])
    other = invite(user, ["maintenance"])
    reader = invite(user, ["reader"])
    assignees = user.call("/orders/assignees")
    assignee = next(member for member in assignees if member["email"] == maintainer.email)["id"]
    assert all(member["email"] != reader.email for member in assignees)
    payload = {
        "visit_id": visit["id"],
        "approval_id": approval["id"],
        "group_id": annotation["id"],
        "assignee_id": assignee,
        "due_on": "2026-12-25",
        "instructions": "Inspeccionar el indicio",
    }
    user.call("/orders", {**payload, "assignee_id": str(uuid4())}, 422)
    user.call("/orders", {**payload, "group_id": str(uuid4())}, 422)
    maintainer.call("/orders", payload, 403)
    order = user.call("/orders", payload, 201)
    user.call("/orders", payload, 409)
    order_path = "/orders/" + order["id"]
    assert order["state"] == "assigned" and order["assignee_email"] == maintainer.email
    assert [item["id"] for item in maintainer.call("/orders")] == [order["id"]]
    assert other.call("/orders") == []
    other.call(order_path, status=404)
    reader.call("/orders", status=403)
    assignment = {
        "assignee_id": assignee,
        "due_on": "2026-12-27",
        "instructions": "Registrar evidencia posterior",
    }
    maintainer.call(order_path, assignment, 403, method="PATCH", **{"If-Match": "1"})
    order = user.call(order_path, assignment, method="PATCH", **{"If-Match": "1"})
    assert order["version"] == 2 and order["due_on"] == "2026-12-27"
    user.call(order_path, assignment, 412, method="PATCH", **{"If-Match": "1"})

    evidence = photo("green")
    attachment = metadata("ejecucion.png", evidence)
    other.call(order_path + "/uploads", attachment, 404)
    uploaded = maintainer.call(order_path + "/uploads", attachment, 201)
    attachment_path = "/order-uploads/" + uploaded["id"]
    assert chunk(maintainer, attachment_path, evidence[:20], checksum="bad").status_code == 422
    assert chunk(maintainer, attachment_path, evidence[:20]).status_code == 200
    assert (
        maintainer.client.head(
            prefix + attachment_path, headers={"X-Organization": maintainer.org}
        ).headers["upload-offset"]
        == "20"
    )
    assert maintainer.call(order_path + "/uploads", attachment, 201)["received"] == 20
    maintainer.call(attachment_path + "/complete", {}, 409)
    assert chunk(maintainer, attachment_path, evidence[20:], 20).status_code == 200
    completed = maintainer.call(attachment_path + "/complete", {})
    assert completed["sha256"] == attachment["sha256"] and completed["mime"] == "image/png"
    intervention = {
        "upload_id": completed["id"],
        "note": "Intervención sintética registrada",
        "occurred_at": "2026-12-18T12:00:00Z",
    }
    maintainer.call(order_path + "/interventions", intervention, 412, **{"If-Match": "1"})
    submitted = maintainer.call(order_path + "/interventions", intervention, 201, **{"If-Match": "2"})
    assert submitted["state"] == "submitted" and submitted["version"] == 3
    assert (
        maintainer.call(order_path + "/interventions", intervention, 201, **{"If-Match": "2"}) == submitted
    )
    assert len(submitted["interventions"]) == 1
    item = submitted["interventions"][0]
    assert item["attachment"]["sha256"] == attachment["sha256"]
    stream = prefix + "/interventions/" + item["id"] + "/attachment"
    for browser in (user, maintainer):
        response = browser.client.get(stream, headers={"X-Organization": browser.org})
        assert response.status_code == 200 and response.content == evidence
        assert "no-store" in response.headers["cache-control"]
    assert other.client.get(stream, headers={"X-Organization": other.org}).status_code == 404
    assert reader.client.get(stream, headers={"X-Organization": reader.org}).status_code == 403
    comparison_path = order_path + "/comparison"
    verify_path = order_path + "/verify"
    assert user.call(comparison_path)["later"] == []
    maintainer.call(comparison_path, status=403)
    early, _, _ = later_visit(
        user, building, sector, "2026-12-18T10:00:00Z", "Anterior a ejecución", "discarded"
    )
    assert user.call(comparison_path)["later"] == []
    after_visit, after_mark, after_approval = later_visit(
        user, building, sector, "2026-12-19T12:00:00Z", "Zona de control posterior", "discarded"
    )
    comparison = user.call(comparison_path)
    assert comparison["before"][0]["id"] == annotation["id"]
    assert all(option["visit_id"] != early["id"] for option in comparison["later"])
    assert (
        comparison["before"][0]["quality"] == comparison["later"][0]["evidences"][0]["quality"] == "usable"
    )
    check = {
        "intervention_id": item["id"],
        "after_visit_id": after_visit["id"],
        "after_approval_id": after_approval["id"],
        "before_annotation_id": annotation["id"],
        "after_annotation_id": after_mark["id"],
        "visibility": "occluded",
        "outcome": "not_comparable",
        "action": "record",
        "reason": "Oclusión simulada",
        "uncertainty": "Sin escala verificada; zona parcialmente oculta",
    }
    user.call(verify_path, {**check, "action": "close"}, 422, **{"If-Match": "3"})
    user.call(verify_path, {**check, "after_annotation_id": None}, 422, **{"If-Match": "3"})
    recorded = user.call(verify_path, check, 201, **{"If-Match": "3"})
    assert recorded["state"] == "submitted" and recorded["history"][0]["outcome"] == "not_comparable"
    close = {
        **check,
        "visibility": "matched",
        "outcome": "resolved",
        "action": "close",
        "reason": "Zona de control sin señal visible",
        "uncertainty": "Comparación visual, sin escala métrica",
    }
    user.call(verify_path, close, 412, **{"If-Match": "3"})
    closed = user.call(verify_path, close, 201, **{"If-Match": "4"})
    assert (
        closed["state"] == "closed" and closed["history"][0]["evidence"]["metric_scale_verified"] is False
    )
    assert closed["history"][0]["evidence"]["after_digest"] == after_approval["snapshot_digest"]
    recurrence_visit, recurrence_mark, recurrence_approval = later_visit(
        user, building, sector, "2026-12-20T12:00:00Z", "Recurrencia sintética", "confirmed"
    )
    reopened = user.call(
        verify_path,
        {
            **close,
            "after_visit_id": recurrence_visit["id"],
            "after_approval_id": recurrence_approval["id"],
            "after_annotation_id": recurrence_mark["id"],
            "outcome": "recurrence",
            "action": "reopen",
            "reason": "Recurrencia visible de ensayo",
        },
        201,
        **{"If-Match": "5"},
    )
    assert reopened["state"] == "reopened" and [entry["action"] for entry in reopened["history"]] == [
        "reopen",
        "close",
        "record",
    ]
    assert maintainer.call(order_path)["state"] == "reopened"
    user.call(order_path, {**assignment, "due_on": "2026-12-01"}, method="PATCH", **{"If-Match": "6"})
    dashboard = user.call("/dashboard")
    assert dashboard["metrics"]["reviewed"]["value"] == 0
    assert dashboard["metrics"]["open"]["value"] == 0
    included = user.call("/dashboard?include_synthetic=true&building_id=" + building["id"])
    metrics = included["metrics"]
    assert metrics["reviewed"]["value"] == len(metrics["reviewed"]["rows"]) == 4
    assert metrics["open"]["value"] == len(metrics["open"]["rows"]) == 1
    assert metrics["overdue"]["value"] == len(metrics["overdue"]["rows"]) == 1
    assert metrics["recurrence"]["value"] == 1 and metrics["recurrence"]["denominator"] == 1
    assert metrics["coverage"]["value"] is None and metrics["coverage"]["denominator"] is None
    assert metrics["coverage"]["rows"][0]["usable_frames"] > 0
    assert user.call("/trends")["series"] == []
    trends = user.call("/trends?include_synthetic=true&building_id=" + building["id"])
    assert len(trends["series"]) == 1
    series = trends["series"][0]
    assert series["basis"] == "series" and series["comparable_visits"] == 3
    assert [point["outcome"] for point in series["points"]] == ["initial", "resolved", "recurrence"]
    assert series["limitations"][0]["outcome"] == "not_comparable"
    assert series["state"] == "open" and series["order_due_on"] == "2026-12-01"
    assert reader.call("/trends?include_synthetic=true")["series"][0]["basis"] == "series"
    assert user.call("/dashboard?include_synthetic=true&priority=urgent")["metrics"]["open"]["value"] == 0
    assert reader.call("/dashboard?include_synthetic=true")["metrics"]["open"]["value"] == 1
    user.call("/dashboard?building_id=" + str(uuid4()), status=404)
    user.company("Otra organización")
    user.call(order_path, status=404)
    user.call(comparison_path, status=404)
    assert user.client.get(stream, headers={"X-Organization": user.org}).status_code == 404
    empty = user.call("/dashboard?include_synthetic=true")
    assert empty["metrics"]["buildings"]["value"] == 0 and empty["metrics"]["open"]["value"] == 0
    assert user.call("/trends?include_synthetic=true")["series"] == []
