"""A kind of finding exists once (stage S2 of the structure plan): outside the table of kinds (headrace.core_findings),
no module of src/headrace writes a kind's name in a kind's context (conformance.finding_scan) but the places stated in
conformance.finding_places, each with its reason; and the tables that once listed kinds are the table's."""
import ast
from pathlib import Path

from conformance.finding_places import FOUNDATION, NOT_A_KIND, PLACES, PRODUCER, TABLE_MODULES
from conformance.finding_scan import scan
from headrace.core_findings import BY_NAME, NAMES

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"


def test_no_module_writes_a_kind_s_name_but_the_stated_places():
    found = scan(SRC, NAMES, skip=TABLE_MODULES)
    assert sorted(found - set(PLACES)) == [], "a new place writes a kind's name: read headrace.core_findings"
    assert sorted(set(PLACES) - found) == [], "a stated place no longer writes the name: remove it from the list"


def test_every_place_is_of_a_stated_kind_and_names_a_kind_of_the_table():
    for (module, owner, kind), (what, reason) in PLACES.items():
        assert what in (PRODUCER, FOUNDATION, NOT_A_KIND) and reason, (module, owner)
        assert kind in NAMES


def test_the_producers_make_every_kind_but_none_beyond_the_table():
    made = {kind for (_, _, kind), (what, _) in PLACES.items() if what == PRODUCER}
    assert made == set(NAMES)


def test_a_kind_s_check_column_names_the_modules_that_make_it():
    """The row's check column is the producers the scan finds for the kind (review of S2, finding F1)"""
    for name in NAMES:
        made = {module for (module, _, kind), (what, _) in PLACES.items() if kind == name and what == PRODUCER}
        assert set(BY_NAME[name].check) == made, name


def test_the_foundation_s_r_checks_are_the_kinds_of_the_r_section():
    from headrace.language_checks import R_SECTION_CHECKS
    assert R_SECTION_CHECKS == tuple(name for name in NAMES if BY_NAME[name].section == "r")


def test_the_scan_finds_each_context_it_states(tmp_path):
    """A constant in each context of conformance.finding_scan is found, and a key of the rules file alone is not, nor
    a comparison through a local name (the scan's stated limit)"""
    (tmp_path / "m.py").write_text(
        'def made():\n    return Violation(type="size")\n\n\n'
        'def compared(v, exempt):\n    return v.type == "naming" or "duplication" not in exempt\n\n\n'
        'LISTED = ("size", "unused_import")\n\n\n'
        'def plain():\n    return "parse_error"\n\n\n'
        'SECTIONS = ("naming", "size")\n\n\n'
        'def key(config):\n    return config.get("size")\n\n\n'
        'POINTS = {"naming": 10, "size": 10}\n\n\n'
        'PAIRS = {"naming": (10, 1), "size": (10, 2)}\n\n\n'
        'RULES = {"naming": lambda v: 1, "size": lambda v: 2}\n\n\n'
        'CALLED = dict(naming=10, size=10)\n\n\n'
        'SECTIONS_READ = {"naming": {"styles": 1}, "size": [1]}\n\n\n'
        'def matched(v):\n    match v.type:\n        case "naming" | "file":\n            return 1\n    return 0\n\n\n'
        'def local(v):\n    t = v.type\n    return t == "naming"\n', encoding="utf-8")
    found = scan(tmp_path, NAMES)
    assert found == {("m.py", "made", "size"), ("m.py", "compared", "naming"), ("m.py", "compared", "duplication"),
                     ("m.py", "LISTED", "size"), ("m.py", "LISTED", "unused_import"), ("m.py", "plain", "parse_error"),
                     ("m.py", "POINTS", "naming"), ("m.py", "POINTS", "size"), ("m.py", "matched", "naming"),
                     ("m.py", "PAIRS", "naming"), ("m.py", "PAIRS", "size"), ("m.py", "RULES", "naming"),
                     ("m.py", "RULES", "size"), ("m.py", "CALLED", "naming"), ("m.py", "CALLED", "size"),
                     ("m.py", "matched", "file")}  # SECTIONS_READ: sections of the rules file; local: the known limit


def test_the_scan_reads_every_module_of_the_package():
    """No module of src/headrace is left unread but the table's own (their parse would fail the scan above)"""
    modules = {path.relative_to(SRC).as_posix() for path in SRC.rglob("*.py")}
    assert set(TABLE_MODULES) <= modules
    for path in SRC.rglob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"))
