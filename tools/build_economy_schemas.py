"""Write the economy schema tree: ``measurement`` / ``subtopic`` of every economy downloader column and the group ``schema.json`` of each folder above them.

    python tools/build_economy_schemas.py

Idempotent. Group files map a common English name to the child folder's column name (see ``pycensus.naming``).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "pycensus"
ECON = PKG / "economy"

# downloader dir -> (default measurement, {regex: subtopic}, {regex: measurement override})
META = {
    "employment/regions/usa/lodes_wac": ("count", {r"Income": "workplaces_by_earnings", r"Age": "workplaces_by_age", r".": "workplaces"}, {}),
    "employment/regions/usa/lodes_rac": ("count", {r"Income": "workplaces_by_earnings", r"Age": "workplaces_by_age", r".": "workplaces"}, {}),
    "employment/regions/germany/ba": ("count", {r".": "workplaces"}, {}),
    "employment/regions/chile/sii": ("count", {r".": "workplaces"}, {}),
    "poverty/regions/chile/casen": ("model", {r".": "poverty"}, {}),
    "income/regions/spain/adrh": (
        "derived",
        {r"^(income|meanHousehold)": "income", r"gini|P80P20": "inequality", r"below|above|poverty": "low_income", r".": "population_profile"},
        {r"^(under18|over65|foreign|male|female|population)": "count"},
    ),
}
NEW = {  # downloaders that had no schema.json: (country, source, full_name, measurement, subtopic, columns)
    "poverty/regions/mexico/coneval": ("mexico", "coneval", "CONEVAL Grado de Rezago Social por AGEB urbana 2020", "derived", "deprivation",
                                       {"deprivationIndex": "Deprivation grade 1 (muy bajo) to 5 (muy alto) of the urban AGEB; not an income-poverty rate."}),
    "poverty/regions/germany/hamburg/sozialmonitoring": ("germany", "sozialmonitoring", "Hamburg Sozialmonitoring Integrierte Stadtteilentwicklung", "derived", "deprivation",
                                                         {"socialStatusIndex": "Social status class 1 (very low) to 4 (high) of the statistical area.",
                                                          "socialDynamicsIndex": "Social dynamics class -1 (negative), 0 (stable), +1 (positive)."}),
}
UNITS = "unit"


def _first(patterns: dict, name: str) -> str:
    for rx, v in patterns.items():
        if re.search(rx, name):
            return v
    return ""


def tag_downloaders() -> None:
    for rel, (default, subs, over) in META.items():
        f = ECON / rel / "schema.json"
        j = json.loads(f.read_text())
        feats = j["features"] if isinstance(j, dict) else j
        for x in feats:
            n = x["feature_name"]
            x["measurement"] = _first(over, n) or default
            x["subtopic"] = _first(subs, n)
        f.write_text(json.dumps(j, indent=1, ensure_ascii=False) + "\n")
    for rel, (country, source, full, meas, sub, cols) in NEW.items():
        feats = [{"category": "poverty", "feature_name": c, "original_name": c, "country": country, "source": source, "definition": d, "type": "index",
                  "subtopic": sub, "measurement": meas} for c, d in cols.items()]
        (ECON / rel / "schema.json").write_text(json.dumps({"country": country, "source": source, "full_name": full, "features": feats}, indent=1, ensure_ascii=False) + "\n")


# common name -> (definition, type, unit, {path of the downloader below economy/<topic>/regions/: column})
COMMON = {
    "employment": {
        "workplaces_total": ("Workplaces located in the area (by workplace).", "count", "workplaces",
                                 {"usa/lodes_wac": "workplaces", "germany/ba": "workplaces", "chile/sii": "workplaces"}),
        "resident_workers_total": ("Workplaces held by the area's residents (by residence).", "count", "workplaces", {"usa/lodes_rac": "workplaces"}),
        "workplaces_low_earnings": ("Workplaces with the lowest earnings band of the source.", "count", "workplaces", {"usa/lodes_wac": "workplacesIncomeLow"}),
        "workplaces_high_earnings": ("Workplaces with the highest earnings band of the source.", "count", "workplaces", {"usa/lodes_wac": "workplacesIncomeHigh"}),
        "resident_workers_low_earnings": ("Workplaces of residents with the lowest earnings band of the source.", "count", "workplaces", {"usa/lodes_rac": "workplacesIncomeLow"}),
        "resident_workers_high_earnings": ("Workplaces of residents with the highest earnings band of the source.", "count", "workplaces", {"usa/lodes_rac": "workplacesIncomeHigh"}),
    },
    "poverty": {
        "income_poverty_rate": ("Share of the population below the official income poverty line.", "percentage", "%", {"chile/casen": "povertyRate"}),
        "multidimensional_poverty_rate": ("Share of the population in multidimensional poverty.", "percentage", "%", {"chile/casen": "povertyRateMultidimensional"}),
        "deprivation_index": ("Ordinal deprivation class of the small area (higher = more deprived in Mexico; see the source for its scale).", "index", "class",
                              {"mexico/coneval": "deprivationIndex"}),
        "social_status_index": ("Ordinal social status class of the small area (higher = better status).", "index", "class",
                                {"germany/hamburg/sozialmonitoring": "socialStatusIndex"}),
    },
    "income": {
        "income_per_capita_mean": ("Mean net income per capita.", "mean", "currency/year", {"spain/adrh": "incomeNetPersonMean"}),
        "income_per_household_mean": ("Mean net income per household.", "mean", "currency/year", {"spain/adrh": "meanHouseholdIncome"}),
        "income_gini": ("Gini index of income.", "index", "0-100", {"spain/adrh": "giniIndex"}),
        "income_p80_p20_ratio": ("Ratio of the 80th to the 20th income percentile.", "index", "ratio", {"spain/adrh": "incomeP80P20Ratio"}),
        "low_income_population": ("Residents below 60% of the median income per consumption unit.", "count", "people", {"spain/adrh": "povertyPopulation"}),
    },
}


def write_groups(root: Path = ECON, common: dict | None = None) -> None:
    ECON = root
    for topic, cols in (common or COMMON).items():
        # every folder from economy/<topic> down to the parent of the downloader gets a group file
        levels: dict[Path, dict] = {}
        for common, (definition, typ, unit, kids) in cols.items():
            for path, child_col in kids.items():
                parts = path.split("/")
                chain = [ECON / topic, ECON / topic / "regions"] + [ECON / topic / "regions" / "/".join(parts[:i]) for i in range(1, len(parts))]
                for d in chain:
                    child = _child_name(d, parts, topic, root)
                    e = levels.setdefault(d, {}).setdefault(common, {"definition": definition, "type": typ, "unit": unit, "children": {}})
                    e["children"][child] = child_col if d == chain[-1] else common
        for d, columns in levels.items():
            (d / "schema.json").write_text(json.dumps({"level": "group", "columns": dict(sorted(columns.items()))}, indent=1, ensure_ascii=False) + "\n")


def _child_name(folder: Path, parts: list[str], topic: str, root: Path = ECON) -> str:
    base = root / topic / "regions"
    rel = folder.relative_to(base).parts if folder != root / topic else ()
    if folder == root / topic:
        return "regions"
    return parts[len(rel)]


if __name__ == "__main__":
    tag_downloaders()
    write_groups()
    from pycensus.schema_types import fill_all
    fill_all()
