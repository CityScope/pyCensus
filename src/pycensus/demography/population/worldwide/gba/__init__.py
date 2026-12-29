"""Population estimated from the built floor area of GlobalBuildingAtlas (footprints and metrics: :mod:`pygeofeatures.buildings.worldwide.gba`).

    from pygeofeatures.buildings.worldwide import gba
    from pycensus.demography.population.worldwide.gba import built_surface_population
    b = gba.fill_heights(gba.load_buildings(aoi, cache_dir))
    built, prof = gba.built_area_raster(b, worldpop_tif)
    est, info = built_surface_population(built, worldpop, prof, census=polys)
"""
from pycensus.demography.population.worldwide.gba.population import built_surface_population

__all__ = ["built_surface_population"]
