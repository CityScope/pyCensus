"""Custom fields for Destatis (Statistisches Bundesamt) that require mathematical operations.

Technical aspects:
    Only :func:`compute_population_density`: other derived fields need base columns
    that :mod:`pycensus.germany.destatis.schema` has no GENESIS codes for.
"""

from __future__ import annotations

import pandas as pd


def compute_population_density(
    population: pd.Series,
    area: pd.Series,
) -> pd.Series:
    """Compute population density (people per square kilometer).

    Args:
        population: Total population (Bevoelkerung).
        area: Area in square kilometers.

    Returns:
        Population density (people per km²).
    """
    return population / area
