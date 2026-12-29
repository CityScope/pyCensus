import numpy as np
import pytest

pytest.importorskip("scipy")
from pycensus.stats import varying


def two_regions(n=6000, seed=0):
    rng = np.random.default_rng(seed)
    lon = np.concatenate([rng.normal(-3, 0.3, n // 2), rng.normal(100, 0.3, n // 2)])      # two far-apart regions
    lat = rng.normal(40, 0.3, n)
    x = rng.normal(0, 1, n)
    slope = np.where(lon < 50, 1.5, -1.5)                                                  # the sign of the effect flips between regions
    y = 0.2 + slope * x + rng.normal(0, 0.5, n)
    blocks = (np.floor((lon + 10) / 0.4) * 1000 + np.floor(lat / 0.4)).astype(int)
    return x[:, None], y, np.ones(n), lon, lat, blocks


def test_gwr_follows_a_coefficient_that_changes_sign_between_regions():
    X, y, w, lon, lat, blocks = two_regions()
    out = varying.gwr_heldout_r2(X, y, w, lon, lat, blocks)
    assert out["global"] < 0.05 and out["gwr"] > 0.6 and out["gain"] > 0.5      # one pooled coefficient averages +1.5 and -1.5 to nothing


def test_every_variable_has_its_own_scale():
    """One effect is the same everywhere, one changes over the map, one is nothing: the sizes say so and the coefficients are right."""
    rng = np.random.default_rng(1)
    n = 4000
    lon, lat = rng.uniform(-3.4, -3, n), rng.uniform(40, 40.3, n)
    X = rng.normal(0, 1, (n, 3))
    X[:, 1] += 0.5 * X[:, 0]
    slope = 2 * np.sin((lon + 3.4) * 10)
    y = 3 + 1.5 * X[:, 0] + slope * X[:, 1] + rng.normal(0, 1, n)
    blocks = (np.floor(lon * 30) * 1000 + np.floor(lat * 30)).astype(int)
    m = varying.gwr_fit(X, y, np.ones(n), lon, lat, blocks)
    assert m.sizes[0] == m.sizes[1] == m.sizes[3] == 1 and m.sizes[2] <= 0.2 and 0 < m.km[2] < 12 and np.isnan(m.km[1])
    c = m.local_coef(lon, lat)
    assert np.abs(c[:, 1] - 1.5).max() < 0.1 and np.abs(c[:, 3]).max() < 0.1 and np.corrcoef(c[:, 2], slope)[0, 1] > 0.95
    noise = varying.gwr_heldout_r2(X, rng.normal(0, 1, n), np.ones(n), lon, lat, blocks)
    assert abs(noise["gain"]) < 0.005                                                     # nothing to find: no local wiggles


def test_partial_pooling_gives_a_new_group_the_coefficients_of_its_region():
    X, y, w, lon, lat, _ = two_regions()
    groups = np.where(lon < 50, np.where(np.arange(len(y)) % 2 == 0, "a", "b"), np.where(np.arange(len(y)) % 2 == 0, "c", "d"))
    region = np.where(lon < 50, "west", "east")
    keep = groups != "d"                                                                    # group d (east) is left out of the fit
    pp = varying.partial_pooling_fit(X[keep], y[keep], w[keep], groups[keep], region[keep], shrink=1.0)
    te = groups == "d"
    pred = pp.predict(X[te], groups[te], region[te])
    r2 = 1 - np.sum((y[te] - pred) ** 2) / np.sum((y[te] - y[te].mean()) ** 2)
    assert r2 > 0.7                                                                         # the east coefficient (-1.5) comes from group c
    assert abs(pp.pooled[1]) < 1.0                                                         # the pooled coefficient is far from either region (+1.5, -1.5)


def test_partial_pooling_pulls_small_groups_more():
    rng = np.random.default_rng(0)
    groups = np.repeat(["big", "small", "rest"], [400, 4, 400])
    X = rng.normal(0, 1, (len(groups), 1))
    y = np.where(groups == "rest", 0.0, 3.0) * X[:, 0]
    pp = varying.partial_pooling_fit(X, y, np.ones(len(y)), groups, shrink=3.0)
    assert abs(pp.coef_of("big")[1] - 3.0) < 0.1 < abs(pp.coef_of("small")[1] - 3.0)
