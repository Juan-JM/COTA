def basis(comparable_visits, limitations, later_visits):
    if comparable_visits >= 3:
        return "series"
    if comparable_visits == 2:
        return "two_comparable"
    if limitations or later_visits:
        return "insufficient"
    return "single"


def next_review(state, priority, status):
    if state == "closed":
        return "Conservar el cierre verificado y revisar si reaparece la señal."
    if priority in ("high", "urgent"):
        return "Priorizar la revisión profesional según la prioridad asignada."
    if status == "insufficient":
        return "Obtener otra vista de la zona con suficiente detalle y visibilidad."
    if status == "single":
        return "Programar otra visita comparable para observar cambios."
    return "Continuar el seguimiento visual y comprobar el resultado de la intervención."
