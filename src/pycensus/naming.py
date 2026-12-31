"""The schema tree: one ``schema.json`` per downloader and one in every folder above it, each mapping the more common column names to the names one level down.

Layout: ``<domain>/<topic>/<worldwide|regions>/<region or country>/[<subregion>/]<downloader>/schema.json``.

* A downloader's ``schema.json`` lists its own columns (a list of features or ``{"columns": {name: metadata}}``); every column should carry ``measurement``
  (``count`` | ``estimate`` | ``model`` | ``derived``) and ``subtopic``.
* Names map **up**, one schema at a time. A downloader column says ``"country_column"``: its name in the schema of the folder above it (the part, or the country). A part
  (``spain/euskadi``) says the same for its own columns. A country group ``schema.json`` is ``{"level": "group", "columns": {name: {..., "global": <global name or null>}}}``.
  Nothing above lists what is below. Global names are the ``feature_name`` of ``census/global_schema.json``.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOMAINS = ("geometry", "demography", "society", "economy", "transport", "land")
MEASUREMENTS = ("count", "estimate", "model", "derived")
SCOPES = ("worldwide", "regions")
#: country (as used in schema keys and ``country=`` arguments) -> its source folder in ``pycensus/clients``
CLIENT_FOLDER = {
    "usa": "us_census", "spain": "ine", "euskadi": "eustat", "andorra": "estadisticaad", "canada": "statcan", "chile": "ine_chile", "eu": "eurostat",
    "germany": "destatis", "israel": "cbs", "mexico": "inegi", "taiwan": "moi",
    "albania": "instat_albania", "armenia": "armstat", "austria": "statistik_austria", "azerbaijan": "azstat", "belgium": "statbel", "bosnia_and_herzegovina": "bhas_bih", "bulgaria": "nsi_bg", "croatia": "dzs",
    "cyprus": "cystat", "czechia": "csu", "france": "insee", "georgia": "geostat", "greece": "elstat", "hungary": "ksh",
    "italy": "agid", "kosovo": "ask_kosovo", "liechtenstein": "llv", "luxembourg": "statec", "moldova": "nbs_md", "monaco": "imsee",
    "montenegro": "monstat", "netherlands": "cbs_nl", "north_macedonia": "makstat", "poland": "gugik", "portugal": "ine_portugal", "romania": "insse",
    "serbia": "rzs", "slovakia": "susr", "slovenia": "surs", "switzerland": "bfs", "turkey": "tuik", "ukraine": "ocha_ukr",
}


def pattern_matches(pattern: str, name: str) -> bool:
    """True if ``name`` equals ``pattern``; ``{year}`` in a pattern stands for any election year token (``2023``, ``2022council``, ...)."""
    if "{" not in pattern:
        return pattern == name
    import re
    return re.fullmatch(re.escape(pattern).replace(r"\{year\}", r"\d{4}[A-Za-z0-9]*"), name) is not None


def load_columns(path: str | Path) -> dict[str, dict]:
    """Columns of a ``schema.json`` as ``{name: metadata}`` (accepts the list-of-features and the ``{"columns": ...}`` forms).

    Args:
        path: Path of a ``schema.json``.

    Returns:
        Column name -> metadata dict.
    """
    j = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(j, dict) and "features" in j:
        return {f["feature_name"]: f for f in j["features"]}
    if isinstance(j, dict) and isinstance(j.get("fields"), dict):  # a cadaster source: its fields are the unified building columns
        meas = j.get("measurement")
        return {k: {"definition": str(v), **({"measurement": meas} if meas else {})} for k, v in j["fields"].items()}
    if isinstance(j, dict):
        return dict(j.get("columns", {}))
    return {f["feature_name"]: f for f in j}


def source_schema(country: str, source: str) -> Path:
    """``schema.json`` of a source: the downloader folder called ``source`` in the ``regions/<country>`` (or ``worldwide``) tree.

    Args:
        country: Country folder name (``usa``, ``spain``, ...) or ``worldwide``.
        source: Downloader folder name (``acs5``, ``infoelectoral``).

    Returns:
        Path of its ``schema.json``; ``FileNotFoundError`` when no such source exists (``ValueError`` when several topics have it: pass them through :func:`downloader_dirs`).
    """
    hits = [d / "schema.json" for d in downloader_dirs() if d.name == source and (country in d.relative_to(ROOT).parts)]
    if not hits:
        raise FileNotFoundError(f"no source {source!r} for {country!r}")
    if len(hits) > 1:
        raise ValueError(f"source {source!r} of {country!r} is in {len(hits)} topics; use downloader_dirs(domain, topic)")
    return hits[0]


def client_schema(country: str, source: str) -> Path:
    """Client column schema of a source: ``clients/<provider>/schema/<source>_schema.json`` (``<provider>`` from :data:`CLIENT_FOLDER`).

    Args:
        country: ``usa``, ``spain``, ... or ``worldwide``.
        source: Source stem, e.g. ``acs5``.

    Returns:
        Path of the file (it may not exist).
    """
    if country == "worldwide":
        return ROOT / "census" / "worldwide" / "schema" / f"{source}_schema.json"
    own = ROOT / "clients" / source / "schema" / f"{source}_schema.json"          # a source with its own client folder (toronto, catastro)
    return own if own.is_file() else ROOT / "clients" / CLIENT_FOLDER.get(country, country) / "schema" / f"{source}_schema.json"


def source_features(country: str, source: str) -> list[dict]:
    """The columns of a source: its ``features`` over every topic it serves in ``regions/<country>``, else those of its client schema.

    Args:
        country: ``usa``, ``spain``, ... or ``worldwide``.
        source: Downloader folder name or client source stem (``acs5``, ``infoelectoral``, ``toronto``).

    Returns:
        List of feature dicts (``feature_name``, ``type``, ...), empty when the source is unknown.
    """
    out = []
    for d in downloader_dirs():
        if d.name == source and country in d.relative_to(ROOT).parts:
            j = json.loads((d / "schema.json").read_text(encoding="utf-8"))
            out += j.get("features", []) if isinstance(j, dict) else j
    if not out:
        f = client_schema(country, source)
        if f.is_file():
            j = json.loads(f.read_text(encoding="utf-8"))
            out = j.get("features", []) if isinstance(j, dict) else j
    return out


def client_schema_files() -> list[tuple[Path, str]]:
    """Every client ``*_schema.json`` (the column schemas of ``clients/<source>/schema/`` and ``census/worldwide/schema/``) with its source stem.

    Returns:
        List of (path, stem), worldwide first, then by client folder.
    """
    out = []
    for d in [ROOT / "census" / "worldwide" / "schema", *sorted((ROOT / "clients").glob("*/schema"))]:
        for q in (sorted(d.glob("*_schema.json")) if d.is_dir() else []):
            out.append((q, q.name[: -len("_schema.json")]))
    return out


def is_group(schema: str | Path) -> bool:
    """True for the ``schema.json`` of a folder above the downloaders (it declares ``"level": "group"``)."""
    j = json.loads(Path(schema).read_text(encoding="utf-8"))
    return isinstance(j, dict) and j.get("level") == "group"


@lru_cache(maxsize=None)
def _downloaders(root: Path, domains: tuple) -> tuple:
    """Every downloader folder of these domains (the tree is read once per process)."""
    return tuple(f.parent for dom in domains if (root / dom).is_dir() for f in sorted((root / dom).rglob("schema.json"))
                 if len(f.relative_to(root).parts) >= 5 and f.relative_to(root).parts[2] in SCOPES and not is_group(f))


def downloader_dirs(domain: str | None = None, topic: str | None = None) -> list[Path]:
    """Every downloader folder (its ``schema.json`` is not a group file) below ``<domain>/<topic>/<worldwide|regions>``, optionally for one domain / topic."""
    return [d for d in _downloaders(ROOT, (domain,) if domain else tuple(DOMAINS)) if topic is None or d.relative_to(ROOT).parts[1] == topic]


def all_schema_files() -> list[Path]:
    """Every source schema file: the old ``*_schema.json`` files and the new downloader ``schema.json`` files."""
    return [q for q, _ in client_schema_files()] + [d / "schema.json" for d in downloader_dirs()]


def country_folder(downloader: str | Path) -> Path:
    """Folder of the country group a downloader belongs to (``<domain>/<topic>/regions/<country>``, or ``.../worldwide``).

    Args:
        downloader: Downloader folder.

    Returns:
        The country (or worldwide) group folder.
    """
    d = Path(downloader).resolve()
    parts = d.relative_to(ROOT).parts
    return ROOT.joinpath(*parts[:3]) if parts[2] == "worldwide" else ROOT.joinpath(*parts[:4])


def groups_above(downloader: str | Path) -> list[Path]:
    """Group folders above a downloader up to its country (or worldwide) folder, nearest first.

    Args:
        downloader: Downloader folder.

    Returns:
        Folders with a group ``schema.json``: the part(s), then the country.
    """
    d = Path(downloader).resolve()
    top = country_folder(d)
    out, cur = [], d.parent
    while top == cur or top in cur.parents:
        if (cur / "schema.json").is_file():
            out.append(cur)
        cur = cur.parent
    return out


def _country_columns(schema: str | Path) -> dict[str, str]:
    """``{column: country_column}`` of a schema file (any of its forms)."""
    j = json.loads(Path(schema).read_text(encoding="utf-8"))
    if isinstance(j, dict) and isinstance(j.get("country_columns"), dict):
        return dict(j["country_columns"])
    return {c: m["country_column"] for c, m in load_columns(schema).items() if isinstance(m, dict) and m.get("country_column")}


def to_country(downloader: str | Path, level: str | Path | None = None) -> dict[str, str]:
    """``{source column: name in the country schema}`` of a downloader.

    Args:
        downloader: Downloader folder.
        level: A group folder above it (a part) to stop at; None = the country.

    Returns:
        Source column -> name there; columns with no equivalent are absent.
    """
    d = Path(downloader).resolve()
    names = {c: n for c, n in _country_columns(d / "schema.json").items()}
    for g in groups_above(d)[:-1] if groups_above(d) else []:
        if level is not None and g == Path(level).resolve():
            return names
        up = _country_columns(g / "schema.json")
        names = {c: up[n] for c, n in names.items() if n in up}
    return names


def to_global(downloader: str | Path) -> dict[str, str]:
    """``{source column: global name}`` of a downloader (the columns with no global equivalent are absent).

    Args:
        downloader: Downloader folder.

    Returns:
        Source column -> global name.
    """
    d = Path(downloader).resolve()
    cols = load_columns(country_folder(d) / "schema.json")
    return {c: cols[n]["global"] for c, n in to_country(d).items() if n in cols and cols[n].get("global")}


def validate(topic: str | Path) -> list[str]:
    """Problems of a topic's schema tree.

    Checks: every downloader column has a valid ``measurement``; every ``country_column`` is a column of the group above;
    every ``global`` of a country column is a global name.

    Args:
        topic: Topic folder.

    Returns:
        List of messages (empty = valid).
    """
    t = Path(topic).resolve()
    gnames = {f["feature_name"] for f in json.loads((ROOT / "census" / "global_schema.json").read_text(encoding="utf-8"))}
    msgs = []
    for d in [x for x in downloader_dirs() if t in x.parents]:
        for c, m in load_columns(d / "schema.json").items():
            if m.get("measurement") not in MEASUREMENTS:
                msgs.append(f"{d.relative_to(ROOT)}: {c}: measurement {m.get('measurement')!r}")
        above = groups_above(d)
        for c, n in _country_columns(d / "schema.json").items():
            if not above:
                msgs.append(f"{d.relative_to(ROOT)}: {c}: has country_column but no group above")
            elif n not in load_columns(above[0] / "schema.json"):
                msgs.append(f"{d.relative_to(ROOT)}: {c}: country_column {n!r} is not a column of {above[0].name}")
    for f in sorted(t.rglob("schema.json")):
        if not is_group(f):
            continue
        for name, meta in load_columns(f).items():
            g = meta.get("global")
            if g is not None and g not in gnames:
                msgs.append(f"{f.relative_to(ROOT)}: {name}: global {g!r} is not in the global schema")
    return msgs
