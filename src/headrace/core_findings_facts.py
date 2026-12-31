"""
Core findings facts - what the documents and the program's own texts do not say of a kind of finding today (the gaps
stage S0 of the structure plan found for the kinds, group 3 of its list), stated as entries of the table of kinds
(core_findings) so that the conformance suite derives its named exceptions from them

Each entry is a cell: (kind,) or (kind, key) -> the fact. A gap that is closed is removed here, and the conformance
test of its cell then passes.
"""
from typing import Dict, Tuple

from .core_findings import NAMES, settings

# CONFIG.md's "Violation types" table of section 7: the Level cell of these kinds names the key that sets the level,
# not the levels themselves
CONFIG_LEVEL_CELLS: Dict[Tuple[str, ...], str] = {
    (name,): (f"CONFIG.md's \"Violation types\" table of section 7 names the key that sets the level of {name}, not its "
              f"default level (kind {name})")
    for name in ("size", "duplication", "test_presence", "pattern", "unused_import")
}

# rules check --families: the settings of a kind it does not name
RULES_CHECK_SILENT: Dict[Tuple[str, ...], str] = {
    # the level keys of a list's entries and of a mapping (review of S2, finding F2 and its second look, S3)
    **{(name, key): (f"rules check --families gives no line of size.overrides or overrides, whether the rules set "
                     f"it or not (key {key})") for name, key in (
        ("size", "size.overrides[].severity"), ("size", "size.overrides[].container_severity"),
        ("size", "overrides[].severity"), ("size", "overrides[].container_severity"))},
    **{(name, key): (f"rules check --families gives the list or mapping that holds the key, not the key itself "
                     f"(key {key})") for name, key in (
        ("pattern", "forbidden_patterns.custom[].severity"), ("implicit_global", "r.implicit_globals.severity"))},
}

# Every table of facts by the conformance test whose cells it states (tests/test_conformance_findings_docs.py)
FACTS: Dict[str, Dict[Tuple[str, ...], str]] = {
    "config-levels": CONFIG_LEVEL_CELLS,
    "rules-check": RULES_CHECK_SILENT,
}


def cells() -> Dict[Tuple[str, ...], str]:
    """(test, kind, ...) -> fact of every stated cell"""
    return {(test, *cell): fact for test, table in FACTS.items() for cell, fact in table.items()}


def setting_cells() -> Tuple[Tuple[str, str], ...]:
    """(kind, key) of every setting of every kind (core_findings.settings), the cells of the settings' tests"""
    return tuple((name, key) for name in NAMES for key in settings(name))
