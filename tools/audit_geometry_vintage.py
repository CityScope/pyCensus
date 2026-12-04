"""List every census source with the geometry vintage it is published on and whether it still has to be resampled to the latest geometry.

    python tools/audit_geometry_vintage.py

Reads census/reference/geometry_vintage.json (one entry per source key of census/sources.py): the geometry the numbers were published on (``native``), the latest geometry of the place
(``latest``), the method that brings them together and ``status`` (verified / unchecked). Prints the sources that are unchecked, that are verified but whose method still has a weaker weight than built area,
and any source of sources.py that has no entry; exit code 1 when anything is listed. A new source needs its entry before it is added.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "pycensus"
sys.path.insert(0, str(ROOT.parent))


def main() -> int:
    from pycensus.census import sources
    reg = json.loads((ROOT / "reference" / "geometry_vintage.json").read_text())
    n = 0
    for country, rows in sources.COUNTRY_SOURCES.items():
        have = reg.get(country, {})
        for s in rows:
            e = have.get(s["key"])
            if e is None:
                print(f"missing    {country}/{s['key']}: no entry in geometry_vintage.json"); n += 1
            elif e["status"] == "unchecked":
                print(f"unchecked  {country}/{s['key']}: published geometry not audited yet (latest: {e['latest']})"); n += 1
            elif "improve" in e["status"]:
                print(f"weak       {country}/{s['key']}: {e['native']} -> {e['latest']} by {e['method']}"); n += 1
    print(f"{n} sources need attention")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
