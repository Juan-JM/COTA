from cota.api import prefix
from PIL import Image
import hashlib, io, os


def sha(b):
    return hashlib.sha256(b).hexdigest()


def test_resume(user):
    org = user.company()
    b = user.call("/buildings", dict(name="Torre", code="T", kind="Oficinas"), 201)
    sector = user.call(f"/buildings/{b['id']}/sectors", dict(name="Fachada", code="A", kind="Sector"), 201)
    visit = user.call(
        "/visits",
        dict(
            building_id=b["id"],
            sector_ids=[sector["id"]],
            scope="Muro exterior",
            captured_at="2026-12-17T12:00:00Z",
        ),
        201,
    )
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buffer, "PNG")
    data = buffer.getvalue()
    payload = dict(
        name="muro.png",
        source="Prueba sintética",
        attribution="COTA",
        license="Interna",
        size=len(data),
        sha256=sha(data),
    )
    dest = "/visits/" + visit["id"] + "/uploads"
    up = user.call(dest, payload, 201)
    url = prefix + "/uploads/" + up["id"]

    def send(offset, blob, checksum):
        headers = {
            "Origin": os.environ["APP_ORIGIN"],
            "X-Organization": org,
            "Upload-Offset": str(offset),
            "Upload-Checksum": checksum,
            "X-CSRF-Token": user.client.get(prefix + "/auth/csrf").json()["token"],
        }
        return user.client.patch(url, content=blob, headers=headers)

    assert send(0, data[:23], "bad").status_code == 422
    assert send(0, data[:23], sha(data[:23])).status_code == 200
    assert send(0, data[:23], sha(data[:23])).status_code == 409
    assert user.client.head(url, headers={"X-Organization": org}).headers["upload-offset"] == "23"
    assert user.call(dest, payload, 201)["received"] == 23
    assert send(23, data[23:], sha(data[23:])).status_code == 200
    complete = "/uploads/" + up["id"] + "/complete"
    item = user.call(complete, {})
    assert item == user.call(complete, {})
    stream = prefix + "/media/" + item["id"] + "/stream"
    r = user.client.get(stream, headers={"Range": "bytes=3-13", "X-Organization": org})
    assert r.status_code == 206 and r.content == data[3:14]
    assert user.call("/usage") == dict(buildings=1, members=1, bytes=len(data))
    from cota.worker import once, database, Queue

    endpoint = "/visits/" + visit["id"]

    def enqueue():
        return user.call(
            endpoint + "/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "quality01"}
        )

    job = enqueue()
    assert enqueue() == job
    path = "/jobs/" + job["job_id"]
    assert user.call(path + "/cancel", {})["state"] == "cancelled"
    user.call(path + "/retry", {}, 202)
    assert once(Queue(database(True)))
    assert user.call(path)["state"] == "completed"
    assert len(user.call(endpoint + "/quality")) == 1
    assert user.call(endpoint + "/coverage")[0]["expected_area"] is None
    response = user.client.get(
        prefix + path + "/events", headers={"X-Organization": org, "Last-Event-ID": "3"}
    )
    assert response.text.count("data:") == 1 and "completed" in response.text
    mark = dict(media_id=item["id"], pts=0, box=[4, 5, 12, 10], label="Indicio manual")
    user.call(endpoint + "/annotations", dict(mark, pts=9), 422)
    user.call(endpoint + "/annotations", mark, 201)
    user.company("Otra")
    user.call(path, status=404)
    user.call(endpoint + "/annotations", status=404)
    assert user.client.get(stream, headers={"X-Organization": user.org}).status_code == 404
    assert user.client.head(url, headers={"X-Organization": user.org}).status_code == 404
