"""Models scored on groups (metro areas) they have not seen."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._deps import need
from .design import group_demean  # noqa: F401  (kept importable from here)
from .metrics import weighted_r2_score as _wr2


def heldout_predictions(X: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, model: str = "gbm", folds: int = 5, seed: int = 0) -> np.ndarray:
    """Predictions for rows whose whole group was left out of the fit.

    Args:
        X: Variables.
        y: Outcome.
        w: Weights.
        groups: Group label per row (never split between folds).
        model: ``ridge`` | ``gbm`` (gradient boosting, missing values allowed) | ``ridge_within`` (group-demeaned X and y: the within-group relation only).
        folds: Number of group folds.
        seed: Random seed of the boosting.

    Returns:
        Array of held-out predictions.
    """
    sk_lin, sk_ens, sk_ms = need("sklearn.linear_model", "sklearn.ensemble", "sklearn.model_selection")
    y, w = np.asarray(y, float), np.asarray(w, float)
    pred = np.zeros(len(y))
    gi = pd.factorize(np.asarray(groups))[0]
    Xv = X.astype(float)
    if model != "gbm":
        Xv = Xv.fillna(Xv.median())
    Z = Xv.to_numpy()
    yy = y
    if model == "ridge_within":
        Z, yy = group_demean(Z, w, gi), group_demean(y, w, gi)
    for tr, te in sk_ms.GroupKFold(folds).split(Z, yy, gi):
        if model == "gbm":
            m = sk_ens.HistGradientBoostingRegressor(max_iter=300, learning_rate=0.1, random_state=seed).fit(Z[tr], yy[tr], sample_weight=w[tr])
            pred[te] = m.predict(Z[te])
        else:
            mu, sd = Z[tr].mean(0), Z[tr].std(0) + 1e-9
            m = sk_lin.RidgeCV(alphas=np.logspace(-2, 4, 13)).fit((Z[tr] - mu) / sd, yy[tr], sample_weight=w[tr])
            pred[te] = m.predict((Z[te] - mu) / sd)
    return pred


def heldout_r2(X: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, models: tuple[str, ...] = ("ridge", "gbm", "ridge_within")) -> dict[str, float]:
    """Weighted R2 of each model on unseen groups (the within-group model is scored on group-demeaned y).

    Args:
        X: Variables.
        y: Outcome.
        w: Weights.
        groups: Group label per row.
        models: Models of ``heldout_predictions``.

    Returns:
        Dict model -> R2.

    Example:
        >>> from pycensus.stats import synthetic
        >>> d = synthetic.make_census(1500, 20)
        >>> heldout_r2(d[["density", "income"]], d.score.values, d.w.values, d.group.values, ("ridge",))["ridge"] > 0.8
        True
    """
    y, w = np.asarray(y, float), np.asarray(w, float)
    out = {}
    for m in models:
        p = heldout_predictions(X, y, w, groups, m)
        out[m] = _wr2(group_demean(y, w, groups), p, w) if m == "ridge_within" else _wr2(y, p, w)
    return out
