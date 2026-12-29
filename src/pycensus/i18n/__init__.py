"""Translations of the words a map or a table shows: column labels, modes, distance bins, interface terms.

    from pycensus import i18n
    i18n.t("transit", "es")                    # "Transporte público"
    i18n.t("modes.walk", "ca")                 # "A peu"
    i18n.label("share_transit", "es")          # label of a column; unknown columns come back unchanged
    i18n.both("level_of_service", ("es", "en"))   # "Nivel de servicio / Level of service"  (for a bilingual map)
    i18n.missing("ca")                         # keys that have no translation in Catalan yet

Where the words live: one JSON file per language in ``i18n/data/<lang>.json`` with the sections ``columns`` (labels of column names: common names, ``share_<mode>``,
``<source>_<name>`` columns are labelled by their common name plus the source), ``modes``, ``bins``, ``ui``. English (``en``) is the reference: every key exists there.
A key without a translation falls back along ``FALLBACK`` (Catalan, Basque and Galician to Spanish, Spanish to English), so a map is never empty.
``register`` adds or overrides words at run time (a study with its own terms); ``missing`` lists what a new language still needs.
Add a language by creating its JSON file (copy ``en.json``) and putting it in ``FALLBACK``.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

import json
from pathlib import Path
from typing import Iterable, Optional

if TYPE_CHECKING:
    import pandas as pd

DATA = Path(__file__).resolve().parent / "data"
FALLBACK = {"en": (), "es": ("en",), "ca": ("es", "en"), "eu": ("es", "en"), "gl": ("es", "en")}
SECTIONS = ("columns", "modes", "bins", "ui")
_cache: dict = {}
_extra: dict = {}


def languages() -> list:
    """Languages with a data file."""
    return sorted(p.stem for p in DATA.glob("*.json") if not p.stem.startswith("literals_"))


def _load(lang: str) -> dict:
    if lang not in _cache:
        f = DATA / f"{lang}.json"
        _cache[lang] = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {s: {} for s in SECTIONS}
    return _cache[lang]


def register(lang: str, words: dict, section: str = "ui") -> None:
    """Add or override translations for ``lang`` (kept in memory only).

    Args:
        lang: Language code (``es``, ``ca``, ``eu`` ...).
        words: ``{key: text}``.
        section: ``columns``, ``modes``, ``bins`` or ``ui``.
    """
    _extra.setdefault(lang, {}).setdefault(section, {}).update(words)


def literals(lang: str) -> dict:
    """English-keyed translations of the labels and descriptions maps show for census columns: ``{english text: text in lang}``.

    Read from ``i18n/data/literals_<lang>.json`` (sections ``columns`` and ``metadata``; one file per language, English is the key so a page can translate
    the text it already has). An unknown language gives an empty dict.
    """
    f = DATA / f"literals_{lang}.json"
    if not f.is_file():
        return {}
    d = json.loads(f.read_text(encoding="utf-8"))
    out: dict = {}
    for sec in ("columns", "metadata"):
        out.update(d.get(sec, {}))
    return out


def _find(lang: str, section: str, key: str) -> Optional[str]:
    for lg in (lang, *FALLBACK.get(lang, ("en",))):
        if key in _extra.get(lg, {}).get(section, {}):
            return _extra[lg][section][key]
        v = _load(lg).get(section, {}).get(key)
        if v:
            return v
    return None


def t(key: str, lang: str = "en", default: Optional[str] = None) -> str:
    """Translation of ``key`` (``section.key`` or just ``key`` for the interface terms; ``modes.walk``, ``bins.0.5-2``, ``columns.median_kmh``).

    Args:
        key: Key with an optional section prefix.
        lang: Language code.
        default: Returned when no language (after the fallbacks) has the key; None = the key itself.
    """
    section, _, rest = key.partition(".")
    if section in SECTIONS and rest:
        v = _find(lang, section, rest)
    else:
        v = _find(lang, "ui", key) or _find(lang, "modes", key) or _find(lang, "columns", key)
    return v if v is not None else (default if default is not None else key)


def label(column: str, lang: str = "en") -> str:
    """Label of a column name: its own translation, or for ``share_<mode>`` / ``<source>_<name>`` the label of the part plus the mode or source; unknown names unchanged.

    Args:
        column: Column name (common name, ``share_transit``, ``mitma_median_km`` ...).
        lang: Language code.
    """
    v = _find(lang, "columns", column)
    if v:
        return v
    if column.startswith("share_"):
        m = _find(lang, "modes", column[6:])
        if m:
            return f"{_find(lang, 'columns', 'share') or 'Share'}: {m}"
    for src in ("mitma", "edm2018", "emef", "state_bus"):
        if column.startswith(src + "_"):
            return f"{label(column[len(src) + 1:], lang)} ({src.upper()})"
    return column


def both(key: str, langs: Iterable[str] = ("es", "en"), sep: str = " / ") -> str:
    """The same key in several languages joined for a bilingual map (languages with the same text give it once)."""
    out = []
    for lg in langs:
        v = t(key, lg)
        if v not in out:
            out.append(v)
    return sep.join(out)


def translate_columns(df: pd.DataFrame, lang: str = "en") -> pd.DataFrame:
    """DataFrame with its column names replaced by their labels in ``lang`` (index and values untouched)."""
    return df.rename(columns={c: label(str(c), lang) for c in df.columns})


def missing(lang: str, section: Optional[str] = None) -> list:
    """Keys of the reference language (English) that ``lang`` does not translate itself (fallbacks do not count)."""
    en, lg = _load("en"), _load(lang)
    out = []
    for s in ([section] if section else SECTIONS):
        out += [f"{s}.{k}" for k in en.get(s, {}) if not lg.get(s, {}).get(k) and not _extra.get(lang, {}).get(s, {}).get(k)]
    return out
