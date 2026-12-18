"""Ethnocultural: Departament d'Estadistica - Poblacio 2010-2025 (population by locality/year) (1 columns).

A view of :mod:`pycensus.clients.estadisticaad.estadisticaad` (see :mod:`pycensus.topic_view`): ``load`` asks the source for these columns only.
"""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.estadisticaad.estadisticaad", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
