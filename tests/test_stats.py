import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn"); pytest.importorskip("scipy"); pytest.importorskip("pyproj")
from pycensus import stats


def _data(n=3000, ng=30, seed=0):
    rng = np.random.default_rng(seed); g = rng.integers(0, ng, n); dens = rng.normal(size=n) + rng.normal(size=ng)[g]
    score = 40 + 15 * dens + rng.normal(0, 5, n); a = dens + rng.normal(0, 0.3, n); b = rng.normal(size=n)
    return pd.DataFrame({"dens": dens, "a": a, "b": b, "noise": rng.normal(size=n), "x2": a * 0.99 + rng.normal(0, 0.01, n)}), score, np.ones(n), g


def test_screening_and_models():
    X, y, w, g = _data(); u = stats.screening.univariate(X, y, w)
    assert u.index[0] in ("dens", "a", "x2") and u.loc["noise", "r2"] < 0.02
    r = stats.models.heldout_r2(X, y, w, g, ("ridge", "gbm"))
    assert r["ridge"] > 0.8 and r["gbm"] > 0.8


def test_blocks_group_correlated_variables():
    X, y, w, g = _data(); bl = stats.blocks.collinearity_blocks(X, 0.5)
    assert any({"a", "x2"} <= set(b) for b in bl)
    imp = stats.blocks.block_importance(X, y, w, g, bl); assert "r2_lost" in imp


def test_outcome_wide_recovers_sign():
    X, y, w, g = _data(); Y = X[["a", "b"]]
    e = stats.outcomewide.effects(Y, y, w, g, controls=None, metro_effects=True, exposure_range=(30, 60), n_boot=5)
    assert e.loc["a", "effect"] > 0.5 and abs(e.loc["b", "effect"]) < 0.5


def test_density_buffers_and_moran():
    rng = np.random.default_rng(1); n = 4000; lon = rng.uniform(-100, -99.8, n); lat = rng.uniform(40, 40.2, n)
    D = stats.density.buffer_densities(lon, lat, np.ones(n), np.ones(n), lon[:50], lat[:50], radii_km=(1, 2))
    assert {"pop_1", "workplaces_2", "popworkplaces_1"} <= set(D) and (D["popworkplaces_1"] > 0).all()
    x = rng.uniform(0, 1e4, 3000); y = rng.uniform(0, 1e4, 3000); smooth = np.sin(x / 1500) + rng.normal(0, 0.2, 3000)
    assert stats.spatial.residual_moran(x, y, smooth)["I"] > 0.3
    assert abs(stats.spatial.residual_moran(x, y, rng.normal(size=3000))["I"]) < 0.1


def test_ratio_columns():
    df = pd.DataFrame({"population": [100.0, 200.0, 0.0], "malePopulation": [50.0, 80.0, 0.0], "medianHouseholdIncome": [40000.0, 80000.0, 50000.0]})
    r = stats.prepare.ratio_columns(df, ["malePopulation", "medianHouseholdIncome"])
    assert abs(r["malePopulation_per"].iloc[0] - 0.5) < 1e-9 and np.isnan(r["malePopulation_per"].iloc[2]) and "log_medianHouseholdIncome" in r
