import numpy as np

from tools.facade_fusion import SurfaceCoverage, retain_base, split_triangles


def test_replace_only_matching_surface():
    detail = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], dtype=np.float32)
    distant = detail + [3, 0, 0]
    base = np.concatenate([detail, distant]).astype(np.float32)
    kept, uv, removed = retain_base(base, base[:, :, :2], SurfaceCoverage(detail))
    np.testing.assert_allclose(kept, distant)
    np.testing.assert_allclose(uv, distant[:, :, :2])
    assert removed == 1


def test_subdivision_does_not_create_surface_outside_triangle():
    triangle = np.array([[[0, 0, 1], [1, 0, 1], [0, 1, 1]]], dtype=np.float32)
    parts = split_triangles(triangle)
    assert len(parts) == 4
    np.testing.assert_allclose(parts[:, :, 2], 1)
    assert (parts[:, :, :2] >= 0).all() and (parts[:, :, :2].sum(axis=2) <= 1).all()
    areas = np.linalg.norm(np.cross(parts[:, 1] - parts[:, 0], parts[:, 2] - parts[:, 0]), axis=1) / 2
    np.testing.assert_allclose(areas.sum(), 0.5)
