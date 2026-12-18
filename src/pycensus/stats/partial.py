"""Partial slopes (Frisch-Waugh) and held-out fit of control sets."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._deps import need
from .design import group_demean
from .metrics import weighted_r2_score


def partial_slopes(y: np.ndarray, Z: np.ndarray, controls: np.ndarray | None, w: np.ndarray, groups: np.ndarray | None = None) -> np.ndarray:
    """Slope of ``y`` on each column of ``Z`` (one at a time) after removing the controls from both (Frisch-Waugh).

    Args:
        y: Outcome, 1-D.
        Z: Variables (n, k), ideally standardised: slope = outcome units per SD.
        controls: Control columns (n, m) such as spline bases, or None.
        w: Weights.
        groups: If given, group fixed effects (demeaning) are taken out first.

    Returns:
        Array of k slopes.

    Example:
        >>> rng = np.random.default_rng(0); c = rng.normal(size=500); z = c + rng.normal(size=500)
        >>> y = 2 * z + 5 * c
        >>> round(float(partial_slopes(y, z[:, None], c[:, None], np.ones(500))[0]), 1)
        2.0
    """
    y, Z, w = np.asarray(y, float), np.asarray(Z, float), np.asarray(w, float)
    C = None if controls is None or np.asarray(controls).shape[1] == 0 else np.asarray(controls, float)
    if groups is not None:
        y, Z = group_demean(y, w, groups), group_demean(Z, w, groups)
        C = group_demean(C, w, groups) if C is not None else None
    elif C is not None:
        C = np.hstack([np.ones((len(y), 1)), C])
    else:
        C = np.ones((len(y), 1))
    q = np.sqrt(w)[:, None]
    A = np.column_stack([y, Z]) * q
    R = A if groups is not None and C is None else A - (C * q) @ np.linalg.lstsq(C * q, A, rcond=None)[0]
    ry, rz = R[:, 0], R[:, 1:]
    return (rz * ry[:, None]).sum(0) / np.maximum((rz ** 2).sum(0), 1e-12)


def heldout_ridge_r2(controls: np.ndarray | None, y: np.ndarray, w: np.ndarray, groups: np.ndarray, group_effects: bool = False,
                     alpha: float = 1e-3, folds: int = 5) -> float:
    """Weighted R2 of a ridge fit on the controls, predicted on whole groups (metros) not used for fitting.

    Args:
        controls: Control columns (n, m) or None (then only group effects / intercept).
        y: Outcome.
        w: Weights.
        groups: Group label per row; folds never split a group.
        group_effects: Add one dummy per group (new groups get 0, i.e. the average).
        alpha: Ridge penalty.
        folds: Number of group folds.

    Returns:
        R2 on the held-out groups.
    """
    import scipy.sparse as sps
    lin, ms = need("sklearn.linear_model", "sklearn.model_selection")
    gi = pd.factorize(np.asarray(groups))[0]
    y, w = np.asarray(y, float), np.asarray(w, float)
    parts = []
    if controls is not None and np.asarray(controls).shape[1]:
        parts.append(sps.csr_matrix(np.asarray(controls, float)))
    if group_effects:
        parts.append(sps.csr_matrix((np.ones(len(y)), (np.arange(len(y)), gi))))
    if not parts:
        return 0.0
    M = sps.hstack(parts).tocsr()
    pred = np.zeros(len(y))
    for tr, te in ms.GroupKFold(folds).split(M, y, gi):
        pred[te] = np.clip(lin.Ridge(alpha=alpha).fit(M[tr], y[tr], sample_weight=w[tr]).predict(M[te]), y[tr].min(), y[tr].max())   # a curve fitted without the densest places must not predict beyond what the outcome reaches there
    return weighted_r2_score(y, pred, w)
