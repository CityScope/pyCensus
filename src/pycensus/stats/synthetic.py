"""Small synthetic census table for examples and tests."""
from __future__ import annotations

import numpy as np
import pandas as pd


def make_census(n: int = 3000, n_groups: int = 30, seed: int = 0) -> pd.DataFrame:
    """Block-group-like table: density, income, poverty, a variable correlated with density (``white``), a group (metro) and a score driven by density and income.

    Args:
        n: Rows.
        n_groups: Number of groups (metros).
        seed: Random seed.

    Returns:
        DataFrame with density, income, poverty, kids, old, year_built, white, noise, score, w (weight) and group.

    Example:
        >>> make_census(100, 5).shape[0]
        100
    """
    rng = np.random.default_rng(seed)
    g = rng.integers(0, n_groups, n)
    density = rng.normal(size=n) + rng.normal(size=n_groups)[g]
    income = -0.4 * density + rng.normal(size=n)
    poverty = -0.5 * income + rng.normal(size=n)
    year = 0.5 * density + rng.normal(size=n)
    return pd.DataFrame({"density": density, "income": income, "poverty": poverty, "kids": rng.normal(size=n), "old": rng.normal(size=n), "year_built": year,
                         "white": -0.6 * density + 0.3 * income + rng.normal(size=n), "noise": rng.normal(size=n),
                         "score": 40 + 15 * density - 3 * income + 2 * year + rng.normal(0, 5, n), "w": rng.integers(300, 3000, n).astype(float), "group": g})
