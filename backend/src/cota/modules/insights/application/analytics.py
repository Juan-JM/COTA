"""Datos agregados para los gráficos de Panel y Tendencias, en una sola lectura de la base."""

import json
from datetime import timedelta

from cota.shared.ports import require

from ..domain.recommendations import level
from ..domain.risk_features import CLASSES, row
from .dashboard import Dashboard
from .risk import FIELDS, MODEL, bundle

# Días hasta la inspección sugerida según el nivel. Mismos plazos que las recomendaciones.
REVIEW_DAYS = {"high": 90, "medium": 365, "low": 730}


def estimate(profile, year):
    """Probabilidades de un edificio, o None si faltan los datos o el modelo."""
    loaded = bundle()
    if loaded is None or not any(profile.get(key) for key in FIELDS):
        return None
    history = bool(profile.get("previous_result"))
    part = loaded["with_history" if history else "without_history"]
    values = row(history, reference_year=year, **{key: profile.get(key) for key in FIELDS})
    probabilities = part["model"].predict_proba([values])[0]
    return {
        "probabilities": {name: float(p) for name, p in zip(CLASSES, probabilities)},
        "level": level(float(probabilities[2]), part["unsafe_base_rate"]),
        "used_history": history,
    }


def model_report():
    """Métricas medidas al entrenar, para mostrarlas sin recalcular nada."""
    path = MODEL.with_name("metrics.json")
    if not path.is_file():
        return None
    saved = json.loads(path.read_text("utf-8"))
    history, blind = saved["with_history"], saved["without_history"]
    return {
        "test_rows": history["test_rows"],
        "train_rows": history["train_rows"],
        "test_cycle": saved["test_cycle"],
        "methods": [
            {
                "name": key,
                "with_history": history[key]["accuracy"],
                "without_history": blind[key]["accuracy"] if key in blind else None,
            }
            for key in ("model", "logistic", "majority", "same_as_before")
        ],
        "calibration": history["unsafe_calibration"],
        "importance": history["importance"],
    }


class Analytics:
    def __init__(self, db, roles):
        self.db, self.roles = db, roles

    def get(self, building):
        data = Dashboard(self.db, self.roles)
        require(
            not building or any(b["id"] == building for b in data.buildings), 404, "Edificio no encontrado."
        )
        buildings = [
            b for b in data.buildings if not b["archived"] and (not building or b["id"] == building)
        ]
        ids = {b["id"] for b in buildings}
        visits = {
            v["id"]: v
            for v in data.visits
            if v["building_id"] in ids
            and (
                not data.media[v["id"]]
                or any(str(m["id"]) not in data.synthetic_media for m in data.media[v["id"]])
            )
        }
        latest = {}
        for approval in sorted(data.approvals, key=lambda item: item["revision"]):
            if approval["visit_id"] in visits and approval["action"] in ("approved", "partial"):
                latest[approval["visit_id"]] = approval
        clusters, eligible, roots = data.case_clusters(visits, latest, data.now, False)
        states = {}
        for _, key, _, state in eligible:
            states.setdefault(roots[key], []).append(state)
        cases = []
        for key, cluster in clusters.items():
            _, visit, case = max(cluster, key=lambda item: item[1]["captured_at"])
            closed = states.get(key) and all(state == "closed" for state in states[key])
            cases.append(
                {
                    "building_id": visit["building_id"],
                    "date": latest.get(visit["id"], {}).get("created_at", visit["captured_at"]),
                    "classification": case["review"]["classification"],
                    "priority": case["review"]["priority"],
                    "open": not closed,
                }
            )
        today = data.now.astimezone(data.zone).date()
        orders = [o for o in data.orders if o["visit_id"] in visits]
        profiles = {p["building_id"]: p for p in self.db.all("facade_profiles", limit=None)}
        rows = []
        for item in buildings:
            profile = profiles.get(item["id"], {})
            forecast = estimate(profile, today.year)
            own = [v for v in visits.values() if v["building_id"] == item["id"]]
            open_cases = [c for c in cases if c["building_id"] == item["id"] and c["open"]]
            last = max((v["captured_at"] for v in own), default=None)
            start = last.astimezone(data.zone).date() if last else today
            rows.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "year_built": profile.get("year_built"),
                    "floors": profile.get("floors"),
                    "materials": profile.get("materials") or [],
                    "visits": len(own),
                    "last_visit": last,
                    "open_cases": len(open_cases),
                    "priority_cases": sum(c["priority"] in ("high", "urgent") for c in open_cases),
                    "forecast": forecast,
                    "next_review_on": start + timedelta(days=REVIEW_DAYS[forecast["level"]])
                    if forecast
                    else None,
                }
            )
        names = {b["id"]: b["name"] for b in buildings}
        events = [{"kind": "visit", "date": v["captured_at"]} for v in visits.values()]
        events += [{"kind": "finding", "date": c["date"]} for c in cases]
        events += [{"kind": "order", "date": o["created_at"]} for o in orders]
        order_ids = {o["id"] for o in orders}
        events += [
            {"kind": "intervention", "date": i["created_at"]}
            for i in data.interventions
            if i["order_id"] in order_ids
        ]
        return {
            "today": today,
            "buildings": rows,
            "events": events,
            "cases": [
                {key: c[key] for key in ("classification", "priority", "open")} for c in cases
            ],
            "orders": [
                {
                    "id": o["id"],
                    "state": o["state"],
                    "due_on": o["due_on"],
                    "building": names[visits[o["visit_id"]]["building_id"]],
                }
                for o in orders
            ],
            "visit_states": [v["state"] for v in visits.values()],
            "model": model_report(),
        }
