from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

from ..infrastructure.text_providers import InvalidOutput, ProviderUnavailable, selection
from .service import digest

DECISIONS = {"confirmed": "confirmado", "discarded": "descartado", "needs_evidence": "requiere evidencia"}
CLASSES = {"crack": "fisura", "stain": "mancha", "surface_loss": "pérdida superficial", "mold": "moho", "paint": "pintura", "glass": "vidrio o ventana dañada", "corrosion": "corrosión", "loose": "elemento suelto o roto", "vegetation": "vegetación", "other": "otra"}
PRIORITIES = {"low": "baja", "medium": "media", "high": "alta", "urgent": "urgente"}
OUTCOMES = {
    "not_comparable": "no comparable",
    "improved": "mejoró",
    "unchanged": "sin cambios",
    "worsened": "empeoró",
    "resolved": "resuelto",
    "recurrence": "reincidencia",
}


def facts(snapshot):
    """Build local paragraphs and a separate anonymous description of their types."""
    approval = snapshot["approval"]
    data = approval["snapshot"]
    paragraphs, catalog = [], []

    def add(code, sentence, sources):
        sources = sorted({str(source) for source in sources if source})
        paragraphs.append({"text": sentence, "source_ids": sources})
        catalog.append({"id": len(catalog) + 1, "code": code, "source_count": len(sources)})

    state = "aprobada" if approval["action"] == "approved" else "cerrada parcialmente"
    add(
        "visit_approved" if approval["action"] == "approved" else "visit_partial",
        f"La inspección quedó {state} y contiene {len(data['groups'])} casos.",
        [approval["id"]],
    )
    for sector in data["sectors"]:
        name = snapshot["sectors"].get(sector["sector_id"], sector["sector_id"])
        add(
            "sector_covered" if sector["usable_frames"] > 0 else "sector_uncovered",
            f"El sector {name} registra {sector['files']} archivos y {sector['usable_frames']} imágenes utilizables.",
            [approval["id"], sector["sector_id"]],
        )
    for case in data["groups"]:
        review = case.get("review") or {}
        decision = review.get("decision")
        classification = CLASSES.get(review.get("classification"))
        priority = PRIORITIES.get(review.get("priority"))
        sources = [mark["id"] for mark in case["evidences"]]
        sentence = f"El caso {case['id']} está {DECISIONS.get(decision, 'pendiente de revisión')}."
        if classification:
            sentence += f" Clasificación registrada: {classification}."
        if priority:
            sentence += f" Prioridad registrada: {priority}."
        add(
            "case_" + (decision if decision in DECISIONS else "pending"),
            sentence,
            sources + [review.get("id"), approval["id"]],
        )
    for verification in snapshot.get("verifications", []):
        event = verification["event"]
        outcome = event["outcome"]
        before_after = event.get("evidence", {})
        sources = [event["id"]]
        for key in ("before", "after"):
            if before_after.get(key):
                sources.append(before_after[key].get("id"))
        add(
            "verification_" + (outcome if outcome in OUTCOMES else "unknown"),
            f"La verificación {event['id']} registró el resultado {OUTCOMES.get(outcome, 'sin clasificar')}.",
            sources,
        )
    pending = data["pending"]
    add(
        "pending",
        f"Quedaron {len(pending['cases'])} casos, {len(pending['sectors'])} sectores y "
        f"{len(pending['notes'])} notas pendientes registrados en el cierre.",
        [approval["id"]],
    )
    add(
        "limits",
        snapshot.get("limits", "Registro visual 2D, sin medición métrica verificada."),
        [approval["id"]],
    )
    return paragraphs, catalog


def order_paragraphs(paragraphs, result):
    if not isinstance(result, dict) or set(result) != {"ids"}:
        raise InvalidOutput()
    ids = result["ids"]
    if (
        not isinstance(ids, list)
        or any(type(item) is not int for item in ids)
        or sorted(ids) != list(range(1, len(paragraphs) + 1))
    ):
        raise InvalidOutput()
    return [paragraphs[index - 1] for index in ids]


class TextDrafts:
    def __init__(self, db, roles):
        self.db, self.roles = db, roles

    def report(self, id):
        report = self.db.one("reports", id=id)
        require(
            report and (report["state"] == "published" or "inspector" in self.roles),
            404,
            "Informe no encontrado.",
        )
        return report

    def preferences(self, lock=False):
        org = self.db.one("organizations", id=self.db.org, lock=lock)
        require(org, 404, "Empresa no encontrada.")
        return {
            "local_enabled": org["local_text_enabled"],
            "api_enabled": org["api_text_enabled"],
            "version": org["version"],
        }

    def update_preferences(self, version, values):
        authorize(self.roles, "owner", "admin")
        current(self.preferences(lock=True), version)
        self.db.update(
            "organizations",
            self.db.org,
            **{key.replace("_enabled", "_text_enabled"): value for key, value in values.items()},
        )
        self.db.audit("report.text_preferences", self.db.org)
        return self.preferences()

    def history(self, id):
        self.report(id)
        return self.db.all("text_drafts", report_id=id, limit=None)

    def create(self, id, provider):
        authorize(self.roles, "inspector")
        report = self.report(id)
        require(
            digest(report["snapshot"]) == report["snapshot_digest"],
            409,
            "El informe no coincide con su huella.",
        )
        paragraphs, catalog = facts(report["snapshot"])
        fallback, used = None, "template"
        if provider != "template":
            if not self.preferences()[provider + "_enabled"]:
                fallback = "provider_disabled"
            else:
                try:
                    paragraphs = order_paragraphs(paragraphs, selection(provider, catalog))
                    used = provider
                except ProviderUnavailable:
                    fallback = "provider_unavailable"
                except InvalidOutput:
                    fallback = "invalid_output"
        row = self.db.insert(
            "text_drafts",
            report_id=id,
            author=self.db.actor,
            provider_requested=provider,
            provider_used=used,
            fallback_reason=fallback,
            input_digest=digest(
                {"snapshot": report["snapshot_digest"], "catalog": catalog, "template_version": 1}
            ),
            content={"paragraphs": paragraphs},
            source_ids=sorted({source for item in paragraphs for source in item["source_ids"]}),
        )
        self.db.audit("report.text_draft", row["id"])
        return row
