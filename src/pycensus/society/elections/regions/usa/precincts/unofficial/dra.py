# -*- coding: utf-8 -*-
"""Presidential (2008, 2012, 2016, 2020, 2024) and 2024 Senate votes on the 2020 Census voting districts -- UNOFFICIAL, validated against county returns.

Source: Dave's Redistricting ``dra2020/vtd_data`` (GitHub, ``2020_VTD/<ST>/Election_Data_<ST>.v08.zip``). One CSV per state with the votes of every 2020
voting district (``GEOID20`` = Census VTD code; block groups in CA, HI, OR and WV, county subdivisions where Maine has no VTD). The precinct results are
VEST's (CC BY 4.0, Harvard Dataverse) and the state offices' own, moved onto the 2020 districts by VEST's block crosswalk, so every number is already at
voting-district resolution; nothing is taken from county totals. Columns ``E_<yy>_<OFFICE>_<Total|Dem|Rep>``.

``load_state`` returns one row per district; ``ELECTIONS`` lists the (year, office) pairs the study uses. ``validate`` compares the sums of a state with the
independent county-level returns of the MIT Election Data + Science Lab (2008-2016 president, 2024 Senate) so a state with missing districts is refused.
"""

from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Union

import io
import re
import time
import zipfile
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

from pycensus.society.elections.common import default_elections_cache, download

if TYPE_CHECKING:
    import geopandas as gpd

URL = "https://raw.githubusercontent.com/dra2020/vtd_data/master/2020_VTD/{st}/Election_Data_{st}.v{v:02d}.zip"
VERSIONS = (8, 7, 6)   # newest first: DC stops at v07
ATTRIBUTION = ("Dave's Redistricting vtd_data (github.com/dra2020/vtd_data), election data 2020 voting districts; precinct results from the Voting and Election "
               "Science Team (Harvard Dataverse, CC BY 4.0) and the state election offices. Unofficial compilation, validated against MEDSL county returns.")

#: (year, office key of ``elections.columns``) -> column prefix of the file
ELECTIONS: Dict[Tuple[int, str], str] = {
    (2008, "president"): "E_08_PRES", (2012, "president"): "E_12_PRES", (2016, "president"): "E_16_PRES", (2020, "president"): "E_20_PRES",
    (2024, "president"): "E_24_PRES", (2024, "senate"): "E_24_SEN",
}
_last = [0.0]


def _csv(st: str, cache_dir=None) -> Optional[pd.DataFrame]:
    root = default_elections_cache(cache_dir) / "dra_vtd"
    for v in VERSIONS:
        dest = root / f"{st}_v{v:02d}.zip"
        if not dest.is_file():
            time.sleep(max(0.0, 0.7 - (time.time() - _last[0])))   # one request at a time, 0.7 s apart
            _last[0] = time.time()
            try:
                download(URL.format(st=st.upper(), v=v), dest, timeout=300, headers={"User-Agent": "pycensus"})
            except Exception:  # noqa: BLE001 - a version that does not exist: try the older one
                continue
        z = zipfile.ZipFile(dest)
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        return pd.read_csv(io.BytesIO(z.read(name)), dtype={"GEOID20": str}, low_memory=False)
    return None


def load_shapes(state_abbr: str, cache_dir: Optional[str] = None) -> Optional[gpd.GeoDataFrame]:
    """The source's own district shapes (GeoJSON of the same release): needed only for districts the Census files lack (Florida's split districts ``...A`` / ``...B``).

    Args:
        state_abbr: Two-letter abbreviation.
        cache_dir: Cache folder; ``None`` = the pycensus cache.

    Returns:
        GeoDataFrame with ``GEOID20`` and polygons (EPSG:4326), or ``None``.
    """
    import geopandas as gpd

    root = default_elections_cache(cache_dir) / "dra_vtd"
    for v in VERSIONS:
        dest = root / f"{state_abbr.upper()}_geojson_v{v:02d}.zip"
        if not dest.is_file():
            time.sleep(max(0.0, 0.7 - (time.time() - _last[0])))
            _last[0] = time.time()
            try:
                download(URL.replace("Election_Data_", "Geojson_").format(st=state_abbr.upper(), v=v), dest, timeout=600, headers={"User-Agent": "pycensus"})
            except Exception:  # noqa: BLE001
                continue
        z = zipfile.ZipFile(dest)
        names = [n for n in z.namelist() if n.lower().endswith(".geojson")]   # the newest release holds only the adjacency graph: shapes are in v07 / v06
        if not names:
            continue
        name = names[0]
        g = gpd.read_file(io.BytesIO(z.read(name)))
        g = g.rename(columns={next(c for c in g.columns if c.upper().startswith("GEOID") or c == "id"): "GEOID20"})
        return g[["GEOID20", "geometry"]].set_crs(4326, allow_override=True) if g.crs is None else g[["GEOID20", "geometry"]].to_crs(4326)
    return None


_REF = Path(__file__).resolve().parent / "verification" / "state_reference_totals.json"
MAX_SHORT = 0.03        # Democratic / Republican votes more than 3% below the official state total: the election is left out of that state
MAX_TOTAL_LOW = 0.08    # total votes more than 8% below, or
MAX_TOTAL_HIGH = 0.03   # 3% above the official total: left out
FIX_ABOVE = 0.005       # below this (0.5%) the source is used as it is; between this and the limits it is calibrated to the official total
#: report of the last load_state calls: (state, election) -> "kept" | "calibrated x.xxx" | "excluded: reason"
REPORT: Dict[Tuple[str, str], str] = {}


def calibrate(out: pd.DataFrame, state_abbr: str) -> pd.DataFrame:
    """Check every election of a state against the official state totals (``verification/state_reference_totals.json``: MEDSL state files for 2008-2016 president and 2024 Senate,
    the FEC for 2020 and 2024 president) and fix or drop it.

    The source's Democratic and Republican votes agree with the official ones to within 1% nearly everywhere; its *total* is often 1-4% short (minor-party and write-in
    votes are missing). So: an election whose Democratic or Republican votes are more than 3% short, or whose total is more than 8% short or 3% over, is dropped from the state (set to
    missing); one whose total is more than 0.5% off is calibrated to the official total by one state-wide amount: Democratic and Republican votes are scaled up only if they are short, and the missing minor-party / write-in votes are added to the districts in proportion to their
    Democratic + Republican votes, so voting-district shares keep the source's spatial pattern. Positive Democratic / Republican deviations are not penalised when the total matches
    (fusion lines in New York and Connecticut: the source counts the candidate's votes on all lines, the reference only the party's own line).

    Args:
        out: Frame of ``load_state``.
        state_abbr: Two-letter abbreviation.
    """
    import json

    ref = json.loads(_REF.read_text(encoding="utf-8")).get(state_abbr.upper(), {}) if _REF.is_file() else {}
    for (year, office) in ELECTIONS:
        k = f"{year}_{office}"
        if f"{k}_total" not in out or out[f"{k}_total"].isna().all():
            continue
        r = ref.get(k)
        if r is None:
            REPORT[(state_abbr, k)] = "kept (no reference total)"
            continue
        d, rp, t = (float(np.nansum(out[f"{k}_{x}"])) for x in ("dem", "rep", "total"))
        dd, dr, dt = (d / r["dem"] - 1 if r["dem"] else 0.0), (rp / r["rep"] - 1 if r["rep"] else 0.0), t / r["total"] - 1
        why = None
        if dd < -MAX_SHORT or dr < -MAX_SHORT:
            why = f"Democratic/Republican votes {dd:+.1%}/{dr:+.1%} of the official"
        elif dt < -MAX_TOTAL_LOW or dt > MAX_TOTAL_HIGH:
            why = f"total {dt:+.1%} of the official"
        if why:
            for x in ("dem", "rep", "total"):
                out[f"{k}_{x}"] = np.nan
            REPORT[(state_abbr, k)] = "excluded: " + why
            continue
        if abs(dt) <= FIX_ABOVE:
            REPORT[(state_abbr, k)] = "kept"
            continue
        fd = r["dem"] / d if dd < -FIX_ABOVE and d > 0 else 1.0
        fr = r["rep"] / rp if dr < -FIX_ABOVE and rp > 0 else 1.0
        dem, rep = out[f"{k}_dem"] * fd, out[f"{k}_rep"] * fr
        other = (out[f"{k}_total"] - out[f"{k}_dem"] - out[f"{k}_rep"]).clip(lower=0.0)
        missing = r["total"] - float(np.nansum(dem)) - float(np.nansum(rep)) - float(np.nansum(other))
        two = (dem + rep).fillna(0.0)
        if missing <= 0 or two.sum() <= 0:
            REPORT[(state_abbr, k)] = "kept (nothing to add)"
            continue
        out[f"{k}_dem"], out[f"{k}_rep"] = dem, rep
        out[f"{k}_total"] = dem + rep + other + missing * two / two.sum()   # the missing minor-party / write-in votes follow the two big parties' votes
        REPORT[(state_abbr, k)] = f"calibrated (total {dt:+.1%}: {missing:,.0f} minor-party votes added in proportion to the two big parties)"
    return out


def load_state(state_abbr: str, cache_dir: Optional[Union[str, Path]] = None, check: bool = True) -> Optional[pd.DataFrame]:
    """Votes per voting district of one state.

    Args:
        state_abbr: Two-letter abbreviation.
        cache_dir: Cache folder; ``None`` = the pycensus cache.

    Returns:
        ``GEOID20`` plus ``<year>_<office>_<dem|rep|total>`` columns (NaN where the state has no such election), or ``None`` without a file.
    """
    d = _csv(state_abbr, cache_dir)
    if d is None:
        return None
    out = pd.DataFrame({"GEOID20": d["GEOID20"].astype(str)})
    for (year, office), pre in ELECTIONS.items():
        for key, suf in (("dem", "Dem"), ("rep", "Rep"), ("total", "Total")):
            c = f"{pre}_{suf}"
            out[f"{year}_{office}_{key}"] = pd.to_numeric(d[c], errors="coerce") if c in d.columns else float("nan")
    return calibrate(out, state_abbr) if check else out


def validate(state_abbr: str, state_fips: str, cache_dir: Optional[Union[str, Path]] = None) -> pd.DataFrame:
    """Sum of the districts per county against the MEDSL county returns, for the elections MEDSL has at county level.

    Args:
        state_abbr: Two-letter abbreviation.
        state_fips: Two-digit state FIPS.
        cache_dir: Cache folder.

    Returns:
        Rows (year, office, county votes vtd, county votes medsl, relative state deviation, worst county relative deviation).
    """
    from pycensus.society.elections.regions.usa.medsl import loader

    d = load_state(state_abbr, cache_dir)
    rows = []
    if d is None:
        return pd.DataFrame(rows)
    d["county"] = d["GEOID20"].str[:5]
    checks = [(y, "president", "county_returns") for y in (2008, 2012, 2016)] + [(2024, "senate", "senate_2024_county")]
    for year, office, _ in checks:
        try:
            m = loader.load(office, year, "county", state_fips=state_fips, state_abbr=state_abbr, cache_dir=None)
        except Exception:  # noqa: BLE001 - no county source for this state/year
            continue
        if m is None or m.empty or f"{year}_{office}_total" not in d or d[f"{year}_{office}_total"].isna().all():
            continue
        m = m[m["GEOID"].astype(str).str.zfill(5).str[:2] == str(state_fips).zfill(2)]
        if m.empty:
            continue
        if "totalvotes" in m.columns:   # the county's own total (candidate rows can miss the small ones)
            want = m.drop_duplicates(["GEOID"]).set_index(m.drop_duplicates(["GEOID"])["GEOID"].astype(str).str.zfill(5))["totalvotes"].astype(float)
        else:
            want = m.groupby(m["GEOID"].astype(str).str.zfill(5))["votes"].sum()
        have = d.groupby("county")[f"{year}_{office}_total"].sum()
        j = pd.concat([have.rename("have"), want.rename("want")], axis=1).fillna(0.0)
        dev = (j["have"] - j["want"]).abs() / j["want"].where(j["want"] > 0)
        rows.append({"state": state_abbr, "year": year, "office": office, "vtd": float(j["have"].sum()), "medsl": float(j["want"].sum()),
                     "state_dev": float(abs(j["have"].sum() - j["want"].sum()) / max(j["want"].sum(), 1.0)),
                     "worst_county_dev": float(dev.max()) if len(dev) else float("nan")})
    return pd.DataFrame(rows)
