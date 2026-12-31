# pyCensus

Census data of many countries in one shared schema, organised by topic.

```bash
pip install "pycensus @ git+https://github.com/CityScope/pyCensus.git"
```

## Try it

Nothing to install: each notebook installs the package and downloads its data on Google Colab.

| Notebook | |
|---|---|
| Cambridge: census layers and statistics | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/CityScope/pyCensus/blob/main/examples/cambridge_census/cambridge_census.ipynb) |
| Census of other countries | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/CityScope/pyCensus/blob/main/examples/other_countries/other_countries.ipynb) |
| Statistics of census tables | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/CityScope/pyCensus/blob/main/examples/statistics/statistics.ipynb) |

Documentation and API reference: https://cityscope.github.io/pyCensus/

---

Settlement layers of GHSL and WSF are in `pycensus.land.urbanization`. Buildings, land use, protected areas, terrain, streets and tracks: [pygeofeatures](https://cityscope.github.io/pyGeoFeatures/).

Common-schema census loaders for the [geohierarchy](../geohierarchy) package.

Each source loads national/regional census (or census-like) data into a plain
`GeoDataFrame` with a `GEOID` column and prefixed attribute columns, ready
for `geohierarchy.GeoHierarchy.add_level`. Importing a source registers a
matching accessor on the GeoDataFrame, e.g.:

```python
from pycensus.demography.population.regions.usa import acs5

gdf = acs5.load(aoi=my_aoi, level="tract")      # the population columns of the ACS 5-year, one folder per topic
gdf.acs5["population"]                  # raw values
gdf.acs5["population"].density          # value / geometry area (m2)
gdf.acs5["poverty_below_1_00"].relative # value / its registered total column
```

Downloaders are organised by topic: `pycensus/<domain>/<topic>/<worldwide|regions>/<country>/<source>/` (domains: demography, society, economy,
transport, land, geometry). `pycensus.clients.<country>` only holds the code the sources of a country share (API access, constants, boundaries, helpers).

Logical column names (`population`, `households`, `gdp`, ...) are shared
across sources and countries wherever the underlying concept matches, so a
downstream consumer doesn't need to know whether a value came from the US
ACS or Spain's INE census.

## Countries implemented

United States (ACS 5-year, 2020 Decennial DHC, LODES RAC/WAC), Mexico
(INEGI Census 2020), Spain (INE Census 2021), Israel (CBS Census 2022),
Germany (Destatis Census 2022 + Bundesagentur commuting data), Euskadi/Basque
Country (Eustat Census 2021), Canada (StatCan), Chile (INE/CASEN/SII),
Andorra, Taiwan, the EU (Eurostat Census 2021 1 km grid, LAU, NUTS indicators), plus worldwide WorldPop gridded population as a fallback
for anywhere else.

## Documentation

* `docs/GLOBAL_CENSUS_COLUMNS.md` -- every global column (definition, type, unit, resampling, which country sources supply it, which none does). Generated: `python tools/generate_column_docs.py`.
* `docs/AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md` -- how to add a new census or other source, what to search online, what to do when a source needs an API key (for AI agents and people).
* `docs/theory/resolution.md` -- the resolution classes: high, medium, low, very low.
* Site: `mkdocs serve` (API reference from the docstrings).
* `tools/census_coverage.py` -- which global columns a result table fills (the census-gap monitor).

## Install

```bash
uv sync
```

or, with plain pip:

```bash
pip install -e .
```

Optional statistics (which census variables go with an outcome such as a transit score, with correlated variables taken into account):

```bash
pip install -e ".[stats]"      # adds scipy, scikit-learn, pyproj  (examples/statistics/statistics.ipynb runs every call in seconds)
```

```python
from pycensus import stats
X = stats.prepare.ratio_columns(df, columns)                       # counts -> shares, money/density -> log
stats.screening.univariate(X, y, w)                                # one variable at a time (weighted R2, Spearman)
stats.models.heldout_r2(X, y, w, metro)                            # ridge / gradient boosting / within-metro, scored on unseen metros
blocks = stats.blocks.collinearity_blocks(X)                       # variables that move together
stats.blocks.block_importance(X, y, w, metro, blocks)              # R2 lost when a whole block is removed
stats.outcomewide.effects(Y, score, w, metro, controls)            # every variable as an outcome of the score, group-clustered bootstrap
D = stats.density.buffer_densities(lon, lat, pop, workplaces, ulon, ulat)  # people / workplaces / both per km2 within 0.5-10 km
stats.density.scan_radii(D, score, w, metro)                       # which radius works best as a control
cs = stats.chain.evaluate_control_sets(blocks, y, w, metro, targets, "density", base)   # every subset of control blocks once
cs.orders(); cs.shapley(); cs.table()                              # all orders (relative influence vs density), order-free share of the fit
stats.decomposition.gelbach(X, y, w, metro, control_groups)        # raw effect = part explained by each control group + what is left
stats.factors.weighted_pca(X, w, 2)                                # correlated controls as factors
stats.attribution.shap_blocks(X, y, w, metro, blocks)              # boosting + SHAP per block (extra: pip install ".[stats-boosting]")
stats.spatial.residual_moran(x, y, residual)                       # is a geographic term needed
```

## API keys

Some sources need an API key or token. Keys are resolved in order: an
explicit argument, then an environment variable, then a `key_name` entry in
`api_keys.json` at the package root (see
`pycensus.api_keys.resolve_api_key`). `api_keys.json` is gitignored -- copy
the keys you have into your own local copy; nothing is required for sources
that don't need auth.

## Usage

```python
import pycensus
from pycensus.demography.population.regions.usa import acs5

gdf = acs5.load(aoi=my_aoi, level="tract")
```

Each source's loader returns a plain GeoDataFrame with a `GEOID` id column
and prefixed attribute columns -- pass it straight to
`geohierarchy.GeoHierarchy.add_level` (using the source's
`SCHEMA.aggregations()` for the `agg` argument) to build a hierarchy, or use
it standalone.

## Tests

```bash
uv run pytest
```

## Adding a new country / census API

See [`docs/AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md`](docs/AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md) for the
step-by-step guide to wiring up a new national census source.

## Use as a library

pyCensus never writes into the current working directory. Every loader takes `cache_dir` (parquet cache) and/or
`data_dir` (raw downloads); when omitted they resolve, in order:

1. the explicit argument;
2. the cache root of `geohierarchy` (`geohierarchy.cache`: `set_cache_root(path)`, else the environment variable `GEOHIERARCHY_CACHE_ROOT`), with the sub-folder `pycensus/` (`pycensus/<country>/` for a country's parquet cache and raw downloads, `pycensus/elections/` ...) and `worldpop/`; `pycensus.cache.set_cache_dir(path)` or `PYCENSUS_CACHE_DIR` moves just these (program setting > package variable > `GEOHIERARCHY_CACHE_ROOT`);
3. a temporary folder as the root: `<tempdir>/geohierarchy-cache`.

```python
import pycensus
from pycensus.cache import get_cache_dir
from pycensus.demography.population.regions.usa import acs5

gdf = acs5.load(states=["MA"], level="tract", cache_dir="/data/my_project/cache")   # explicit
# or: export GEOHIERARCHY_CACHE_ROOT=/data/my_project/cache   (then omit cache_dir)
print(get_cache_dir("elections"))
```

Other environment variables: `PYCENSUS_API_KEYS_FILE` (path to an `api_keys.json`; keys can also be passed as arguments or
environment variables) and `PYCENSUS_WORLDPOP_DIRS` (os.pathsep-separated folders searched for WorldPop rasters; or pass `worldpop_path`).

WorldPop rasters use the `worldpop` folder of the cache root (outside the package folder): explicit `folder`/`worldpop_path`, else `<cache root>/worldpop`.

## Large files

A pre-commit hook (`tools/check_large_files.py`, installed with `python3 tools/check_large_files.py --install`) refuses a commit with a file over 10 MB once: run the same commit again to keep it. Files over 49 MB are never committed.

## Local files

This repository is public. API keys (`api_keys.json`, `.env`), notes about a particular machine or its processes (hosting, uploads,
local paths) and upload scripts are never committed: keep notes as `*.local.md` or under `local/`, which `.gitignore` excludes.

Licence: [EUPL-1.2](LICENSE)
