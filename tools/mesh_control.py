"""Intersección de un rayo con una malla para los controles de fachada."""

import numpy as np


def first_hit(triangles, origin, direction):
    """Devuelve el punto positivo más cercano, sin descartar caras invertidas."""
    origin = np.asarray(origin, dtype=float)
    direction = np.asarray(direction, dtype=float)
    closest = np.inf
    # Möller–Trumbore en bloques para limitar la memoria en mallas grandes.
    for start in range(0, len(triangles), 65536):
        block = np.asarray(triangles[start:start + 65536], dtype=float)
        a, b, c = block.transpose(1, 0, 2)
        e1, e2 = b - a, c - a
        h = np.cross(direction, e2)
        det = np.einsum("ij,ij->i", e1, h)
        valid = np.abs(det) > 1e-12
        inv = np.divide(1., det, out=np.zeros_like(det), where=valid)
        s = origin - a
        u = inv * np.einsum("ij,ij->i", s, h)
        q = np.cross(s, e1)
        v = inv * (q @ direction)
        t = inv * np.einsum("ij,ij->i", e2, q)
        hit = valid & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9)
        closest = min(closest, np.min(t[hit], initial=np.inf))
    return origin + direction * closest if np.isfinite(closest) else None
