import numpy as np
from cota.modules.registration.domain.camera import triangulate


def test_depth_and_degeneracy():
    a = np.eye(3, 4)
    b = a.copy()
    b[0, 3] = -1
    assert np.allclose(triangulate([(0, 0), (-0.5, 0)], [a, b]), [0, 0, 2, 1])
    assert triangulate([(0, 0), (0.5, 0)], [a, b]) is None
    assert triangulate([(0, 0), (0, 0)], [a, a]) is None
