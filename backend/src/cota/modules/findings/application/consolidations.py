from cota.modules.inspections.public import access
from cota.modules.tenancy.public import authorize
from cota.shared.ports import require

from ..domain.consolidations import complete_groups, merge, split


class Consolidations:
    def __init__(self, db, roles):
        access(roles)
        self.db, self.roles = db, roles

    def _visit(self, id, lock=False):
        visit = self.db.one("visits", id=id, lock=lock)
        require(visit, 404, "Inspección no encontrada.")
        return visit

    def _annotations(self, id):
        return {str(row["id"]): row for row in self.db.all("annotations", visit_id=id, limit=None)}

    def _view(self, id, state, annotations):
        media = {row["id"]: row for row in self.db.all("media", visit_id=id, limit=None)}
        quality = {}
        for row in self.db.all("quality", visit_id=id, limit=None):
            quality.setdefault(row["media_id"], row["result"])
        groups = complete_groups(state["groups"] if state else {}, annotations)
        output = []
        for group_id, members in groups.items():
            evidences = []
            for annotation_id in members:
                mark = annotations[annotation_id]
                source = media[mark["media_id"]]
                result = quality[source["id"]]
                numerator, denominator = result["time_base"]
                seconds = (mark["pts"] - result["frames"][0]["pts"]) * numerator / denominator
                evidences.append(
                    dict(
                        **mark,
                        origin="model_confirmed" if mark.get("analysis_origin") else "manual",
                        sector_id=source["sector_id"],
                        media_name=source["name"],
                        media_sha256=source["sha256"],
                        media_mime=source["mime"],
                        time_base=result["time_base"],
                        image_size=[result["width"], result["height"]],
                        seconds=seconds,
                    )
                )
            output.append({"id": group_id, "evidences": evidences})
        return {
            "version": state["version"] if state else 1,
            "can_undo": bool(state and state["head_id"]),
            "groups": output,
        }

    def get(self, id):
        self._visit(id)
        state = self.db.one("consolidations", visit_id=id)
        return self._view(id, state, self._annotations(id))

    def history(self, id):
        self._visit(id)
        return sorted(
            self.db.all("consolidation_events", visit_id=id, limit=None),
            key=lambda event: event["revision"],
            reverse=True,
        )

    def edit(self, id, version, change):
        authorize(self.roles, "inspector")
        visit = self._visit(id, lock=True)
        require(
            visit["state"] not in ("approved", "partial", "archived"),
            409,
            "Reabre la inspección para cambiar su consolidación.",
        )
        state = self.db.one("consolidations", visit_id=id)
        require(
            version == (state["version"] if state else 1),
            412,
            "Hay una versión más reciente. Actualiza antes de guardar.",
        )
        annotations = self._annotations(id)
        before = state["groups"] if state else {}
        head = state["head_id"] if state else None
        groups = complete_groups(before, annotations)
        action = change.action
        undone = None
        if action == "merge":
            after = merge(groups, [str(x) for x in change.group_ids])
        elif action == "split":
            after = split(groups, str(change.group_id), [str(x) for x in change.annotation_ids])
        else:
            require(head, 409, "No hay una operación para deshacer.")
            undone = self.db.one("consolidation_events", id=head, visit_id=id)
            after = undone["before_groups"]
        # Only the visit row is locked, serializing edits even before a grouping exists.
        event = self.db.insert(
            "consolidation_events",
            visit_id=id,
            author=self.db.actor,
            action=action,
            reason=change.reason,
            revision=version + 1,
            before_groups=before,
            after_groups=after,
            previous_id=head,
            undoes_id=undone["id"] if undone else None,
        )
        new_head = undone["previous_id"] if undone else event["id"]
        if state is None:
            state = self.db.insert("consolidations", visit_id=id)
        state = self.db.update("consolidations", state["id"], groups=after, head_id=new_head)
        self.db.update("visits", id)
        self.db.audit("consolidation." + action, event["id"])
        return self._view(id, state, annotations)
