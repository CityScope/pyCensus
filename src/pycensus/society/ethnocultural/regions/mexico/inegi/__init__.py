"""Ethnocultural: INEGI Censo de Poblacion y Vivienda 2020 (10 columns).

A view of :mod:`pycensus.clients.inegi.inegi` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.inegi.inegi", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
