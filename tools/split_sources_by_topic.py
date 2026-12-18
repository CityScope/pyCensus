"""Split every multi-topic census source into one topic view per topic and (re)build the group schemas above them.

    python tools/split_sources_by_topic.py

For each source in ``SOURCES`` the columns of its schema (``clients/<country>/schema/<source>_schema.json``) are classified into ``<domain>/<topic>`` by
``topic_rules.classify``; the folder ``<domain>/<topic>/regions/<country>/[<subregion>/]<source>/`` gets a ``schema.json`` (its columns with ``measurement``
and ``subtopic``) and an ``__init__.py`` that calls the source client for those columns only (``pycensus.topic_view``). Then every folder above the views
gets a group ``schema.json`` (common name -> child name); existing group files are kept and only extended.

Idempotent: views are rewritten, group files only gain missing entries. Run the ``build_<domain>_schemas.py`` tools first (they rewrite their group files), this one last.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_rules import classify  # noqa: E402

PKG = Path(__file__).resolve().parents[1] / "src" / "pycensus"
CLIENTS = PKG / "clients"

# schema file (under clients/), folder path under regions/, client module, load function
SOURCES = [
    ("estadisticaad/schema/estadisticaad_schema.json", "andorra/estadisticaad", "pycensus.clients.estadisticaad.estadisticaad", "load"),
    ("statcan/schema/statcan_schema.json", "canada/statcan", "pycensus.clients.statcan.statcan", "load"),
    ("toronto/schema/toronto_schema.json", "canada/toronto/neighbourhood_profiles", "pycensus.clients.toronto", "load"),
    ("ine_chile/schema/ine_schema.json", "chile/ine", "pycensus.clients.ine_chile.ine", "load"),
    ("ine_chile/schema/ine_manzana_schema.json", "chile/ine_manzana", "pycensus.clients.ine_chile.ine.manzana", "load"),
    ("eurostat/schema/census_grid_schema.json", "europe/census_grid", "pycensus.clients.eurostat.census_grid", "load"),
    ("eurostat/schema/eurostat_schema.json", "europe/eurostat", "pycensus.clients.eurostat.eurostat", "load"),
    ("eurostat/schema/lau_schema.json", "europe/lau", "pycensus.clients.eurostat.lau", "load"),
    ("eustat/schema/eustat_schema.json", "spain/euskadi/eustat", "pycensus.clients.eustat.eustat", "load"),
    ("eustat/schema/eustat_municipal_schema.json", "spain/euskadi/eustat_municipal", "pycensus.clients.eustat.eustat.municipal_indicators", "load_municipal_indicators"),
    ("catastro/schema/catastro_schema.json", "spain/catastro_sections", "pycensus.clients.catastro", "load_attributes"),
    ("destatis/schema/destatis_schema.json", "germany/destatis", "pycensus.clients.destatis.destatis", "load"),
    ("cbs/schema/cbs_schema.json", "israel/cbs", "pycensus.clients.cbs.cbs", "load"),
    ("inegi/schema/inegi_schema.json", "mexico/inegi", "pycensus.clients.inegi.inegi", "load"),
    ("ine/schema/ine_schema.json", "spain/ine", "pycensus.clients.ine.ine", "load"),
    ("ine/schema/censo2021_schema.json", "spain/censo2021", "pycensus.clients.ine.censo2021", "load"),
    ("moi/schema/moi_schema.json", "taiwan/moi", "pycensus.clients.moi.moi", "load"),
    ("us_census/schema/acs1_schema.json", "usa/acs1", "pycensus.clients.us_census.acs1", "load"),
    ("us_census/schema/acs3_schema.json", "usa/acs3", "pycensus.clients.us_census.acs3", "load"),
    ("us_census/schema/acs5_schema.json", "usa/acs5", "pycensus.clients.us_census.acs5", "load"),
    ("us_census/schema/dhc_schema.json", "usa/dhc", "pycensus.clients.us_census.dhc", "load"),
]
#: measurement of a source's columns: a fixed value, or "mixed" = counts for demography / land topics, survey estimates for the rest
MEASUREMENT = {
    "usa/acs1": "estimate", "usa/acs3": "estimate", "usa/acs5": "estimate", "usa/dhc": "count", "andorra/estadisticaad": "count", "chile/ine": "count",
    "chile/ine_manzana": "count", "europe/census_grid": "count", "europe/lau": "count", "europe/eurostat": "estimate", "spain/euskadi/eustat": "count",
    "spain/ine": "count", "spain/euskadi/eustat_municipal": "count", "spain/catastro_sections": "count", "taiwan/moi": "count", "germany/destatis": "mixed", "spain/censo2021": "mixed", "israel/cbs": "mixed", "mexico/inegi": "mixed",
    "canada/statcan": "mixed", "canada/toronto/neighbourhood_profiles": "mixed",
}


def measurement(source: str, topic: str) -> str:
    """``count`` or ``estimate`` for a column of ``source`` in ``topic``."""
    m = MEASUREMENT[source]
    if m != "mixed":
        return m
    return "count" if topic.split("/")[0] in ("demography", "land", "geometry") else "estimate"


def _init(folder: Path, doc: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / "__init__.py"
    if not f.exists():
        f.write_text(f'"""{doc}"""\n')


def write_views() -> set[Path]:
    """Write every topic view; returns the topic roots touched."""
    roots: set[Path] = set()
    for schema_rel, path, client, function in SOURCES:
        j = json.loads((CLIENTS / schema_rel).read_text())
        feats = j["features"] if isinstance(j, dict) else j
        names = [f["feature_name"] for f in feats]
        by_topic: dict[str, list] = {}
        for f in feats:
            topic, sub = classify(f["feature_name"], f.get("definition", ""), f.get("category"))
            by_topic.setdefault(topic, []).append({**f, "subtopic": sub, "measurement": measurement(path, topic)})
        for topic, cols in by_topic.items():
            domain, tname = topic.split("/")
            root = PKG / domain / tname
            roots.add(root)
            _init(PKG / domain, f"{domain.title()}.")
            _init(root, f"{domain.title()} / {tname}.")
            cur = root / "regions"
            _init(cur, "Regions and countries.")
            parts = path.split("/")
            for p in parts[:-1]:
                cur = cur / p
                _init(cur, p.replace("_", " ").title() + ".")
            view = cur / parts[-1]
            view.mkdir(parents=True, exist_ok=True)
            meta = {k: v for k, v in (j.items() if isinstance(j, dict) else []) if k not in ("features",)}
            meta.update({"client": client, "function": function, "source_features": names, "features": cols})
            (view / "schema.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
            full = (j.get("full_name") if isinstance(j, dict) else "") or parts[-1]
            (view / "__init__.py").write_text(
                f'"""{tname.replace("_", " ").title()}: {full} ({len(cols)} columns).\n\nA view of :mod:`{client}` (see :mod:`pycensus.topic_view`): ``load`` asks the source '
                f'for these columns only.\n"""\nfrom pathlib import Path\n\nfrom pycensus.topic_view import make_view\n\n'
                f'VIEW = make_view("{client}", Path(__file__).parent / "schema.json", "{function}")\nload = VIEW.load\nFEATURES = VIEW.features\n')
    return roots


def _leaf_features(j) -> list | None:
    """The feature dicts of a downloader schema (features list), or None for another form."""
    if isinstance(j, dict) and "features" in j:
        return j["features"]
    return j if isinstance(j, list) else None


def build_group(folder: Path, top: Path) -> None:
    """Make the group ``schema.json`` of a country (or part) folder list the columns of the downloaders below it.

    A downloader column with no ``country_column`` gets one with its own name, and the group gets a column of that name (``global`` = the name when it is a global name,
    else null). Names map up; nothing in the group lists what is below.

    Args:
        folder: The country, part or worldwide folder.
        top: Not used for the mapping; kept for the recursion into parts.
    """
    gnames = {f["feature_name"] for f in json.loads((PKG / "census" / "global_schema.json").read_text())}
    sf = folder / "schema.json"
    group = json.loads(sf.read_text()) if sf.exists() else {"level": "group", "columns": {}}
    cols = dict(group.get("columns", {}))
    is_part = len(folder.relative_to(PKG).parts) > 4 and "regions" in folder.parts
    changed = False
    for kid in sorted(p for p in folder.iterdir() if p.is_dir() and p.name != "__pycache__" and (p / "schema.json").is_file()):
        kj = json.loads((kid / "schema.json").read_text())
        if isinstance(kj, dict) and kj.get("level") == "group":
            build_group(kid, top)
            kj = json.loads((kid / "schema.json").read_text())
            feats = [{"feature_name": n, **m} for n, m in kj["columns"].items()]
        else:
            feats = _leaf_features(kj)
            if feats is None:
                continue
        for f in feats:
            n = f["feature_name"]
            if "country_column" in f:
                continue
            f["country_column"] = n
            e = cols.setdefault(n, {"info": f.get("info", ""), "definition": f.get("definition", ""), "type": f.get("type", ""), "unit": f.get("unit", "")})
            if not is_part:
                e.setdefault("global", n if n in gnames else None)
            changed = True
        if changed and not (isinstance(kj, dict) and kj.get("level") == "group"):
            (kid / "schema.json").write_text(json.dumps(kj, indent=1, ensure_ascii=False) + "\n")
    if cols and changed:
        sf.write_text(json.dumps({"level": "group", "columns": dict(sorted(cols.items()))}, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    for root in sorted(write_views()):
        for group in sorted(root.glob('regions/*')) + sorted(root.glob('worldwide')):
            if group.is_dir():
                build_group(group, root)
