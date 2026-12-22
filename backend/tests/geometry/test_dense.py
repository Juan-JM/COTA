"""Datos sintéticos para validar exportación y recuperación, sin necesitar CUDA."""

import json
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from tools.mesh_control import first_hit

from cota.modules.geometry.infrastructure import dense, surface


def test_control_ray_near_surface_and_gap():
    wall = np.array([[0, 0, 3], [1, 0, 3], [0, 1, 3]], dtype=float)
    obstacle = wall - [0, 0, 2]
    tri = np.stack([wall, obstacle])
    eye = np.array([0.2, 0.2, 0.0])
    assert np.allclose(first_hit(tri, eye, np.array([0, 0, 1])), [0.2, 0.2, 1])
    assert first_hit(tri, eye, np.array([0, 0, -1])) is None
    assert first_hit(tri, eye, np.array([1, 0, 1])) is None


def example(folder, face="3 0 1 2 6 0 0 1 0 0 1"):
    (folder / "mesh.ply").write_text(f"""ply
format ascii 1.0
comment TextureFile texture.png
element vertex 3
property float x
property float y
property float z
element face 2
property list uchar int vertex_indices
property list uchar float texcoord
end_header
0 0 1
1 0 1
0 1 1
{face}
3 1 2 0 6 0 0 0 0 0 0
""")
    (folder / "texture.png").write_bytes(cv2.imencode(".png", np.zeros((2, 2, 3), np.uint8))[1].tobytes())


def test_surface_keeps_holes_coordinates_and_atlas(tmp_path):
    example(tmp_path)
    out = tmp_path / "test.glb"
    report = surface.export_mesh(tmp_path, out)
    blob = out.read_bytes()
    assert report["faces"] == report["untextured_faces"] == 1
    magic, version, size, length = struct.unpack_from("<4sIII", blob)
    assert (magic, version, size) == (b"glTF", 2, len(blob))
    doc = json.loads(blob[20 : 20 + length])
    data = blob[28 + length :]
    assert doc["accessors"][0]["count"] == 3
    assert struct.unpack_from("<9f", data) == (0, 0, -1, 1, 0, -1, 0, -1, -1)
    assert struct.unpack_from("<6f", data, 36) == (0, 1, 1, 1, 0, 0)
    assert data[doc["bufferViews"][2]["byteOffset"] :].startswith((tmp_path / "texture.png").read_bytes())


@pytest.mark.parametrize(
    "face", ["3 0 1 3 6 0 0 1 0 0 1", "3 0 1 2 6 nan 0 1 0 0 1", "3 0 1 2 6 0 0 0 0 0 0"]
)
def test_invalid_mesh(tmp_path, face):
    example(tmp_path, face)
    with pytest.raises(ValueError):
        surface.export_mesh(tmp_path, tmp_path / "test.glb")


def test_absent_binary_preserves_cloud(tmp_path, monkeypatch):
    result = {"state": "sparse", "model": 0, "artifact": {"sha256": "sample"}}
    monkeypatch.setenv("COTA_COLMAP_CUDA", str(tmp_path / "absent"))
    dense.enrich(tmp_path, result, lambda: None)
    assert result["failed_stage"] == "config" and result["state"] == "sparse"
    assert result["artifact"]["sha256"] == "sample"


def test_cancel_before_start(tmp_path, monkeypatch):
    def cancel():
        raise InterruptedError()

    monkeypatch.setenv("COTA_COLMAP_CUDA", sys.executable)
    with pytest.raises(InterruptedError):
        dense.enrich(tmp_path, {"model": 0}, cancel)


def test_partial_result_after_failure(tmp_path, monkeypatch):
    def run(exe, stage, options, folder, tick):
        if stage == "stereo_fusion":
            Path(options["output_path"]).write_bytes(b"ply\nelement vertex 12\nend_header\n")
        if stage == "delaunay_mesher":
            raise RuntimeError("synthetic")

    monkeypatch.setattr(dense, "execute", run)
    monkeypatch.setenv("COTA_COLMAP_CUDA", sys.executable)
    result = {"model": 0, "state": "sparse"}
    dense.enrich(tmp_path, result, lambda: None)
    assert result["state"] == "sparse" and result["dense_points"] == 12
    assert result["failed_stage"] == "delaunay_mesher" and "mesh" not in result
