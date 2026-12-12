"""Variables that are correlated with each other form one block: importance is measured per block, not per variable."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ._deps import need
from .metrics import weighted_r2_score as _wr2
from .models import heldout_predictions


def collinearity_blocks(X: pd.DataFrame, threshold: float = 0.5, sample: int = 60000, seed: int = 0) -> list[list[str]]:
    """Cluster columns with average linkage on 1 - |Spearman|, cut at ``1 - threshold``.

    Args:
        X: Variables.
        threshold: Minimum |Spearman| inside a block.
        sample: Rows used for the correlations.
        seed: Random seed of the sample.

    Returns:
        List of lists of column names.

    Example:
        >>> from pycensus.stats import synthetic
        >>> d = synthetic.make_census(1000, 10)
        >>> any({"density", "white"} <= set(b) for b in collinearity_blocks(d[["density", "white", "noise"]], 0.5))
        True
    """
    hier, = need("scipy.cluster.hierarchy")
    from scipy.spatial.distance import squareform
    S = (X.sample(min(sample, len(X)), random_state=seed) if len(X) > sample else X).corr(method="spearman").abs().fillna(0).to_numpy()
    D = 1 - S
    np.fill_diagonal(D, 0)
    D = (D + D.T) / 2
    lab = hier.fcluster(hier.linkage(squareform(D, checks=False), "average"), 1 - threshold, "distance")
    return [[c for c, l in zip(X.columns, lab) if l == k] for k in np.unique(lab)]


def block_importance(X: pd.DataFrame, y: np.ndarray, w: np.ndarray, groups: np.ndarray, blocks: list[list[str]], model: str = "gbm") -> pd.DataFrame:
    """Held-out R2 lost when one whole block is removed (leave-one-block-out).

    Args:
        X: Variables.
        y: Outcome.
        w: Weights.
        groups: Group label per row.
        blocks: Lists of column names (see ``collinearity_blocks``).
        model: Model of ``heldout_predictions``.

    Returns:
        Rows (block, size, r2_lost, r2_full); positive r2_lost = the block holds information the others do not.
    """
    y, w = np.asarray(y, float), np.asarray(w, float)
    base = _wr2(y, heldout_predictions(X, y, w, groups, model), w)
    rows = [(b[0], len(b), base - _wr2(y, heldout_predictions(X.drop(columns=b), y, w, groups, model), w)) for b in blocks]
    return pd.DataFrame(rows, columns=["block", "size", "r2_lost"]).sort_values("r2_lost", ascending=False).assign(r2_full=base)
