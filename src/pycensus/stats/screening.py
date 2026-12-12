"""The plain screening: one variable at a time."""
from __future__ import annotations

import numpy as np
import pandas as pd


def weighted_r2(y: np.ndarray, x: np.ndarray, w: np.ndarray) -> float:
    """Squared weighted correlation of two vectors (rows with missing values or zero weight are skipped).

    Args:
        y: Outcome.
        x: Variable.
        w: Weights.

    Returns:
        R2, or NaN with fewer than 10 rows or a constant ``x``.
    """
    ok = np.isfinite(y) & np.isfinite(x) & (w > 0)
    y, x, w = y[ok], x[ok], w[ok]
    if len(y) < 10 or np.std(x) == 0:
        return float("nan")
    my, mx = np.average(y, weights=w), np.average(x, weights=w)
    c = np.average((x - mx) * (y - my), weights=w)
    return float(c * c / (np.average((x - mx) ** 2, weights=w) * np.average((y - my) ** 2, weights=w)))


def univariate(X: pd.DataFrame, y: np.ndarray, w: np.ndarray) -> pd.DataFrame:
    """Weighted R2, signed rank correlation and coverage of every column against ``y``.

    A high value says the variable goes with the outcome, not that it acts on it: correlated variables share the same value (see ``blocks.collinearity_blocks``).

    Args:
        X: Variables.
        y: Outcome.
        w: Weights.

    Returns:
        Rows (variable, r2, spearman, coverage), best first.

    Example:
        >>> from pycensus.stats import synthetic
        >>> d = synthetic.make_census(800, 10)
        >>> univariate(d[["density", "noise"]], d.score.values, d.w.values).index[0]
        'density'
    """
    from scipy.stats import rankdata
    y, w = np.asarray(y, float), np.asarray(w, float)
    rows = []
    for c in X:
        x = X[c].to_numpy(float)
        ok = np.isfinite(x) & np.isfinite(y)
        rs = weighted_r2(rankdata(y[ok]), rankdata(x[ok]), w[ok]) if ok.sum() > 10 else float("nan")
        sign = np.sign(np.cov(x[ok], y[ok])[0, 1]) if ok.sum() > 10 else 0
        rows.append((c, weighted_r2(y, x, w), sign * np.sqrt(rs) if rs == rs else np.nan, float(ok.mean())))
    return pd.DataFrame(rows, columns=["variable", "r2", "spearman", "coverage"]).set_index("variable").sort_values("r2", ascending=False)
