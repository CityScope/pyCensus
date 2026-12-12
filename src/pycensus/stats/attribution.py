"""Gradient-boosting attribution: SHAP per block of variables and double machine learning slopes (needs lightgbm and shap)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._deps import need
from .metrics import weighted_r2_score

PARAMS = dict(n_estimators=400, learning_rate=0.05, num_leaves=31, min_child_samples=200, subsample=0.8, subsample_freq=1, colsample_bytree=0.9, verbose=-1, n_jobs=8)


def shap_blocks(X: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, blocks: dict[str, list[str]], folds: int = 5, sample: int = 15000,
                params: dict | None = None, seed: int = 0) -> dict:
    """Boosting on whole held-out groups, then the mean |SHAP| of every variable and of every block (a block's SHAP values are added before the absolute value).

    Args:
        X: Variables (missing values allowed).
        y: Outcome.
        w: Weights.
        groups: Group (metro) per row, never split between folds.
        blocks: Block name -> its columns of ``X``.
        folds: Group folds.
        sample: Rows explained per fold.
        params: LightGBM parameters (default ``PARAMS``).
        seed: Random seed.

    Returns:
        dict with ``r2`` (held-out), ``variables`` (Series, mean |SHAP|) and ``blocks`` (DataFrame: mean_abs_shap, share).
    """
    lgb, shap, ms = need("lightgbm", "shap", "sklearn.model_selection")
    y, w = np.asarray(y, float), np.asarray(w, float)
    gi = pd.factorize(np.asarray(groups))[0]
    rng = np.random.default_rng(seed)
    pred = np.zeros(len(y))
    sv, wt = [], []
    for tr, te in ms.GroupKFold(folds).split(X, y, gi):
        m = lgb.LGBMRegressor(**(params or PARAMS)).fit(X.iloc[tr], y[tr], sample_weight=w[tr])
        pred[te] = m.predict(X.iloc[te])
        sub = rng.choice(te, min(sample, len(te)), replace=False)
        sv.append(pd.DataFrame(shap.TreeExplainer(m).shap_values(X.iloc[sub]), columns=X.columns))
        wt.append(w[sub])
    S, ww = pd.concat(sv, ignore_index=True), np.concatenate(wt)
    var = (S.abs().mul(ww, axis=0).sum() / ww.sum()).rename("mean_abs_shap")
    blk = pd.Series({b: float((S[cs].sum(axis=1).abs() * ww).sum() / ww.sum()) for b, cs in blocks.items()}, name="mean_abs_shap")
    return {"r2": weighted_r2_score(y, pred, w), "variables": var.sort_values(ascending=False),
            "blocks": pd.DataFrame({"mean_abs_shap": blk, "share": blk / blk.sum()}).sort_values("share", ascending=False)}


def double_ml_slopes(targets: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, controls: pd.DataFrame, folds: int = 5,
                     params: dict | None = None) -> pd.Series:
    """Slope of y on each target after removing the controls with cross-fitted boosting (no assumed shape of the controls).

    Args:
        targets: Standardised variables, one column each.
        y: Outcome.
        w: Weights.
        groups: Group (metro) per row; folds are whole groups.
        controls: Control variables (missing values allowed).
        folds: Group folds.
        params: LightGBM parameters (default ``PARAMS`` with 250 trees).

    Returns:
        Series of slopes (outcome units per unit of target).
    """
    lgb, ms = need("lightgbm", "sklearn.model_selection")
    p = dict(params or PARAMS, n_estimators=250)
    y, w = np.asarray(y, float), np.asarray(w, float)
    gi = pd.factorize(np.asarray(groups))[0]

    def resid(v: np.ndarray) -> np.ndarray:
        r = np.zeros(len(v))
        for tr, te in ms.GroupKFold(folds).split(controls, v, gi):
            r[te] = v[te] - lgb.LGBMRegressor(**p).fit(controls.iloc[tr], v[tr], sample_weight=w[tr]).predict(controls.iloc[te])
        return r

    ry = resid(y)
    out = {}
    for c in targets:
        rx = resid(targets[c].to_numpy(float))
        out[c] = float((w * rx * ry).sum() / (w * rx ** 2).sum())
    return pd.Series(out, name="slope")
