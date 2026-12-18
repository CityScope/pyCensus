"""ACS 5-year estimates: American Community Survey source.

Importing this module registers the ``gdf.acs`` GeoDataFrame accessor (see
:mod:`pycensus.accessors`). Use :func:`load` to fetch data.
"""

from pycensus.accessors import register_source_accessor
from pycensus.clients.us_census.acs1.loader import load
from pycensus.clients.us_census.acs1.schema import SCHEMA

register_source_accessor(SCHEMA)

__all__ = ["load", "SCHEMA"]
