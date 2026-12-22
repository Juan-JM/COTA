import pytest
from cota.shared.ports import Error
from cota.modules.findings.public import validate_region


def test_box_bounds():
    assert validate_region((60, 60, 4, 4), 64, 64) == [60, 60, 4, 4]
    for box in [(-1, 0, 2, 2), (1, 1, 0, 1), (61, 60, 4, 4)]:
        with pytest.raises(Error):
            validate_region(box, 64, 64)
