"""Degree of urbanisation computed from a population raster, for places the global GHSL products leave out."""
from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from shapely.geometry.base import BaseGeometry

#: (name, minimum density in inh/km2, minimum inhabitants): urban centre, then urban cluster
LEVELS = (("centre", 1500, 50000), ("cluster", 300, 5000))


def urban_area(raster: str | Path, bounds: Sequence[float], point: tuple[float, float], levels: Sequence[tuple[str, float, float]] = LEVELS,
               crs: str = "EPSG:3035", res: float = 1000.0, label: str = "") -> tuple[BaseGeometry, str]:
    """The urban area around a point: 4-neighbour grid cells above the density with enough inhabitants.

    Args:
        raster: Population counts raster.
        bounds: ``(min_lon, min_lat, max_lon, max_lat)`` of the grid.
        point: ``(lon, lat)`` of the town.
        levels: ``(name, density, inhabitants)`` in order of preference.
        crs: Equal-area CRS of the grid, in metres.
        res: Cell size in metres.
        label: Name printed with the totals.

    Returns:
        Geometry in WGS84 and ``urban <name>`` of the first level reached.

    Raises:
        KeyError: No level is reached.
    """
    import geopandas as gpd
    import numpy as np
    import rasterio
    from rasterio import features
    from rasterio.warp import Resampling, reproject
    from scipy import ndimage
    from shapely.geometry import shape
    from shapely.ops import unary_union

    with rasterio.open(raster) as src:
        corners = gpd.GeoSeries.from_xy([bounds[0], bounds[2]], [bounds[1], bounds[3]], crs=4326).to_crs(crs).total_bounds
        x0, y0 = np.floor(corners[0] / res) * res, np.floor(corners[1] / res) * res
        x1, y1 = np.ceil(corners[2] / res) * res, np.ceil(corners[3] / res) * res
        w, h = int((x1 - x0) / res), int((y1 - y0) / res)
        tr = rasterio.transform.from_origin(x0, y1, res, res)
        pop = np.zeros((h, w), dtype="float64")
        reproject(rasterio.band(src, 1), pop, src_transform=src.transform, src_crs=src.crs, dst_transform=tr, dst_crs=crs, resampling=Resampling.sum, dst_nodata=0)
    pop = np.nan_to_num(np.where(pop < 0, 0, pop))
    town = gpd.GeoSeries.from_xy([point[0]], [point[1]], crs=4326).to_crs(crs).iloc[0]
    out = {}
    for name, dens, tot in levels:
        lab, _ = ndimage.label(pop >= dens * (res / 1000) ** 2)
        r, c = rasterio.transform.rowcol(tr, town.x, town.y)
        k = lab[r, c]
        if k == 0:   # town cell below the threshold: take a neighbouring cluster
            k = lab[max(r - 1, 0):r + 2, max(c - 1, 0):c + 2].max()
        total = pop[lab == k].sum() if k else 0
        print(f"   {label} {name}: cluster pop {total:,.0f} (needs {tot:,})")
        if k and total >= tot:
            polys = [shape(g) for g, v in features.shapes((lab == k).astype("uint8"), mask=(lab == k), transform=tr)]
            out[name] = gpd.GeoSeries([unary_union(polys)], crs=crs).to_crs(4326).iloc[0]
    for name, _, _ in levels:
        if name in out:
            return out[name], f"urban {name}"
    raise KeyError(levels[-1][0])
