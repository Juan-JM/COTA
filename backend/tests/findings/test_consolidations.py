import hashlib
import io
import os
from uuid import uuid4

from conftest import Browser
from PIL import Image, ImageDraw

from cota.api import prefix
from cota.worker import Queue, database, once


def test_consolidation_preserves_original_evidence(user):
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
            "scope": "Prueba sintética HU20",
            "captured_at": "2026-12-17T12:00:00Z",
        },
        201,
    )
    endpoint = f"/visits/{visit['id']}"
    sources = []
    for offset in range(3):
        image = Image.new("RGB", (480, 270), (160, 160, 160))
        draw = ImageDraw.Draw(image)
        for x in range(0, 480, 4):
            draw.line((x, 30, x, 269), fill=(60, 60, 60), width=2)
        draw.line((10 + offset, 10, 10 + offset, 20), fill="black", width=2)
        draw.line((15 + offset, 10, 15 + offset, 20), fill="black", width=2)
        data = io.BytesIO()
        image.save(data, "PNG")
        blob = data.getvalue()
        digest = hashlib.sha256(blob).hexdigest()
        upload = user.call(
            endpoint + "/uploads",
            {
                "name": f"muro-{offset}.png",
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
        sources.append(user.call(url + "/complete", {}))
    job = user.call(endpoint + "/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "hu20-quality"})
    assert once(Queue(database(True)))
    assert user.call("/jobs/" + job["job_id"])["state"] == "completed"

    def mark(source, box, label):
        return user.call(
            endpoint + "/annotations",
            {
                "media_id": source["id"],
                "pts": 0,
                "box": box,
                "label": label,
            },
            201,
        )

    same = [mark(source, [8 + i, 8, 4, 14], "Señal A") for i, source in enumerate(sources)]
    nearby = mark(sources[0], [14, 8, 4, 14], "Señal B próxima")
    path = endpoint + "/consolidation"

    def change(version, status=200, **body):
        return user.call(
            path,
            {"reason": "Control explícito", **body},
            status,
            method="PATCH",
            **{"If-Match": str(version)},
        )

    initial = user.call(path)
    assert initial["version"] == 1 and len(initial["groups"]) == 4 and not initial["can_undo"]
    ids = [row["id"] for row in same]
    change(1, 404, action="merge", group_ids=[ids[0], str(uuid4())])
    change(1, 422, action="merge", group_ids=[ids[0], ids[0]])
    result = change(1, action="merge", group_ids=ids)
    assert result["version"] == 2 and result["can_undo"] and len(result["groups"]) == 2
    group = next(g for g in result["groups"] if g["id"] == ids[0])
    assert [m["id"] for m in group["evidences"]] == ids
    assert {m["media_sha256"] for m in group["evidences"]} == {s["sha256"] for s in sources}
    assert all(
        m["origin"] == "manual" and m["author"] and m["sector_id"] == sector["id"] and m["pts"] == 0
        for m in group["evidences"]
    )
    assert any(g["id"] == nearby["id"] and len(g["evidences"]) == 1 for g in result["groups"])
    change(1, 412, action="undo")
    change(2, 422, action="split", group_id=ids[0], annotation_ids=ids)
    separated = change(2, action="split", group_id=ids[0], annotation_ids=[ids[1]])
    assert separated["version"] == 3 and len(separated["groups"]) == 3
    assert [len(g["evidences"]) for g in separated["groups"]].count(2) == 1
    # An annotation added after a grouping still survives undo of that grouping.
    later = mark(sources[2], [16, 8, 4, 14], "Nueva señal")
    undone = change(3, action="undo")
    assert undone["version"] == 4 and len(undone["groups"]) == 3
    assert any(g["id"] == later["id"] for g in undone["groups"])
    assert user.call(path) == undone
    restored = change(4, action="undo")
    assert restored["version"] == 5 and len(restored["groups"]) == 5 and not restored["can_undo"]
    change(5, 409, action="undo")
    assert len(user.call(endpoint + "/annotations")) == 5
    history = user.call(path + "/history")
    assert [e["action"] for e in history] == ["undo", "undo", "split", "merge"]
    assert [e["revision"] for e in history] == [5, 4, 3, 2]
    assert history[0]["undoes_id"] == history[-1]["id"]

    review_path = endpoint + "/review"
    proposal = same[0]
    case_path = review_path + "/cases/" + proposal["id"]

    def review_change(path, version, body, status=200):
        return user.call(path, body, status, method="PATCH", **{"If-Match": str(version)})

    summary = user.call(review_path)
    version = summary["version"]
    correction = [[8, 8], [12, 8], [12, 22], [8, 22]]
    review = {
        "decision": "confirmed",
        "classification": "crack",
        "priority": "high",
        "reason": "Revisión visual sintética",
        "contours": [{"annotation_id": proposal["id"], "points": correction}],
    }
    invalid = {
        **review,
        "contours": [{"annotation_id": proposal["id"], "points": [[-1, 8], [12, 8], [12, 22]]}],
    }
    review_change(case_path, version, invalid, 422)
    review_change(case_path, version, {**review, "priority": None}, 422)
    saved = review_change(case_path, version, review)
    assert saved["contours"][proposal["id"]] == correction and saved["author"]
    review_change(case_path, version, review, 412)
    summary = user.call(review_path)
    assert summary["version"] == version + 1
    group = next(g for g in summary["groups"] if g["id"] == proposal["id"])
    assert group["review"]["classification"] == "crack"
    assert group["evidences"][0]["box"] == proposal["box"]
    approval = {"mode": "approved", "reason": "Cierre", "coverage_confirmed": True, "pending": []}
    review_change(review_path + "/approve", summary["version"], approval, 422)
    partial = review_change(
        review_path + "/approve",
        summary["version"],
        {**approval, "mode": "partial", "coverage_confirmed": False, "pending": ["Falta revisar el resto"]},
    )
    assert partial["action"] == "partial" and len(partial["snapshot"]["pending"]["cases"]) == 4
    assert partial["snapshot"]["pending"]["notes"] == ["Falta revisar el resto"]
    closed = user.call(review_path)
    assert closed["state"] == "partial"
    review_change(case_path, closed["version"], review, 409)
    change(5, 409, action="merge", group_ids=ids)
    user.call(
        endpoint + "/annotations",
        {"media_id": sources[0]["id"], "pts": 0, "box": [4, 4, 3, 3], "label": "Cierre bloqueado"},
        409,
    )
    reopened = review_change(review_path + "/reopen", closed["version"], {"reason": "Revisar pendientes"})
    assert reopened["snapshot"]["previous_approval_id"] == partial["id"]
    next_summary = user.call(review_path)
    assert next_summary["state"] == "reviewable"
    second = review_change(
        case_path, next_summary["version"], {**review, "priority": "medium", "reason": "Nueva evidencia"}
    )
    audit = user.call(review_path + "/history")
    assert audit["reviews"][0]["id"] == second["id"] and audit["reviews"][1]["id"] == saved["id"]
    assert audit["approvals"][1]["snapshot_digest"] == partial["snapshot_digest"]

    # Changing group membership invalidates the previous decision; undo restores its exact evidence set.
    stale = change(5, action="merge", group_ids=ids[:2])
    changed = user.call(review_path)
    assert next(g for g in changed["groups"] if g["id"] == ids[0])["review"] is None
    change(stale["version"], action="undo")
    current = user.call(review_path)
    assert next(g for g in current["groups"] if g["id"] == ids[0])["review"]["id"] == second["id"]

    reviewer = Browser().signup()
    user.call("/invites", {"email": reviewer.email, "roles": ["inspector"]}, 201)
    reviewer.org = reviewer.call("/invites/accept", {"token": reviewer.mail("invite")})["active_org"]
    concurrent_version = reviewer.call(review_path)["version"]
    discard = {"decision": "discarded", "reason": "Control de revisión sintética"}
    first_other = review_path + "/cases/" + ids[1]
    review_change(first_other, concurrent_version, discard)
    reviewer.call(first_other, discard, 412, method="PATCH", **{"If-Match": str(concurrent_version)})
    for group in user.call(review_path)["groups"]:
        if group["review"] is None:
            review_change(review_path + "/cases/" + group["id"], user.call(review_path)["version"], discard)
    ready = user.call(review_path)
    assert all(sector["usable_frames"] > 0 for sector in ready["sectors"])
    full = review_change(review_path + "/approve", ready["version"], approval)
    assert full["action"] == "approved" and full["snapshot"]["pending"] == {
        "cases": [],
        "sectors": [],
        "notes": [],
    }
    assert user.call(review_path)["state"] == "approved"

    analyst = Browser().signup()
    user.call("/invites", {"email": analyst.email, "roles": ["analyst"]}, 201)
    analyst.org = analyst.call("/invites/accept", {"token": analyst.mail("invite")})["active_org"]
    assert analyst.call(path)["version"] == 7
    assert analyst.call(review_path)["state"] == "approved"
    analyst.call(
        path, {"action": "undo", "reason": "Sin permiso"}, 403, method="PATCH", **{"If-Match": "5"}
    )
    user.company("Segunda organización")
    user.call(path, status=404)
    user.call(path + "/history", status=404)
    user.call(review_path, status=404)
    change(7, 404, action="merge", group_ids=ids)
