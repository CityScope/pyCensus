# Settlement layers

No key is needed.

```python
from pycensus.land import urbanization

area = (-71.11, 42.36, -71.09, 42.37)
cells = urbanization.load(area)                  # lon, lat, smod, cls
cls = urbanization.sample([-71.1], [42.365])     # class 1-4 at points, 0 = no land
year = urbanization.wsf_evolution.download(area)
surface = urbanization.ghsl_built.download(area, epoch=2000)
```

## Degree of urbanisation

GHS-SMOD, 1 km. The global file (36 MB) is downloaded once.

| Function | Returns |
|---|---|
| `load` | 1 km cells of an area |
| `sample`, `sample_smod` | class or GHSL code at points |
| `polygon_resolution` | high / medium / low / very low label of each polygon |
| `from_population.urban_area` | urban area around a point, from a population raster |

| Class | GHS-SMOD codes |
|---|---|
| 4 urban centre | 30 |
| 3 urban cluster | 23 (dense), 22 (semi-dense) |
| 2 suburban or peri-urban | 21 |
| 1 rural | 13, 12, 11 |
| 0 no land | 10 (water), no data |

## Labels of a dataset

```python
from pycensus import compose

labelled = compose.label_polygons(polygons, "my_source")   # polygons: a GeoDataFrame of native zones
```

It adds `source`, `resolution` (0 very low to 3 high, -1 unknown) and `resolution_name` to every row. `labels` gives your own labels, and then nothing is downloaded.

## Rasters

Each function returns the path of a GeoTIFF with the pixels that touch the box of the area.

| Layer | Value | Pixel | Years | Coordinates | Nodata |
|---|---|---|---|---|---|
| `wsf_evolution` | year of first settlement | 30 m | 1985 to 2015 | EPSG:4326 | 0 (no settlement or no data) |
| `ghsl_built` | built surface, m² per cell | 100 m | 1975 to 2030 every 5, 2025 and 2030 projected | Mollweide | as published |

The settlement year is what the satellite shows in a 30 m pixel. It is not the construction date of a building.

The building height of GHSL, GHS-BUILT-H, is in `pygeofeatures.buildings.worldwide.ghsl_height`.

To put a layer on your polygons use `pygeofeatures.clients.raster.sample`.

## Sources

| Source | Licence | URL |
|---|---|---|
| GHS-SMOD R2023A (European Commission, JRC) | open data | <https://human-settlement.emergency.copernicus.eu/> |
| GHS-BUILT-S R2023A (European Commission, JRC) | CC BY 4.0 | <https://human-settlement.emergency.copernicus.eu/> |
| World Settlement Footprint Evolution (DLR) | CC BY 4.0 | <https://download.geoservice.dlr.de/WSF_EVO/> |
