"""Partial slopes (Frisch-Waugh) and held-out fit of control sets."""
from __future__ import annotations

import hashlib
from collections import OrderedDict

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


_FOLDS: OrderedDict = OrderedDict()   # the last few results of `_fold_rows`: the variables of one study are read on the same rows


def _fold_rows(codes: np.ndarray, folds: int) -> tuple:
    """``(order, start)``: the rows sorted by the fold they are held out in (``GroupKFold``), and where each fold starts."""
    ms, = need("sklearn.model_selection")
    key = (hashlib.blake2b(np.ascontiguousarray(codes).tobytes(), digest_size=16).digest(), folds)
    if key not in _FOLDS:
        tests = [te for _, te in ms.GroupKFold(folds).split(codes[:, None], codes, codes)]
        _FOLDS[key] = np.concatenate(tests), np.r_[0, np.cumsum([len(t) for t in tests])]
        while len(_FOLDS) > 16:
            _FOLDS.popitem(last=False)
    _FOLDS.move_to_end(key)
    return _FOLDS[key]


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
    gi = pd.factorize(np.asarray(groups))[0]
    y, w = np.asarray(y, float), np.asarray(w, float)
    X = None if controls is None or not np.asarray(controls).shape[1] else np.asarray(controls, float)
    if X is None and not group_effects:
        return 0.0
    order, at = _fold_rows(gi, folds)
    pred = np.zeros(len(y))
    if group_effects:      # many sparse columns
        import scipy.sparse as sps
        lin, = need("sklearn.linear_model")
        M = sps.hstack(([] if X is None else [sps.csr_matrix(X)]) + [sps.csr_matrix((np.ones(len(y)), (np.arange(len(y)), gi)))]).tocsr()
        for f in range(folds):
            te, tr = order[at[f]:at[f + 1]], np.sort(np.r_[order[:at[f]], order[at[f + 1]:]])
            pred[te] = np.clip(lin.Ridge(alpha=alpha).fit(M[tr], y[tr], sample_weight=w[tr]).predict(M[te]), y[tr].min(), y[tr].max())   # a curve fitted without the densest places must not predict beyond
        return weighted_r2_score(y, pred, w)
    # the sums of the products of each fold once; a fit without a fold uses the total minus its own
    A = np.column_stack([np.ones(len(y)), X[order], y[order]])
    parts = [A[a:b] for a, b in zip(at, at[1:])]
    sums = np.array([(q * w[order[a:b], None]).T @ q for q, a, b in zip(parts, at, at[1:])])
    low, high = np.array([q[:, -1].min() for q in parts]), np.array([q[:, -1].max() for q in parts])
    for f, q in enumerate(parts):
        G, others = sums.sum(0) - sums[f], np.arange(folds) != f
        mean = G[0, 1:] / G[0, 0]
        C = G[1:, 1:] - G[0, 0] * np.outer(mean, mean)
        b = np.linalg.solve(C[:-1, :-1] + alpha * np.eye(X.shape[1]), C[:-1, -1])
        pred[order[at[f]:at[f + 1]]] = np.clip(mean[-1] + (q[:, 1:-1] - mean[:-1]) @ b, low[others].min(), high[others].max())
    return weighted_r2_score(y, pred, w)
