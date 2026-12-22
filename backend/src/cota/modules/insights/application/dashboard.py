from collections import defaultdict
from datetime import datetime, time, timedelta
from unicodedata import normalize
from zoneinfo import ZoneInfo

from cota.modules.identity.public import now
from cota.modules.inspections.public import usage
from cota.modules.tenancy.public import PLANS
from cota.shared.ports import require


def synthetic(source):
    text = "".join(c for c in normalize("NFKD", source.casefold()) if ord(c) < 128).strip()
    return text.startswith(
        ("prueba sintetica", "fixture sintetico", "evidencia sintetica", "synthetic fixture")
    )


def metric(rows, denominator=None):
    return {"value": len(rows), "numerator": len(rows), "denominator": denominator, "rows": rows}


class Dashboard:
    def __init__(self, db, roles):
        self.db, self.roles = db, set(roles)
        self.org = db.one("organizations", id=db.org)
        self.zone = ZoneInfo(self.org["timezone"])
        self.now = now()
        self.buildings = db.all("buildings", limit=None)
        self.sectors = db.all("sectors", limit=None)
        self.visits = db.all("visits", limit=None)
        self.visit_sectors = defaultdict(set)
        for row in db.all("visit_sectors", limit=None):
            self.visit_sectors[row["visit_id"]].add(row["sector_id"])
        self.media = defaultdict(list)
        uploads = {row["id"]: row for row in db.all("uploads", limit=None)}
        self.synthetic_media = set()
        for row in db.all("media", limit=None):
            self.media[row["visit_id"]].append(row)
            if synthetic(uploads[row["upload_id"]]["source"]):
                self.synthetic_media.add(str(row["id"]))
        self.quality = {}
        for row in db.all("quality", limit=None):
            self.quality.setdefault(row["media_id"], row["result"])
        self.approvals = db.all("visit_approvals", limit=None)
        self.approval_by_id = {row["id"]: row for row in self.approvals}
        self.orders = db.all("work_orders", limit=None)
        self.interventions = db.all("interventions", limit=None)
        synthetic_uploads = {
            row["id"] for row in db.all("order_uploads", limit=None) if synthetic(row["source"])
        }
        self.synthetic_interventions = {
            row["id"] for row in self.interventions if row["upload_id"] in synthetic_uploads
        }
        self.verifications = db.all("order_verifications", limit=None)
        self.audit = db.all("audit", limit=None)

    def _local_day(self, day):
        return datetime.combine(day, time.min, self.zone)

    def get(self, building, sector, start, end, classification, priority, include_synthetic):
        today = self.now.astimezone(self.zone).date()
        start, end = start or today - timedelta(days=29), end or today
        require(start <= end, 422, "La fecha inicial debe preceder a la final.")
        require(
            not building or any(b["id"] == building for b in self.buildings), 404, "Edificio no encontrado."
        )
        require(
            not sector
            or any(
                s["id"] == sector and (not building or s["building_id"] == building) for s in self.sectors
            ),
            404,
            "Sector fuera del edificio.",
        )
        scoped_buildings = {b["id"] for b in self.buildings if not building or b["id"] == building}
        if sector:
            scoped_buildings &= {s["building_id"] for s in self.sectors if s["id"] == sector}
        scoped_visits = {
            v["id"]: v
            for v in self.visits
            if v["building_id"] in scoped_buildings
            and (not sector or sector in self.visit_sectors[v["id"]])
            and (
                include_synthetic
                or not self.media[v["id"]]
                or any(str(m["id"]) not in self.synthetic_media for m in self.media[v["id"]])
            )
        }
        first, cutoff = self._local_day(start), min(self._local_day(end + timedelta(days=1)), self.now)
        previous_start = self._local_day(start - (end - start + timedelta(days=1)))
        filters = {
            "classification": classification,
            "priority": priority,
            "sector": sector,
            "include_synthetic": include_synthetic,
        }
        metrics, history = self._rollup(scoped_buildings, scoped_visits, first, cutoff, filters)
        preceding, _ = self._rollup(
            scoped_buildings, scoped_visits, previous_start, min(first, self.now), filters
        )
        for name, value in metrics.items():
            prior = preceding[name]["value"]
            value["previous"] = prior
            value["delta"] = (
                value["value"] - prior if value["value"] is not None and prior is not None else None
            )
        plan = PLANS[self.org["plan"]]
        consumption = [
            {
                "label": "Edificios",
                "used": sum(not b["archived"] for b in self.buildings),
                "limit": plan[1],
            },
            {"label": "Miembros", "used": self.db.count("memberships", active=True), "limit": plan[2]},
            {"label": "Almacenamiento (GB)", "used": usage(self.db) / 1e9, "limit": plan[3]},
        ]
        return {
            "filters": {
                "building_id": building,
                "sector_id": sector,
                "from_date": start,
                "to_date": end,
                "classification": classification,
                "priority": priority,
                "include_synthetic": include_synthetic,
            },
            "timezone": self.org["timezone"],
            "updated_at": self.now,
            "cutoff": cutoff,
            "metrics": metrics,
            "history": history,
            "consumption": consumption,
            "plan_name": plan[0],
            "options": {
                "buildings": [
                    {"id": b["id"], "name": b["name"], "archived": b["archived"]} for b in self.buildings
                ],
                "sectors": [
                    {"id": s["id"], "building_id": s["building_id"], "name": s["name"]}
                    for s in self.sectors
                ],
            },
        }

    def _case_visible(self, case, filters):
        if not case["review"] or case["review"]["decision"] != "confirmed":
            return False
        return filters["include_synthetic"] or not any(
            str(m["media_id"]) in self.synthetic_media for m in case["evidences"]
        )

    def _match_case(self, case, filters):
        return (
            (not filters["classification"] or case["review"]["classification"] == filters["classification"])
            and (not filters["priority"] or case["review"]["priority"] == filters["priority"])
            and (
                not filters["sector"]
                or any(str(m["sector_id"]) == str(filters["sector"]) for m in case["evidences"])
            )
        )

    def include_intervention(self, row, include_synthetic):
        return include_synthetic or row["id"] not in self.synthetic_interventions

    def include_verification(self, row, include_synthetic):
        if include_synthetic:
            return True
        if row["intervention_id"] in self.synthetic_interventions:
            return False
        before, after = row["evidence"]["before"], row["evidence"].get("after")
        if str(before["media_id"]) in self.synthetic_media or (
            after and str(after["media_id"]) in self.synthetic_media
        ):
            return False
        return any(str(m["id"]) not in self.synthetic_media for m in self.media[row["after_visit_id"]])

    def _order_state(self, order, cutoff, include_synthetic):
        if cutoff == self.now and include_synthetic:
            return order["state"]
        events = [
            (row["created_at"], "submitted")
            for row in self.interventions
            if row["order_id"] == order["id"]
            and row["created_at"] < cutoff
            and self.include_intervention(row, include_synthetic)
        ]
        events.extend(
            (row["created_at"], "closed" if row["action"] == "close" else "reopened")
            for row in self.verifications
            if row["order_id"] == order["id"]
            and row["created_at"] < cutoff
            and row["action"] != "record"
            and self.include_verification(row, include_synthetic)
        )
        return max(events, default=(order["created_at"], "assigned"))[1]

    def case_clusters(self, visits, latest, cutoff, include_synthetic):
        candidates = {}
        for id, approval in latest.items():
            for case in approval["snapshot"]["groups"]:
                if self._case_visible(case, {"include_synthetic": include_synthetic}):
                    candidates[(str(id), case["id"])] = (visits[id], case)
        eligible_orders = []
        for order in self.orders:
            if order["visit_id"] not in visits or order["created_at"] >= cutoff:
                continue
            approval = self.approval_by_id[order["approval_id"]]
            for case in approval["snapshot"]["groups"]:
                # La orden del informe (sin caso propio) cubre todos los confirmados.
                wanted = (
                    case["id"] == str(order["group_id"])
                    if order["group_id"]
                    else bool(case["review"]) and case["review"]["decision"] == "confirmed"
                )
                if not wanted or not self._case_visible(case, {"include_synthetic": include_synthetic}):
                    continue
                key = (str(order["visit_id"]), case["id"])
                candidates.setdefault(key, (visits[order["visit_id"]], case))
                eligible_orders.append(
                    (order, key, case, self._order_state(order, cutoff, include_synthetic))
                )
        # Match only explicit comparable persistent/recurring evidence recorded by the inspector.
        parent = {key: key for key in candidates}

        def root(key):
            while parent[key] != key:
                key = parent[key]
            return key

        order_keys = {order["id"]: key for order, key, _, _ in eligible_orders}
        for event in self.verifications:
            after = event["evidence"].get("after")
            before_key = order_keys.get(event["order_id"])
            after_key = (str(event["after_visit_id"]), after["group_id"]) if after else None
            if (
                event["created_at"] < cutoff
                and self.include_verification(event, include_synthetic)
                and event["visibility"] == "matched"
                and event["outcome"] != "resolved"
                and after
                and after["decision"] == "confirmed"
                and before_key in parent
                and after_key in parent
            ):
                parent[root(after_key)] = root(before_key)
        clusters = defaultdict(list)
        for key, value in candidates.items():
            clusters[root(key)].append((key, *value))
        return clusters, eligible_orders, {key: root(key) for key in parent}

    def _rollup(self, building_ids, visits, first, cutoff, filters):
        building_names = {b["id"]: b["name"] for b in self.buildings}
        changes = {
            row["resource"]
            for row in self.audit
            if row["action"] == "building.changed" and row["created_at"] >= cutoff
        }
        known = [
            b
            for b in self.buildings
            if b["id"] in building_ids and b["created_at"] < cutoff and str(b["id"]) not in changes
        ]
        building_history_missing = sum(
            b["id"] in building_ids and b["created_at"] < cutoff and str(b["id"]) in changes
            for b in self.buildings
        )
        active = [
            {"id": b["id"], "label": b["name"], "building": b["name"], "kind": "building"}
            for b in known
            if not b["archived"]
        ]
        published = [
            a
            for a in self.approvals
            if a["visit_id"] in visits
            and a["action"] in ("approved", "partial")
            and a["created_at"] < cutoff
        ]
        latest, interval = {}, {}
        for approval in sorted(published, key=lambda row: row["revision"]):
            latest[approval["visit_id"]] = approval
            if approval["created_at"] >= first:
                interval[approval["visit_id"]] = approval
        reviewed = [
            {
                "id": id,
                "label": visits[id]["scope"],
                "building": building_names[visits[id]["building_id"]],
                "kind": "visit",
                "state": a["action"],
                "when": a["created_at"],
            }
            for id, a in interval.items()
        ]

        clusters, eligible_orders, roots = self.case_clusters(
            visits, latest, cutoff, filters["include_synthetic"]
        )
        order_states = defaultdict(list)
        for order, key, _, state in eligible_orders:
            order_states[roots[key]].append(state)
        open_cases, confirmed = [], []
        for key, cluster in clusters.items():
            _, visit, case = max(cluster, key=lambda item: item[1]["captured_at"])
            if not self._match_case(case, filters):
                continue
            row = {
                "id": case["id"],
                "visit_id": visit["id"],
                "label": case["evidences"][0]["label"],
                "kind": "case",
                "building": building_names[visit["building_id"]],
                "priority": case["review"]["priority"],
                "classification": case["review"]["classification"],
                "state": "closed"
                if order_states[key] and all(s == "closed" for s in order_states[key])
                else "open",
            }
            confirmed.append(row)
            if row["state"] == "open":
                open_cases.append(row)
        urgent = [row for row in open_cases if row["priority"] in ("high", "urgent")]

        overdue, known_orders, recurring, followed, activity = [], [], [], [], list(reviewed)
        assignment_history_missing = 0
        assignment_changes = {
            row["resource"]
            for row in self.audit
            if row["action"] == "order.reassigned" and row["created_at"] >= cutoff
        }
        for order, key, case, state in eligible_orders:
            if not self._match_case(case, filters):
                continue
            row = {
                "id": order["id"],
                "label": case["evidences"][0]["label"],
                "building": building_names[visits[order["visit_id"]]["building_id"]],
                "kind": "order",
                "state": state,
                "due_on": order["due_on"],
                "mine": order["assignee_id"] == self.db.actor,
            }
            if state != "closed" and str(order["id"]) not in assignment_changes:
                known_orders.append(row)
                if order["due_on"] < cutoff.astimezone(self.zone).date():
                    overdue.append(row)
            elif state != "closed":
                assignment_history_missing += 1
            checks = sorted(
                [
                    e
                    for e in self.verifications
                    if e["order_id"] == order["id"]
                    and e["created_at"] < cutoff
                    and self.include_verification(e, filters["include_synthetic"])
                ],
                key=lambda e: e["revision"],
            )
            closed_once, comparable, recurred = False, False, False
            for check in checks:
                if closed_once and check["visibility"] == "matched":
                    comparable = True
                    recurred = recurred or check["action"] == "reopen"
                closed_once = closed_once or check["action"] == "close"
                if check["created_at"] >= first:
                    activity.append({**row, "state": check["action"], "when": check["created_at"]})
            if comparable:
                followed.append(row)
                if recurred:
                    recurring.append(row)
            if order["created_at"] >= first:
                activity.append({**row, "state": "assigned", "when": order["created_at"]})
            activity.extend(
                {**row, "state": "submitted", "when": item["created_at"]}
                for item in self.interventions
                if item["order_id"] == order["id"]
                and first <= item["created_at"] < cutoff
                and self.include_intervention(item, filters["include_synthetic"])
            )

        latest_sector = {}
        for id, a in interval.items():
            for coverage in a["snapshot"]["sectors"]:
                sid = coverage["sector_id"]
                if filters["sector"] and sid != str(filters["sector"]):
                    continue
                prior = latest_sector.get(sid)
                if not prior or visits[id]["captured_at"] > visits[prior]["captured_at"]:
                    latest_sector[sid] = id
        coverage_rows = []
        sector_names = {str(s["id"]): s["name"] for s in self.sectors}
        for sid, id in latest_sector.items():
            files = [
                m
                for m in self.media[id]
                if str(m["sector_id"]) == sid
                and (filters["include_synthetic"] or str(m["id"]) not in self.synthetic_media)
            ]
            coverage_rows.append(
                {
                    "id": sid,
                    "visit_id": id,
                    "label": sector_names.get(sid, sid),
                    "kind": "coverage",
                    "building": building_names[visits[id]["building_id"]],
                    "files": len(files),
                    "usable_frames": sum(self.quality.get(m["id"], {}).get("usable", 0) for m in files),
                }
            )
        return {
            "buildings": {**metric(active, len(known)), "missing_history": building_history_missing},
            "reviewed": metric(reviewed, sum(v["created_at"] < cutoff for v in visits.values())),
            "open": metric(open_cases, len(confirmed)),
            "urgent": metric(urgent, len(open_cases)),
            "coverage": {"value": None, "numerator": None, "denominator": None, "rows": coverage_rows},
            "overdue": {
                **metric(overdue, len(known_orders)),
                "missing_history": assignment_history_missing,
            },
            "recurrence": {
                "value": len(recurring) / len(followed) if followed else None,
                "numerator": len(recurring),
                "denominator": len(followed),
                "rows": recurring,
            },
        }, sorted(activity, key=lambda row: row["when"], reverse=True)
