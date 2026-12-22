from collections import defaultdict

from cota.shared.ports import require

from ..domain.trends import basis, next_review
from .dashboard import Dashboard


def case_point(visit, case):
    return {
        "visit_id": str(visit["id"]),
        "captured_at": visit["captured_at"],
        "scope": visit["scope"],
        "label": case["evidences"][0]["label"],
        "outcome": "initial",
        "uncertainty": "Sin comparación anterior.",
        "sources": len(case["evidences"]),
    }


class Trends:
    def __init__(self, db, roles):
        self.model = Dashboard(db, roles)

    def get(self, building, sector, priority, include_synthetic):
        data = self.model
        require(
            not building or any(b["id"] == building for b in data.buildings), 404, "Edificio no encontrado."
        )
        require(
            not sector
            or any(
                s["id"] == sector and (not building or s["building_id"] == building) for s in data.sectors
            ),
            404,
            "Sector no encontrado.",
        )
        visits = {
            v["id"]: v
            for v in data.visits
            if (not building or v["building_id"] == building)
            and (not sector or sector in data.visit_sectors[v["id"]])
            and (
                include_synthetic
                or any(str(m["id"]) not in data.synthetic_media for m in data.media[v["id"]])
            )
        }
        latest = {}
        for approval in sorted(data.approvals, key=lambda row: row["revision"]):
            if approval["visit_id"] in visits and approval["action"] in ("approved", "partial"):
                latest[approval["visit_id"]] = approval
        clusters, orders, roots = data.case_clusters(visits, latest, data.now, include_synthetic)
        order_groups = defaultdict(list)
        for order, key, _, state in orders:
            order_groups[roots[key]].append((order, state))
        building_names = {row["id"]: row["name"] for row in data.buildings}
        results = []
        for key, cases in clusters.items():
            sorted_cases = sorted(cases, key=lambda item: item[1]["captured_at"])
            _, initial_visit, initial_case = sorted_cases[0]
            _, _last_visit, last_case = sorted_cases[-1]
            if not data._match_case(
                last_case, {"classification": None, "priority": priority, "sector": sector}
            ):
                continue
            linked_orders = order_groups[key]
            ids = {row["id"] for row, _ in linked_orders}
            points = {str(initial_visit["id"]): case_point(initial_visit, initial_case)}
            limited = []
            checks = sorted(
                [
                    event
                    for event in data.verifications
                    if event["order_id"] in ids and data.include_verification(event, include_synthetic)
                ],
                key=lambda event: event["created_at"],
            )
            for check in checks:
                after_visit = visits.get(check["after_visit_id"])
                if not after_visit:
                    continue
                after = check["evidence"].get("after")
                point = {
                    "visit_id": str(after_visit["id"]),
                    "captured_at": after_visit["captured_at"],
                    "scope": after_visit["scope"],
                    "label": after["label"] if after else "Sin original de la zona",
                    "outcome": check["outcome"],
                    "uncertainty": check["uncertainty"],
                    "visibility": check["visibility"],
                    "sources": 1 if after else 0,
                }
                if check["visibility"] == "matched":
                    points[point["visit_id"]] = point
                else:
                    limited.append(point)
            ordered_points = sorted(points.values(), key=lambda item: item["captured_at"])
            later_visits = sum(
                1
                for visit in visits.values()
                if visit["id"] in latest
                and visit["building_id"] == initial_visit["building_id"]
                and visit["captured_at"] > initial_visit["captured_at"]
            )
            status = basis(len(points), len(limited), later_visits)
            open_orders = [order for order, state in linked_orders if state != "closed"]
            state = "closed" if linked_orders and not open_orders else "open"
            human_priority = last_case["review"]["priority"]
            results.append(
                {
                    "id": f"{key[0]}/{key[1]}",
                    "label": last_case["evidences"][0]["label"],
                    "building_id": initial_visit["building_id"],
                    "building": building_names[initial_visit["building_id"]],
                    "priority": human_priority,
                    "state": state,
                    "basis": status,
                    "points": ordered_points,
                    "limitations": limited,
                    "comparable_visits": len(points),
                    "next_review": next_review(state, human_priority, status),
                    "order_due_on": min((order["due_on"] for order in open_orders), default=None),
                }
            )
        priorities = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
        results.sort(
            key=lambda row: (
                row["state"] == "closed",
                priorities[row["priority"]],
                row["building"],
                row["label"],
            )
        )
        return {
            "series": results,
            "buildings": [{"id": row["id"], "name": row["name"]} for row in data.buildings],
            "sectors": [
                {"id": row["id"], "building_id": row["building_id"], "name": row["name"]}
                for row in data.sectors
            ],
            "method": "Registro descriptivo de originales y comparaciones visuales verificadas. No existe escala física ni pronóstico validado.",
            "updated_at": data.now,
            "include_synthetic": include_synthetic,
        }
