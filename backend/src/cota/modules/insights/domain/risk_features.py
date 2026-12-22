"""Variables del pronóstico. El entrenamiento y la API construyen las filas aquí."""

from math import nan

CLASSES = ("safe", "swarmp", "unsafe")
MATERIALS = {
    "masonry": "Ladrillo o bloque (mampostería)",
    "natural_stone": "Piedra natural",
    "terra_cotta": "Terracota",
    "cast_stone": "Piedra artificial",
    "concrete": "Hormigón",
    "stucco": "Revoque o estuco",
    "metal": "Metal",
    "glass": "Vidrio",
    "other": "Otro",
}
HISTORY = "previous_result"


def names(with_history):
    base = ["building_age", "floors", *(f"material_{key}" for key in MATERIALS)]
    return [HISTORY, *base] if with_history else base


def row(with_history, *, previous_result, year_built, floors, materials, reference_year):
    """Una fila numérica. Lo desconocido queda como NaN, nunca como cero."""
    age = reference_year - year_built if year_built and year_built <= reference_year else nan
    chosen = set(materials or ())
    values = [age, floors or nan, *((key in chosen) if chosen else nan for key in MATERIALS)]
    if with_history:
        values.insert(0, CLASSES.index(previous_result) if previous_result in CLASSES else nan)
    return [float(value) for value in values]
