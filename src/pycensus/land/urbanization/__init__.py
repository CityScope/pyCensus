"""Degree of urbanisation (``pycensus.land.urbanization``): the settlement class of every 1 km cell of the world.

The classes are those of the UN degree-of-urbanisation method (GHSL SMOD): rural (very low density, low density, rural cluster), suburban or peri-urban,
urban cluster (semi-dense, dense) and urban centre. They are used to measure how big a native polygon is in settlement terms
(``geohierarchy.resolution``: rural-equivalent cells, which gives the high / medium / low / very low resolution label of the polygons of any source),
and as a class of the places in fits and maps.

    from pycensus.land import urbanization
    pts = urbanization.load(aoi)                          # GeoDataFrame of the 1 km cells of the AOI: lon, lat, smod (GHSL code), cls (1 rural ... 4 urban centre)
    cls = urbanization.sample(lon, lat)                   # class (1-4) at points, 0 where the grid has no land
    smod = urbanization.sample_smod(lon, lat)             # the GHSL code (30 urban centre ... 11 very low density rural, 10 water) at points
    res = urbanization.polygon_resolution(polygons)       # high / medium / low / very low label of each polygon (needs ``polygons`` in any CRS)

Source: ``worldwide/ghsl_smod`` (European Commission, JRC, GHS-SMOD R2023A, 1 km, Mollweide). Open data, no key; the global file (36 MB) is downloaded once.
"""
from __future__ import annotations

from .worldwide.ghsl_smod import (CLASS_NAMES, EPOCHS, SMOD_TO_CLASS, download, load, polygon_resolution, sample, sample_smod, simple_class)

__all__ = ["CLASS_NAMES", "EPOCHS", "SMOD_TO_CLASS", "download", "load", "polygon_resolution", "sample", "sample_smod", "simple_class"]
