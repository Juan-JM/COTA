from PIL import Image
import pytest
from ml.datasets.prepare import inspect


def test_empty_and_wrong_mask(tmp_path):
    im = tmp_path / "image.jpg"
    mask = tmp_path / "mask.png"
    Image.new("RGB", (32, 32)).save(im)
    Image.new("L", (32, 32)).save(mask)
    assert inspect(im, mask, {0, 1})["classes"] == {0: 1024}
    for size, value in [((32, 24), 1), ((32, 32), 4)]:
        Image.new("L", size, value).save(mask)
        with pytest.raises(ValueError):
            inspect(im, mask, {0, 1})
