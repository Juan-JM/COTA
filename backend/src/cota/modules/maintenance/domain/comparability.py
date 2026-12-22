from cota.shared.ports import require


def validate_comparison(before, after, visibility, outcome, action, order_state):
    """Evidence is reviewed by a person; no metric scale is inferred from image coordinates."""
    if visibility == "matched":
        require(
            after and before["sector_id"] and before["sector_id"] == after["sector_id"],
            422,
            "Selecciona evidencia posterior del mismo sector.",
        )
        require(
            before["quality"] == after["quality"] == "usable",
            422,
            "Las dos regiones necesitan capturas aptas para una comparación visual.",
        )
        require(
            outcome != "not_comparable",
            422,
            "Indica el cambio observado o explica por qué no es comparable.",
        )
        if action == "close":
            require(
                order_state == "submitted" and outcome == "resolved" and after["decision"] == "discarded",
                422,
                "Para cerrar se requiere una intervención pendiente y evidencia de resolución.",
            )
        if action == "reopen":
            require(
                order_state in ("submitted", "closed")
                and after["decision"] == "confirmed"
                and outcome in ("improved", "unchanged", "worsened", "recurrence"),
                422,
                "Para reabrir se requiere evidenciar persistencia o reaparición de la señal.",
            )
    else:
        require(
            outcome == "not_comparable" and action == "record",
            422,
            "Una comparación no concluyente solo registra la limitación; conserva el estado de la orden.",
        )
        if visibility == "occluded":
            require(after, 422, "Selecciona el original que documenta la oclusión.")
