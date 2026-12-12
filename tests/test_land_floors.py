"""The floors rule of the package: floors = max(round(height / 3), 1); built floor area = footprint x floors."""
import numpy as np

from pycensus.land.floors import FLOOR_HEIGHT_M, built_floor_area, floors_from_height


def test_floors_from_height():
    assert FLOOR_HEIGHT_M == 3.0
    f = floors_from_height([0.5, 2.0, 2.9, 4.4, 4.5, 8.7, 14.5, np.nan])
    assert f[:7].tolist() == [1, 1, 1, 1, 2, 3, 5] and np.isnan(f[7])   # a building has at least one floor; 4.4 / 3 = 1.52 rounds to 2


def test_built_floor_area_uses_floors_then_height():
    a = built_floor_area([100.0, 100.0, 100.0, 100.0], floors=[3, np.nan, 0, np.nan], height=[None, 8.7, 5.8, np.nan])
    assert a[:3].tolist() == [300.0, 300.0, 200.0] and np.isnan(a[3])
    assert built_floor_area([50.0], floors=[4]).tolist() == [200.0]
