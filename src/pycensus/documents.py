"""The raw content of slow documents, read once: the text of a PDF and the columns of an Excel sheet are kept beside the file and read again only when the file is newer.

What a client makes of them is not kept, so a change of its code is never hidden by an old result.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Callable, Sequence, Any

import polars as pl


def _kept(source: Path, key: object, ending: str, make: Callable[[Path], None]) -> Path:
    source = Path(source)
    f = source.with_name(f"{source.stem}.{hashlib.md5(json.dumps(key, sort_keys=True).encode()).hexdigest()[:8]}{ending}")
    if not f.is_file() or f.stat().st_mtime < source.stat().st_mtime:
        part = f.with_name(f"{f.name}.{os.getpid()}")
        make(part)
        part.replace(f)
    return f


def pdf_text(source: Path, **options: Any) -> str:
    """The text of every page of a PDF, one after the other (``options``: of ``pdfplumber``'s ``extract_text``)."""
    def make(part: Path) -> None:
        import pdfplumber

        with pdfplumber.open(source) as pdf:
            part.write_text("\n".join((p.extract_text(**options) or "") for p in pdf.pages), encoding="utf-8")

    return _kept(source, options, ".txt", make).read_text(encoding="utf-8")


def excel_columns(source: Path, sheet: str, columns: Sequence[str]) -> pl.DataFrame:
    """Columns of a sheet of an Excel file whose first row has their names."""
    def make(part: Path) -> None:
        import pandas as pd

        pl.from_pandas(pd.read_excel(source, sheet_name=sheet, usecols=list(columns))[list(columns)]).write_parquet(part)

    return pl.read_parquet(_kept(source, [sheet, *columns], ".parquet", make))
