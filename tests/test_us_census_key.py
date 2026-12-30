"""The US Census client explains a missing key."""

import pytest

from pycensus.clients.us_census import api


def test_a_request_without_a_key_says_how_to_get_one(monkeypatch):
    def web_page(**_):
        raise ValueError("Expecting value: line 1 column 1 (char 0)")

    monkeypatch.setattr(api, "get_census", web_page)
    request = ("acs/acs5", 2022, "tract", "25", ["B01003_001E"])
    with pytest.raises(ValueError, match="US_CENSUS_API_KEY"):
        api.fetch_variables(*request)
    with pytest.raises(ValueError, match="Expecting value"):
        api.fetch_variables(*request, api_key="k")
