"""Ethnocultural: US Census ACS 5-year (5 columns).

A view of :mod:`pycensus.clients.us_census.acs5` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.us_census.acs5", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
