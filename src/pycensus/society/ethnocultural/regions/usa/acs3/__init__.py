"""Ethnocultural: US Census ACS 3-year (historical, through 2013) (1 columns).

A view of :mod:`pycensus.clients.us_census.acs3` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.us_census.acs3", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
