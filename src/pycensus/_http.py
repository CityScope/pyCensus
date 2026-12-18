"""One polite way to read public data: a pause before every call, a few retries, and a cache folder next to the other pycensus downloads (``<cache>/transitcosts`` by default)."""
from __future__ import annotations

import time
import urllib.request
from pathlib import Path
from typing import Optional


def fetch(url: str, tries: int = 5, pause: float = 1.0) -> bytes:
    """GET ``url`` with a pause before every call and a few retries (open-data servers reset connections now and then).

    Args:
        url: Address to read.
        tries: Attempts before giving up.
        pause: Seconds to wait before the first attempt; each retry waits two seconds longer.

    Returns:
        The response body.
    """
    for k in range(tries):
        time.sleep(pause + 2 * k)
        try:
            return urllib.request.urlopen(url, timeout=120).read()
        except OSError:
            if k == tries - 1:
                raise
    return b""


def cached(name: str, url: str, cache_dir: Optional[str] = None) -> Path:
    """Path of ``name`` in the cache folder, downloaded from ``url`` the first time.

    Args:
        name: File name in the cache.
        url: Where to download it from.
        cache_dir: Cache folder; None = ``<pycensus cache>/transitcosts``.
    """
    from pycensus.cache import default_cache_dir

    base = Path(cache_dir) if cache_dir else Path(default_cache_dir()).parent / "transitcosts"
    base.mkdir(parents=True, exist_ok=True)
    p = base / name
    if not p.is_file() or p.stat().st_size == 0:
        p.write_bytes(fetch(url))
    return p
