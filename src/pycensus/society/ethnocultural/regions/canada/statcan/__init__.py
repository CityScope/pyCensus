"""Ethnocultural: Statistics Canada 2021 Census of Population -- Population and dwelling counts (PID 98-10-0002) (1 columns).

A view of :mod:`pycensus.clients.statcan.statcan` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.statcan.statcan", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
