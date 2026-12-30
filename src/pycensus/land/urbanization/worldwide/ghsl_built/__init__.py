"""GHSL built-up surface (European Commission, JRC, R2023A), 100 m.

``GHS-BUILT-S`` is the built surface of each cell in square metres, epochs 1975 to 2030 (Mollweide).
The building height of the same family, GHS-BUILT-H, is in :mod:`pygeofeatures.buildings.worldwide.ghsl_height`.

Pesaresi, M. et al. (2024). Advances on the Global Human Settlement Layer by joint assessment of Earth
Observation and population survey data. International Journal of Digital Earth 17 (1).
"""

from .loader import EPOCHS, download

__all__ = ["EPOCHS", "download"]
