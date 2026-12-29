"""The ethnocultural minority of a place (the column ``ethnoculturalMinority``, a count of people), defined by a preset in the schema of its country (or region).

What counts as a minority depends on the issues and the culture of each place: race and Hispanic origin in the US, religion in Israel, origin outside the EU in the EU, language
where it is what divides people. The schema of the country (``society/ethnocultural/regions/<country>/schema.json``, optionally one of a region below it) holds the preset::

    "ethnoculturalMinority": {"info": "...", "partition": "us_race_hispanic_origin", "majority": ["nonHispanicWhitePopulation"], "universe": "population"}
    "ethnoculturalMinority": {"info": "...", "partition": "il_religion", "components": ["muslimPopulation", "christianPopulation", ...], "universe": "population"}

``components`` are summed; ``majority`` is subtracted from the universe. The groups added together must be **mutually exclusive**: every feature of a source schema names
the partitions it belongs to (``"partitions": ["us_race_hispanic_origin"]``: groups that together cover the people once, so that no person is in two of them), and the
components of a preset must all be in one partition. Black and Hispanic residents, where the census asks race and origin separately, are not a partition: the non-Hispanic
races and the Hispanic group are. Black and Muslim are never in one partition.

    from pycensus import ethnocultural
    ethnocultural.preset("usa")                       # the preset
    ethnocultural.validate("usa")                     # [] when every component exists and shares one partition
    ethnocultural.add_ethnocultural_minority(df, "usa")             # adds ethnoculturalMinority (the sum) to a table
"""
from __future__ import annotations
from typing import TYPE_CHECKING

import json
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

if TYPE_CHECKING:
    import pandas as pd

ROOT = Path(__file__).resolve().parent / "society" / "ethnocultural" / "regions"


def preset(country: str, region: Optional[str] = None) -> Optional[dict]:
    """The preset of a region (if it has its own) or of the country.

    Args:
        country: Country folder (``usa``, ``israel``, ``germany`` ...).
        region: Optional folder of a region below the country.
    """
    for folder in ([ROOT / country / region] if region else []) + [ROOT / country]:
        f = folder / "schema.json"
        if f.is_file():
            j = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(j, dict) and j.get("ethnoculturalMinority"):
                return j["ethnoculturalMinority"]
    return None


def partitions(country: str) -> Dict[str, set]:
    """``{feature: partitions}`` of the downloader schemas of a country."""
    out: Dict[str, set] = {}
    for f in (ROOT / country).rglob("schema.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(j, dict) and "source" in j:
            for ft in j.get("features") or j.get("columns") or []:
                if isinstance(ft, dict) and ft.get("partitions"):
                    out.setdefault(ft["feature_name"], set()).update(ft["partitions"])
    return out


def validate(country: str, region: Optional[str] = None) -> List[str]:
    """Problems of a preset: a component without a partition, components that do not share the preset's ``partition``, none given. Empty = valid."""
    p = preset(country, region)
    if p is None:
        return [f"{country}: no minority preset"]
    names = list(p.get("components") or []) + list(p.get("majority") or [])
    if not p.get("components") and not p.get("majority"):
        return [f"{country}: the preset has neither components nor majority"]
    part, known = p.get("partition"), partitions(country)
    out = []
    for n in names:
        if part not in known.get(n, set()):
            out.append(f"{country}: {n} is not in the partition {part!r} (groups that overlap cannot be added)")
    return out


def _find(df, name: str):
    if name in df.columns:
        return name
    twins = sorted(c for c in df.columns if isinstance(c, str) and c.endswith("_" + name) and not c.startswith("worldpop_"))
    return twins[0] if twins else None


def add_ethnocultural_minority(df: pd.DataFrame, country: str, region: Optional[str] = None, population: str = "population") -> Optional[pd.Series]:
    """Add ``ethnoculturalMinority`` (the people of the preset's groups) to ``df`` when the preset is valid and every column it needs is present.

    Args:
        df: Table of a place (changed in place).
        country: Country folder.
        region: Optional region folder.
        population: Column of the universe (the preset's ``universe`` name, else this).

    Returns:
        The preset used, or None (nothing added).
    """
    p = preset(country, region)
    if p is None or "ethnoculturalMinority" in df.columns or validate(country, region):
        return None
    comps = [_find(df, n) for n in (p.get("components") or p.get("majority"))]
    if any(c is None for c in comps):
        return None
    s = np.nansum(np.column_stack([np.asarray(df[c], dtype=float) for c in comps]), axis=1)
    if p.get("components"):
        df["ethnoculturalMinority"] = s
    else:
        u = _find(df, p.get("universe", population)) or population
        df["ethnoculturalMinority"] = np.clip(np.asarray(df[u], dtype=float) - s, 0.0, None)
    return p
