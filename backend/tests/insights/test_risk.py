from math import isnan

import pytest

from cota.modules.insights.application import risk
from cota.modules.insights.domain.recommendations import level, recommend
from cota.modules.insights.domain.risk_features import names, row


def test_features_keep_unknown_values_missing():
    empty = row(True, previous_result=None, year_built=None, floors=None, materials=[], reference_year=2026)
    assert len(empty) == len(names(True)) and all(isnan(value) for value in empty)
    full = row(
        True, previous_result="unsafe", year_built=1996, floors=8, materials=["glass"], reference_year=2026
    )
    values = dict(zip(names(True), full))
    assert values["previous_result"] == 2 and values["building_age"] == 30
    assert values["material_glass"] == 1 and values["material_masonry"] == 0
    assert "previous_result" not in names(False)


def test_levels_and_recommendations_are_explainable():
    assert [level(p, 0.2) for p in (0.1, 0.2, 0.31)] == ["low", "medium", "high"]
    items = recommend("high", dict(previous_result="unsafe", materials=["glass"]), 2, 3)
    assert items[0]["when"] == "Cuanto antes" and all(item["reason"] for item in items)
    assert any("(2)" in item["action"] for item in items)
    assert any("línea base" in item["action"] for item in recommend("low", {}, 0, 0))


def test_profile_and_forecast_are_scoped(user):
    if risk.bundle() is None:
        pytest.skip("Falta ml/risk/model.joblib; genera el modelo con ml/risk/train.py")
    first = user.company()
    building = user.call("/buildings", dict(name="Torre", code="T", kind="Oficinas"), 201)
    base = "/buildings/" + building["id"]
    empty = user.call(base + "/risk")
    assert empty["forecast"] is None and len(empty["missing"]) == 4
    data = dict(version=0, year_built=1960, floors=8, materials=["masonry"], previous_result="unsafe")
    assert user.call(base + "/facade-profile", data)["version"] == 1
    user.call(base + "/facade-profile", data, 412)
    user.call(base + "/facade-profile", dict(data, version=1, materials=["paja"]), 422)
    forecast = user.call(base + "/risk")["forecast"]
    assert forecast["used_history"] and abs(sum(forecast["probabilities"].values()) - 1) < 1e-6
    assert forecast["recommendations"][0]["when"] == "Cuanto antes"
    user.call(base + "/facade-profile", dict(data, version=1, previous_result=None))
    assert not user.call(base + "/risk")["forecast"]["used_history"]
    user.company("Campus")
    user.call(base + "/risk", status=404)
    user.call(base + "/facade-profile", data, 404)
    assert first != user.org


def test_analytics_is_scoped_to_the_organization(user):
    user.company()
    building = user.call("/buildings", dict(name="Torre", code="T", kind="Oficinas"), 201)
    data = user.call("/analytics")
    assert [b["name"] for b in data["buildings"]] == ["Torre"]
    assert data["buildings"][0]["forecast"] is None and data["orders"] == []
    user.company("Campus")
    assert user.call("/analytics")["buildings"] == []
    user.call("/analytics?building_id=" + building["id"], status=404)
