"""Recorrido con segmentación controlada y datos sintéticos, en base aislada."""

import base64
import hashlib
import os
import subprocess
from types import SimpleNamespace

import cv2
import numpy as np

from cota.api import prefix
from cota.worker import Queue, database, once


def test_video_keyframes_and_camera_motion():
    from ml.inference.camera import Camera
    from ml.inference.preview import follow, link, proposals

    wall = cv2.GaussianBlur(np.random.default_rng(42).integers(0, 256, (240, 900), dtype=np.uint8), (5, 5), 0)
    camera = Camera(320, 240)
    for n in range(60):
        camera.add(wall[:, n * 8 : n * 8 + 320])
    frames = [{"pts": n, "sharpness": 10, "reason": "usable"} for n in range(60)]
    # La cámara recorre varias zonas: se analiza más de un cuadro, pero no todos.
    keys = camera.keyframes(frames)
    assert 2 <= len(keys) <= 8
    x, y, w, h = camera.warp([200, 50, 40, 40], 0, 10)
    assert abs(x - 120) <= 2 and abs(y - 50) <= 2 and abs(w - 40) <= 2
    assert camera.warp([200, 50, 40, 40], 0, 59) is None
    patch = base64.b64encode(cv2.imencode(".png", np.full((40, 40), 255, np.uint8))[1]).decode()
    groups = link(camera, [(0, "crack", [200, 50, 40, 40], patch, {}), (10, "crack", [121, 50, 40, 40], patch, {})])
    assert len(groups) == 1
    wide = base64.b64encode(cv2.imencode(".png", np.full((40, 90), 255, np.uint8))[1]).decode()
    two = link(camera, [(0, "paint", [200, 50, 40, 40], patch, {}), (10, "paint", [120, 50, 90, 40], wide, {})])
    assert len(two) == 2 and two[1]["seen"][0][1][0] >= 158
    seen = [s["pts"] for s in follow(camera, groups[0], frames)]
    assert 0 in seen and 20 in seen and 59 not in seen
    prob = np.zeros((100, 100), np.float32)
    prob[:, 40:43] = 0.91
    assert list(proposals(prob, 0.65, "crack"))[0][0] == (40, 0, 3, 100)
    assert not list(proposals(prob, 0.65, "stain"))


def test_private_candidates_and_track(user, tmp_path, monkeypatch):
    from ml.inference import tiled

    from cota.modules.learning.presentation import routes as learning
    from cota.modules.vision.application import processing, service

    monkeypatch.setattr(learning, "DATA", tmp_path)
    monkeypatch.setattr(service, "DATA", tmp_path)
    user.company()
    assert user.call("/models/available") == []
    building = user.call("/buildings", {"name": "Control", "code": "ML", "kind": "Edificio"}, 201)
    sector = user.call(
        f"/buildings/{building['id']}/sectors", {"name": "Muro", "code": "M", "kind": "Sector"}, 201
    )
    visit = user.call(
        "/visits",
        {
            "building_id": building["id"],
            "sector_ids": [sector["id"]],
            "scope": "Control sintético HU15-16",
            "captured_at": "2026-12-18T12:00:00Z",
        },
        201,
    )
    path = f"/visits/{visit['id']}"
    rng = np.random.default_rng(5)
    texture = rng.integers(45, 220, (120, 160, 3), dtype=np.uint8)
    texture[35:85, 68:82] = 0
    for n in range(8):
        frame = cv2.warpAffine(
            texture, np.float32([[1, 0, n], [0, 1, 0]]), (160, 120), borderMode=cv2.BORDER_REFLECT
        )
        if n >= 5:
            frame[:] = 255
        cv2.imwrite(str(tmp_path / f"{n:03}.png"), frame)
    video = tmp_path / "synthetic.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-framerate",
            "10",
            "-i",
            str(tmp_path / "%03d.png"),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
    )
    blob = video.read_bytes()
    upload = user.call(
        path + "/uploads",
        {
            "name": video.name,
            "source": "Prueba sintética",
            "attribution": "COTA",
            "license": "Interna",
            "size": len(blob),
            "sha256": hashlib.sha256(blob).hexdigest(),
            "sector_id": sector["id"],
        },
        201,
    )
    route = f"/uploads/{upload['id']}"
    response = user.client.patch(
        prefix + route,
        content=blob,
        headers={
            "Origin": os.environ["APP_ORIGIN"],
            "X-Organization": user.org,
            "X-CSRF-Token": user.client.get(prefix + "/auth/csrf").json()["token"],
            "Upload-Offset": "0",
            "Upload-Checksum": hashlib.sha256(blob).hexdigest(),
            "Content-Type": "application/offset+octet-stream",
        },
    )
    assert response.status_code == 200
    media = user.call(route + "/complete", {}, 200)
    queue = Queue(database(worker=True))
    user.call(path + "/jobs", {"tasks": ["quality"]}, 202, **{"Idempotency-Key": "quality"})
    assert once(queue)
    quality = user.call(path + "/quality")[0]["result"]
    pts = next(row["pts"] for row in quality["frames"] if row["reason"] == "usable")
    body = {"media_id": media["id"], "task": "fcd", "version": "pilot01", "pts": pts}
    user.call(path + "/analyses", body, 409, **{"Idempotency-Key": "blocked"})
    assert user.call(path + "/observations") == []

    # Solo en este test: sustituir la publicación y la red por un control de máscara conocido.
    spec = SimpleNamespace(
        task="fcd",
        version="synthetic-control",
        digest="a" * 64,
        experimental=False,
        labels=(1,),
        names=("crack",),
        thresholds=(0.5,),
    )
    monkeypatch.setattr(service, "published", lambda *args: spec)
    monkeypatch.setattr(processing, "published", lambda *args: spec)
    monkeypatch.setattr(tiled, "load", lambda *args: None)
    monkeypatch.setattr(
        tiled, "probabilities", lambda model, frame, *args: (frame.mean(2) < 25)[None].astype(np.float32)
    )
    body["version"] = spec.version
    run = user.call(path + "/analyses", body, 202, **{"Idempotency-Key": "segment"})
    assert user.call(path + "/analyses", body, 202, **{"Idempotency-Key": "segment"})["id"] == run["id"]
    assert once(queue)
    run_path = f"/analyses/{run['id']}"
    result = user.call(run_path)
    assert result["state"] == "completed"
    output = result["result"]["outputs"][0]
    assert output["regions"]
    component = max(output["regions"], key=lambda row: row["area_pixels"])["component"]
    mask_path = run_path + f"/masks/{output['mask_id']}"
    mask = user.client.get(prefix + mask_path, headers={"X-Organization": user.org})
    assert mask.status_code == 200 and mask.headers["cache-control"] == "private, no-store"
    assert hashlib.sha256(mask.content).hexdigest() == output["mask_sha256"]
    assert not user.call(path + "/annotations")

    tracked = user.call(
        run_path + "/tracks",
        {"label": "crack", "component": component, "count": 4},
        202,
        **{"Idempotency-Key": "track"},
    )
    assert once(queue)
    trace = user.call(f"/tracks/{tracked['id']}/samples")
    assert trace["state"] == "completed"
    samples = trace["result"]["evidence"]
    assert len(samples) == 4 and trace["result"]["last_valid_pts"] == samples[-1]["pts"]
    assert samples[0]["origin"] == "initial_candidate" and samples[-1]["origin"] == "redetected"
    cut = user.call(
        run_path + "/tracks",
        {"label": "crack", "component": component, "count": 8},
        202,
        **{"Idempotency-Key": "cut"},
    )
    assert once(queue)
    stopped = user.call(f"/tracks/{cut['id']}/samples")["result"]
    assert stopped["reason"] == "scene_cut" and len(stopped["evidence"]) == 5
    assert stopped["last_valid_pts"] < stopped["attempted_pts"]

    details = {"label": "crack", "component": component, "description": "Fisura sintética revisada"}
    mark = user.call(run_path + "/confirm", details, 201)
    motion_path = f"/annotations/{mark['id']}/motion"
    reference_path = f"/media/{mark['media_id']}/reference-layer"
    assert user.call(reference_path) is None
    motion = user.call(motion_path)
    assert motion["reason"] == "scene_cut"
    assert len(motion["samples"]) == 5
    assert motion["samples"][0]["box"] == mark["box"]
    assert motion["samples"][-1]["box"][0] == mark["box"][0] + 4
    assert motion["last_valid_pts"] == motion["samples"][-1]["pts"]
    assert user.call(run_path + "/confirm", details, 201)["id"] == mark["id"]
    evidence = user.call(path + "/consolidation")["groups"][0]["evidences"][0]
    assert (
        evidence["origin"] == "model_confirmed"
        and evidence["analysis_origin"]["model_version"] == spec.version
    )
    user.company("Otra empresa")
    user.call(motion_path, status=404)
    user.call(path + "/quality", status=404)
    user.call(reference_path, status=404)
    user.call(path + "/observations", status=404)
    user.call(run_path, status=404)
    user.call(mask_path, status=404)
    user.call(f"/tracks/{tracked['id']}/samples", status=404)
