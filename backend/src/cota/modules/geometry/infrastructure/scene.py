"""Poses, nube y superficie opcional de un plano del sector declarado."""

import hashlib, struct, json, subprocess
import numpy as np
import pycolmap as col
from .colmap_runner import reconstruct
from .dense import enrich


def export_points(rec, path, *, points=None):
    cloud = list(rec.points3D.values() if points is None else points)
    xyz = np.array([p.xyz for p in cloud], dtype="<f4")
    colors = np.array([p.color for p in cloud], dtype=np.uint8)
    if not len(xyz) or not np.isfinite(xyz).all():
        raise ValueError("Nube vacía")
    # Rotación de 180 grados en X para el visor. El archivo de poses no cambia de base.
    xyz[:, 1:] *= -1
    colors = np.column_stack([colors, np.full(len(colors), 255, dtype=np.uint8)])
    data = xyz.tobytes() + colors.tobytes()
    doc = {
        "asset": {"version": "2.0", "generator": "COTA"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "COLOR_0": 1}, "mode": 0}]}],
        "buffers": [{"byteLength": len(data)}],
        "bufferViews": [
            {"buffer": 0, "byteLength": xyz.nbytes, "target": 34962},
            {"buffer": 0, "byteOffset": xyz.nbytes, "byteLength": colors.nbytes, "target": 34962},
        ],
        "accessors": [
            dict(
                bufferView=0,
                componentType=5126,
                count=len(xyz),
                type="VEC3",
                min=xyz.min(0).tolist(),
                max=xyz.max(0).tolist(),
            ),
            dict(bufferView=1, componentType=5121, count=len(xyz), type="VEC4", normalized=True),
        ],
    }
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    path.write_bytes(
        struct.pack("<4sIIII", b"glTF", 2, 28 + len(header) + len(data), len(header), 0x4E4F534A)
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )
    return dict(
        bytes=path.stat().st_size,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        center=np.median(xyz, axis=0).tolist(),
        radius=float(np.percentile(np.linalg.norm(xyz - np.median(xyz, axis=0), axis=1), 70)),
    )


def build(path, folder, quality, shot, tick, sector_id):
    frames = [f for f in quality["frames"] if f["shot"] == shot and f["reason"] == "usable"]
    if len(frames) < 8:
        return dict(state="unavailable", reason="Pocos cuadros nítidos en este plano.")
    picks = [frames[k] for k in np.linspace(0, len(frames) - 1, min(24, len(frames)), dtype=int)]
    images = folder / "frames"
    images.mkdir(parents=True)
    indices = "+".join(f"eq(n\\,{f['ordinal']})" for f in picks)
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-threads",
            "4",
            "-i",
            str(path),
            "-an",
            "-vf",
            "select=" + indices,
            "-fps_mode",
            "passthrough",
            "-q:v",
            "2",
            str(images / "%05d.jpg"),
        ],
        check=True,
        timeout=600,
    )
    names = sorted(images.glob("*.jpg"))
    if len(names) != len(picks):
        raise ValueError("Los tiempos no coinciden")
    times = {file.name: f["pts"] for file, f in zip(names, picks, strict=True)}
    tick()
    try:
        summary = reconstruct(folder)
    except (RuntimeError, ValueError):
        return dict(
            state="unavailable",
            reason="No se recuperaron vistas compatibles. Revisa el solape y el movimiento de cámara.",
        )
    rec = col.Reconstruction(folder / "sparse" / str(summary["model"]))
    if rec.num_reg_images() < 4 or rec.num_points3D() < 30 or rec.compute_mean_reprojection_error() > 4:
        return dict(state="unavailable", reason="Geometría insuficiente o inestable.")
    poses = {
        im.name: dict(
            pts=times[im.name],
            world_to_camera=im.cam_from_world().matrix().tolist(),
            model=im.camera.model.name,
            params=im.camera.params.tolist(),
        )
        for im in rec.images.values()
    }
    result = dict(
        **summary,
        poses=poses,
        artifact=export_points(rec, folder / "sparse.glb"),
        time_base=quality["time_base"],
        state="sparse",
        axes=[1, -1, -1],
        dense=False,
        sector_id=str(sector_id) if sector_id else None,
        unregistered=[dict(image=name, pts=pts) for name, pts in times.items() if name not in poses],
        scale_verified=False,
        reason="Solo geometría dispersa. MVS con CUDA no está configurado en este perfil.",
    )
    tick()
    enrich(folder, result, tick)
    (folder / "manifest.json").write_text(json.dumps(result, indent=2))
    return result
