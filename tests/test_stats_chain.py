import numpy as np
import pytest

pytest.importorskip("sklearn"); pytest.importorskip("scipy")
from pycensus.stats import chain, decomposition, design, factors, metrics, partial, synthetic


@pytest.fixture(scope="module")
def d():
    return synthetic.make_census(2500, 25)


def test_partial_slopes_remove_confounder(d):
    w = d.w.values; z = design.standardise(d.white, w)
    raw = partial.partial_slopes(d.score.values, z[:, None], None, w)[0]
    ctl = partial.partial_slopes(d.score.values, z[:, None], design.spline_basis(d.density, 5), w)[0]
    assert abs(ctl) < abs(raw) / 2


def test_control_sets_orders_and_shapley(d):
    w = d.w.values
    bl = {"INC": design.spline_basis(d.income, 5, True), "YB": design.spline_basis(d.year_built, 5, True)}
    T = {k: design.standardise(d[c], w) for k, c in (("density", "density"), ("INC", "income"), ("YB", "year_built"))}
    cs = chain.evaluate_control_sets(bl, d.score.values, w, d.group.values, T, "density", base=design.spline_basis(d.density, 5, True))
    assert len(cs.r2) == 4 and len(cs.orders()) == 4 and len(cs.table()) == 4
    assert abs(cs.shapley().sum() - (cs.r2[frozenset(bl)] - cs.r2[frozenset()])) < 1e-9


def test_gelbach_adds_up(d):
    r = decomposition.gelbach(d[["white", "noise"]], d.score.values, d.w.values, d.group.values, {"density": design.spline_basis(d.density, 5), "income": design.spline_basis(d.income, 5)})
    assert (r["check"].abs() < 1e-6).all()


def test_factors_and_metrics(d):
    s, ev, ld = factors.weighted_pca(d[["income", "poverty", "year_built"]], d.w.values, 2)
    assert s.shape == (len(d), 2) and ev.iloc[0] > ev.iloc[1]
    sh = np.array([.1, .2, .3]); w = np.array([10., 20., 30.])
    assert metrics.deviance_skill(sh, np.full(3, (w * sh).sum() / w.sum()), w) == pytest.approx(0, abs=1e-12)
    assert metrics.calibration(sh, sh * 2, w) == pytest.approx(2)


def test_attribution_boosting(d):
    pytest.importorskip("lightgbm"); pytest.importorskip("shap")
    from pycensus.stats import attribution
    X = d[["density", "income", "noise"]]
    r = attribution.shap_blocks(X, d.score.values, d.w.values, d.group.values, {"density": ["density"], "other": ["income", "noise"]}, sample=500)
    assert r["blocks"].index[0] == "density" and r["r2"] > 0.5
