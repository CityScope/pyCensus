"""Rule table that assigns a census column to a ``<domain>/<topic>`` and a subtopic, from its name, definition and old category.

First matching rule wins. Used by ``split_sources_by_topic.py``; the result is stored in each topic view's ``schema.json``, so the rules are only needed to regenerate it.
"""
from __future__ import annotations

import re

#: (topic path, subtopic, regex on "<feature_name> <definition> <category>" lower-cased)
RULES: list[tuple[str, str, str]] = [
    ("land/housing", "tourist_dwellings", r"touris"),
    ("economy/poverty", "poverty", r"poverty|deprivation|low.income|below.*median|vulnerab|social assistance|benefit|snap|food stamps"),
    ("economy/income", "inequality", r"gini|p80|quintile|decile"),
    ("transport/vehicles", "car_ownership", r"vehicle|car ownership|cars?\b|motori[sz]ation|no.car"),
    ("transport/mobility", "commute_mode", r"commut|means of transport|mode of transport|transport to work|travel time|public transport|transit|walk(ed|ing)? to work|bicycl|bike|work from home|work at home|worked at home|drive alone|carpool|motorcycle"),
    ("economy/income", "income", r"income|earnings|wage|salary|renta\b|ingreso"),
    ("land/housing", "rent_and_value", r"\brent|home ?value|house ?price|housing cost|mortgage"),
    ("economy/employment", "employment", r"employ|labou?r|workers?\b|\bjobs?\b|\bworkplaces?\b|occupation|industry|unemploy|participation|inactive"),
    ("demography/migration", "residential_mobility", r"moved|mobility status|migrat|residence 1 year|lived in the same|one year ago|inmigra|emigra|arrivals|departures|movers"),
    ("society/ethnocultural", "nativity", r"foreign|immigrant|born|birthplace|nativity|nationality|citizen|naturali|non.?national"),
    ("society/ethnocultural", "language", r"language|\bspeak|mother tongue|idioma|lengua|english"),
    ("society/ethnocultural", "religion", r"relig|muslim|christian|catholic|jewish|hindu|buddh|sikh|protestant|orthodox|atheist|no affiliation"),
    ("society/ethnocultural", "ethnicity", r"\brace|racial|ethnic|hispanic|latino|\bblack|african|\basian|indigenous|aboriginal|\bnative|minority|\bwhite|pacific|\borigin"),
    ("society/education", "attainment", r"educat|school|degree|bachelor|diploma|literacy|illiterate|enrol|attainment|universit|student|graduate|college"),
    ("society/health", "disability", r"disab|difficulty|impair"),
    ("society/health", "insurance", r"insur|coverage|health|uninsured"),
    ("demography/households", "tenure", r"households? (owner|renter)|tenure|owner.occupied|renter.occupied|home.?ownership|\bowner|\brenter"),
    ("land/housing", "stock", r"housing|dwelling|\bhomes?\b|vacan|\brooms?\b|bedroom|built|units?\b|apartment|vivienda|building|detached|attached|multifamily|mobile home|structure|heating|plumb|crowd"),
    ("demography/households", "household_size", r"household|famil(y|ies)|living alone|single.person|couple|lone.parent|marital|married|divorc|widow|broadband|internet|computer"),
    ("demography/population", "veterans", r"veteran"),
    ("demography/population", "age_sex", r"\bage\b|aged|under|over|years|\bmale|female|\bmen\b|women|\bsex|gender|children|elderly|senior|youth|\bold\b|young|birth|\d+plus|\d+to\d+|\bplus\b"),
]
#: old schema category -> topic, used only when neither the name nor the definition matches a rule
CATEGORY = {"population": ("demography/population", "total"), "housing": ("land/housing", "stock"), "income": ("economy/income", "income"),
            "employment": ("economy/employment", "employment"), "migration": ("demography/migration", "residential_mobility"),
            "education": ("society/education", "attainment"), "transport": ("transport/mobility", "commute_mode"),
            "religion": ("society/ethnocultural", "religion"), "raceEthinicity": ("society/ethnocultural", "ethnicity"),
            "raceEthnicity": ("society/ethnocultural", "ethnicity"), "health": ("society/health", "insurance"), "disability": ("society/health", "disability"),
            "economy": ("economy/income", "income"), "demographics": ("demography/population", "age_sex")}
COMPILED = [(t, s, re.compile(rx)) for t, s, rx in RULES]


def _words(name: str) -> str:
    return re.sub(r"[_\W]+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=\d)", " ", name)).lower()


def classify(name: str, definition: str = "", category: str = "") -> tuple[str, str]:
    """Topic path and subtopic of a column: rules on the name first, then on the definition, then the old category.

    Args:
        name: Column (feature) name.
        definition: Column definition text.
        category: Old category of the schema.

    Returns:
        ``("<domain>/<topic>", subtopic)``.
    """
    for text in (_words(name), (definition or "").lower()):
        for topic, sub, rx in COMPILED:
            if rx.search(text):
                return topic, sub
    return CATEGORY.get(category or "", ("demography/population", "total"))
