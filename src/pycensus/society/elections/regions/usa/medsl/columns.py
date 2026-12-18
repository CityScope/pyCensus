# -*- coding: utf-8 -*-
"""The one column-naming scheme for US election results, shared by every state, source and level.

    {year}_{office}_{measure}            e.g.  2024_president_democrat_share,  2018_governor_other_share

Measures (all always written together, so states and sources compare directly). Shares are over the votes cast, like every other country's election columns (valid votes):

    total_votes        people who voted: all votes cast for the office (summed when resampled)
    democrat_votes     Democratic candidate's votes (summed)
    republican_votes   Republican candidate's votes (summed)
    other_votes        all other candidates' votes: third parties, independents, write-ins (summed)
    democrat_share     democrat_votes / total_votes
    republican_share   republican_votes / total_votes
    other_share        other_votes / total_votes   (the three shares add up to 1; resampled as means weighted by total_votes)

Two more measures exist ONLY where the election's own source publishes the registered voters (an official count, never an estimate):

    registered_voters  registered voters of the unit (summed when resampled)
    turnout            total_votes / registered_voters

The statewide presidential and Senate results on the 2020 voting districts have neither, and the citizen-voting-age estimate (Census CVAP) is too noisy below the county to publish
(it is used only inside ``add_vtd_elections`` to place a district's votes among its blocks), so those elections carry no turnout. Until 2026-11-28 the files also held an estimated
``eligible_voters`` and ``turnout`` and shares over the eligible voters; ``usa_fixed_score/convert_election_shares.py`` converts older files (new share = old share / old turnout) and drops those two columns.

Offices use fixed names below no matter what the source calls them. ``democrat`` / ``republican`` means the major-party nominee of that
party; fusion lines or a second party label for the same candidate are summed into the party. Years are election years (four digits).
"""

from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

import numpy as np

OFFICES = (
    "president", "senate", "house", "governor", "lieutenant_governor", "attorney_general", "secretary_of_state",
    "state_senate", "state_house",
)
COUNT_MEASURES = ("total_votes", "democrat_votes", "republican_votes", "other_votes", "registered_voters")
SHARE_MEASURES = ("democrat_share", "republican_share", "other_share")
MEASURES = COUNT_MEASURES + SHARE_MEASURES + ("turnout",)

_PATTERN = re.compile(r"^(\d{4})_(" + "|".join(OFFICES) + r")_(" + "|".join(MEASURES) + r")$")


def column_name(year: int, office: str, measure: str) -> str:
    """Standard election column name ``<year>_<office>_<measure>``.

    Args:
        year: Election year.
        office: Office key.
        measure: Measure key.

    Returns:
        The column name.

    Raises:
        ValueError: For an unknown office or measure.
    """
    if office not in OFFICES or measure not in MEASURES:
        raise ValueError(f"unknown office/measure: {office!r}, {measure!r}")
    return f"{int(year)}_{office}_{measure}"


def parse_column(name: str) -> Optional[Tuple[int, str, str]]:
    """(year, office, measure) of a standard election column, else None.

    Args:
        name: Column name.
    """
    m = _PATTERN.match(str(name))
    return (int(m.group(1)), m.group(2), m.group(3)) if m else None


def votes_to_columns(year: int, office: str, dem, rep, total: int, registered=None) -> Dict[str, np.ndarray]:
    """The seven standard columns from vote counts (arrays), plus ``registered_voters`` and ``turnout`` when ``registered`` is given; rows with no votes get NaN.

    Args:
        year: Election year.
        office: Office key.
        dem: Democratic votes.
        rep: Republican votes.
        total: Total votes.
        registered: Registered voters from the election's own source, or ``None`` (then no registered_voters / turnout column).
    """
    dem, rep, total = (np.asarray(x, dtype=float) for x in (dem, rep, total))
    ok = np.isfinite(total) & (total > 0)
    tot = np.where(ok, total, np.nan)
    other = np.clip(total - dem - rep, 0.0, None)
    out = {"total_votes": tot, "democrat_votes": np.where(ok, dem, np.nan), "republican_votes": np.where(ok, rep, np.nan), "other_votes": np.where(ok, other, np.nan),
           "democrat_share": np.clip(dem / tot, 0.0, 1.0), "republican_share": np.clip(rep / tot, 0.0, 1.0), "other_share": np.clip(other / tot, 0.0, 1.0)}
    if registered is not None:
        reg = np.asarray(registered, dtype=float)
        out["registered_voters"] = np.where(ok & (reg > 0), reg, np.nan)
        out["turnout"] = total / np.where(ok & (reg > 0), reg, np.nan)
    return {column_name(year, office, k): v for k, v in out.items()}
