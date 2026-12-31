"""headrace rules check on size.overrides (design A6 rulings 15-17): overrides is a key of the size section; an entry
key no entry reads, an entry that matches no scanned file (or holds a comma), an entry every file of which an earlier
one takes, and an entry that sets no size key are warnings; every loader warning on the key is an error."""
import pytest

from headrace.cli_rules import lint_rules

import _changelog

SHOWN = ".headrace/rules.yaml"


def _project(tmp_path, size_rules, files=("src/app.py", "tests/test_app.py", "tests/unit/test_b.py"), extra=""):
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\nsize:\n" + size_rules + extra, encoding="utf-8")
    for name in files:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x = 1\n", encoding="utf-8")
    return tmp_path


def _findings(root, level=None):
    return [f["message"] if level else (f["level"], f["message"]) for f in lint_rules(root)
            if level is None or f["level"] == level]


# The info of a written size.overrides (the designer's answer 41: read until the next tag, config_deprecated); the
# findings below are those of main without it
ALIAS_INFO = (f"rules file {SHOWN}: "  # the form of every line on a deprecated key (q32 L1, step 6 review)
              "size.overrides is read until the next tag; write the list as the top-level key overrides")
# What a keyless entry does (ruling D4 of answer 41: the old name is read as before, the sentence says so)
KEYLESS = "sets no size key: the files it matches keep the limits of size, and no later entry applies to them"


def _about_overrides(root):
    return [(f["level"], f["message"]) for f in lint_rules(root) if "overrides" in f["message"]
            and f["message"] != ALIAS_INFO]


# ---------- Ruling 15: the keys ----------

def test_overrides_is_a_key_of_the_size_section(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**', max_file_lines: 1000}\n")
    assert _about_overrides(root) == []


def test_an_entry_key_no_entry_reads_is_a_warning(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**', max_file_line: 1000, reason: long tests,"
                              " max_file_lines: 900}\n")
    assert _about_overrides(root) == [
        ("warning", f"unknown key 'max_file_line' in size.overrides item 'tests/**' of {SHOWN} has no effect")]


def test_the_loader_warnings_on_overrides_are_refusals(tmp_path):
    """A wrong limit of an entry, or an entry that is no mapping, could check less: each is a refusal of the rules file
    (design K1, line A1), an error, where each was an error with its fallback"""
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**', max_file_lines: none}\n    - 3\n")
    assert _about_overrides(root) == [
        ("error", f"rules file cannot be loaded, a mistake in it would loosen the gate: {SHOWN} (size.overrides[1].max_file_lines at line 4 is 'none'; "
                  "a right value is a positive integer, such as 400)"),
        ("error", f"rules file cannot be loaded, a mistake in it would loosen the gate: {SHOWN} (size.overrides[2] at line 5 is 3; a right value is a "
                  "mapping with pattern, a glob such as src/**)")]


# ---------- Ruling 16: the matches ----------

def test_an_entry_that_matches_no_scanned_file_is_a_warning(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'spec/**', max_file_lines: 1000}\n")
    assert _about_overrides(root) == [
        ("info", "size.overrides[].pattern 'spec/**' names nothing in the project: spec is not in the project")]


def test_an_entry_that_matches_only_files_outside_scope_is_a_warning(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**', max_file_lines: 1000}\n",
                    extra="scope: ['src/**']\n")
    assert _about_overrides(root) == [("warning", "size.overrides 'tests/**' matches no scanned file")]


def test_an_entry_that_matches_only_gitignored_files_says_so(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'generated/**', max_file_lines: 1000}\n",
                    files=("src/app.py", "generated/gen.py"))
    (root / ".gitignore").write_text("generated/\n", encoding="utf-8")
    assert _about_overrides(root) == [
        ("warning", "size.overrides 'generated/**' matches no scanned file (the files may be ignored by .gitignore)")]


def test_a_pattern_with_a_comma_that_matches_no_file_is_named(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**, src/**', max_file_lines: 1000}\n")
    assert _about_overrides(root) == [
        ("warning", "size.overrides 'tests/**, src/**': pattern contains a comma; list items are not split"),
        ("warning", "size.overrides 'tests/**, src/**' matches no scanned file")]


# ---------- Ruling 17: entries with no effect ----------

def test_an_entry_every_file_of_which_an_earlier_entry_takes_is_a_warning(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**', max_file_lines: 1000}\n"
                              "    - {pattern: 'tests/unit/**', max_file_lines: 700}\n"
                              "    - {pattern: '**/test_*.py', max_file_lines: 800}\n")
    assert _about_overrides(root) == [
        ("warning", "size.overrides 'tests/unit/**': every file it matches is matched by an earlier override, so it "
                    "has no effect"),
        ("warning", "size.overrides '**/test_*.py': every file it matches is matched by an earlier override, so it "
                    "has no effect")]


def test_an_entry_that_takes_some_files_of_its_own_is_in_effect(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/unit/**', max_file_lines: 700}\n"
                              "    - {pattern: 'tests/**', max_file_lines: 1000}\n")
    assert _about_overrides(root) == []


def test_an_entry_that_sets_no_size_key_is_a_warning(tmp_path):
    root = _project(tmp_path, "  overrides:\n    - {pattern: 'tests/**', reason: long tests}\n"
                              "    - {pattern: 'src/**'}\n")
    assert _about_overrides(root) == [
        ("warning", f"size.overrides 'tests/**' {KEYLESS}"),
        ("warning", f"size.overrides 'src/**' {KEYLESS}")]


def test_without_overrides_rules_check_is_unchanged(tmp_path):
    for rules in ("  max_file_lines: 300\n", "  overrides:\n", "  overrides: []\n"):
        root = _project(tmp_path, rules)
        assert _about_overrides(root) == []
        assert _findings(root, "warning") == []


# ---------- The lead's ruling 7 (L3) of 2026-12-04, round 2 of class-methods-rules ----------

@pytest.mark.parametrize("value", ("null", "0", "many"))
def test_an_entry_that_writes_max_class_methods_as_null_is_not_said_to_set_no_size_key(tmp_path, value):
    """A written value of max_class_methods, a null, 0 or a word included (S5): the entry has written the key, as
    config_class_methods.class_methods_limit reads it, so the lint does not say that it sets no size key; the error on
    the value stays (the CHANGELOG says so for each, the second review's M6), the refusal of the rules file now (design
    K1, line A1). A null of another size key is a refusal too"""
    (tmp_path / "one").mkdir()
    (tmp_path / "other").mkdir()
    root = _project(tmp_path / "one", f"  overrides:\n    - {{pattern: 'tests/**', max_class_methods: {value}}}\n")
    assert [message for message in _findings(root, "warning") if KEYLESS in message] == []
    errors = [message for message in _findings(root, "error") if "max_class_methods" in message]
    assert len(errors) == 1 and errors[0].startswith(
        f"rules file cannot be loaded, a mistake in it would loosen the gate: {SHOWN} (size.overrides[1].max_class_methods at line 4 is "), errors
    other = _project(tmp_path / "other", "  overrides:\n    - {pattern: 'tests/**', max_file_lines: null}\n")
    assert [message for message in _findings(other, "error") if message.startswith(
        f"rules file cannot be loaded, a mistake in it would loosen the gate: {SHOWN} (size.overrides[1].max_file_lines at line 4 is ")], _findings(other)


LINT_ENTRY = (
    "- `headrace rules check` no longer says that an entry of `size.overrides` that writes `max_class_methods` sets no "
    "size key, whatever value it writes: for `max_class_methods: null`, for `0` and for a word such as `many` it gives "
    "the error on the value alone (`size.overrides item 1 ('pkg/**'): max_class_methods should be a positive integer, "
    "using the value of size`), where it gave that error and the warning `size.overrides 'pkg/**' sets no size key: "
    "the files it matches keep the limits of size, and no later entry applies to them`.")


def test_the_changelog_says_what_rules_check_does_for_each_written_value():
    changed = _changelog.since("internal 0.1.2", "Changed")
    assert LINT_ENTRY in changed
