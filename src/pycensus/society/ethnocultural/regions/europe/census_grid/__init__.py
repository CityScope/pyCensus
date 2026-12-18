"""Ethnocultural: Eurostat Census 2021 population grid, 1 km (GEOSTAT / Census hub, V3) (4 columns).

A view of :mod:`pycensus.clients.eurostat.census_grid` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.eurostat.census_grid", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
