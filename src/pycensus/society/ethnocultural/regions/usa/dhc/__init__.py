"""Ethnocultural: US Census DHC 2020 (7 columns).

A view of :mod:`pycensus.clients.us_census.dhc` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.us_census.dhc", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
