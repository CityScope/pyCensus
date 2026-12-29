# -*- coding: utf-8 -*-
"""Citizen voting-age population (CVAP): the people who have the right to vote, per 2020 block group -- U.S. Census Bureau special tabulation of the ACS 2018-2022.

``load_blockgroups`` returns the estimate of every block group (the file's ``Total`` line, ``cvap_est``). Blocks have no CVAP of their own: ``block_eligible`` gives each block
its voting-age population (18+, 2020 census) times its block group's CVAP / VAP ratio, so the blocks of a group sum to the group's CVAP. Used as the weight that shares the votes of a voting
district among its blocks, and as the ``eligible_voters`` the turnout is measured on.
"""

from __future__ import annotations
from typing import TYPE_CHECKING
from typing import Any

import io
import time
import zipfile
from typing import Optional

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from numpy.typing import ArrayLike

URL = "https://www2.census.gov/programs-surveys/decennial/rdo/datasets/2022/2022-cvap/CVAP_2018-2022_ACS_csv_files.zip"
ATTRIBUTION = "U.S. Census Bureau, Citizen Voting Age Population by Race and Ethnicity, ACS 2018-2022 special tabulation (2020 block groups)."
_cache: dict = {}


def load_blockgroups(cache_dir: Optional[str] = None) -> pd.Series:
    """CVAP estimate of every block group.

    Args:
        cache_dir: Cache folder; ``None`` = the pycensus ``cvap`` cache namespace.

    Returns:
        Series indexed by the 12-digit block group GEOID.
    """
    key = str(cache_dir)
    if key in _cache:
        return _cache[key]
    from pycensus.cache import get_cache_dir
    from pycensus.society.elections.common import download

    root = get_cache_dir("cvap", create=True) if cache_dir is None else __import__("pathlib").Path(cache_dir)
    parquet = root / "cvap_blockgroups_2018_2022.parquet"
    if parquet.is_file():
        s = pd.read_parquet(parquet)["cvap"]
    else:
        zp = root / "CVAP_2018-2022.zip"
        if not zp.is_file():
            time.sleep(0.7)
            download(URL, zp, timeout=900, headers={"User-Agent": "pycensus"})
        csv = root / "BlockGr.csv"
        raw = io.BytesIO(zipfile.ZipFile(zp).read("BlockGr.csv")) if not csv.is_file() else csv
        d = pd.read_csv(raw, encoding="latin1", usecols=["lntitle", "geoid", "cvap_est"])
        d = d[d["lntitle"] == "Total"]
        s = pd.Series(pd.to_numeric(d["cvap_est"], errors="coerce").to_numpy(), index=d["geoid"].astype(str).str[-12:].to_numpy(), name="cvap")
        s = s[~s.index.duplicated(keep="first")]
        s.to_frame().to_parquet(parquet)
    if s.index.str.startswith("09").any():   # Connecticut: the CVAP file uses the planning-region codes (09110..); the study's blocks, census and elections use the legacy counties
        from pycensus.geometry.census_units.regions.usa import ct_crosswalk

        f = ct_crosswalk.to_legacy(s.rename("cvap").rename_axis("GEOID").reset_index(), "GEOID", "blockgroup")
        s = f.drop_duplicates("GEOID").set_index("GEOID")["cvap"]
    _cache[key] = s
    return s


def block_eligible(geoid: ArrayLike, vap: ArrayLike, cache_dir: Optional[str] = None) -> np.ndarray:
    """People with the right to vote in each block: the block's voting-age population x (its block group's CVAP / the group's total voting-age population), at most the voting-age population.

    A block group without a CVAP estimate keeps its voting-age population (all adults counted as eligible).

    Args:
        geoid: Block GEOIDs (15 digits).
        vap: Voting-age population (18+) of the blocks, same order.
        cache_dir: Cache folder.

    Returns:
        Array aligned with ``geoid``.
    """
    bg = pd.Series(np.asarray(geoid).astype(str)).str[:12].to_numpy()
    vap = np.nan_to_num(np.asarray(vap, dtype=float), nan=0.0)
    tot = pd.Series(vap).groupby(bg).transform("sum").to_numpy()
    cv = load_blockgroups(cache_dir).reindex(bg).to_numpy(dtype=float)
    ratio = np.where(np.isfinite(cv) & (tot > 0), np.clip(cv / np.where(tot > 0, tot, 1.0), 0.0, 1.0), 1.0)
    return vap * ratio
