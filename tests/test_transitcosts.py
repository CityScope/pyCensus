"""Transit costs (pycensus.transport.transitcosts): the fit reads each country's own cost level; the live downloads are marked ``network``."""
import numpy as np
import pandas as pd
import pytest

from pycensus.transport.transitcosts.worldwide.transit_costs_project import fit_costs


def projects(seed: int = 0) -> pd.DataFrame:
    """Synthetic projects: tunnel 300, elevated 90, at grade 70 million per km, 100 per station; country A builds at 0.4 of the world level, B at 2.5."""
    rng = np.random.default_rng(seed)
    rows = []
    for country, f in (("A", 0.4), ("B", 2.5), ("C", 1.0)) * 12:
        t, e, g = rng.uniform(0, 8, 3)
        st = rng.integers(2, 15)
        cost = f * (300 * t + 90 * e + 70 * g + 100 * st) * np.exp(rng.normal(0, 0.1))
        rows.append({"Country": country, "Length": t + e + g, "Tunnel": t, "Elevated": e, "Atgrade": g, "Stations": st, "RR": 0, "Real_cost_2023_dollars": cost})
    return pd.DataFrame(rows)


def test_country_factors_follow_the_countrys_own_cost_level():
    out = fit_costs(projects(), shrink=0.05)
    f = out["country_factor"]
    assert f["A"] < 0.6 < 1.5 < f["B"]
    assert out["unit_cost_musd_per_km"]["tunnel"] > out["unit_cost_musd_per_km"]["elevated"] > 0
    assert out["country_projects"] == {"A": 12, "B": 12, "C": 12}


def test_factors_are_centred_on_the_world_level():
    f = np.array(list(fit_costs(projects())["country_factor"].values()))
    assert abs(np.mean(np.log(f))) < 0.05


@pytest.mark.network
def test_download_transit_costs_project():
    from pycensus.transport.transitcosts.worldwide.transit_costs_project import construction_costs

    c = construction_costs()
    assert c["country_factor"]["ES"] < c["country_factor"]["US"]


@pytest.mark.network
@pytest.mark.network
def test_download_ntd_and_world_bank():
    from pycensus.transport.transitcosts.regions.usa.ntd import operating_costs
    from pycensus.economy.income.worldwide.world_bank import income
    from pycensus.economy.prices.worldwide.world_bank import price_level

    assert operating_costs(2023)["modes"]["metro"]["usd_per_vehicle_hour"] > 0
    assert price_level(["USA"])["US"] == 1.0 and income(["USA"])["US"] > 50000
