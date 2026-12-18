"""Gelbach decomposition: how much of a variable's raw effect is explained by each control group (independent of the order of the groups)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .design import group_demean, standardise


def gelbach(X: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, control_groups: dict[str, np.ndarray]) -> pd.DataFrame:
    """Raw slope of y on each variable (per SD) = within-group slope + parts explained by each control group + what is left with all controls.

    Exact for a linear model: ``effect_within - effect_controlled = sum(explained_by_*)``.

    Args:
        X: Variables; missing values are allowed (each variable uses the rows that have it).
        y: Outcome.
        w: Weights.
        groups: Group (metro) per row; group effects are taken out first and shown as ``explained_by_groups``.
        control_groups: Name -> design columns (n, m) of each control group.

    Returns:
        One row per variable: effect_national, effect_within, effect_controlled, explained_by_groups, explained_by_<name>..., check (~0).

    Example:
        >>> from pycensus.stats import synthetic, design
        >>> d = synthetic.make_census(2000, 20)
        >>> r = gelbach(d[["white"]], d.score.values, d.w.values, d.group.values, {"density": design.spline_basis(d.density, 5)})
        >>> abs(float(r["check"].iloc[0])) < 1e-6
        True
    """
    y, w = np.asarray(y, float), np.asarray(w, float)
    names = list(control_groups)
    C = np.hstack([control_groups[n] for n in names])
    cols = np.concatenate([[k] * control_groups[n].shape[1] for k, n in enumerate(names)])
    rows = []
    for c in X:
        x = X[c].to_numpy(float)
        m = np.isfinite(x)
        ww = w * m
        z = np.where(m, standardise(np.where(m, x, np.nanmean(x)), ww), 0.0)
        xm, ym = np.average(z, weights=ww), np.average(y, weights=ww)
        b_nat = (ww * (z - xm) * (y - ym)).sum() / (ww * (z - xm) ** 2).sum()
        xd, yd, Cd = group_demean(z, ww, groups), group_demean(y * m, ww, groups), group_demean(C * m[:, None], ww, groups)
        b0 = (ww * xd * yd).sum() / (ww * xd ** 2).sum()
        q = np.sqrt(ww)[:, None]
        beta = np.linalg.lstsq(np.hstack([xd[:, None], Cd]) * q, yd[:, None] * q, rcond=None)[0][:, 0]
        gam = (ww[:, None] * xd[:, None] * Cd).sum(0) / (ww * xd ** 2).sum()
        part = [float((gam[cols == k] * beta[1:][cols == k]).sum()) for k in range(len(names))]
        rows.append({"variable": c, "effect_national": b_nat, "effect_within": b0, "effect_controlled": beta[0],
                     "explained_by_groups": b_nat - b0, **{f"explained_by_{n}": p for n, p in zip(names, part)}, "check": b0 - beta[0] - sum(part)})
    return pd.DataFrame(rows).set_index("variable")
