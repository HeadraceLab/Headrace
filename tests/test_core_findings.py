"""The table of the kinds of findings (headrace.core_findings, stage S2 of the structure plan): what is said or computed
per kind elsewhere in the program is derived from its rows, with the values of before (main 23a84dd7)."""
import pytest

from headrace import core_findings as table
from headrace.core_findings import BY_NAME, KIND, KINDS, NAMES


def test_one_row_per_kind_with_known_rules():
    assert len(NAMES) == len(set(NAMES)) == 18  # with dependency_cycle, second_opinion (answer 40), rules_file (1.3)
    for kind in KINDS:
        assert kind.points in table.POINTS_RULES
        assert kind.identity in (table.MEASURED, table.DUPLICATE_NAME, table.SAME_BODY, table.TEST_FILE, table.EMPTY,
                                 table.MESSAGE)
        assert (kind.cap_key is not None) == (kind.points == table.CAPPED)
        assert (kind.note_prefixes is None) == (kind.note_label is None and not kind.exemptible)
        assert kind.instructions_switch is None or kind.switch is not None


def test_kind_names_every_row_and_nothing_else():
    assert [getattr(KIND, name) for name in NAMES] == list(NAMES)
    with pytest.raises(AttributeError):
        KIND.nonsense


def test_the_exemption_names_and_their_notes_are_the_table_s():
    from headrace import config_exemptions
    assert config_exemptions.EXEMPTIBLE_CHECKS is table.EXEMPTIBLE
    assert config_exemptions.CHECK_NOTE_PREFIXES is table.NOTE_PREFIXES
    assert table.EXEMPTIBLE == ("naming", "dependency", "size", "duplication", "duplicate_content", "test_presence",
                                "pattern", "unused_import", "script_structure", "implicit_global", "side_effect",
                                "artifact_placement", "dependency_cycle",
                                "second_opinion")  # a check a project adds (the designer's answer 40)
    # a file exempt from every check of the built-in engine is exempt from every check, as before answer 40
    assert table.BUILT_IN_EXEMPTIBLE == table.EXEMPTIBLE[:-1]


def test_the_points_rules_are_the_table_s():
    from headrace import core, core_score
    assert core_score.ZERO_POINT_INFO_TYPES is table.ZERO_AT_INFO_TYPES == table.names_where(points=table.ZERO_AT_INFO) == ("duplicate_content",)
    assert core_score.FULL_POINT_TYPES is table.FULL_TYPES == table.names_where(points=table.FULL) == ("file", "path", "rules_file")
    assert core.ZERO_POINT_INFO_TYPES is core_score.ZERO_POINT_INFO_TYPES
    assert core_score.CAPPED_TYPES is table.CAPPED_TYPES == tuple(name for name, _ in table.capped()) == ("size",
                                                                                                           "duplication")
    assert table.capped() == (("size", "size.max_score"), ("duplication", "duplication.max_score"))


def test_the_cap_s_default_is_the_key_s_default():
    from headrace.config_keys import row
    from headrace.core_score import CAP_DEFAULTS
    for _, key in table.capped():
        assert row(key).default == CAP_DEFAULTS[key]
    assert set(CAP_DEFAULTS) == {key for _, key in table.capped()}


def test_the_cap_is_read_by_its_key():
    assert table.cap_setting({"duplication": {"max_score": 7}}, 20) == 7
    assert table.cap_setting({"duplication": {}}, 20) == 20 and table.cap_setting({}, 3) == 3
    assert table.cap_setting({"size": {"max_score": 40}}, 100, "size.max_score") == 40
    assert table.cap_settings({"size": {"max_score": 40}}) == {"size.max_score": 40, "duplication.max_score": 20}


def test_the_baseline_reads_the_table():
    from headrace import baseline
    assert baseline.NEVER_KNOWN is table.NOT_ACCEPTED == ("dependency_cycle", "parse_error", "file", "path",
                                                          "second_opinion", "rules_file")  # a provider may reword (point P4)
    assert baseline.PARSE_ERROR == "parse_error"
    assert table.identity_of("size") == table.MEASURED and table.identity_of("not a kind") == table.MESSAGE
    # The kinds whose findings exist by what other files hold (design of the identities, rule 2.3; implicit_global
    # verified for ruling 9): the ratchet keeps their entries while a file of the family was not fully checked
    assert table.ACROSS_FILES == table.names_where(across_files=True) == ("duplication", "duplicate_content",
                                                                           "implicit_global")
    assert table.SAME_BODY == "function 'X', the function that has the body"


def test_explain_violation_reads_the_table_s_texts():
    from headrace.core_findings_texts import EXPLANATIONS
    from headrace.tools.explain_tools import ExplainViolationTool
    assert ExplainViolationTool.VIOLATION_EXPLANATIONS is EXPLANATIONS
    assert set(EXPLANATIONS) == set(NAMES)
    # the order of before: the texts' order (the R kinds after unused_import, path before file)
    assert list(EXPLANATIONS)[-4:] == ["parse_error", "path", "file", "rules_file"]


def test_the_recommendations_and_extra_fixes_are_the_table_s():
    assert table.OWN_RECOMMENDATION == ("parse_error",)
    assert table.RECOMMENDATIONS == {"test_presence": "consider adding tests"}
    assert table.EXTRA_FIX == {"naming": table.OVERRIDE_BASES, "duplication": table.LANGUAGE_SHARING}


def test_the_instructions_words_are_the_table_s():
    assert table.weights_clause({"size.max_score": 100, "duplication.max_score": 20}) == (
        "a duplicate body at info 0, duplicate names at most 20 together")
    assert table.weights_clause({"size.max_score": 40, "duplication.max_score": 20}) == (
        "a duplicate body at info 0, size findings at most 40 together, duplicate names at most 20 together")
    assert table.instruction_switches() == (("Dangerous-call patterns", "forbidden_patterns", "dangerous_calls"),
                                            ("Unused imports check", "unused_imports", "enabled"))


def test_the_notes_of_a_check_that_does_not_run_begin_with_the_kind_s_label():
    """The notes are literals where they are made (core_skips, skip_notes, r_globals, tree_sitter_parser), since the
    documents quote them verbatim (test_doc_quotes_match_source); each kind's label opens a note written in the
    source, and the label opens the kind's note prefixes"""
    from pathlib import Path
    source = "".join(path.read_text(encoding="utf-8") for path in (Path(table.__file__).parent).rglob("*.py")
                     if not path.name.startswith("core_findings"))
    for kind in KINDS:
        if kind.note_label:
            assert f'"{kind.note_label} (' in source or f'"{kind.note_label} for' in source \
                or f'f"{kind.note_label} (' in source, kind.name
            # size's notes begin with its other check too, the nesting depth measured with the lengths (answer 24)
            assert all(prefix.startswith(kind.note_label) or prefix in kind.runs_as for prefix in kind.note_prefixes), \
                kind.name


def test_every_switch_is_a_key_of_the_table_of_keys():
    """The level keys are held by tests/test_conformance_findings_levels.py"""
    from headrace.config_keys import row
    for kind in KINDS:
        if kind.switch:
            assert row(kind.switch) is not None, kind.name


def test_a_kind_has_a_note_label_exactly_when_an_exemption_of_it_covers_notes():
    """The label is the words the table of languages uses for the notes of the kind's check (review of S2, F1)"""
    from conformance.languages import CHECKS
    for kind in KINDS:
        assert (kind.note_label is not None) == bool(kind.note_prefixes), kind.name
        # an r section check, a kind made by a step of the engine (write_time) and a second opinion, a check outside
        # the built-in engine, have no row there
        if kind.note_label and kind.name not in ("implicit_global", "second_opinion") and not kind.write_time:
            words = {w for check in CHECKS if check.name in kind.runs_as for w in check.note_words}
            assert kind.note_label in words, kind.name


def test_a_row_states_its_checks_or_its_languages_not_both():
    """The languages of a kind come from its checks (runs_as) or are stated (languages), never both (second look of
    the review of S2: a stated languages beside runs_as is read by nothing); the table refuses a row with both"""
    assert [kind.name for kind in KINDS if kind.runs_as and kind.languages is not None] == []
    with pytest.raises(ValueError):
        table._languages_of(BY_NAME["size"]._replace(languages=("python",)))


def test_a_row_that_names_an_unknown_check_is_refused_with_the_row_the_check_and_the_table():
    """AZL-45: a check in runs_as that the table of languages does not hold ended the import of the package with a bare
    KeyError of the first language and the check; the error names the kind's row, the unknown check and where the
    checks are listed. A check of the r section is a check of that table too"""
    with pytest.raises(ValueError) as refused:
        table._languages_of(BY_NAME["size"]._replace(runs_as=("file length", "line width")))
    message = str(refused.value)
    assert "kind size" in message and "'line width'" in message and "'file length'" not in message
    assert "CHECK_NAMES" in message and "R_SECTION_CHECKS" in message and "language_checks.py" in message
    assert table._languages_of(BY_NAME["artifact_placement"]) == ("r",)
