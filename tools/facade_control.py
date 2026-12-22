"""Comprueba reproyección de la malla con tres fotos ajenas a su ajuste."""

import json
import sys
from pathlib import Path

import numpy as np
import pycolmap
from cota.modules.geometry.infrastructure.surface import read_surface
from facade_lab import basis, in_perimeter
from mesh_control import first_hit


def measure(folder, version=1, *, mesh_path=None, vertices=None):
    rec = pycolmap.Reconstruction(folder / "sparse/0")
    localized = pycolmap.Reconstruction(folder / "review")
    reserved = (folder / "review.txt").read_text().splitlines()
    crop = json.loads(
        (
            folder / ("crop.json" if version == 1 else f"crop-v{version}.json")
        ).read_text()
    )
    model = folder / ("facade" if version == 1 else f"facade-v{version}")
    if vertices is None:
        vertices, _, _ = read_surface(mesh_path or model / "texture/mesh.ply")
    triangles = (vertices * [1, -1, -1]).reshape(-1, 3, 3)
    frame = np.array(crop["basis"]) if "basis" in crop else basis(rec)
    points = rec.points3D
    summary = {}
    for name in reserved:
        image = localized.find_image_with_name(name)
        to_camera = image.cam_from_world().matrix()
        candidates = [
            (p, points[p.point3D_id])
            for p in image.points2D
            if p.has_point3D() and p.point3D_id in points
        ]
        if not candidates:
            summary[name] = {"sampled": 0, "reprojected": 0}
            continue
        mask = in_perimeter(
            np.array([pt.xyz for _, pt in candidates]) @ frame,
            np.array(crop["footprint"]),
            crop["heights"],
        )
        candidates = [
            entry for entry, keep in zip(candidates, mask, strict=True) if keep
        ]
        candidates.sort(key=lambda entry: tuple(entry[0].xy))
        sampled = [
            candidates[i]
            for i in np.linspace(
                0, len(candidates) - 1, min(60, len(candidates)), dtype=int
            )
        ]
        errors = []
        for observation, pt in sampled:
            eligible = [e for e in pt.track.elements if e.image_id in rec.images]
            source = max(
                eligible,
                key=lambda e: np.linalg.norm(
                    rec.images[e.image_id].projection_center()
                    - image.projection_center()
                ),
            )
            view = rec.images[source.image_id]
            uv = view.points2D[source.point2D_idx].xy
            ray = view.camera.cam_from_img(uv)
            if ray is None:
                continue
            rot = view.cam_from_world().rotation.matrix()
            hit = first_hit(
                triangles, view.projection_center(), rot.T @ np.r_[ray, 1.0]
            )
            if hit is None:
                continue
            local = to_camera @ np.r_[hit, 1]
            if local[2] > 0:
                target = image.camera.img_from_cam(local)
                errors.append(float(np.linalg.norm(target - observation.xy)))
        summary[name] = {
            "sampled": len(sampled),
            "reprojected": len(errors),
            "median_px": float(np.median(errors)) if errors else None,
            "p90_px": float(np.percentile(errors, 90)) if errors else None,
        }
    return summary


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    version = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    model = folder / ("facade" if version == 1 else f"facade-v{version}")
    report = json.dumps(measure(folder, version), indent=2)
    (model / "control.json").write_text(report, encoding="utf-8")
    print(report)
