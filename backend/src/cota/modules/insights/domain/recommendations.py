"""Reglas visibles que convierten un pronóstico en qué revisar y cuándo. No son una norma."""

CHECKS = {
    "masonry": "juntas, piezas flojas, fisuras y parapetos",
    "natural_stone": "piezas sueltas, anclajes y juntas",
    "terra_cotta": "piezas rotas o sueltas y sus anclajes",
    "cast_stone": "piezas sueltas, anclajes y juntas",
    "concrete": "fisuras, desprendimientos y acero expuesto",
    "stucco": "abombamientos, fisuras y desprendimiento del revoque",
    "metal": "corrosión y fijaciones",
    "glass": "vidrios fisurados, sellos y fijaciones",
}


def level(probability, base_rate):
    """Compara la probabilidad de 'Insegura' con la frecuencia del conjunto de entrenamiento."""
    if probability >= base_rate * 1.5:
        return "high"
    if probability <= base_rate * 0.67:
        return "low"
    return "medium"


def recommend(risk, profile, priority_cases, open_cases):
    """Lista ordenada de acciones; cada una dice por qué aparece."""
    result = []

    def add(action, reason, when):
        result.append({"action": action, "reason": reason, "when": when})

    previous = profile.get("previous_result")
    if previous == "unsafe":
        add(
            "Comprobar con un profesional que las condiciones peligrosas se corrigieron y proteger el paso.",
            "Se declaró que la última revisión encontró peligro.",
            "Cuanto antes",
        )
    elif previous == "swarmp":
        add(
            "Verificar que las reparaciones pendientes se ejecutaron.",
            "Se declaró que la última revisión pidió reparaciones.",
            "En la próxima visita",
        )
    if priority_cases:
        add(
            f"Revisar en campo los hallazgos de prioridad alta o urgente ({priority_cases}).",
            "Son casos confirmados y abiertos en COTA.",
            "Cuanto antes",
        )
    elif open_cases:
        add(
            f"Dar seguimiento a los hallazgos abiertos ({open_cases}).",
            "Son casos confirmados y abiertos en COTA.",
            "En la próxima visita",
        )
    when = {"high": "Dentro de 3 meses", "medium": "Dentro de 12 meses", "low": "Dentro de 24 meses"}[risk]
    add(
        "Programar una inspección exterior completa.",
        {
            "high": "La probabilidad estimada de 'Insegura' supera en 50 % o más la frecuencia de referencia.",
            "medium": "La probabilidad estimada de 'Insegura' está cerca de la frecuencia de referencia.",
            "low": "La probabilidad estimada de 'Insegura' es menor que la frecuencia de referencia.",
        }[risk],
        when,
    )
    checks = [f"{CHECKS[key]}" for key in profile.get("materials") or () if key in CHECKS]
    if checks:
        add(
            "Revisar " + "; ".join(dict.fromkeys(checks)) + ".",
            "Puntos habituales según el material declarado.",
            "Durante la inspección",
        )
    if not previous:
        add(
            "Documentar el estado actual como línea base.",
            "Sin revisión previa el pronóstico es mucho menos informativo.",
            "En la próxima visita",
        )
    return result
