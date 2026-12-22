from uuid import uuid4

from cota.shared.ports import require


def complete_groups(stored, annotation_ids):
    """Untouched annotations form individual, provisional cases."""
    assigned = {annotation for members in stored.values() for annotation in members}
    return {
        **stored,
        **{annotation: [annotation] for annotation in annotation_ids if annotation not in assigned},
    }


def merge(groups, ids):
    require(len(ids) >= 2 and len(set(ids)) == len(ids), 422, "Selecciona dos o más casos distintos.")
    require(all(id in groups for id in ids), 404, "Caso fuera de la inspección.")
    result = dict(groups)
    members = [annotation for id in ids for annotation in result.pop(id)]
    result[ids[0]] = members
    return result


def split(groups, id, selected):
    require(id in groups, 404, "Caso fuera de la inspección.")
    members = groups[id]
    require(
        0 < len(selected) < len(members)
        and len(set(selected)) == len(selected)
        and set(selected) <= set(members),
        422,
        "Selecciona una parte de las evidencias del caso.",
    )
    return {
        **groups,
        id: [annotation for annotation in members if annotation not in selected],
        str(uuid4()): [annotation for annotation in members if annotation in selected],
    }
