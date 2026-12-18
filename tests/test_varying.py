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
    out = varying.gwr_heldout_r2(X, y, w, lon, lat, blocks, anchors=30, neighbours=600)
    assert out["global"] < 0.05 and out["gwr"] > 0.6 and out["gain"] > 0.5      # one pooled coefficient averages +1.5 and -1.5 to nothing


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
