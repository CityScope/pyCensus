"""Universe columns: the denominators of shares.

A share (``_share``, ``_rate``, ``_per_<unit>``) is a numerator over a **universe**, the count it is a part of. The universe is a normal count column
of the same source (``relative_to`` names it) or, for the whole population, a global column such as ``population``. Pure denominators that no map should
list on their own, such as the total of a census table, are named ``<subject>_universe`` (``age_universe``, ``hh_size_universe``):

* they resample like every count (summed up, split by the table's weight down);
* a share is recomputed from numerator and universe after resampling, never averaged (see :mod:`pycensus.resample`);
* they stay in the data but are hidden from map menus (:func:`visible`).

    from pycensus import universe
    universe.name("age")                                 # 'age_universe'
    universe.is_universe("toronto_age_universe")         # True (a source prefix is allowed)
    universe.visible(["population", "age_universe"])     # ['population']
    universe.of(features, "age25To29")                   # 'age_universe'
"""
from __future__ import annotations

from typing import Iterable, Optional

SUFFIX = "_universe"


def name(subject: str) -> str:
    """Name of the universe column of a table.

    Args:
        subject: Short name of what the table counts, e.g. ``"age"``.

    Returns:
        ``"<subject>_universe"``.
    """
    return subject + SUFFIX


def is_universe(column: str) -> bool:
    """Whether a column is a universe column (a source prefix before the name is allowed).

    Args:
        column: Column name.

    Returns:
        True when the name ends with ``_universe``.
    """
    return column.endswith(SUFFIX)


def visible(columns: Iterable[str]) -> list[str]:
    """The columns a map or a menu lists: everything but universe columns.

    Args:
        columns: Column names.

    Returns:
        The names without universe columns, in the given order.
    """
    return [c for c in columns if not is_universe(c)]


def of(features: Iterable[dict], column: str) -> Optional[str]:
    """The universe a column is relative to.

    Args:
        features: The ``features`` list of a source schema.
        column: ``feature_name`` of the share or part.

    Returns:
        The ``relative_to`` column, ``None`` when the column has none or is unknown.
    """
    for f in features:
        if f.get("feature_name") == column:
            return f.get("relative_to")
    return None


def problems(features: list[dict], global_names: Iterable[str] = ()) -> list[str]:
    """Check the universes of a source schema.

    A ``relative_to`` must name a column of the schema or a global column, and a universe column must be a count.

    Args:
        features: The ``features`` list of a source schema.
        global_names: Global ``feature_name`` values that a universe may also name.

    Returns:
        One message per problem; empty when all is well.
    """
    have = {f["feature_name"]: f for f in features}
    ok = set(have) | set(global_names)
    out = []
    for f in features:
        r = f.get("relative_to")
        if r and r not in ok:
            out.append(f"{f['feature_name']}: relative_to {r} is not a column of the schema or a global column")
        if is_universe(f["feature_name"]) and f.get("type") != "count":
            out.append(f"{f['feature_name']}: a universe column is a count")
    return out
