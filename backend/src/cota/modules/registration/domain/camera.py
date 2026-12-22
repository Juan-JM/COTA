"""Triangulación DLT con observación independiente en píxeles originales."""

import numpy as np


def triangulate(rays, matrices):
    rows = []
    for (x, y), p in zip(rays, matrices, strict=True):
        rows.extend((x * p[2] - p[0], y * p[2] - p[1]))
    _, singular, v = np.linalg.svd(rows)
    if singular[-2] < 1e-7 or abs(v[-1, 3]) < 1e-8:
        return None
    point = v[-1] / v[-1, 3]
    if any((p @ point)[2] <= 0 for p in matrices):
        return None
    return point


def verify(views, pixels):
    mats = [v.cam_from_world().matrix() for v in views]
    rays = [v.camera.cam_from_img(np.array(uv, dtype=float)) for v, uv in zip(views, pixels, strict=True)]
    if any(r is None for r in rays):
        return {"state": "unresolved"}
    point = triangulate(rays[:2], mats[:2])
    if point is None:
        return {"state": "unresolved"}
    errors = []
    for v, p, uv in zip(views, mats, pixels, strict=True):
        if (p @ point)[2] <= 0:
            return {"state": "unresolved"}
        xy = v.camera.img_from_cam(p @ point)
        if xy is None or not (0 <= xy[0] < v.camera.width and 0 <= xy[1] < v.camera.height):
            return {"state": "unresolved"}
        errors.append(float(np.linalg.norm(xy - uv)))
    return {
        "state": "consistent" if max(errors) < 0.01 * views[2].camera.width else "unresolved",
        "xyz": point[:3].tolist(),
        "residual_px": errors,
    }
