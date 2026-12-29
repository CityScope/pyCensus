"""Long-distance mode shares of Spain from the MITMA travel-time study, as ``SourceLayer`` s for ``pycensus.compose``.

The study tells the modes of the trips over 5 km only (road, conventional rail, high-speed rail, air, sea), so these are shares of those trips by zone of origin, not of all trips:
walking, cycling and most local transit are not in the files (see ``travel_times.mode_shares``). Where a place is served by rail only (no local buses), ``share_rail`` is a lower
bound of its transit share; where local buses or metro exist it adds the long-distance rail to them. Which places use it is decided later; each layer says what it covers.

    from pycensus.transport.mobility.regions.spain.mitma import long_distance
    long_distance.layers()                      # [SourceLayer("mitma_long_distance_rail", ...), SourceLayer("mitma_long_distance_air", ...)]
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from pathlib import Path
from typing import Iterable, Optional

from pycensus.compose import SourceLayer
from pycensus.transport.mobility.regions.spain.mitma import travel_times as tt

if TYPE_CHECKING:
    import pandas as pd

SCHEMA = Path(__file__).resolve().parent / "long_distance_schema.json"
COLUMNS = {"mitma_long_distance_rail": "share_rail", "mitma_long_distance_air": "share_air"}


def zone_shares(dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, trips_per_segment: Optional[float] = None) -> pd.DataFrame:
    """The mode shares of the trips over 5 km by zone of origin (``travel_times.mode_shares``) joined to the zone polygons (``ID``, EPSG:4326)."""
    sh = tt.mode_shares("origin_zone", dates=dates, cache_dir=cache_dir, trips_per_segment=trips_per_segment)
    z = tt.zones(cache_dir)[["ID", "geometry"]]
    return z.merge(sh, left_on="ID", right_index=True, how="inner")


def layers(dates: Optional[Iterable[str]] = None, cache_dir: Optional[str] = None, trips_per_segment: Optional[float] = None) -> list:
    """One ``SourceLayer`` for the rail share and one for the air share of the trips over 5 km (zones of origin; municipalities, some with districts).

    Args:
        dates: Days of the study to read (``None``: six spread over the year; each file is 12-140 MB).
        cache_dir: Cache folder.
        trips_per_segment: Trips a non-road segment stands for (``None``: the mean of a road segment of the same distance bin; see ``travel_times.mode_shares``).
    """
    g = zone_shares(dates, cache_dir, trips_per_segment)
    return [SourceLayer(name, g[["ID", col, "geometry"]].dropna(subset=[col]), col, SCHEMA, submunicipal=False) for name, col in COLUMNS.items()]
