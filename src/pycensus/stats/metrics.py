"""Scores of predictions: weighted R2, deviance skill and calibration of shares."""
from __future__ import annotations

import numpy as np


def weighted_r2_score(y: np.ndarray, pred: np.ndarray, w: np.ndarray) -> float:
    """Weighted R2 = 1 - SSE / SST (can be negative on new data).

    Args:
        y: Observed values.
        pred: Predictions.
        w: Weights.

    Returns:
        R2.

    Example:
        >>> weighted_r2_score(np.array([1., 2., 3.]), np.array([1., 2., 3.]), np.ones(3))
        1.0
    """
    y, pred, w = (np.asarray(a, float) for a in (y, pred, w))
    return float(1 - (w * (y - pred) ** 2).sum() / (w * (y - (w * y).sum() / w.sum()) ** 2).sum())


def binomial_deviance(share: np.ndarray, pred: np.ndarray, w: np.ndarray) -> float:
    """Weighted binomial deviance of predicted shares (weights = the number of trials, e.g. workers).

    Args:
        share: Observed shares in [0, 1].
        pred: Predicted shares.
        w: Weights (trials).

    Returns:
        Deviance (lower is better).
    """
    p = np.clip(np.asarray(pred, float), 1e-6, 1 - 1e-6)
    s = np.asarray(share, float)
    return float((np.asarray(w, float) * -2 * (s * np.log(p) + (1 - s) * np.log(1 - p))).sum())


def deviance_skill(share: np.ndarray, pred: np.ndarray, w: np.ndarray) -> float:
    """Skill = 1 - deviance of the prediction / deviance of the pooled rate (0 = no better than the average share, 1 = perfect).

    Args:
        share: Observed shares.
        pred: Predicted shares.
        w: Weights (trials).

    Returns:
        Skill.

    Example:
        >>> s = np.array([.1, .3]); deviance_skill(s, np.full(2, .2), np.ones(2))
        0.0
    """
    share, w = np.asarray(share, float), np.asarray(w, float)
    base = np.full_like(share, (w * share).sum() / w.sum())
    return float(1 - binomial_deviance(share, pred, w) / binomial_deviance(share, base, w))


def calibration(share: np.ndarray, pred: np.ndarray, w: np.ndarray) -> float:
    """Pooled predicted / pooled observed share (1 = unbiased, above 1 = over-predicts).

    Args:
        share: Observed shares.
        pred: Predicted shares.
        w: Weights (trials).

    Returns:
        Ratio.
    """
    w = np.asarray(w, float)
    return float((w * np.asarray(pred, float)).sum() / max((w * np.asarray(share, float)).sum(), 1e-12))
