"""Ethnocultural: CBS Census 2022 (locality-level, 2021 boundary vintage) (15 columns).

A view of :mod:`pycensus.clients.cbs.cbs` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.cbs.cbs", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
