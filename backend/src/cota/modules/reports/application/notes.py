"""Análisis del informe: borrador de la IA que el inspector corrige y completa."""

from uuid import UUID

from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

from ..domain.guidance import GUIDANCE
from ..infrastructure import writer
from ..infrastructure.text_providers import InvalidOutput, ProviderUnavailable
from .service import Reports

SEVERITY = {"low": "leve", "medium": "moderado", "high": "grave", "urgent": "urgente"}
EMPTY = {"summary": "", "actions": [], "observations": "", "model": "", "version": 0}


class ReportNotes(Reports):
    def _current(self, visit_id, lock=False):
        approval = self.latest(self.visit(visit_id, lock=lock))
        return approval, self.db.one("report_notes", approval_id=approval["id"])

    def get(self, visit_id):
        return self._current(visit_id)[1] or EMPTY

    def _facts(self, approval):
        facts = {}
        for case in approval["snapshot"].get("groups", []):
            review = case.get("review") or {}
            if review.get("decision") != "confirmed":
                continue
            name, _, advice = GUIDANCE.get(review["classification"], GUIDANCE["other"])
            item = facts.setdefault(name, {"tipo": name, "cantidad": 0, "gravedad": {}, "guia": advice})
            item["cantidad"] += 1
            level = SEVERITY.get(review["priority"], "moderado")
            item["gravedad"][level] = item["gravedad"].get(level, 0) + 1
        return list(facts.values())

    def _save(self, visit_id, approval, row, values):
        if row:
            return self.db.update("report_notes", row["id"], author=self.db.actor, **values)
        return self.db.insert(
            "report_notes", visit_id=visit_id, approval_id=approval["id"], author=self.db.actor, **values
        )

    def generate(self, visit_id):
        authorize(self.roles, "inspector")
        approval, row = self._current(visit_id, lock=True)
        facts = self._facts(approval)
        require(facts, 409, "No hay hallazgos confirmados que analizar.")
        building = self.db.one("buildings", id=UUID(approval["snapshot"]["visit"]["building_id"]))
        context = f"Inmueble: {building['name']}. {approval['snapshot']['visit']['scope']}."
        try:
            summary, actions = writer.write(context, facts, row["observations"] if row else "")
        except ProviderUnavailable:
            require(False, 503, "La IA local no responde. Abre LM Studio, inicia su servidor y vuelve a probar.")
        except InvalidOutput:
            require(False, 502, "La IA devolvió un texto incompleto. Vuelve a generarlo.")
        saved = self._save(
            visit_id, approval, row, {"summary": summary, "actions": actions, "model": writer.model_name()}
        )
        self.db.audit("report.analysis.generated", saved["id"])
        return saved

    def edit(self, visit_id, version, body):
        authorize(self.roles, "inspector")
        approval, row = self._current(visit_id, lock=True)
        if row:
            current(row, version)
        saved = self._save(visit_id, approval, row, body)
        self.db.audit("report.analysis.edited", saved["id"])
        return saved
