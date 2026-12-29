"""pycensus.stats optional imports."""
import math

from pycensus.stats import _deps


def test_need_returns_the_modules():
    assert _deps.need("math") == [math]
