"""Combine correlated controls into a few factors (weighted PCA)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .design import standardise


def weighted_pca(X: pd.DataFrame, w: np.ndarray, k: int = 2) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """Weighted principal components of standardised columns (e.g. income, poverty, construction year -> a socio-economic factor).

    Args:
        X: Columns without missing values.
        w: Weights (population).
        k: Number of components.

    Returns:
        (scores (n, k) as PC1.., explained-variance share of every component, loadings (columns x k)).

    Example:
        >>> rng = np.random.default_rng(0); a = rng.normal(size=300)
        >>> X = pd.DataFrame({"a": a, "b": a + .1 * rng.normal(size=300), "c": rng.normal(size=300)})
        >>> s, ev, ld = weighted_pca(X, np.ones(300), 1); float(ev.iloc[0]) > 0.6
        True
    """
    w = np.asarray(w, float)
    Z = np.column_stack([standardise(X[c].to_numpy(float), w) for c in X])
    ev, vec = np.linalg.eigh((Z * w[:, None]).T @ Z / w.sum())
    o = np.argsort(ev)[::-1]
    ev, vec = ev[o], vec[:, o]
    pcs = [f"PC{i + 1}" for i in range(k)]
    return pd.DataFrame(Z @ vec[:, :k], columns=pcs, index=X.index), pd.Series(ev / ev.sum(), name="explained"), pd.DataFrame(vec[:, :k], index=X.columns, columns=pcs)
