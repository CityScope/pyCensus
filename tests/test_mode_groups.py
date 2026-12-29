import numpy as np
import pandas as pd

from pycensus.transport.mode_groups import motorized_commuters as car_commuters, transit_over_motorized as transit_over_car


def test_car_is_everything_not_transit_or_active():
    d = pd.DataFrame(dict(publicTransportCommuters=[10], walkCommuters=[20], bikeCommuters=[5], carCommuters=[50], acs5_commutersNotWorkingFromHome=[100]))
    assert car_commuters(d)[0] == 65   # 100 - 10 - 20 - 5 (includes motorcycle, taxi, other)
    share, n = transit_over_car(d.publicTransportCommuters, car_commuters(d))
    assert np.isclose(share[0], 10 / 75) and n[0] == 75


def test_fallbacks_and_prefix():
    d = pd.DataFrame(dict(carCommuters=[40], motorcycleCommuters=[2], motorizedCommuters=[42]))
    assert car_commuters(d)[0] == 42
    d = pd.DataFrame(dict(carCommuters=[40]))
    assert car_commuters(d)[0] == 40
    share, n = transit_over_car([0.0], [0.0])
    assert np.isnan(share[0])
