"""One column per name: which source columns answer which name in a scope.

A study asks for columns in one of three scopes:

* ``"source"``: every column of every source under its own prefixed name (``censo2021_population``); nothing is merged;
* ``"country"``: the names of the country schema (``population``, ``transit_share``): a source column that maps to the same country column joins the same name;
* ``"global"``: the global names; a country column with ``global: null`` has none and is left out.

:func:`plan` returns, per name, the source columns that can fill it; the value of each cell is chosen among them by :mod:`pycensus.compose`
(submunicipal first, then real > survey > accurate model > model, then best resolution). Every source keeps its prefixed columns, so nothing is lost.
Universe columns (:mod:`pycensus.universe`) are dropped from the plan unless ``universes=True``.

    from pycensus import resolve
    p = resolve.plan([acs5_dir, medsl_dir], scope="global")
    p["population"]          # [Candidate(source='acs5', column='population', ...)]
    resolve.names(p)         # the column list a map offers
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Literal

from pycensus import naming, universe

Scope = Literal["source", "country", "global"]


@dataclass(frozen=True)
class Candidate:
    """A source column that can fill a name.

    Attributes:
        source: Source (downloader folder) name.
        column: Column name in the source's own schema.
        data_type: ``real`` / ``survey`` / ``accurate_model`` / ``model`` (``None`` if the schema gives none).
        native_level: Native level of the column in the source (``None`` if the schema gives none).
    """

    source: str
    column: str
    data_type: str | None
    native_level: str | None


def plan(downloaders: Iterable[str | Path], scope: Scope = "country", universes: bool = False) -> dict[str, list[Candidate]]:
    """The names of a scope and the source columns that fill each.

    Args:
        downloaders: Downloader folders, in priority order (the order breaks the last tie in a cell).
        scope: ``"source"``, ``"country"`` or ``"global"``.
        universes: Keep universe columns (``*_universe``).

    Returns:
        ``{name: [Candidate, ...]}``; at most one entry per name, candidates in the given source order.
    """
    out: dict[str, list[Candidate]] = {}
    for d in map(Path, downloaders):
        cols = naming.load_columns(d / "schema.json")
        mapping = {"source": None, "country": naming.to_country(d), "global": naming.to_global(d)}[scope]
        for c, meta in cols.items():
            name = f"{d.name}_{c}" if mapping is None else mapping.get(c)
            if name is None or (not universes and universe.is_universe(name)):
                continue
            nl = meta.get("native_level") or (meta.get("native_levels") or [None])[0]
            out.setdefault(name, []).append(Candidate(d.name, c, meta.get("data_type"), nl))
    return out


def names(p: dict[str, list[Candidate]]) -> list[str]:
    """The column list of a plan, in the order the names first appear.

    Args:
        p: A plan from :func:`plan`.

    Returns:
        The names.
    """
    return list(p)


def duplicates(p: dict[str, list[Candidate]]) -> dict[str, list[Candidate]]:
    """The names that more than one source fills (the ones :mod:`pycensus.compose` has to choose in).

    Args:
        p: A plan from :func:`plan`.

    Returns:
        ``{name: candidates}`` for names with two or more candidates.
    """
    return {k: v for k, v in p.items() if len(v) > 1}
