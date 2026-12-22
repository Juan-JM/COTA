"""Casos sintéticos para la auditoría independiente del piloto."""

import pytest
from ml.evaluation.audit_pilot import check_metrics, reserve


def sample():
    rows = [
        {
            "image": name,
            "image_sha256": name,
            "split": name,
            "group": name,
            "size": [4, 2],
            "classes": {"4": 2},
        }
        for name in ("train", "valid", "test")
    ]
    return {"rows": rows, "counts": {r["split"]: 1 for r in rows}, "license": "synthetic", "url": "fixture"}


def test_group_leak():
    data = sample()
    data["rows"][0]["group"] = "test"
    with pytest.raises(ValueError, match="Cruce"):
        reserve(data)


@pytest.mark.parametrize("broken", [None, "threshold", "support", "recall", "duplicate"])
def test_metrics(broken):
    counts = {"true_positive": 1, "predicted_pixels": 2, "positive_pixels": 2}
    network = dict(**counts, label=4, threshold=0.6, iou=1 / 3, dice=0.5, precision=0.5, recall=0.5)
    images = [{"image": "test", "classes": [counts]}]
    report = {"network": [network], "images": images}

    def run():
        return check_metrics(report, reserve(sample()), [4], [{"label": 4, "threshold": 0.6}])

    if not broken:
        result = run()[0]
        assert result["positive_images"] == 1
        assert result["below_pilot_reference"] == ["precision", "recall"]
        return
    if broken == "duplicate":
        images.append(images[0])
    elif broken == "support":
        counts["positive_pixels"] = 1
    else:
        network[broken] = 0.9
    with pytest.raises(ValueError):
        run()
