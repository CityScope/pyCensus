"""Settlement: degree of urbanisation, settlement year, built surface and building height.

The classes of the degree of urbanisation are those of the UN method (GHSL SMOD): rural (very low density, low density, rural cluster), suburban or
peri-urban, urban cluster (semi-dense, dense) and urban centre. They give the settlement size of a polygon (``geohierarchy.resolution``) and the class
of a place.

    from pycensus.land import urbanization
    cells = urbanization.load(aoi)                  # 1 km cells: lon, lat, smod (GHSL code), cls (1 rural ... 4 urban centre)
    cls = urbanization.sample(lon, lat)             # class at points, 0 where the grid has no land
    smod = urbanization.sample_smod(lon, lat)       # GHSL code at points
    res = urbanization.polygon_resolution(polygons) # high / medium / low / very low label of each polygon

Sources in ``worldwide/``: ``ghsl_smod`` (the functions above), ``wsf_evolution`` and ``ghsl_built``, each of the last two with ``download(aoi)`` of a
clipped GeoTIFF. ``from_population`` derives urban areas from a population raster.
"""
from __future__ import annotations

from .worldwide import ghsl_built, ghsl_smod, wsf_evolution
from .worldwide.ghsl_smod import CLASS_NAMES, EPOCHS, SMOD_TO_CLASS, download, load, polygon_resolution, sample, sample_smod, simple_class

__all__ = ["CLASS_NAMES", "EPOCHS", "SMOD_TO_CLASS", "download", "ghsl_built", "ghsl_smod", "load", "polygon_resolution", "sample", "sample_smod",
           "simple_class", "wsf_evolution"]
