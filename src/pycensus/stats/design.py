"""Design-matrix helpers: splines, weighted standardising, group demeaning."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._deps import need


def spline_basis(x: np.ndarray, n_knots: int = 4, quantile: bool = False) -> np.ndarray:
    """Cubic spline basis of one variable; missing values take the median.

    Args:
        x: 1-D values.
        n_knots: Number of knots (columns = n_knots + 1).
        quantile: Knots at quantiles (True) or evenly spaced (False).

    Returns:
        Array (len(x), n_knots + 1).

    Example:
        >>> spline_basis(np.arange(100.0), 5).shape
        (100, 6)
    """
    pre, = need("sklearn.preprocessing")
    x = np.asarray(x, float)
    x = np.where(np.isfinite(x), x, np.nanmedian(x))
    return pre.SplineTransformer(n_knots=n_knots, degree=3, include_bias=False,
                                 knots="quantile" if quantile else "uniform").fit_transform(x[:, None])


def standardise(x: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Weighted z-score (weighted mean 0, weighted SD 1).

    Args:
        x: 1-D values without missing values.
        w: Weights.

    Returns:
        Standardised values.
    """
    x = np.asarray(x, float)
    w = np.asarray(w, float)
    mu = (w * x).sum() / w.sum()
    return (x - mu) / np.sqrt((w * (x - mu) ** 2).sum() / w.sum())


def group_demean(A: np.ndarray, w: np.ndarray, groups: np.ndarray) -> np.ndarray:
    """Subtract the weighted group mean (group fixed effects) from a vector or every column of a matrix.

    Args:
        A: 1-D or 2-D array.
        w: Weights.
        groups: Group label per row (any hashable).

    Returns:
        Array of the same shape as ``A``.

    Example:
        >>> group_demean(np.array([1.0, 3.0, 10.0, 14.0]), np.ones(4), ["a", "a", "b", "b"]).tolist()
        [-1.0, 1.0, -2.0, 2.0]
    """
    A = np.asarray(A, float)
    w = np.asarray(w, float)
    idx = pd.factorize(np.asarray(groups))[0]
    ng = idx.max() + 1
    sw = np.maximum(np.bincount(idx, w, ng), 1e-12)
    if A.ndim == 1:
        return A - (np.bincount(idx, w * A, ng) / sw)[idx]
    mu = np.vstack([np.bincount(idx, w * A[:, j], ng) for j in range(A.shape[1])]).T / sw[:, None]
    return A - mu[idx]
