"""The schema tree: one ``schema.json`` per downloader and one in every folder above it, each mapping the more common column names to the names one level down.

Layout: ``<domain>/<topic>/<worldwide|regions>/<region or country>/[<subregion>/]<downloader>/schema.json``.

* A downloader's ``schema.json`` lists its own columns (a list of features or ``{"columns": {name: metadata}}``); every column should carry ``measurement``
  (``count`` | ``estimate`` | ``model`` | ``derived``) and ``subtopic``.
* A higher folder's ``schema.json`` is ``{"level": "group", "columns": {common_name: {..., "children": {child_folder: child_column_name}}}}``: ``child_column_name`` is the name in that
  child's own ``schema.json`` (itself possibly a common name of the child's level), so names resolve level by level down to the source column.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import _legacy

ROOT = Path(__file__).resolve().parent
DOMAINS = ("geometry", "demography", "society", "economy", "transport", "land")
MEASUREMENTS = ("count", "estimate", "model", "derived")
SCOPES = ("worldwide", "regions")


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
    j = json.loads(Path(path).read_text())
    if isinstance(j, dict) and "features" in j:
        return {f["feature_name"]: f for f in j["features"]}
    if isinstance(j, dict) and isinstance(j.get("fields"), dict):  # a cadaster source: its fields are the unified building columns
        meas = j.get("measurement")
        return {k: {"definition": str(v), **({"measurement": meas} if meas else {})} for k, v in j["fields"].items()}
    if isinstance(j, dict):
        return dict(j.get("columns", {}))
    return {f["feature_name"]: f for f in j}


def legacy_file(country: str, filename: str) -> Path:
    """A file of the old ``census/countries/<country>/schema/`` folder (a schema or a blocs file), at its new location when it has moved.

    Args:
        country: ``usa``, ``spain``, ... or ``worldwide``.
        filename: Old file name, e.g. ``elections_blocs.json``.

    Returns:
        Path of the file.
    """
    old = f"census/{'worldwide' if country == 'worldwide' else 'countries/' + country}/schema/{filename}"
    new = _legacy.FILES.get(old, old)
    if new.startswith("census/countries/"):
        country, rest = new[len("census/countries/"):].split("/", 1)
        for extra, owner in _legacy.EXTRA_FOLDER_COUNTRY.items():       # a source split off its country's folder
            if owner == country and rest == f"schema/{extra}_schema.json":
                return ROOT / f"clients/{extra}/{rest}"
        return ROOT / f"clients/{_legacy.CLIENT_FOLDER.get(country, country)}/{rest}"
    return ROOT / new


def schema_file(country: str, source: str) -> Path:
    """Schema file of a source given its old ``<country>/<source>_schema.json`` name (new location when the source has moved).

    Args:
        country: ``usa``, ``spain``, ... or ``worldwide``.
        source: Old source key, e.g. ``elections``.

    Returns:
        Path of the schema file.
    """
    return legacy_file(country, f"{source}_schema.json")


def legacy_schema_files() -> list[tuple[Path, str]]:
    """Every source schema file with its old source stem (``elections`` for ``elections_schema.json``), in the order of the old ``*/schema/*_schema.json`` glob.

    Returns:
        List of (path, stem); moved sources keep the stem of their old file name.
    """
    out = []
    for d in [ROOT / "census" / "worldwide" / "schema", *sorted((ROOT / "clients").glob("*/schema"))]:
        for q in (sorted(d.glob("*_schema.json")) if d.is_dir() else []):
            out.append((q.relative_to(ROOT).as_posix(), q, q.name[: -len("_schema.json")]))
    for old, new in _legacy.FILES.items():
        if old.endswith("_schema.json"):
            out.append((old, ROOT / new, Path(old).name[: -len("_schema.json")]))
    return [(q, stem) for _, q, stem in sorted(out, key=lambda t: t[0])]


def is_group(schema: str | Path) -> bool:
    """True for the ``schema.json`` of a folder above the downloaders (it declares ``"level": "group"``)."""
    j = json.loads(Path(schema).read_text())
    return isinstance(j, dict) and j.get("level") == "group"


def downloader_dirs(domain: str | None = None, topic: str | None = None) -> list[Path]:
    """Every downloader folder (its ``schema.json`` is not a group file) below ``<domain>/<topic>/<worldwide|regions>``, optionally for one domain / topic."""
    out = []
    for dom in ([domain] if domain else DOMAINS):
        for f in sorted((ROOT / dom).rglob("schema.json")) if (ROOT / dom).is_dir() else []:
            parts = f.relative_to(ROOT).parts
            if len(parts) >= 5 and parts[2] in SCOPES and (topic is None or parts[1] == topic) and not is_group(f):
                out.append(f.parent)
    return out


def legacy_key(schema: str | Path) -> str:
    """``<country>/<stem>_schema.json`` key of a schema file, also for a moved source."""
    p = Path(schema).resolve()
    rel = p.relative_to(ROOT).as_posix()
    back = {new: old for old, new in _legacy.FILES.items()}
    rel = back.get(rel, rel)
    rel = rel.removeprefix("census/").replace("countries/", "")
    if rel.startswith("clients/"):
        folder, rest = rel[len("clients/"):].split("/", 1)
        country = _legacy.EXTRA_FOLDER_COUNTRY.get(folder) or next((c for c, f in _legacy.CLIENT_FOLDER.items() if f == folder), folder)
        rel = f"{country}/{rest}"
    return rel.replace("/schema/", "/")


def all_schema_files() -> list[Path]:
    """Every source schema file: the old ``*_schema.json`` files and the new downloader ``schema.json`` files."""
    old = [q for d in [ROOT / "census" / "worldwide" / "schema", *sorted((ROOT / "clients").glob("*/schema"))] if d.is_dir() for q in sorted(d.glob("*_schema.json"))]
    return old + [d / "schema.json" for d in downloader_dirs()]


def parents_with_schema(downloader: str | Path) -> list[Path]:
    """Folders above a downloader that hold a ``schema.json``, nearest first, up to its topic folder."""
    d = Path(downloader).resolve()
    topic = ROOT / Path(*d.relative_to(ROOT).parts[:2])
    out, cur = [], d.parent
    while cur != topic.parent:
        if (cur / "schema.json").is_file():
            out.append(cur)
        cur = cur.parent
    return out


def to_common(downloader: str | Path, level: str | Path | None = None) -> dict[str, str]:
    """``{source column: common name}`` of a downloader, following the group mappings upward.

    Args:
        downloader: Downloader folder.
        level: Group folder whose names are wanted (a parent of the downloader); None = the highest group that maps the column.

    Returns:
        Source column -> common name at that level; columns with no equivalent are absent (at the highest level reached).
    """
    d = Path(downloader).resolve()
    names = {c: c for c in load_columns(d / "schema.json")}
    child = d
    for p in parents_with_schema(d):
        up = {}
        for common, meta in load_columns(p / "schema.json").items():
            target = (meta.get("children") or {}).get(child.name)
            for src, cur in names.items():
                if target is not None and pattern_matches(target, cur):
                    up[src] = common
        if not up:
            break
        names = up
        if level is not None and p == Path(level).resolve():
            break
        child = p
    return names


def validate(topic: str | Path) -> list[str]:
    """Problems of a topic's schema tree: a downloader column without ``measurement`` / a bad value, and a mapping to a column that does not exist.

    Args:
        topic: Topic folder.

    Returns:
        List of messages (empty = valid).
    """
    t = Path(topic).resolve()
    msgs = []
    for d in [x for x in downloader_dirs() if t in x.parents]:
        for c, m in load_columns(d / "schema.json").items():
            if m.get("measurement") not in MEASUREMENTS:
                msgs.append(f"{d.relative_to(ROOT)}: {c}: measurement {m.get('measurement')!r}")
    for f in sorted(t.rglob("schema.json")):
        if not is_group(f):
            continue
        for common, meta in load_columns(f).items():
            for child, col in (meta.get("children") or {}).items():
                cf = f.parent / child / "schema.json"
                if not cf.is_file():
                    msgs.append(f"{f.relative_to(ROOT)}: {common}: no schema.json for child {child!r}")
                elif not any(pattern_matches(col, c) for c in load_columns(cf)):
                    msgs.append(f"{f.relative_to(ROOT)}: {common}: child {child!r} has no column {col!r}")
    return msgs
