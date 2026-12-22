from cota.shared.ports import require


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _intersects(a, b, c, d):
    def on_segment(p, q, r):
        return all(min(p[i], r[i]) <= q[i] <= max(p[i], r[i]) for i in range(2))

    ab_c, ab_d, cd_a, cd_b = _cross(a, b, c), _cross(a, b, d), _cross(c, d, a), _cross(c, d, b)
    return (
        ab_c * ab_d < 0
        and cd_a * cd_b < 0
        or ab_c == 0
        and on_segment(a, c, b)
        or ab_d == 0
        and on_segment(a, d, b)
        or cd_a == 0
        and on_segment(c, a, d)
        or cd_b == 0
        and on_segment(c, b, d)
    )


def validate_contour(points, width, height):
    require(
        3 <= len(points) <= 128 and len(set(points)) == len(points),
        422,
        "El contorno requiere entre 3 y 128 vértices distintos.",
    )
    require(
        all(0 <= x <= width and 0 <= y <= height for x, y in points),
        422,
        "El contorno queda fuera del original.",
    )
    edges = list(zip(points, points[1:] + points[:1], strict=True))
    require(
        sum(a[0] * b[1] - a[1] * b[0] for a, b in edges) != 0, 422, "El contorno no delimita una región."
    )
    for i, (a, b) in enumerate(edges):
        for j in range(i + 2, len(edges)):
            if i == 0 and j == len(edges) - 1:
                continue
            c, d = edges[j]
            require(not _intersects(a, b, c, d), 422, "El contorno se cruza consigo mismo.")
    return [list(point) for point in points]
