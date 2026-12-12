"""Give every column of every schema an ``info`` field: a very short statement (at most 60 characters) of what the column measures.

    python tools/add_info.py            # add the missing ``info`` fields (derived from the column's ``definition``: its first clause, shortened)
    python tools/add_info.py --check    # report only; exit status 1 if a column has no ``info``

``info`` is written by hand when the shortened definition is not clear enough and is then never overwritten. It covers the downloader schemas (columns /
features), the group schemas (common names) and ``census/global_schema.json``.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from add_data_type import dump

PKG = Path(__file__).resolve().parents[1] / "src" / "pycensus"
MAX = 60


def short(text: str) -> str:
    """First clause of a definition, without parentheses, at most ``MAX`` characters (cut at a word boundary)."""
    t = re.sub(r"\s+", " ", str(text)).strip()
    t = re.sub(r"\s*\([^)]*\)", "", t)
    t = re.split(r"(?<=[a-z0-9%\)])\.\s|;\s|\s[-–—]\s|:\s", t, maxsplit=1)[0].rstrip(". ")
    if len(t) > MAX:
        t = t[:MAX].rsplit(" ", 1)[0].rstrip(",;:- ")
    return t[:1].upper() + t[1:] if t else t


def entries(j):
    """The column dicts of a schema: ``(dict, name)``; for a group schema the dict of each common name."""
    if isinstance(j, list):
        return [(c, c.get("feature_name")) for c in j if isinstance(c, dict)]
    cols = j.get("columns") if isinstance(j, dict) else None
    if isinstance(cols, list) or isinstance(j.get("features"), list):
        return [(c, c.get("feature_name") or c.get("name")) for c in (j.get("features") or cols) if isinstance(c, dict)]
    if isinstance(cols, dict):
        return [(v, k) for k, v in cols.items() if isinstance(v, dict)]
    return []


def with_info(c: dict, name: str) -> dict:
    """The column dict with ``info`` inserted before ``definition`` (the dict is rebuilt to keep the order of the other keys)."""
    out = {}
    for k, v in c.items():
        if k == "definition":
            out["info"] = short(v) or short(re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", name or "").lower())
        out[k] = v
    if "info" not in out:
        out = {"info": short(re.sub(r"(?<=[a-z])(?=[A-Z0-9])", " ", name or "").lower()), **out}
    return out


def main() -> int:
    check = "--check" in sys.argv
    missing = added = files = 0
    for f in sorted(list(PKG.rglob("*schema.json")) + [PKG / "census" / "global_schema.json"]):
        raw = f.read_text(encoding="utf-8")
        j = json.loads(raw)
        changed = False
        for c, name in entries(j):
            if "info" in c and c["info"]:
                continue
            missing += 1
            if check:
                continue
            new = with_info(c, name)
            c.clear()
            c.update(new)
            added += 1
            changed = True
        if changed:
            f.write_text(dump(j, raw), encoding="utf-8")
            files += 1
    print(f"{'columns without info: ' + str(missing) if check else f'added info to {added} columns in {files} files'}")
    return 1 if check and missing else 0


if __name__ == "__main__":
    sys.exit(main())
