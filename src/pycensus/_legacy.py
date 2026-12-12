"""Old module and file paths of the ``census/`` + ``cadaster/`` layout, mapped to the ``<domain>/<topic>/...`` layout, so existing imports keep working.

``import pycensus`` installs a finder: importing an old dotted name returns the SAME module object as the new name (no copy).
``FILES`` maps old schema / bloc file paths (relative to the package) to the new ones, for ``pycensus.naming.schema_file``.
Entries are added as each domain moves; new code should use the new names.
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.util
import sys

#: country (as used in schema keys, ``country=`` arguments and the old layout) -> its source folder in ``pycensus/clients``
CLIENT_FOLDER: dict[str, str] = {
    "usa": "us_census", "spain": "ine", "euskadi": "eustat", "andorra": "estadisticaad", "canada": "statcan", "chile": "ine_chile", "eu": "eurostat",
    "germany": "destatis", "israel": "cbs", "mexico": "inegi", "taiwan": "moi",
}
#: source folders that belong to a country whose main folder is another source
EXTRA_FOLDER_COUNTRY: dict[str, str] = {"catastro": "spain", "toronto": "canada"}

#: old dotted module prefix -> new dotted module prefix
MODULES: dict[str, str] = {
    "pycensus.census.countries.usa.elections": "pycensus.society.elections.regions.usa.medsl",
    "pycensus.census.countries.usa.elections_precinct": "pycensus.society.elections.regions.usa.precincts",
    "pycensus.census.countries.spain.elections": "pycensus.society.elections.regions.spain.infoelectoral",
    "pycensus.census.countries.andorra.elections": "pycensus.society.elections.regions.andorra.eleccions_ad",
    "pycensus.census.countries.israel.elections": "pycensus.society.elections.regions.israel.knesset",
    "pycensus.census.countries.taiwan.elections": "pycensus.society.elections.regions.taiwan.cec",
    "pycensus.census.countries.germany.elections": "pycensus.society.elections.regions.germany.hamburg.wahlen_hamburg",
    "pycensus.census.countries.canada.elections": "pycensus.society.elections.regions.canada.toronto.city_of_toronto",
    "pycensus.census.countries.chile.elections": "pycensus.society.elections.regions.chile.gran_concepcion.servel",
    "pycensus.census.countries.mexico.elections": "pycensus.society.elections.regions.mexico.guadalajara.ine_computos",
    "pycensus.census.countries.usa.religion": "pycensus.society.ethnocultural.regions.usa.religion_census",
    "pycensus.census.countries.usa.lodes_wac": "pycensus.economy.employment.regions.usa.lodes_wac",
    "pycensus.census.countries.usa.lodes_rac": "pycensus.economy.employment.regions.usa.lodes_rac",
    "pycensus.census.countries.germany.ba": "pycensus.economy.employment.regions.germany.ba",
    "pycensus.census.countries.chile.sii": "pycensus.economy.employment.regions.chile.sii",
    "pycensus.census.countries.chile.casen": "pycensus.economy.poverty.regions.chile.casen",
    "pycensus.census.countries.spain.adrh": "pycensus.economy.income.regions.spain.adrh",
    "pycensus.census.countries.mexico.coneval": "pycensus.economy.poverty.regions.mexico.coneval",
    "pycensus.census.countries.germany.hamburg_sozialmonitoring": "pycensus.economy.poverty.regions.germany.hamburg.sozialmonitoring",
    "pycensus.census.countries.andorra.enm_mobility": "pycensus.transport.mobility.regions.andorra.enm_mobility",
    "pycensus.census.countries.china.shanghai_transport_survey": "pycensus.transport.mobility.regions.china.shanghai.transport_survey",
    "pycensus.census.countries.germany.ba_pendler": "pycensus.transport.mobility.regions.germany.ba_pendler",
    "pycensus.census.countries.germany.verbindungen": "pycensus.transport.mobility.regions.germany.verbindungen",
    "pycensus.census.countries.germany.mid_hamburg": "pycensus.transport.mobility.regions.germany.hamburg.mid",
    "pycensus.census.countries.israel.cbs_commute": "pycensus.transport.mobility.regions.israel.cbs_commute",
    "pycensus.census.countries.mexico.inegi_movilidad": "pycensus.transport.mobility.regions.mexico.inegi_movilidad",
    "pycensus.census.countries.mexico.imeplan_eod": "pycensus.transport.mobility.regions.mexico.guadalajara.imeplan_eod",
    "pycensus.census.countries.spain.mobility.mitma": "pycensus.transport.mobility.regions.spain.mitma",
    "pycensus.census.countries.spain.mobility.ecepov": "pycensus.transport.mobility.regions.spain.ecepov",
    "pycensus.census.countries.spain.mobility.em_capv": "pycensus.transport.mobility.regions.spain.euskadi.em_capv",
    "pycensus.census.countries.spain.mobility.donostia_pmus": "pycensus.transport.mobility.regions.spain.euskadi.donostia_pmus",
    "pycensus.census.countries.taiwan.motc_mode_use": "pycensus.transport.mobility.regions.taiwan.motc_mode_use",
    "pycensus.census.countries.taiwan.taipei_mode_use": "pycensus.transport.mobility.regions.taiwan.taipei.mode_use",
    "pycensus.census.countries.taiwan.shuangbei_commute": "pycensus.transport.mobility.regions.taiwan.greater_taipei.shuangbei_commute",
    "pycensus.census.countries.usa.acs_commute_time": "pycensus.transport.mobility.regions.usa.acs_commute_time",
    "pycensus.census.countries.usa.fuel_prices": "pycensus.transport.fuel_prices.regions.usa.eia_seds",
    "pycensus.census.countries.spain.mobility.resample": "pycensus.transport.mobility.regions.spain.resample",
    "pycensus.census.countries.spain.mobility": "pycensus.transport.mobility.regions.spain",
    "pycensus.cadaster.countries.spain.catastro": "pycensus.land.cadaster.regions.spain.catastro",
    "pycensus.cadaster.countries.spain.araba": "pycensus.land.cadaster.regions.spain.euskadi.araba",
    "pycensus.cadaster.countries.spain.bizkaia": "pycensus.land.cadaster.regions.spain.euskadi.bizkaia",
    "pycensus.cadaster.countries.spain.gipuzkoa": "pycensus.land.cadaster.regions.spain.euskadi.gipuzkoa",
    "pycensus.cadaster.countries.spain.navarra": "pycensus.land.cadaster.regions.spain.navarra",
    "pycensus.cadaster.countries.usa.nsi": "pycensus.land.cadaster.regions.usa.nsi",
    "pycensus.cadaster.countries.canada.toronto_massing": "pycensus.land.cadaster.regions.canada.toronto.massing",
    "pycensus.cadaster.countries.germany.hamburg_lod2": "pycensus.land.cadaster.regions.germany.hamburg.lod2",
    "pycensus.cadaster.worldwide.gba": "pycensus.land.cadaster.worldwide.gba",
    "pycensus.cadaster.countries.spain._inspire_bu": "pycensus.land.cadaster.regions.spain._inspire_bu",
    "pycensus.cadaster": "pycensus.land.cadaster",
    "pycensus.census.countries.spain.serpavi": "pycensus.land.housing.regions.spain.serpavi",
    "pycensus.census.countries.spain.valor_tasado": "pycensus.land.housing.regions.spain.valor_tasado",
    "pycensus.census.countries.usa.housing": "pycensus.land.housing.regions.usa.housing",
    "pycensus.census.countries.taiwan.moi.realprice": "pycensus.land.housing.regions.taiwan.moi_realprice",
    "pycensus.geography.dem": "pycensus.land.terrain",
    "pycensus.geography.hydrography": "pycensus.land.hydrography",
    "pycensus.geography.geology": "pycensus.land.geology",
    "pycensus.census.worldwide.worldpop": "pycensus.demography.population.worldwide.worldpop",
    "pycensus.census.worldwide.gba": "pycensus.demography.population.worldwide.gba",
    "pycensus.census.countries.usa.cvap": "pycensus.demography.population.regions.usa.cvap",
    "pycensus.census.countries": "pycensus.clients",
    "pycensus.clients.usa.voting_districts": "pycensus.geometry.electoral_districts.regions.usa.census_vtd",
    "pycensus.census.countries.usa.voting_districts": "pycensus.geometry.electoral_districts.regions.usa.census_vtd",
    "pycensus.clients.usa.ct_crosswalk": "pycensus.geometry.census_units.regions.usa.ct_crosswalk",
    "pycensus.census.countries.usa.ct_crosswalk": "pycensus.geometry.census_units.regions.usa.ct_crosswalk",
    "pycensus.census.worldwide.un_metro_areas": "pycensus.geometry.census_units.worldwide.un_metro_areas",
    "pycensus.clients.spain.catastro": "pycensus.clients.catastro",
    "pycensus.clients.canada.toronto": "pycensus.clients.toronto",
    "pycensus.clients.usa": "pycensus.clients.us_census",
    "pycensus.clients.spain": "pycensus.clients.ine",
    "pycensus.clients.euskadi": "pycensus.clients.eustat",
    "pycensus.clients.andorra": "pycensus.clients.estadisticaad",
    "pycensus.clients.canada": "pycensus.clients.statcan",
    "pycensus.clients.chile": "pycensus.clients.ine_chile",
    "pycensus.clients.eu": "pycensus.clients.eurostat",
    "pycensus.clients.germany": "pycensus.clients.destatis",
    "pycensus.clients.israel": "pycensus.clients.cbs",
    "pycensus.clients.mexico": "pycensus.clients.inegi",
    "pycensus.clients.taiwan": "pycensus.clients.moi",
    "pycensus.elections_common": "pycensus.society.elections.common",
    "pycensus.elections": "pycensus.society.elections.frame",
    "pycensus.electoral": "pycensus.society.elections.blocs"
}
for _old, _new in list(MODULES.items()):    # the moved modules are also known under the new source-folder names (``clients.us_census.x`` for ``clients.usa.x``)
    for _prefix in ("pycensus.census.countries.", "pycensus.clients."):
        if _old.startswith(_prefix):
            _country, _, _tail = _old[len(_prefix):].partition(".")
            if _tail and _country in CLIENT_FOLDER:
                MODULES.setdefault(f"pycensus.clients.{CLIENT_FOLDER[_country]}.{_tail}", _new)
#: old file path (relative to the package) -> new file path
FILES: dict[str, str] = {
    "census/countries/usa/schema/elections_schema.json": "society/elections/regions/usa/medsl/schema.json",
    "census/countries/usa/schema/elections_precinct_schema.json": "society/elections/regions/usa/precincts/schema.json",
    "census/countries/usa/schema/elections_blocs.json": "society/elections/regions/usa/precincts/blocs.json",
    "census/countries/spain/schema/elections_schema.json": "society/elections/regions/spain/infoelectoral/schema.json",
    "census/countries/spain/schema/elections_blocs.json": "society/elections/regions/spain/infoelectoral/blocs.json",
    "census/countries/andorra/schema/elections_schema.json": "society/elections/regions/andorra/eleccions_ad/schema.json",
    "census/countries/andorra/schema/elections_blocs.json": "society/elections/regions/andorra/eleccions_ad/blocs.json",
    "census/countries/israel/schema/knesset_elections_schema.json": "society/elections/regions/israel/knesset/schema.json",
    "census/countries/israel/schema/israel_elections_blocs.json": "society/elections/regions/israel/knesset/blocs.json",
    "census/countries/taiwan/schema/cec_elections_schema.json": "society/elections/regions/taiwan/cec/schema.json",
    "census/countries/taiwan/schema/taiwan_elections_blocs.json": "society/elections/regions/taiwan/cec/blocs.json",
    "census/countries/germany/schema/elections_schema.json": "society/elections/regions/germany/hamburg/wahlen_hamburg/schema.json",
    "census/countries/germany/schema/elections_blocs.json": "society/elections/regions/germany/hamburg/wahlen_hamburg/blocs.json",
    "census/countries/canada/schema/elections_schema.json": "society/elections/regions/canada/toronto/city_of_toronto/schema.json",
    "census/countries/canada/schema/elections_blocs.json": "society/elections/regions/canada/toronto/city_of_toronto/blocs.json",
    "census/countries/chile/schema/elections_schema.json": "society/elections/regions/chile/gran_concepcion/servel/schema.json",
    "census/countries/chile/schema/elections_blocs.json": "society/elections/regions/chile/gran_concepcion/servel/blocs.json",
    "census/countries/mexico/schema/elections_schema.json": "society/elections/regions/mexico/guadalajara/ine_computos/schema.json",
    "census/countries/mexico/schema/elections_blocs.json": "society/elections/regions/mexico/guadalajara/ine_computos/blocs.json",
    "census/countries/usa/schema/religion_schema.json": "society/ethnocultural/regions/usa/religion_census/schema.json",
    "census/countries/usa/schema/lodes_wac_schema.json": "economy/employment/regions/usa/lodes_wac/schema.json",
    "census/countries/usa/schema/lodes_rac_schema.json": "economy/employment/regions/usa/lodes_rac/schema.json",
    "census/countries/germany/schema/ba_schema.json": "economy/employment/regions/germany/ba/schema.json",
    "census/countries/chile/schema/sii_schema.json": "economy/employment/regions/chile/sii/schema.json",
    "census/countries/chile/schema/casen_schema.json": "economy/poverty/regions/chile/casen/schema.json",
    "census/countries/spain/schema/adrh_schema.json": "economy/income/regions/spain/adrh/schema.json",
    "census/countries/germany/schema/ba_pendler_schema.json": "transport/mobility/regions/germany/ba_pendler/schema.json",
    "census/countries/germany/schema/mid_hamburg_schema.json": "transport/mobility/regions/germany/hamburg/mid/schema.json",
    "census/countries/israel/schema/cbs_commute_schema.json": "transport/mobility/regions/israel/cbs_commute/schema.json",
    "census/countries/mexico/schema/inegi_movilidad_schema.json": "transport/mobility/regions/mexico/inegi_movilidad/schema.json",
    "census/countries/mexico/schema/imeplan_eod_schema.json": "transport/mobility/regions/mexico/guadalajara/imeplan_eod/schema.json",
    "census/countries/spain/schema/em_capv_schema.json": "transport/mobility/regions/spain/euskadi/em_capv/schema.json",
    "census/countries/spain/schema/donostia_pmus_schema.json": "transport/mobility/regions/spain/euskadi/donostia_pmus/schema.json",
    "census/countries/taiwan/schema/taipei_mode_use_schema.json": "transport/mobility/regions/taiwan/taipei/mode_use/schema.json",
    "cadaster/global_schema.json": "land/cadaster/global_schema.json",
    "census/countries/usa/schema/housing_schema.json": "land/housing/regions/usa/housing/schema.json",
    "census/countries/taiwan/schema/moi_realprice_schema.json": "land/housing/regions/taiwan/moi_realprice/schema.json",
    "census/worldwide/schema/worldpop_schema.json": "demography/population/worldwide/worldpop/schema.json",
    "census/worldwide/schema/gba_schema.json": "demography/population/worldwide/gba/schema.json",

}


class _AliasLoader(importlib.abc.Loader):
    def __init__(self, real: str) -> None:
        self.real = real

    def create_module(self, spec):
        return importlib.import_module(self.real)

    def exec_module(self, module) -> None:  # the real module is already executed
        return None


def _exists_on_disk(name: str) -> bool:
    from pathlib import Path
    rel = Path(__file__).resolve().parent.parent.joinpath(*name.split("."))
    return rel.is_dir() or rel.with_suffix(".py").is_file()


class _EmptyPackageLoader(importlib.abc.Loader):
    """Stands in for an old parent package that no longer exists (only the dotted names below it are aliased)."""

    def create_module(self, spec):
        import types
        mod = types.ModuleType(spec.name)
        mod.__path__ = []
        return mod

    def exec_module(self, module) -> None:
        return None


_BUSY: set = set()


class _AliasFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, name: str, path=None, target=None):
        if name in _BUSY:
            return None
        _BUSY.add(name)
        try:
            return self._find_spec(name)
        finally:
            _BUSY.discard(name)

    def _find_spec(self, name: str):
        asked = name
        matches = [old for old in MODULES if name == old or name.startswith(old + ".")]
        if not matches and name.startswith("pycensus.clients.") and not _exists_on_disk(name):  # a moved source keyed by its old ``census.countries`` name
            alt = "pycensus.census.countries." + name[len("pycensus.clients."):]
            matches = [old for old in MODULES if alt == old or alt.startswith(old + ".")]
            name = alt if matches else name
        if matches:
            old = max(matches, key=len)                  # the most specific alias wins
            real = MODULES[old] + name[len(old):]
            try:
                mod = importlib.import_module(real)
            except ImportError:
                mod = None
            if mod is not None:
                return importlib.util.spec_from_loader(asked, _AliasLoader(real), is_package=hasattr(mod, "__path__"))
        if name not in MODULES and any(old.startswith(name + ".") for old in MODULES) and not _exists_on_disk(name):
            return importlib.util.spec_from_loader(asked, _EmptyPackageLoader(), is_package=True)
        return None


def install() -> None:
    """Put the alias finder first on ``sys.meta_path`` (once)."""
    if not any(isinstance(f, _AliasFinder) for f in sys.meta_path):
        sys.meta_path.insert(0, _AliasFinder())
