"""Custom fields for Euskadi census data that require mathematical operations.

Technical aspects:
    Only keeps a computed field whose inputs actually exist in
    ``schema.json`` (``population``, ``areaKm2``). Eustat
    also publishes language, household and age tables (see ``api.py``) that are
    not fetched yet.
"""

from __future__ import annotations

import pandas as pd


def compute_population_density(
    population: pd.Series,
    area: pd.Series,
) -> pd.Series:
    """Compute population density (people per square kilometer).

    Args:
        population: Total population
        area: Area in square kilometers

    Returns:
        Population density (people per km^2)
    """
    return population / area
