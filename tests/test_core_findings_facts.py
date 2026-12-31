"""What the documents and the instructions do not say of a kind today (headrace.core_findings_facts, stage S2 of the
structure plan): each fact is a cell of a conformance test of the kinds, keyed by a kind of the table and, for a
setting, by one of the kind's settings; the suite derives its named exceptions from these cells."""
from headrace.core_findings import NAMES, settings
from headrace.core_findings_facts import FACTS, cells, setting_cells


def test_every_cell_names_a_kind_and_one_of_its_settings():
    for test, table in FACTS.items():
        for cell, fact in table.items():
            assert cell[0] in NAMES and fact, (test, cell)
            if test == "config-levels":
                assert len(cell) == 1
            else:
                assert len(cell) == 2 and cell[1] in settings(cell[0]), (test, cell)


def test_the_cells_are_those_of_main():
    """21 cells of main 23a84dd7 (5 level cells of CONFIG.md, 13 settings the instructions do not name, 3 that rules
    check --families does not name) and 9 of the level keys every row names since the review of S2 (finding F2: 5 the
    instructions do not name, 4 that rules check --families gives only as the list or mapping that holds them), less the 3
    cells of rules check --families that S0 facts A-30 and A-35 closed (the designer's reply 6, S0 group 3), less the
    18 cells of the instructions that S0 facts A-15, A-23 and A-25 held: Q9's rule keeps them (a key at its default is
    not named), so they are no gaps (the lead's ruling of 2026-11-27)"""
    assert list(FACTS) == ["config-levels", "rules-check"]
    assert [len(FACTS[test]) for test in ("config-levels", "rules-check")] == [5, 6]  # + overrides[] (answer 41)
    assert len(cells()) == 11


def test_the_setting_cells_are_every_setting_of_every_kind():
    assert setting_cells() == tuple((name, key) for name in NAMES for key in settings(name))
    assert len(setting_cells()) == 25  # dependency_cycles.enabled and .severity (brief cycle); overrides[] (answer 41)
