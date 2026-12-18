"""How much of a share (or any rate) is explained by blocks of variables, in and out of sample, with spatial folds.

Blocks are named groups of columns (``level of service``, ``density``, ``census``). A model is a tuple of block names; a block can enter with its square and a block with many
columns can be reduced to the ``k`` columns most correlated with the outcome, chosen on the training units of each fold only (so the selection cannot leak into the test units).

    out = explained_by_blocks(y, w, {"L": Block(los, square=True), "D": Block(dens, square=True), "C": Block(census, select=5)},
                              {"los": ("L",), "los_density_census": ("L", "D", "C")}, fold)
    out["los"]["r2_cv"], out["los"]["r2_in_sample"]
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np


@dataclass
class Block:
    """A block of variables: ``values`` (n,) or (n, k); ``square`` adds the squares; ``select`` keeps the k columns most correlated with the outcome (per training fold)."""

    values: np.ndarray
    square: bool = False
    select: Optional[int] = None


def weighted_corr(x: np.ndarray, y: np.ndarray, w: np.ndarray) -> float:
    """Weighted Pearson correlation."""
    mx, my = np.average(x, weights=w), np.average(y, weights=w)
    c = np.average((x - mx) * (y - my), weights=w)
    return float(c / (np.sqrt(np.average((x - mx) ** 2, weights=w) * np.average((y - my) ** 2, weights=w)) + 1e-12))


def weighted_r2(y: np.ndarray, pred: np.ndarray, w: np.ndarray) -> float:
    """1 - weighted squared error / weighted variance around the weighted mean."""
    m = np.average(y, weights=w)
    return float(1 - np.sum(w * (y - pred) ** 2) / max(np.sum(w * (y - m) ** 2), 1e-300))


def ridge_wls(X: np.ndarray, y: np.ndarray, w: np.ndarray, ridge: float = 0.02) -> np.ndarray:
    """Weighted least squares with a light ridge (relative to the total weight; the intercept is not penalised): ``[intercept, coefficients]``. Small places have few units."""
    X1 = np.c_[np.ones(len(X)), X]
    R = ridge * w.sum() * np.eye(X1.shape[1])
    R[0, 0] = 0
    A = X1.T @ (X1 * w[:, None]) + R + 1e-9 * np.eye(X1.shape[1])
    return np.linalg.solve(A, X1.T @ (w * y))


def top_columns(C: np.ndarray, y: np.ndarray, w: np.ndarray, k: int) -> np.ndarray:
    """Indices of the ``k`` columns of ``C`` with the largest absolute weighted correlation with ``y``."""
    r = np.array([abs(weighted_corr(C[:, j], y, w)) for j in range(C.shape[1])])
    return np.argsort(-r)[:k]


def _design(blocks: dict, parts: Sequence[str], train: np.ndarray, y: np.ndarray, w: np.ndarray) -> np.ndarray:
    cols = []
    for p in parts:
        b = blocks[p]
        V = np.asarray(b.values, float)
        V = V[:, None] if V.ndim == 1 else V
        if b.select:
            V = V[:, top_columns(V[train], y[train], w[train], b.select)]
        cols.append(np.hstack([V, V ** 2]) if b.square else V)
    return np.hstack(cols)


def explained_by_blocks(y: np.ndarray, w: np.ndarray, blocks: dict, models: dict[str, Sequence[str]], fold: np.ndarray, ridge: float = 0.02) -> dict:
    """Weighted R2 of each model, out of sample (``r2_cv``: the folds of ``fold`` held out in turn) and in sample (``r2_in_sample``).

    Args:
        y: Outcome (n,). w: Weights (n,). blocks: ``{name: Block}``. models: ``{model name: block names}``. fold: Fold label of each unit (spatial folds: whole neighbourhoods together).
    """
    y, w, fold = np.asarray(y, float), np.asarray(w, float), np.asarray(fold)
    out: dict = {}
    for name, parts in models.items():
        res = {}
        for mode in ("r2_cv", "r2_in_sample"):
            pr = np.zeros(len(y))
            for k in (np.unique(fold) if mode == "r2_cv" else [None]):
                tr = fold != k if k is not None else np.ones(len(y), bool)
                te = fold == k if k is not None else np.ones(len(y), bool)
                X = _design(blocks, parts, tr, y, w)
                mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-9
                Xs = (X - mu) / sd
                b = ridge_wls(Xs[tr], y[tr], w[tr], ridge)
                pr[te] = np.c_[np.ones(te.sum()), Xs[te]] @ b
            res[mode] = weighted_r2(y, pr, w)
        out[name] = res
    return out
