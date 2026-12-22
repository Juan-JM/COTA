from cota.modules.insights.domain.trends import basis, next_review


def test_comparison_support_and_priority_are_explicit():
    assert basis(1, 0, 0) == "single"
    assert basis(1, 1, 1) == "insufficient"
    assert basis(1, 0, 1) == "insufficient"
    assert basis(2, 1, 2) == "two_comparable"
    assert basis(3, 1, 3) == "series"
    assert "Priorizar" in next_review("open", "urgent", "single")
    assert "otra vista" in next_review("open", "medium", "insufficient")
    assert "cierre verificado" in next_review("closed", "low", "series")
