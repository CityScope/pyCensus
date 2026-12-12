"""Ethnocultural: City of Toronto Neighbourhood Profiles (2021 Census of Population, 158 neighbourhoods) (62 columns).

A view of :mod:`pycensus.clients.toronto` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.toronto", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
