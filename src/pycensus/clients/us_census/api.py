"""Census Bureau data.census.gov API client shared by ACS and DHC (decennial).

Technical aspects:
    Wraps `pygris.data.get_census`, which hits
    ``https://api.census.gov/data/{year}/{dataset}``. The Census API scopes
    a request with a ``for``/``in`` geography predicate (e.g.
    ``for=tract:*&in=state:06+county:001``); :data:`pycensus.usa.constants.GEO_HIERARCHIES`
    supplies that chain per level. LODES does not use this endpoint -- see
    :mod:`pycensus.usa.lodes_rac` and :mod:`pycensus.usa.lodes_wac`.

    ACS (not DHC) fills suppressed/inapplicable estimates with large-magnitude
    negative sentinel codes (``-666666666`` and similar, all more negative
    than ``-111111111``) instead of leaving the cell blank -- see
    "Estimate and margin of error meaning" in the ACS technical docs.
    :func:`fetch_variables` nulls these out so they don't corrupt sums/means
    downstream.

Source:
    https://www.census.gov/data/developers/data-sets.html
    https://www.census.gov/programs-surveys/acs/technical-documentation/table-and-geography-changes.html
"""

from __future__ import annotations

from typing import List, Optional

import polars as pl
from pygris.data import get_census

from pycensus.clients.us_census import constants, utils

_SENTINEL_THRESHOLD = -111_111_111
"""Values at or below this are ACS suppression sentinels, not real estimates."""

#: Message when the Census API refuses a request without a key.
MISSING_KEY = (
    "The US Census API needs a key. Get a free one at https://api.census.gov/data/key_signup.html "
    "and set the environment variable US_CENSUS_API_KEY."
)


def fetch_variables(
    dataset: str,
    year: int,
    level: str,
    state: str,
    variables: List[str],
    api_key: Optional[str] = None,
    counties: Optional[List[str]] = None,
) -> pl.DataFrame:
    """Fetch raw variable codes for one state/level/year from the Census API.

    Args:
        dataset: API dataset path, e.g. ``"acs/acs5"`` or ``"dec/dhc"``.
        year: Vintage year.
        level: Logical geography level, a key of
            :data:`pycensus.usa.constants.GEO_HIERARCHIES`.
        state: State name, abbreviation, or FIPS code.
        variables: Raw Census variable codes to request (max 50 per call,
            the Census API's own limit).
        api_key: Census API key. The API refuses requests without one.
        counties: 3-digit county FIPS codes to request instead of every county of the state (levels below county).

    Returns:
        Polars DataFrame with a ``GEOID`` column plus one column per
        successfully returned variable code.

    Raises:
        ValueError: The API refused the request because there is no key.
    """
    hierarchy = constants.GEO_HIERARCHIES.get(level, ["state", "county", "tract"])
    fips = utils.state_fips(state)

    ct_new = fips == "09" and dataset.startswith("acs") and year >= 2022 and level in ("tract", "blockgroup")   # Connecticut: ACS planning-region codes (see below)
    want_counties = counties if ct_new else None
    if ct_new:
        counties = None   # the legacy county codes (001..015) do not exist in the API: ask for all, convert to legacy GEOIDs, keep the wanted counties afterwards
    geo_filter = {h: f"{h}:{fips}" if h == "state" else f"{h}:{','.join(counties)}" if (h == "county" and counties) else f"{h}:*" for h in hierarchy[:-1]}

    rows = []
    for batch_start in range(0, len(variables), 50):
        batch = variables[batch_start : batch_start + 50]
        try:
            rows_batch = get_census(
                dataset=dataset,
                year=year,
                variables=batch,
                params={"for": f"{hierarchy[-1]}:*", "in": list(geo_filter.values()), "key": api_key},
                return_geoid=True,
            )
        except ValueError as exc:   # without a key the API answers with a web page instead of JSON
            if api_key:
                raise
            raise ValueError(MISSING_KEY) from exc
        rows.append(pl.DataFrame(rows_batch))

    df = rows[0]
    for extra in rows[1:]:
        new_cols = [c for c in extra.columns if c not in df.columns]
        df = df.join(extra.select(["GEOID", *new_cols]), on="GEOID", how="left")

    if ct_new:
        # Connecticut: the ACS has used the planning-region codes (09110..) since 2022 while census, blocks and elections keep the legacy counties: rename to the legacy GEOIDs
        from pycensus.geometry.census_units.regions.usa import ct_crosswalk

        df = ct_crosswalk.to_legacy(df.with_columns(pl.col("GEOID").cast(pl.Utf8)), "GEOID", level)
        if want_counties:
            df = df.filter(pl.col("GEOID").str.slice(2, 3).is_in([str(c).zfill(3) for c in want_counties]))
    value_cols = [c for c in df.columns if c != "GEOID"]
    return df.with_columns(
        pl.col("GEOID").cast(pl.Utf8),
        *[
            pl.when(pl.col(c).cast(pl.Float64, strict=False) <= _SENTINEL_THRESHOLD)
            .then(None)
            .otherwise(pl.col(c))
            .alias(c)
            for c in value_cols
        ],
    )
