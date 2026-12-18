# Geometry levels

A **level** is a set of polygons: states, counties, tracts, places. pyCensus keeps three layers of level names, like the column schemas. Mapping always points **up**: nothing above lists what is below.

| Layer | File | Says |
|---|---|---|
| Source | the source's `schema.json` | which levels it publishes natively |
| Country | `geometry/census_units/regions/<country>/schema.json` | the country's own level names, each with the global name it renames (or `null`; only `block` may lack a country level) |
| Global | the global names only | `nation`, `region`, `subregion`, `municipality`, `district`, `section`, `block` |

There are no global geometries: a global name only renames a country level. `to_global("county", "usa")` is `["subregion", "municipality"]` (a level can stand for several global names: the county covers the whole country, so it is also the US municipality rung); `from_global("subregion", "usa")` is `county`. `place` has no global name.

## Country schema

```json
{"level": "group", "country": "usa",
 "levels": {"county": {"global": "subregion", "info": "...", "geometry": "tiger"},
            "puma":   {"global": null, "info": "...", "geometry": "tiger"}}}
```

* `levels`: the country's level names. `global` is a global name, a list of names, or `null`; each global name is used by at most one level. `geometry` is the name of the subfolder that provides the polygons.
** Levels are **flat**. They are not a chain. Places, PUMAs and school districts are levels like any other.

## Connections are measured, not declared

No file says how levels connect. When a column is resampled, the operation measures the connection on the polygons it loads anyway, inside the AOI, and only for the few levels that reach rule 3 below.

A connection is **complete** when:

1. every polygon of the finer level lies inside one polygon of the coarser level;
2. every polygon of the coarser level is the merge of finer polygons: the polygons need not be the same, but the finer level has no gaps, so the areas of a coarse polygon's children add up to its own area (2 % difference is accepted);
3. no polygon crosses a boundary of the other level, so the boundaries match (a 100 m tolerance absorbs differences between sources).

A tract is complete with its county; a place is not (places leave gaps and can cross county lines). `geohierarchy.connections.connection_report(fine, coarse, tol_m=100)` returns `contained`, `crossing` and
`ratio_min` / `ratio_max` (smallest and largest ratio of the children's area to the coarse polygon's own area). `is_complete(report, max_diff=0.02)` is the yes/no. The measures live in geohierarchy and work on polygons, H3 cells and raster grids without building polygons for the last two (cell and pixel centres are looked up directly). `GeoHierarchy.add_level` detects the kind of what it is given (GeoDataFrame, H3 id array or table, raster), and `GeoHierarchy.connection(fine, coarse, aoi)` / `.uncovered(target, source, aoi)` cache the results.

## Which level a column is resampled from

`levels.choose_source(country, target, native, load, existing, aoi)` applies, in order (`load(level)` returns a level's polygons; nothing is loaded for rules 0 and 1):

0. A column already at the target is **kept**.
1. A column the census publishes **natively** at the target is downloaded. If you ask for county and tract and the source has both, both are downloaded; nothing is summed up.
2. Otherwise **finer before coarser** (smaller median polygon inside the AOI).
3. **Complete connections** before incomplete ones, measured on the polygons.
4. The least **uncovered area**, measured only inside the AOI (`uncovered_fraction`). A place layer that covers the whole AOI can beat a county layer for that AOI.

## Add a level, a source or a country

**A level to a country**
1. Add it to `levels` in the country's `schema.json` (`global`, `info`, `geometry`).
2. Put the polygon downloader in `geometry/census_units/regions/<country>/<geometry>/` and name that folder in `geometry`.

**A source**
1. In the source's `schema.json` give each column `native_levels` (the country's own level names it is published at, finest first); other levels are resampled.
2. Use the country's level names in the loader. Never add a global name to a source.

**A country**
1. Create `geometry/census_units/regions/<country>/schema.json` as above.
2. Give each level a `global` name only where the country has a real equivalent. A country may lack rungs; do not repeat a level to fill one.
3. Add a test in `tests/test_levels.py` that the global names are unique.

Single-country work (a country's map or study) uses the **country** names. Only comparisons across countries use the global ones.

## Parts of a country (Euskadi, Catalonia, a city)

A part of a country sits in the country's folder, like the data does (`regions/spain/euskadi/`), and its key is `"spain/euskadi"`. Its `schema.json` has `"country"` and `"subregion"` and each level says which country level it is instead of naming a global level:

```json
{"level": "group", "country": "spain", "subregion": "euskadi",
 "levels": {"territory": {"country_level": "province", "info": "...", "geometry": "eustat"},
            "comarca":   {"country_level": null, "info": "...", "geometry": null}}}
```

The global names come from the country (`to_global("province", "spain")`), so `resolve("subregion", "spain/euskadi")` is `territory`. A level with no country equivalent (`comarca`) keeps its own name only. A part never repeats the country's global names.
