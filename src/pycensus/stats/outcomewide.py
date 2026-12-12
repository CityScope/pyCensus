"""Outcome-wide analysis: the exposure (a transit score) against EVERY census variable as an outcome, so the consequences of the exposure are all in one table."""
from __future__ import annotations
import numpy as np
import pandas as pd
from ._deps import need
from .design import group_demean


from .design import spline_basis as spline  # noqa: F401


def _effects(S, Y, M, w, g, controls, metro, lo, hi):
    if metro:
        S = group_demean(S, w, g); Y = group_demean(np.where(M, Y, 0.0), w, g)
        controls = group_demean(controls, w, g) if controls is not None else None
    X = np.hstack([S] + ([controls] if controls is not None else []))
    if not metro:
        X = np.hstack([np.ones((len(X), 1)), X])
    off, k = (0 if metro else 1), S.shape[1]; eff = np.zeros(Y.shape[1])
    for j in range(Y.shape[1]):
        sj = np.sqrt(w * M[:, j])[:, None]
        b = np.linalg.lstsq(X * sj, np.where(M[:, [j]], Y[:, [j]], 0.0) * sj, rcond=None)[0]; eff[j] = (hi - lo) @ b[off:off + k, 0]
    return eff


def effects(Y: pd.DataFrame, exposure: np.ndarray, weight: np.ndarray, groups: np.ndarray, controls: np.ndarray | None = None, metro_effects: bool = True,
            exposure_range: tuple[float, float] = (5.0, 80.0), n_boot: int = 40, seed: int = 0) -> pd.DataFrame:
    """Change of every outcome (in its SDs) when the exposure goes from ``exposure_range[0]`` to ``[1]``.

    Spline exposure term, optional controls, group fixed effects and a bootstrap resampling whole groups. Missing values are allowed: each outcome uses the rows that have it.

    Args:
        Y: Outcomes, one column each.
        exposure: Exposure per row (e.g. a transit score).
        weight: Weights.
        groups: Group (metro) per row.
        controls: Design columns (n, m), e.g. ``spline_basis`` of density and income stacked, or None.
        metro_effects: Group fixed effects.
        exposure_range: (from, to) values of the exposure.
        n_boot: Bootstrap draws.
        seed: Random seed.

    Returns:
        Rows (effect, lo, hi: 95 % interval) per outcome, largest |effect| first.

    Example:
        >>> from pycensus.stats import synthetic
        >>> d = synthetic.make_census(1500, 15)
        >>> effects(d[["white"]], d.score.values, d.w.values, d.group.values, exposure_range=(30, 60), n_boot=5).index[0]
        'white'
    """
    pre, = need("sklearn.preprocessing")
    s = np.asarray(exposure, float); w = np.asarray(weight, float); gi = pd.factorize(np.asarray(groups))[0]
    st = pre.SplineTransformer(n_knots=5, degree=3, knots="quantile", include_bias=False).fit(s[:, None]); S = st.transform(s[:, None])
    lo, hi = st.transform([[exposure_range[0]]])[0], st.transform([[exposure_range[1]]])[0]
    Yv = Y.to_numpy(float); M = np.isfinite(Yv)
    mu = np.nansum(np.where(M, Yv, 0) * w[:, None], 0) / (w[:, None] * M).sum(0)
    sd = np.sqrt(np.nansum(np.where(M, (Yv - mu) ** 2, 0) * w[:, None], 0) / (w[:, None] * M).sum(0)); Yz = np.where(M, (Yv - mu) / sd, 0.0)
    e0 = _effects(S, Yz, M, w, gi, controls, metro_effects, lo, hi)
    rng = np.random.default_rng(seed); ng = gi.max() + 1; members = [np.where(gi == i)[0] for i in range(ng)]; boots = []
    for _ in range(n_boot):
        rows = np.concatenate([members[i] for i in rng.integers(0, ng, ng)])
        boots.append(_effects(S[rows], Yz[rows], M[rows], w[rows], gi[rows], controls[rows] if controls is not None else None, metro_effects, lo, hi))
    b = np.array(boots)
    return pd.DataFrame({"effect": e0, "lo": np.percentile(b, 2.5, 0), "hi": np.percentile(b, 97.5, 0)}, index=Y.columns).sort_values("effect", key=abs, ascending=False)
