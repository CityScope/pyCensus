"""Correlation of pooled places."""
import numpy as np
import pytest

pytest.importorskip("sklearn")
from pycensus.stats import controlled


def _two_places():
    r = np.random.default_rng(0)
    n = 1200
    place = np.repeat([0, 1], n)
    density = np.exp(r.normal(8, 1, 2 * n))
    x = r.normal(0, 1, 2 * n) + 6 * place          # the second place has more of x ...
    y = 5 * np.log(density) + 2 * x - 40 * place    # ... and less of y, for reasons of its own; inside each place x goes with y
    return place, density, x, y + r.normal(0, 1, 2 * n), np.ones(2 * n), np.arange(2 * n) % 12 + 12 * place


def test_each_place_is_compared_with_itself():
    place, density, x, y, w, groups = _two_places()
    names = {"x": x, "per_place": place.astype(float)}
    pooled = controlled.correlation(y, density, w, names, groups)
    inside = controlled.correlation(y, density, w, names, groups, places=place)
    assert next(v for v in pooled["variables"] if v["name"] == "x")["slope"] < 0
    assert [v["name"] for v in inside["variables"]] == ["x"]          # one value per place says nothing inside it
    assert inside["variables"][0]["slope"] == pytest.approx(2, abs=0.1)


def test_coarse_variables_lose_the_strength_of_their_size():
    r = np.random.default_rng(1)
    n, unit = 6000, np.repeat(np.arange(60), 100)
    density, wide = np.exp(r.normal(8, 1, n)), r.normal(0, 1, 60)[unit]
    fine = {f"f{k}": 0.6 * wide + r.normal(0, 1, n) for k in range(12)}      # what differs between units goes with the target, the rest does not
    y = 5 * np.log(density) + 2 * wide + r.normal(0, 1, n)
    mean = (np.bincount(unit, fine["f0"]) / 100)[unit]
    out = controlled.correlation(y, density, np.ones(n), {**fine, "big": mean}, np.arange(n) // 50, top=50, coarse=["big"])
    v = {q["name"]: q for q in out["variables"]}
    assert v["big"]["units"] == 60 and v["big"]["factor"] > 1.4
    assert v["big"]["influence"] == pytest.approx(v["f0"]["influence"], rel=0.15)
    few = controlled.correlation(y, density, np.ones(n), {**fine, "big": (unit // 3).astype(float)}, np.arange(n) // 50, top=50, coarse=["big"])
    assert "big" not in [q["name"] for q in few["variables"]]                # 20 units
