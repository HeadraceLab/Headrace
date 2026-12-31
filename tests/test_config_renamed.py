"""The old name test_coverage read for one tag (the designer's answer 32, reading Q32 of 2026-11-28): the section and
each key in it, in the shared rules, a languages entry and a family file; the check name in exemptions[].checks; the
kind name explain_violation takes. rules check gives one info line per old name read; with the old and the new section
in one level the new one is used, the old one is not read, an error; never neither."""
from headrace import Headrace
from headrace.cli_rules import lint_rules

SHOWN = ".headrace/rules.yaml"
LEAD = f"rules file {SHOWN}: "  # every line on an old name names its file (L1 of the review of q32)
SECTION_INFO = LEAD + "test_coverage is read until the next tag; write the key as the top-level key test_presence"
BOTH_ERROR = LEAD + "test_coverage is not read: test_presence is used"
FAMILY_LEAD = "rules file .headrace/rules.python.yaml: "


def _project(tmp_path, rules, files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    for name, text in {**(files or {}), ".headrace/rules.yaml": "layers: []\n" + rules}.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    return tmp_path


def _tests(root, path="src/a.py"):
    return [(v.type, v.severity, v.message) for v in Headrace(str(root)).check_file(path).violations
            if "test" in v.type]


def _about(root):
    # an exemption of the one file of these projects covers every scanned file, which rules check says (design K1,
    # line C) and which is not what these tests are about
    return [(f["level"], f["message"]) for f in lint_rules(root) if ("test_coverage" in f["message"]
            or "test_presence" in f["message"]) and "covers every scanned file" not in f["message"]]


# ---------- the section and its keys, at each level ----------

def test_the_shared_section_is_read_under_its_old_name(tmp_path):
    root = _project(tmp_path, "test_coverage:\n  enabled: false\n")
    assert _tests(root) == []
    assert _about(root) == [("info", SECTION_INFO)]


def test_each_key_of_the_old_section_is_read(tmp_path):
    root = _project(tmp_path, "test_coverage:\n  severity: warning\n  patterns: ['{stem}_spec.py']\n")
    assert _tests(root) == [("test_presence", "warning", "no test file matching test_presence.patterns was found")]
    (tmp_path / "src" / "a_spec.py").write_text("x = 2\n", encoding="utf-8")
    assert _tests(root) == []


def test_a_languages_entry_is_read_under_its_old_name(tmp_path):
    root = _project(tmp_path, "languages:\n  python:\n    test_coverage: {enabled: false}\n")
    assert _tests(root) == []
    assert _about(root) == [("info", LEAD + "languages.python.test_coverage is read until the next tag; write the key "
                                     "as languages.python.test_presence")]


def test_a_family_file_is_read_under_its_old_name(tmp_path):
    root = _project(tmp_path, "", {".headrace/rules.python.yaml": "test_coverage:\n  enabled: false\n"})
    assert _tests(root) == []
    found = [f for f in lint_rules(root) if "test_coverage" in f["message"]]
    assert [(f["level"], f["message"], f.get("file")) for f in found] == [
        ("info", FAMILY_LEAD + SECTION_INFO[len(LEAD):], ".headrace/rules.python.yaml")]


# ---------- the exemption name and the kind name of an argument ----------

def test_the_exemption_name_is_read(tmp_path):
    root = _project(tmp_path, "exemptions:\n  - {pattern: 'src/**', reason: frozen, checks: [test_coverage]}\n")
    assert _tests(root) == []
    assert _about(root) == [("info", LEAD + "exemptions item 1: the check name test_coverage is read until the next "
                                     "tag; write test_presence")]


def test_explain_violation_reads_the_old_kind_name():
    from headrace.tools.explain_tools import ExplainViolationTool
    old = ExplainViolationTool().execute_tool(None, {"violation_type": "test_coverage", "message": "m"})
    new = ExplainViolationTool().execute_tool(None, {"violation_type": "test_presence", "message": "m"})
    assert old == new and new["type"] == "test_presence"


# ---------- both written in one level ----------

def test_with_both_sections_the_new_one_is_used_with_an_error(tmp_path):
    root = _project(tmp_path, "test_presence:\n  severity: warning\ntest_coverage:\n  enabled: false\n")
    assert [t[1] for t in _tests(root)] == ["warning"]
    assert _about(root) == [("error", BOTH_ERROR)]


def test_both_in_a_languages_entry_and_a_family_file(tmp_path):
    root = _project(tmp_path, "languages:\n  python:\n    test_presence: {severity: warning}\n"
                              "    test_coverage: {enabled: false}\n")
    assert [t[1] for t in _tests(root)] == ["warning"]
    assert _about(root) == [("error", LEAD + "languages.python.test_coverage is not read: "
                                      "languages.python.test_presence is used")]
    root = _project(tmp_path / "f", "", {".headrace/rules.python.yaml": "test_presence: {severity: warning}\n"
                                                                    "test_coverage: {enabled: false}\n"})
    assert [t[1] for t in _tests(root)] == ["warning"]
    assert ("error", FAMILY_LEAD + BOTH_ERROR[len(LEAD):]) in _about(root)


def test_a_new_section_that_is_null_lets_the_old_one_stand_in(tmp_path):
    root = _project(tmp_path, "test_presence:\ntest_coverage:\n  enabled: false\n")
    assert _tests(root) == []
    assert _about(root) == [("info", SECTION_INFO)]


def test_a_new_section_that_is_no_mapping_lets_the_old_one_stand_in(tmp_path):
    root = _project(tmp_path, "test_presence: off\ntest_coverage:\n  enabled: false\n")
    assert _tests(root) == []
    assert _about(root) == [("warning", LEAD + "test_presence is not a mapping and is not read: test_coverage is read "
                                        "in its place"), ("info", SECTION_INFO)]


# ---------- the table, the schema ----------

def test_each_test_presence_row_has_a_deprecation_entry_derived_from_it():
    from headrace.config_deprecated import DEPRECATED_KEYS, deprecated_entry
    from headrace.config_keys import KEY_PATHS, ROWS
    new = [key.path for key in ROWS if key.path.split(".")[0] == "test_presence"]
    assert new == ["test_presence", "test_presence.enabled", "test_presence.severity", "test_presence.patterns"]
    renamed = [entry for entry in DEPRECATED_KEYS if entry.new in new]
    assert [(entry.old, entry.new) for entry in renamed] == [(path.replace("test_presence", "test_coverage"), path)
                                                             for path in new]
    assert all(entry.old not in KEY_PATHS and deprecated_entry(entry.old) is entry for entry in renamed)


def test_the_schemas_mark_the_old_names_deprecated():
    from headrace.config_schema import family_schema, rules_schema
    shared = rules_schema()["properties"]
    for section in (shared["test_coverage"], family_schema("python")["properties"]["test_coverage"]):
        assert section["deprecated"] is True and "replaced by test_presence." in section["description"]
        assert all(node.get("deprecated") is True for node in section["properties"].values())
        assert "replaced by test_presence.enabled." in section["properties"]["enabled"]["description"]
    checks = shared["exemptions"]["items"]["properties"]["checks"]
    assert "test_coverage" in checks["items"]["anyOf"][0]["enum"]
    assert "test_coverage" in checks["description"] and "test_presence" in checks["description"]


# ---------- the wording of the review of q32 (L1 to L4), step 6 of the result design ----------

def test_the_old_name_in_the_shared_file_and_in_a_family_file_gives_two_lines_that_name_their_files(tmp_path):
    """L1: the text output of rules check names the file of each line on an old name"""
    root = _project(tmp_path, "test_coverage: {enabled: false}\n",
                    {".headrace/rules.python.yaml": "test_coverage:\n  enabled: false\n"})
    assert [message for level, message in _about(root) if level == "info" and " is also the shared value" not in message and " governs; the shared value " not in
            message] == [SECTION_INFO, FAMILY_LEAD + SECTION_INFO[len(LEAD):]]  # (a shadowed value: ruling 11's line)


def test_an_old_section_that_is_no_mapping_is_named_as_it_is_written(tmp_path):
    """L2: the message names test_coverage, which the file writes, not test_presence; the section takes the default
    values as before, so the finding is the same"""
    root = _project(tmp_path, "test_coverage: off\n")
    assert _tests(root) == [("test_presence", "info", "no test file named after this file was found (the check goes "
                                                      "by file name)")]
    # a refusal (design K1, line A1), at the place as written
    assert [message for level, message in _about(root) if level == "error" and "(test_coverage at line " in message]
    assert not [message for _, message in _about(root) if "test_presence section" in message]


def test_an_old_section_that_is_no_mapping_in_a_family_file_or_a_languages_entry_is_named_as_written(tmp_path):
    root = _project(tmp_path, "", {".headrace/rules.python.yaml": "test_coverage: off\n"})
    # refusals (design K1, line A1), at the place as written
    assert [message for level, message in _about(root) if "rules.python.yaml (test_coverage at line 1 is " in message]
    root = _project(tmp_path / "e", "languages:\n  python:\n    test_coverage: off\n")
    assert [message for level, message in _about(root) if "(languages.python.test_coverage at line 4 is " in message]
    for found in (_about(root), _about(tmp_path)):
        assert not [message for _, message in found if "test_presence section" in message]


def test_a_null_new_section_counts_as_not_written_and_config_md_says_so(tmp_path):
    """L3: a test_presence that is null is not written (the loader's rule for every section), so test_coverage stands
    in with its info line alone; one that is no mapping gives the warning too; CONFIG.md says both"""
    from pathlib import Path
    root = _project(tmp_path, "test_presence:\ntest_coverage:\n  enabled: false\n")
    assert [level for level, _ in _about(root)] == ["info"]
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert "a `test_presence` that is null counts as not written, and one that is no mapping lets `test_coverage` " \
           "stand in with a warning" in config


def test_an_old_check_name_with_blanks_around_it_is_read(tmp_path):
    """L4: the old name in exemptions[].checks is read with the blanks around it stripped, as the new one is"""
    root = _project(tmp_path, "exemptions:\n  - {pattern: 'src/**', reason: frozen, checks: [' test_coverage ']}\n")
    assert _tests(root) == []
    assert _about(root) == [("info", LEAD + "exemptions item 1: the check name test_coverage is read until the next "
                                     "tag; write test_presence")]


def test_a_level_marked_as_written_under_the_old_name_is_written_back_as_a_plain_mapping():
    """The mark of L2 (config_renamed.RenamedRules) is a mapping for every reader and writer: the YAML writer of the
    rules file writes it as the mapping it holds"""
    from headrace.config_renamed import lint_renamed
    from headrace.rule_ui import dump_rules_yaml
    data = lint_renamed({"test_coverage": "off", "languages": {"python": {"test_coverage": "off"}}})
    assert dump_rules_yaml(data) == dump_rules_yaml({"test_presence": "off",
                                                     "languages": {"python": {"test_presence": "off"}}})
