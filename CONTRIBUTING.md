# Contributing

## 1. Scope

| Belongs here | Belongs elsewhere |
|---|---|
| Census, elections, economy, mobility surveys, costs, housing, population grids, settlement layers (GHSL, WSF) | Areas, H3, resampling: `geohierarchy`; OSM, buildings, land use, protected areas, terrain, Vs30, streets, tracks: `pygeofeatures` |
| Geometry levels of each country, column schemas | Maps, GTFS, routing, scores |
| Statistics of census tables (`pycensus.stats`) | Code of one study |

### Statistics or located data

This package holds statistical and aggregated data. Geographic data with a clear location belongs in `pygeofeatures`.

| Question | Statistics, here | Located data, `pygeofeatures` |
|---|---|---|
| What is one row or pixel? | a total, mean, share or estimate of many people or things | one thing or one place |
| What is its geometry? | a zone or cell chosen to count in | its own shape or position |
| Would another zoning change the value? | yes | no |

| Example | Where |
|---|---|
| households per tract, income per municipality, votes per district | here |
| WorldPop and other population grids | here. A model spreads census counts over cells, so a cell is an estimate of people and not a measurement at that place |
| GHSL (degree of urbanisation, built surface, building height) and WSF settlement year | here. A cell summarises the settlement inside it |
| mean elevation or number of schools per census zone | here, computed from a layer of `pygeofeatures` |
| building, road, school, fault | `pygeofeatures` |
| elevation model, even with 30 m pixels, and Vs30 | `pygeofeatures` |

- An independent package on top of `geohierarchy` and `pygeofeatures`; its code and docs name no other package of ours.
- Search the dependencies before writing a function: shared code goes in the lowest package that needs it.
- Check `pyproject.toml` before adding a dependency.

## 2. Structure

| Path under `src/pycensus/` | What |
|---|---|
| `<domain>/<topic>/regions/<country>/[<part>/]<source>/` | downloaders: `__init__.py`, `schema.json`, loader |
| `<domain>/<topic>/worldwide/<source>/` | worldwide downloaders |
| `<domain>/<topic>/regions/<country>/schema.json` | group schema: country names to global names |
| `geometry/census_units/regions/<country>/schema.json` | levels of a country |
| `clients/<family>/` | one provider: API, constants, geography, engines, `schema/` |
| `census/global_schema.json` | global column names |
| `stats/` | statistics |
| `reference/` | categories, currencies, year-built bands, geometry vintages |
| `naming.py`, `levels.py` | schema tree, level names |
| `resolve.py`, `compose.py`, `universe.py` | one value per plain name, denominators |
| `cache.py`, `_http.py`, `api_keys.py` | cache, downloads, keys |

Domains: `geometry`, `demography`, `society`, `economy`, `transport`, `land`.

| Other folder | What |
|---|---|
| `tests/` | pytest |
| `tools/` | schema builders, audits, large-file check |
| `docs/` | site; `gen_api.py` writes the API pages; `countries/` is one status page per country |
| `examples/` | one folder per example, with its notebook, script and `data/`. Downloads and results go to `data/`, which git ignores. A private example has its own `.gitignore` with `*` |

## 3. Set up and test

```bash
uv sync --extra stats --extra osm   # not --all-extras: gpu and rapids need CUDA
uv run pytest
uv run pytest -m network                                   # live servers, downloads, keys
uv run --no-project --with-requirements docs/requirements.txt mkdocs build --strict
python tools/check_large_files.py --install                # pre-commit hook, once
python tools/check_large_files.py --untracked
python tools/audit_standards.py --details                  # read the lines of your source
```

- Some tests are marked `live` and need `PTLOS_LIVE_TESTS=1`. Use `network` in new tests.
- Files over 10 MB are refused once, over 49 MB always.
- The audit reports old findings; add none.

## 4. Standards

### Only in this package

- A downloader folder holds one source. What several sources share goes in `clients/<family>/`; what every source shares, in the root modules.
- Values never invented: codes, geometry and categories come from the source; an unavailable column is absent, not zero.
- A renamed column or function changes in all repositories.
- Keys only through `pycensus.api_keys.resolve_api_key`. No Overpass: read the `.osm.pbf`.

<!-- shared standards: the same text in every repository -->

### Organising modules

- One folder per topic, one purpose per file. A name says what is inside: `h3_convolution.py`, not `helpers2.py`.
- Folders inside a package are layers too: general modules never import the specific ones, and no two modules import each other.
- `__init__.py` is the facade: a docstring that lists the modules, the public imports and `__all__`. No logic.
- Public functions first in the file, private helpers (`_name`) next to the function that uses them. Another module never imports a `_name`: make it public or move it.
- Keep apart: reading and downloading, computing, drawing, writing. Computing functions take tables and return tables.
- Country, city or source differences are data (a schema, a table, a settings object), not `if country == ...` in general code.
- A file near 1,000 lines becomes a folder with one file per topic and the same public names.
- New module: code file, its line in the facade, its test file, its docs. Then its row in *Structure* above.

### Code

| Topic | Practice |
|---|---|
| Size | files under about 1,000 lines, functions under about 100; a function does one thing |
| Names | full words in `snake_case`, classes in `CamelCase`, constants in `UPPER_CASE`; the unit at the end: `radius_m`, `headway_min`, `area_km2` |
| Types | on every argument and return value |
| Arguments | explicit, with safe defaults; more than about 6: a dataclass; never a mutable default |
| State | no global that changes; no environment variable, file or network read at import |
| Errors | fail early with a message that names the value and what was expected; never `except: pass`; catch only the error you expect |
| Missing data | absent or null, never 0 and never invented |
| Tables | Polars first, lazy or by columns; pandas only where a library needs it (GeoDataFrames); no Python loop over rows |
| Geometry | the coordinate system is explicit; distances and areas in a metric one, never in degrees |
| Buffers on cells | convolution on H3 (`geohierarchy.h3_convolution`), not geometric buffers |
| Speed | measure before optimising; GPU and compiled code optional, with a CPU path that gives the same numbers |
| Memory | process by chunks; write a table to a temporary name and rename it, so an interrupted run leaves no broken file |
| Randomness | a fixed seed as an argument |
| Messages | `logging` or `warnings` in library code; `print` only in scripts |
| Reuse | search this package and the ones below first; one implementation of each thing |
| Refactors | same results before and after; change every caller, leave no alias, wrapper or commented-out code |
| Paths and cache | `pathlib`; cache folder from an argument, an environment variable or a temporary folder; nothing hard-coded |
| Web | at least 0.5 s between calls, cached, with retries; stop when a site refuses |
| Dependencies | in `pyproject.toml`, heavy or rare ones as an extra imported inside the function; `uv.lock` updated |

Check: `uvx ruff check --select E9,F <changed files>` gives no new error.

### Docstrings and comments

Every module, class and public function has a Google docstring; private ones, one line.

```python
def walk_time(distance_m: float, speed_kmh: float = 5.0) -> float:
    """Minutes to walk a distance.

    Args:
        distance_m: Distance along the street, in metres.
        speed_kmh: Walking speed, in km/h.

    Returns:
        Time in minutes.

    Raises:
        ValueError: ``speed_kmh`` is not positive.
    """
    if speed_kmh <= 0:
        raise ValueError(f"speed_kmh must be positive, got {speed_kmh}")
    return 60 * distance_m / (1000 * speed_kmh)
```

- First line: what it does, in one sentence. Then only what the name and the types do not say: units, columns of a table, files written, a method's reference.
- For tables: the required columns and the ones returned.
- Comments give the reason for something unexpected. No dates, authors, history, or repetition of the code.

### Files

| Kind | Where |
|---|---|
| code, docs, small settings, small test data | tracked |
| downloads | the cache, never the repository |
| results, maps, figures, logs | untracked output folders |
| keys, passwords, server names, local paths | never, not even in a notebook output |
| private notes | `*.local.md`, ignored by git |

UTF-8, LF line ends, lower-case names without spaces. Over 10 MB a commit is refused once, over 49 MB always.

### Documentation

Markdown in `docs/`, built with Material for MkDocs.

| Page | Content |
|---|---|
| `README.md` | one line of purpose, install, table of Colab examples, link to the docs |
| `docs/index.md` | what the package is for, where to start |
| `docs/getting-started/` | installation, first result in a few lines |
| `docs/guide/` | how to do one thing per page, with code that runs |
| `docs/theory/` | formulas, meaning of each symbol, assumptions, defaults, references (`references.md`) |
| API reference | written by `docs/gen_api.py` from the docstrings; never by hand |
| `examples/<name>/<name>.ipynb` | Colab badge, install cell, **Area**, **Parameters**, one short text per step with its table or plot, map, download; runs by default in Cambridge, Massachusetts; run it before the upload of its outputs |

Git keeps the notebooks without outputs; the outputs and result pages are in the release `docs-outputs`, which the docs are built from.

```bash
uv tool install nbstripout && nbstripout --install   # once per clone: outputs stay on your disk, not in git
python3 tools/docs_outputs.py fetch                  # outputs of the release, to build the docs
python3 tools/docs_outputs.py upload                 # after running a notebook (needs `gh auth login`), before the push
```

A new page goes in `nav` of `mkdocs.yml`.

- Plain words, short sentences, tables, one idea per line. What it does now, not how it came to be. No praise, no repetition.
- A change of behaviour, argument or column changes its docs in the same pull request.
- Every link, path and command in the docs has been tried. `mkdocs build --strict` passes without warnings.

### Tests

- One `tests/test_<module>.py` per module, on small synthetic data whose right answer you can work out by hand.
- No network and no untracked file. A test that needs the network is marked and skipped by default.
- A bug fix comes with the test that failed before it. Test the edges: empty table, one row, nulls, border of the area.
- Slow tests are split so that they can run in parallel. A skipped test says why.

### Git

- Branch from `main`, one subject per pull request, a title that says what changes for the user.
- Do not mix a refactor with a change of results.

<!-- end of the shared standards -->

## 5. Add a downloader

### 5.1 Before writing

- Use the finest unit the publisher has; most local source first; newest geometry.
- Open the file: column names, row count, CRS. An HTTP 200 can be an error page.
- Find an independent total (published population or households).
- Level names must exist in the country's level schema (section 6).

### 5.2 Choose the pattern

| Case | Pattern |
|---|---|
| One topic | loader inside the downloader folder (5.4) |
| One provider table serving several topics | engine in `clients/<family>/<source>/`, one view per topic (5.5) |

### 5.3 Files

| File | Content |
|---|---|
| `<domain>/<topic>/regions/<country>/<source>/__init__.py` | exports `load`; docstring |
| `.../<source>/loader.py` | download and parse |
| `.../<source>/schema.json` | its columns (5.6) |
| `.../<country>/schema.json` | group schema, if missing (5.7) |
| `__init__.py` in every new folder level | one-line docstring |
| `clients/<family>/{api,constants,geography}.py` | code shared by sources of one provider |
| `tests/test_<name>.py` | offline test; must mention the source folder name |

Discovery is by `schema.json` (`naming.downloader_dirs()`); no registry to edit.

### 5.4 Loader

```python
"""My source: population per municipality.

Publisher, page URL, file URL, licence, date read.
Unit of a row, years, levels, original column names.
Not available: ...
Total checked: ... against ...
"""
from __future__ import annotations

from typing import Optional, Union

import geopandas as gpd
import polars as pl

from pycensus import levels
from pycensus._http import cached
from pycensus.cache import get_data_dir
from pycensus.clients.myprovider import geography

URL = "https://example.org/population_{year}.csv"
LATEST_YEAR = 2025


def load(aoi: Optional[gpd.GeoDataFrame] = None, level: str = "municipality",
         year: Union[int, str] = "latest", data_dir: Optional[str] = None) -> gpd.GeoDataFrame:
    """Population per unit.

    Args:
        aoi: Keep the units that intersect it; None = whole country.
        level: Level name of the country or global name.
        year: Data year or "latest".
        data_dir: Cache folder; None = the pycensus cache.

    Returns:
        EPSG:4326 frame with GEOID, geometry and mysource_population (people).

    Raises:
        NotImplementedError: The level is not published.
    """
    level = levels.resolve(level, "mycountry")
    if level != "municipality":
        raise NotImplementedError(level)
    year = LATEST_YEAR if year == "latest" else int(year)
    raw = get_data_dir("mycountry", data_dir) / "raw" / "mysource"
    path = cached(f"population_{year}.csv", URL.format(year=year), str(raw))
    table = pl.read_csv(path, schema_overrides={"code": pl.String}).select(
        pl.col("code").alias("GEOID"), pl.col("pop").alias("mysource_population"))
    shapes = geography.load_boundaries(level)
    out = shapes.merge(table.to_pandas(), on="GEOID", how="left")
    if aoi is not None:
        out = out[out.intersects(aoi.to_crs(4326).union_all())]
    return out.reset_index(drop=True)
```

- Columns are `<source>_<feature_name>`; the source's own variable goes in `original_name`.
- Sum counts; average means with a weight; recompute shares.
- A missing value stays null.
- `pycensus.cache.load_region` keeps one parquet per region and fetches only missing columns.
- Key needed: `resolve_api_key(name, env_var, explicit)`, a specific key name, an entry in `api_keys.example.json`, a clear error before any download.

### 5.5 View of a shared source

```python
"""Population: my source (1 column). A view of pycensus.clients.myprovider.mysource."""
from pathlib import Path

from pycensus.topic_view import make_view

VIEW = make_view("pycensus.clients.myprovider.mysource", Path(__file__).parent / "schema.json", "load")
load = VIEW.load
FEATURES = VIEW.features
```

- The view's `schema.json` also has `client`, `function` and `source_features` (every column of the engine).
- Live example: `demography/population/regions/andorra/estadisticaad/`.
- An engine with a `ColumnSchema` keeps `clients/<family>/schema/<source>_schema.json`.

### 5.6 Source `schema.json`

```json
{"country": "mycountry", "source": "mysource", "full_name": "My source",
 "source_url": "https://example.org/", "license": "CC BY 4.0",
 "years": [2025], "levels": ["municipality"],
 "features": [{
   "feature_name": "population", "original_name": "pop", "codes": ["pop"],
   "definition": "Residents on 1 January.", "info": "Resident people",
   "category": "population", "subtopic": "age_sex", "type": "count", "unit": "", "count": true,
   "measurement": "count", "data_type": "real", "native_levels": ["municipality"],
   "resampling_up": "sum", "resampling_down": "weighted_divide", "resampling_weight": "population",
   "country_column": "population"}]}
```

| Key | Values |
|---|---|
| `scope`, `dtype`, `kind`, `range`, `categories` | written by `python tools/fill_schema_types.py` ([docs/SCHEMAS.md](docs/SCHEMAS.md)); run it after editing and check `tools/schema_unclear.local.md` |
| `type` | `count`, `mean`, `median`, `ratio`, `share`, `category` |
| `count` | true only for things that add up |
| `measurement` | `count`, `estimate`, `model`, `derived` |
| `data_type` | `real`, `survey`, `accurate_model` (needs `accuracy_reason`), `model` |
| `native_levels` | levels the source publishes, finest first |
| `resampling_weight` | weight column; default `built_area` |
| `relative_to` | denominator of a share |
| `derived_from` | numerators of a computed share |
| `country_column` | name in the group schema above; omit if none |

- A computed share is `<x>_share` and names `relative_to`; a share published by the source keeps its own name without it.
- A column used only as a denominator is `<subject>_universe` (hidden on maps).
- Column rules: [docs/COLUMN_NAMES.md](docs/COLUMN_NAMES.md).

### 5.7 Group and global names

Names map up one folder at a time: source `country_column`, then the group's `global`.

```json
{"level": "group", "columns": {"population": {"info": "Resident people", "definition": "Residents.", "type": "count", "unit": "", "global": "population"}}}
```

- A part of a country (`spain/euskadi`) has its own group schema, with `country_column` to the country's.
- `global` is a `feature_name` of `census/global_schema.json`, or null.
- Add a global name only for a concept that recurs across countries: `feature_name`, `category`, `info`, `definition`, `type`, `unit`, `count`, `resampling_weight`.
- Worldwide and Europe-wide products keep the source in the global name (`worldpop_population`).
- One plain name, several sources: submunicipal first, then real > survey > accurate model > model, then finest resolution (`resolve.plan`, `compose`).

### 5.8 Geometry, vintage, resolution

- Return EPSG:4326 with a string `GEOID`.
- Never declare how levels nest; `geohierarchy.connections` measures it.
- Add the source to `reference/geometry_vintage.json` under the country: `native`, `latest`, `method`, `status`.
- Data on old geometry: `pycensus.vintage.resample_to_latest`.
- Resolution (high, medium, low, very low) is measured per polygon (`geohierarchy.resolution`); only list `native_levels` correctly.

### 5.9 Downloads and cache

- Cache under `get_data_dir(country, data_dir)/raw/<source>`, one prefix per source.
- Fetch only what the area needs.
- A published figure in a page or PDF: `published_shares.fetch`; never type it by hand without saying how it was read.
- A site that blocks scripts: do not work around it. Read a file already in the cache, and state page, file and cache path in the error and in [the manual-download table](docs/AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md).
- Transport sources: also [docs/TRANSPORT_SOURCES.md](docs/TRANSPORT_SOURCES.md) (modes, distance bins, speeds).

### 5.10 Test and docs

```python
def test_load(monkeypatch, tmp_path):
    raw = tmp_path / "raw" / "mysource"
    raw.mkdir(parents=True)
    (raw / "population_2025.csv").write_text("code,pop\n01,10\n")   # cached file: no download
    shapes = gpd.GeoDataFrame({"GEOID": ["01"]}, geometry=[box(0, 0, 1, 1)], crs=4326)
    monkeypatch.setattr(geography, "load_boundaries", lambda level: shapes)
    assert loader.load(data_dir=str(tmp_path))["mysource_population"].sum() == 10
```

- Run the live loader once and compare the total with the independent figure; write both in the docstring.
- `python tools/fill_schema_types.py`; check a loaded table with `pycensus.validate.check`.
- `uv run pytest` (schema tests read every `schema.json`).
- `python tools/audit_standards.py --details`.
- `python tools/generate_column_docs.py` (never edit `docs/GLOBAL_CENSUS_COLUMNS.md`).
- `python tools/build_schema_figures.py`.
- Update `docs/countries/<country>.md`.
- API pages are generated at build time; a new top-level module also goes in `extra.api.topics` of `mkdocs.yml`.

## 6. Other additions

### Country or part of a country

1. `geometry/census_units/regions/<country>/schema.json` and `__init__.py`.

```json
{"level": "group", "country": "andorra", "iso": ["AD", "AND"], "info": "Geometry levels of Andorra.",
 "levels": {"parish": {"global": ["region", "subregion", "municipality"], "info": "Parish.", "geometry": "estadisticaad"}}}
```

| Key | Rule |
|---|---|
| `levels` | the country's own names, coarse to fine |
| `global` | `nation`, `region`, `subregion`, `municipality`, `district`, `section`, `block`: string, list or null; each used once per country |
| `geometry` | source that returns the polygons, or null |
| `country_level` | replaces `global` in a part: the parent level it refines |

2. Only `block` may be missing; other gaps go in `NO_EQUIVALENT` of `tests/test_levels.py`.
3. `clients/<family>/geography.py`: `IMPLEMENTED_LEVELS`, `load_boundaries` from a real source.
4. Add the country to `CLIENT_FOLDER` in `naming.py`.
5. Test `levels.resolve("<name>", "<country>")`.

Level names: [docs/GEOMETRY_LEVELS.md](docs/GEOMETRY_LEVELS.md).

### Geometry level

Add it to the level schema and to `geography.py`. Raise `NotImplementedError` for levels without a source.

### Geometry vintage

- Put the newest geometry in `geography.py`.
- Update `reference/geometry_vintage.json`; resample older data.
- Check with `python tools/audit_geometry_vintage.py`.

### Statistic

| Kind | Where |
|---|---|
| Published figure (e.g. a transit share) | a downloader using `published_shares.fetch`; no own estimates |
| Method on census tables | `stats/<topic>.py`, listed in the `stats` docstring; extra `stats`; `tests/test_stats*.py`; theory page with references |

### Derived column

- From source columns to a global name: a rule in `derived_columns.py` (`_COPY_RULES`, `_SUM_RULES`, `_RATE_RULES`, `_COMMUTE_BINS`).
- State approximations in a comment.
- Never replace an existing column.
- In a schema: `measurement: derived`, `derived_from`; its `data_type` is the worst of its inputs.

## 7. Before a pull request

- [ ] Total matches an independent figure (both written down).
- [ ] No placeholder or invented values.
- [ ] Original names kept; global names mapped.
- [ ] Offline test; `uv run pytest` passes.
- [ ] No new audit findings.
- [ ] Generated docs rebuilt; `mkdocs build --strict` passes.
- [ ] Large-file check clean; no keys, paths or data.
- [ ] Country page updated, gaps included.

More: [new city or country](docs/AGENT_GUIDE_NEW_CITY_OR_COUNTRY.md) (what to search, key handling).
