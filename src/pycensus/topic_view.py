"""Topic views: one downloader per topic on top of a multi-topic census source.

A source such as ACS 5-year serves demography, economy, housing ... columns from one request. Its topic folders (``demography/population/regions/usa/acs5``,
``economy/income/regions/usa/acs5``, ...) are views: each lists its own columns in ``schema.json`` and calls the source with only those columns.
The source keeps one cache per region, in which every request adds only the columns it lacks, so two topics never download a column twice;
:func:`load_topics` asks the source once for the union of several views.

    from pycensus.demography.population.regions.usa import acs5 as pop
    from pycensus.economy.income.regions.usa import acs5 as income
    gdf = pop.load(aoi, level="tract")                                    # population columns only
    gdf = pop.load(aoi, level="tract", year=[2019, 2023])                 # several years, a ``year`` column
    from pycensus.topic_view import load_topics
    gdf = load_topics([pop, income], aoi=aoi, level="tract")              # one source request
"""
from __future__ import annotations
from typing import Any, Union

import importlib
import inspect
import json
from pathlib import Path
from typing import Callable, Iterable, Optional

import pandas as pd

KEEP_ALWAYS = ("GEOID", "geometry", "year")


def _features(schema_file: Path) -> list[str]:
    j = json.loads(schema_file.read_text(encoding="utf-8"))
    return [f["feature_name"] for f in (j["features"] if isinstance(j, dict) else j)]


class TopicView:
    """The downloader of one topic of one source.

    Args:
        client: Dotted module of the source client, e.g. ``pycensus.clients.us_census.acs5``.
        schema_file: ``schema.json`` of the view (its columns).
        function: Name of the client's load function.
    """

    def __init__(self, client: str, schema_file: str | Path, function: str = "load") -> None:
        """Read the view's schema and remember the client function to call."""
        self.client = client
        self.function = function
        self.schema_file = Path(schema_file)
        self.features = _features(self.schema_file)
        j = json.loads(self.schema_file.read_text(encoding="utf-8"))
        self._source_features = set(j.get("source_features", [])) if isinstance(j, dict) else set()

    def client_function(self) -> Callable:
        """The source's load function."""
        return getattr(importlib.import_module(self.client), self.function)

    def source_features(self) -> set[str]:
        """Every column name of the whole source (all its topics)."""
        if self._source_features:
            return self._source_features
        schema = getattr(importlib.import_module(self.client), "SCHEMA", None)
        return set(schema.columns) if schema is not None else set(self.features)

    def prefix(self) -> str:
        """Column prefix the source puts on its output (``acs_``), or an empty string."""
        schema = getattr(importlib.import_module(self.client), "SCHEMA", None)
        return f"{schema.prefix}_" if schema is not None and getattr(schema, "prefix", None) else ""

    def select(self, frame: pd.DataFrame, features: Optional[Iterable[str]] = None) -> pd.DataFrame:
        """Keep the geometry / id columns and the wanted columns (columns of other topics of the source are dropped).

        Args:
            frame: Result of the source's load function.
            features: Columns to keep (default: this view's).

        Returns:
            The frame without the columns of other topics.
        """
        mine = set(features if features is not None else self.features)
        others = self.source_features() - mine
        prefix = self.prefix()
        drop = [c for c in frame.columns if c not in KEEP_ALWAYS and (c in others or (prefix and c.startswith(prefix) and c[len(prefix):] in others))]
        return frame.drop(columns=drop)

    def load(self, *args: Any, year: Optional[Union[int, str, list]] = None, **kwargs: Any) -> Any:
        """Load the view's columns.

        Args:
            *args: Passed to the source's load function (``aoi`` ...).
            year: One year, ``"latest"``, or a list of years (one request each, a ``year`` column added, rows stacked).
            **kwargs: Passed to the source's load function.

        Returns:
            The source's result limited to this view's columns.
        """
        return load_topics([self], *args, year=year, **kwargs)


def make_view(client: str, schema_file: str | Path, function: str = "load") -> TopicView:
    """Build the :class:`TopicView` of a topic folder (called from the folder's ``__init__``).

    Args:
        client: Dotted module of the source client.
        schema_file: ``schema.json`` of the topic folder.
        function: Name of the client's load function.

    Returns:
        The view; its ``load`` is the folder's downloader.
    """
    return TopicView(client, schema_file, function)


def _one_year(view: TopicView, features: list[str], args, kwargs, year):
    kw = dict(kwargs)
    if year is not None:
        kw["year"] = year
    fn = view.client_function()
    if "features" in inspect.signature(fn).parameters and "features" not in kw:
        kw["features"] = features
    return view.select(fn(*args, **kw), features)


def load_topics(views: list, *args: Any, year: Optional[Union[int, str, list]] = None, **kwargs: Any) -> Any:
    """Load the columns of several topic views with one request per source and year.

    Views of the same source are merged into one call with the union of their columns; views of different sources are loaded separately and joined on
    ``GEOID`` when they share it.

    Args:
        views: Topic views (:class:`TopicView`) or the topic folders' modules (they expose ``VIEW``).
        *args: Passed to the source's load function.
        year: One year, ``"latest"``, or a list of years (a ``year`` column is added when a list is given).
        **kwargs: Passed to the source's load function.

    Returns:
        The columns of all views.
    """
    views = [getattr(v, "VIEW", v) for v in views]
    by_source: dict[tuple, list[TopicView]] = {}
    for v in views:
        by_source.setdefault((v.client, v.function), []).append(v)
    many = isinstance(year, (list, tuple))
    frames = []
    for group in by_source.values():
        features = sorted({f for v in group for f in v.features})
        parts = []
        for y in (list(year) if many else [year]):
            part = _one_year(group[0], features, args, kwargs, y)
            parts.append(part.assign(year=y) if many else part)
        frames.append(pd.concat(parts, ignore_index=True) if len(parts) > 1 else parts[0])
    out = frames[0]
    for other in frames[1:]:
        key = [c for c in ("GEOID", "year") if c in out.columns and c in other.columns]
        if key:
            out = out.merge(other[[c for c in other.columns if c in key or c not in out.columns]], on=key, how="outer")
    return out
