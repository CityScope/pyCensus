"""Ethnocultural: Eustat municipal statistics (BDE PXWeb) (13 columns).

A view of :mod:`pycensus.clients.eustat.eustat.municipal_indicators` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.eustat.eustat.municipal_indicators", Path(__file__).parent / "schema.json", "load_municipal_indicators")
load = VIEW.load
FEATURES = VIEW.features
