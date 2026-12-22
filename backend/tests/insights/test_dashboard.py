from cota.modules.insights.application.dashboard import synthetic


def test_synthetic_metadata_is_explicit():
    assert synthetic("Prueba sintética de comparación")
    assert synthetic("Fixture sintético de prueba")
    assert not synthetic("Fotografía original de revestimiento con pintura sintética")


def test_empty_period_and_invalid_dates(user):
    user.company("Sin expedientes")
    data = user.call("/dashboard?from_date=2026-01-01&to_date=2026-01-31")
    assert data["metrics"]["open"]["value"] == 0
    assert data["metrics"]["recurrence"]["value"] is None
    assert data["metrics"]["coverage"]["denominator"] is None
    assert data["history"] == []
    assert data["consumption"][1]["used"] == 1
    user.call("/dashboard?from_date=2026-02-01&to_date=2026-01-01", status=422)
