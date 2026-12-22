"""Una observación manual no implica aprobación de un hallazgo."""

from cota.shared.ports import require


def validate_region(box, width, height):
    x, y, w, h = box
    require(
        min(x, y) >= 0 and min(w, h) > 0 and x + w <= width and y + h <= height,
        422,
        "La marca queda fuera del cuadro.",
    )
    return list(box)
