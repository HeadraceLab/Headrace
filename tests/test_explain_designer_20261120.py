"""explain_violation after the tester reports of 2026-11-20: the test_presence explanation says that the check looks
for a test file by name and measures no coverage, and names the settings that steer it (op-21, fr-33, co-32, wo-25)."""
from headrace.tools.explain_tools import ExplainViolationTool


def _explain(kind, message=""):
    result = ExplainViolationTool().execute_tool(None, {"violation_type": kind, "message": message})
    return result["explanation"], result["fixes"]


def test_test_coverage_says_the_check_looks_for_a_test_file_by_name():
    description, _ = _explain("test_presence")
    assert "test file" in description and "name" in description, description
    assert "measures no coverage" in description, description


def test_test_coverage_says_patterns_can_take_the_place_of_the_names():
    """Recheck of the batch, low finding L3: with test_presence.patterns the check need not go by the file's name
    (a pattern can name the directory), and the explanation said "by file name" for every case"""
    description, _ = _explain("test_presence")
    assert "by file name (such as" in description, description
    assert "or by the patterns of test_presence.patterns" in description, description
    assert "looks, by file name, for" not in description, description


def test_test_coverage_fixes_name_the_patterns_and_enabled_settings():
    _, fixes = _explain("test_presence")
    assert any("test_presence.patterns" in fix for fix in fixes), fixes
    assert any("test_presence.enabled" in fix for fix in fixes), fixes
    assert not any("test-driven" in fix for fix in fixes), fixes


def test_test_coverage_texts_follow_the_wording_rules():
    description, fixes = _explain("test_presence")
    for text in [description, *fixes]:
        assert text == text.strip() and not text.endswith(".") and text[:1].islower(), text


def _inheritance(fixes):
    return [fix for fix in fixes if "inheritance" in fix]


def test_duplication_of_go_files_advises_no_inheritance():
    # wo-21: Go has no inheritance; the fixes said 'use inheritance or composition' for every language
    _, fixes = _explain("duplication", "function name 'TestRun' is already defined in other files: cmd/a_test.go, "
                                       "cmd/b_test.go")
    assert _inheritance(fixes) == [], fixes
    assert any("embed" in fix for fix in fixes), fixes


def test_duplication_of_rust_and_r_files_advises_no_inheritance():
    _, rust = _explain("duplication", "function name 'parse' is already defined in other files: src/a.rs")
    _, r = _explain("duplication", "function name 'clean' is already defined in other files: R/a.R, R/b.r")
    assert _inheritance(rust) == [] and any("trait" in fix for fix in rust), rust
    assert _inheritance(r) == [] and any("function" in fix and "source" not in fix for fix in r), r


def test_duplication_of_a_language_with_inheritance_keeps_inheritance():
    _, fixes = _explain("duplication", "class name 'User' is already defined in other files: app/models/user.py")
    assert "use inheritance or composition" in fixes, fixes


def test_duplication_without_a_known_file_is_neutral():
    for message in ("", "function name 'run' is already defined in other files: a.go, b.py"):
        _, fixes = _explain("duplication", message)
        assert "use inheritance or composition" not in fixes, (message, fixes)
        assert "share the code through composition, or through inheritance where the language has it" in fixes, \
            (message, fixes)


def test_duplication_of_r_files_says_each_script():
    """Low finding on fix/designer-c: the message can name several other files, so "both scripts" was wrong. Planted
    change: the old wording back"""
    _, r = _explain("duplication", "function name 'clean' is already defined in other files: R/a.R, R/b.R, R/c.R")
    assert "share the code through one function that each script calls, kept in one file or package" in r
    assert not any("both" in fix for fix in r)


def test_test_coverage_names_an_exemption_from_this_check_only():
    """Rework RW8 (review L-3): for directories where no test file is expected the fix is an exemption that names
    the check, as the table of CONFIG.md section 6 says, not one that skips every check. Planted change: the plain
    exemption back"""
    _, fixes = _explain("test_presence")
    assert ("for directories where no test file is expected, add an exemption with checks: [test_presence], or turn "
            "the check off with test_presence.enabled: false") in fixes, fixes
    assert not any("with exemptions," in fix for fix in fixes), fixes
