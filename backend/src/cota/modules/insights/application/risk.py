"""Pronóstico del estado general de la fachada en su próxima inspección."""

from functools import lru_cache
from pathlib import Path

from cota.modules.tenancy.public import authorize
from cota.shared.ports import current, require

from ..domain.recommendations import level, recommend
from ..domain.risk_features import CLASSES, row
from .trends import Trends

MODEL = Path(__file__).resolve().parents[6] / "ml/risk/model.joblib"
FIELDS = ("year_built", "floors", "materials", "previous_result")
LIMITS = [
    "Estima el estado general del edificio. No predice el crecimiento de un daño ni una fecha de fallo.",
    "Se entrenó con edificios de Nueva York sujetos a inspección obligatoria. No está validado en Bolivia.",
    "Los ciclos de inspección de esos datos duran unos 5 años.",
    "La equivalencia entre su última revisión y las clases de Nueva York no está validada.",
    "Las marcas detectadas en las fotos no entran en el modelo.",
    "Su acierto es bajo. La decisión es del inspector.",
]


@lru_cache(maxsize=1)
def bundle():
    """Carga el modelo una vez. Solo se lee el archivo que genera ml/risk/train.py."""
    if not MODEL.is_file():
        return None
    import joblib
    import sklearn

    loaded = joblib.load(MODEL)
    return loaded if loaded["sklearn"] == sklearn.__version__ else None


class Risk:
    def __init__(self, db, roles):
        self.db, self.roles = db, roles

    def building(self, id, lock=False):
        item = self.db.one("buildings", id=id, lock=lock)
        require(item, 404, "Edificio no encontrado.")
        return item

    def profile(self, id):
        self.building(id)
        saved = self.db.one("facade_profiles", building_id=id)
        if not saved:
            return dict(year_built=None, floors=None, materials=[], previous_result=None, version=0)
        return {key: saved[key] for key in (*FIELDS, "version")}

    def save(self, id, data):
        authorize(self.roles, "owner", "admin", "analyst")
        require(not self.building(id, True)["archived"], 409, "El edificio está archivado.")
        saved = self.db.one("facade_profiles", building_id=id, lock=True)
        version = data.pop("version")
        if saved:
            current(saved, version)
            self.db.update("facade_profiles", saved["id"], **data, updated_by=self.db.actor)
        else:
            require(version == 0, 412, "Hay una versión más reciente. Actualiza antes de guardar.")
            self.db.insert("facade_profiles", building_id=id, **data, updated_by=self.db.actor)
        self.db.audit("facade_profile.saved", id)
        return self.profile(id)

    def forecast(self, id):
        profile = self.profile(id)
        result = {"profile": profile, "limits": LIMITS, "forecast": None}
        result["missing"] = [key for key in FIELDS if not profile[key]]
        if len(result["missing"]) == len(FIELDS):
            result["unavailable"] = "Completa al menos un dato de la fachada en la ficha del inmueble."
            return result
        loaded = bundle()
        if loaded is None:
            result["unavailable"] = "El modelo no está instalado o no coincide con la versión de la librería."
            return result
        history = bool(profile["previous_result"])
        part = loaded["with_history" if history else "without_history"]
        year = Trends(self.db, self.roles)
        values = row(
            history, reference_year=year.model.now.year, **{key: profile[key] for key in FIELDS}
        )
        probabilities = part["model"].predict_proba([values])[0]
        risk = level(float(probabilities[2]), part["unsafe_base_rate"])
        series = [s for s in year.get(id, None, None, False)["series"] if s["state"] == "open"]
        priority = sum(s["priority"] in ("high", "urgent") for s in series)
        result["forecast"] = {
            "probabilities": {name: float(p) for name, p in zip(CLASSES, probabilities)},
            "level": risk,
            "unsafe_base_rate": part["unsafe_base_rate"],
            "used_history": history,
            "model_version": loaded["version"],
            "open_cases": len(series),
            "priority_cases": priority,
            "recommendations": recommend(risk, profile, priority, len(series)),
        }
        return result
