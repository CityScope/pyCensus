"""VerBindungen project static working population (commuters), 1km x 1km grid, for Germany."""

from pycensus.transport.mobility.regions.germany.verbindungen.loader import download_grid, load

__all__ = ["download_grid", "load"]
