"""A shared soft threshold of size (warn_file_lines, warn_function_lines) judged in one place (design A, the lead's
rulings 1 and 4 after the third look, 2026-12-13): the normalizing of the shared size section checks only that the
value is a positive integer; whether it lies below a limit is judged after the family rules are read, against the
limits in effect of the families the project reads (config_family.limits_of_family, the function the check reads).
No message names a limit that no family of the project has: a value below none of them is dropped in main's words
with the largest of their limits, a value that is no positive integer in main's words with the limit in effect of the
project's primary family. The note of a family whose files do not read it is given only for a family whose files the
check reads, in the same words in rules check and in every check result. Every limit is asked of the product
(tests/_size_limits.py)."""
import json

import pytest

from headrace import Headrace
from headrace.config_family import JUDGED_SETS_LINE

from _size_limits import FILE, FUNCTION, limit

_GO = {"go.mod": "module x\n\ngo 1.21\n", "src/a.go": "package p\n"}
_PY = {"a.py": "x = 1\n"}
_TS = {"web/b.ts": "export const x = 1;\n"}
_IGNORED = "size.{key} should be a positive integer less than {limit_key} ({limit}), ignored"
_FOR_FAMILY = ("size.{key} should be a positive integer less than {limit_key} ({limit}) for the family {family}, "
               "ignored for that family's files")
_LIMIT_KEY = {"warn_file_lines": FILE, "warn_function_lines": FUNCTION}


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _rules_check(root, monkeypatch, capsys):
    import sys
    from headrace import cli
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", "--format", "json"])
    try:
        code = cli.main()
    except SystemExit as stop:
        code = stop.code
    return [(finding["level"], finding["message"]) for finding in json.loads(capsys.readouterr().out)], code


def _said(key, value, source=None):
    """main's words of a dropped shared soft threshold; with source (where the limit it was judged against comes
    from), the words design D adds to a drop (the lead's ruling 5 after the independent look: always said)"""
    return _IGNORED.format(key=key, limit_key=_LIMIT_KEY[key], limit=value) + (
        f" (judged against {value} from {source})" if source else "")


def _refusal(key, limit_value, place=None, others=""):
    """The words of the refusal of a soft threshold that is no positive integer (design K1, line A1): its place, and a
    right value naming the limit main's words named"""
    return (f"{place or 'size.' + key} at line", f"; a right value is a positive integer less than {_LIMIT_KEY[key]} "
                                                 f"({limit_value}){others})")


def _refused(findings, words) -> bool:
    return any(level == "error" and "a mistake in it would loosen the gate" in message and words[0] in message
               and message.endswith(words[1]) for level, message in findings)


def _soft_messages(findings, key):
    """The messages about the soft threshold key, without design D's info line naming the families in one of the two
    sets only (config_family.JUDGED_SETS_LINE, the designer's ruling 10), held by its own assertions"""
    return [(level, message) for level, message in findings if f"size.{key}" in message
            and not message.startswith(JUDGED_SETS_LINE.split("{differ}")[0].format(soft=key))]


# ---------- the look's three probes ----------

@pytest.mark.parametrize("key, value", [("warn_function_lines", 80), ("warn_file_lines", 1200)])
def test_a_go_project_s_soft_threshold_above_go_s_limit_names_go_s_limit(tmp_path, monkeypatch, capsys, key, value):
    """review3 H1, probes g80 and g12: a Go project's shared soft threshold above Go's limit in effect is dropped in
    main's words with Go's limit (65 lines a function, 500 a file today), not the largest of all families (70, 1100);
    rules check gives it as its one error and fails; stderr and every check result say the same"""
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": f"size:\n  {key}: {value}\n"})
    said = _said(key, limit("go", _LIMIT_KEY[key]), "built-in defaults of go")
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, key) == [("error", f"rules file .headrace/rules.yaml: {said}")]
    assert code == 1
    result = Headrace(str(root)).check_new_code("src/a.go", "package p\n")
    assert [note for note in result.skipped_checks if f"size.{key}" in note] == [said]
    assert capsys.readouterr().err.count(f"size.{key}") == 1


def test_a_python_project_s_soft_threshold_that_is_no_integer_names_python_s_limit(tmp_path, monkeypatch, capsys):
    """review3 H1, probe pa: a value that is no positive integer is a refusal (design K1, line A1) whose right value
    names the limit in effect of the project's primary family (Python's 1000 lines a file), not 1100"""
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": "language: python\nsize:\n  warn_file_lines: abc\n"})
    words = _refusal("warn_file_lines", limit("python", FILE))
    result = Headrace(str(root)).check_new_code("a.py", "x = 1\n")
    assert [v for v in result.violations if v.type == "rules_file" and words[0] in v.message
            and words[1].removesuffix(")") in v.message], result.violations
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _refused(findings, words) and code == 1, findings


# ---------- one per soft key for a mixed project ----------

# key, the project's languages, its files, a value above the limit of every family of all (so the normalizing of the
# shared section alone would drop it), the families (the largest limit of theirs lies below the largest of all
# families, so a message naming the latter fails the test)
_MIXED = [("warn_file_lines", "[python, go]", {**_PY, **_GO}, 1200, ("python", "go")),
          ("warn_function_lines", "[go, typescript]", {**_GO, **_TS}, 80, ("go", "js"))]


@pytest.mark.parametrize("key, languages, files, value, families", _MIXED)
def test_a_mixed_project_s_soft_threshold_above_every_family_names_the_largest_of_their_limits(
        tmp_path, monkeypatch, capsys, key, languages, files, value, families):
    """Ruling 1: in a project of two families a shared soft threshold above the limit in effect of both is dropped with
    the largest of THEIR limits (Python's 1000 a file with Go; Go's 65 a function with JS/TS), in every output"""
    from headrace.config_keys import FAMILIES
    largest = max(limit(family, _LIMIT_KEY[key]) for family in families)
    assert value > max(limit(family, _LIMIT_KEY[key]) for family in FAMILIES) > largest
    root = _write(tmp_path, {**files, ".headrace/rules.yaml": f"language: {languages}\nsize:\n  {key}: {value}\n"})
    said = _said(key, largest, "built-in defaults of " + next(
        family for family in families if limit(family, _LIMIT_KEY[key]) == largest))
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, key) == [("error", f"rules file .headrace/rules.yaml: {said}")]
    assert code == 1
    result = Headrace(str(root)).check_new_code("src/a.go", "package p\n")
    assert [note for note in result.skipped_checks if f"size.{key}" in note] == [said]


@pytest.mark.parametrize("key", ["warn_file_lines", "warn_function_lines"])
def test_a_mixed_project_s_soft_threshold_that_is_no_integer_names_the_number_a_drop_names(
        tmp_path, monkeypatch, capsys, key):
    """Ruling 10: a value that is no positive integer names the number a drop of the shared level names, the largest
    built-in value of the project's families (Go and Python: Python's), not the largest of all families"""
    root = _write(tmp_path, {**_GO, **_PY, ".headrace/rules.yaml": f"language: [go, python]\nsize:\n  {key}: abc\n"})
    words = _refusal(key, max(limit("go", _LIMIT_KEY[key]), limit("python", _LIMIT_KEY[key])))
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _refused(findings, words) and code == 1, findings


def test_the_family_s_own_limit_is_not_named_for_a_wrong_value(tmp_path, monkeypatch, capsys):
    """Ruling 10: main's load-time rule reads no family's own written limit (Go's rules write 300): a wrong value names
    Go's built-in value, as main named its default"""
    rules = "language: go\nsize:\n  warn_file_lines: abc\nlanguages:\n  go:\n    size:\n      max_file_lines: 300\n"
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": rules})
    findings, _ = _rules_check(root, monkeypatch, capsys)
    assert _refused(findings, _refusal("warn_file_lines", limit("go", FILE))), findings


def test_a_shared_limit_written_is_the_limit_named(tmp_path, monkeypatch, capsys):
    """Ruling 1, main's case: a shared limit written is every family's limit in effect, so the words are main's"""
    root = _write(tmp_path, {**_GO, **_PY, ".headrace/rules.yaml": "language: [python, go]\nsize:\n"
                                                                    "  max_file_lines: 600\n  warn_file_lines: 700\n"})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, "warn_file_lines") == [
        ("error", f"rules file .headrace/rules.yaml: {_said('warn_file_lines', 600, '.headrace/rules.yaml')}")]
    assert code == 1


# ---------- an entry of size.overrides under a shared soft threshold that is dropped ----------

@pytest.mark.parametrize("value", [700, 1200])
def test_an_entry_says_nothing_of_a_shared_soft_threshold_that_is_dropped(tmp_path, monkeypatch, capsys, value):
    """The entry's own limit (600) lies below the shared soft threshold; the shared one lies below no family's limit
    (Go alone), so it is dropped, in main's words, and the entry says nothing of it (main dropped it first)"""
    rules = (f"language: go\nsize:\n  warn_file_lines: {value}\n  overrides:\n    - pattern: 'src/**'\n"
             "      max_file_lines: 600\n")
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": rules})
    findings, _ = _rules_check(root, monkeypatch, capsys)
    assert [finding for finding in findings if "warn_file_lines" in finding[1]] == [
        ("error", "rules file .headrace/rules.yaml: "
                  f"{_said('warn_file_lines', limit('go', FILE), 'built-in defaults of go')}")]


def test_an_entry_still_says_a_shared_soft_threshold_it_undercuts_that_is_kept(tmp_path, caplog):
    """The shared soft threshold is kept (below Python's limit); an entry whose own limit lies below it says so, as
    before"""
    from headrace.config import ConfigManager
    rules = ("language: python\nsize:\n  warn_file_lines: 700\n  overrides:\n    - pattern: 'src/**'\n"
             "      max_file_lines: 600\n")
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": rules})
    manager = ConfigManager(str(root))
    assert manager.config["size"]["warn_file_lines"] == 700
    assert any("warn_file_lines (700) of size is not below max_file_lines (600) of this override" in record.getMessage()
               for record in caplog.records)


# ---------- ruling 4: the note per family, for families whose files the check reads, in one wording ----------

def test_no_note_for_a_family_whose_files_the_check_does_not_read(tmp_path, monkeypatch, capsys):
    """review3 low 1: a project that names Python and Go and has no Go file reads 700 for its Python files; no note
    and no rules-check warning names Go"""
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": "language: [python, go]\nsize:\n  warn_file_lines: 700\n"})
    result = Headrace(str(root)).check_new_code("a.py", "x = 1\n")
    assert not [note for note in result.skipped_checks if "warn_file_lines" in note]
    assert result.thresholds["warn_file_lines"] == 700
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not _soft_messages(findings, "warn_file_lines") and code == 0


def test_rules_check_and_the_check_result_word_the_note_per_family_alike(tmp_path, monkeypatch, capsys):
    """review3 low 2: the per-family note of a shared soft threshold a family's files do not read has one wording, in
    rules check (a warning) and in every check result"""
    root = _write(tmp_path, {**_PY, **_GO, ".headrace/rules.yaml": "language: [python, go]\nsize:\n"
                                                                    "  warn_file_lines: 700\n"})
    said = _FOR_FAMILY.format(key="warn_file_lines", limit_key=FILE, limit=limit("go", FILE), family="go")
    assert said in Headrace(str(root)).check_new_code("a.py", "x = 1\n").skipped_checks
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, "warn_file_lines") == [("warning", said)]
    assert code == 0


# ---------- ruling 5 after the third look (F4): an entry's soft threshold with no limit of its own ----------

_ENTRY = "using the value of size"


def _entry_said(where, key, value):
    return f"{where}: {key} should be a positive integer less than {_LIMIT_KEY[key]} ({value}), {_ENTRY}"


def _entry_rules(language, key, value, extra="", top_level=False):
    entry = f"    - pattern: '**/*.go'\n      {key}: {value}\n{extra}"
    if top_level:
        return f"language: {language}\noverrides:\n{entry}"
    return f"language: {language}\nsize:\n  overrides:\n{entry}"


@pytest.mark.parametrize("key, value", [("warn_file_lines", 1200), ("warn_function_lines", 80)])
def test_an_entry_s_soft_threshold_with_no_limit_names_go_s_limit(tmp_path, monkeypatch, capsys, key, value):
    """F4, probe ge: a Go project's entry that writes a soft threshold above Go's limit in effect and no limit of the
    same kind is judged like the shared level: dropped, its words naming Go's limit (500 a file, 65 a function), not
    the largest of all families (1100, 70)"""
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": _entry_rules("go", key, value)})
    said = _entry_said("size.overrides item 1 ('**/*.go')", key, limit("go", _LIMIT_KEY[key]))
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert ("error", f"rules file .headrace/rules.yaml: {said}") in findings
    assert not [message for _, message in findings if "(1100)" in message or "(70)" in message]
    assert code == 1
    result = Headrace(str(root)).check_new_code("src/a.go", "package p\n")
    assert said in result.skipped_checks and result.thresholds[key] is None


def test_an_entry_of_the_top_level_list_is_judged_alike_and_dropped_everywhere(tmp_path, monkeypatch, capsys):
    """F4: an entry of the top-level overrides list, whose size keys the size section reads as well, is judged alike
    and its soft threshold is read nowhere once dropped"""
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": _entry_rules("go", "warn_file_lines", 1200,
                                                                         top_level=True)})
    said = _entry_said("overrides item 1 ('**/*.go')", "warn_file_lines", limit("go", FILE))
    guard = Headrace(str(root))
    assert said in guard.check_new_code("src/a.go", "package p\n").skipped_checks
    assert all("warn_file_lines" not in entry for entry in guard.config["size"]["overrides"])
    assert all("warn_file_lines" not in entry for entry in guard.config["overrides"])
    assert guard.check_file("src/a.go").thresholds["warn_file_lines"] is None


def test_a_mixed_project_s_entry_names_the_largest_of_its_families_limits(tmp_path, monkeypatch, capsys):
    """F4 with ruling 9: in a project of Python and Go whose rules write nothing for a family, an entry with no limit
    of its own is judged against the shared level's limit, the primary family's in effect (Python's 1000): 1200 is
    dropped naming it, 900 is kept with rules check's warning for Go"""
    files = {**_GO, **_PY}
    root = _write(tmp_path, {**files, ".headrace/rules.yaml": _entry_rules("[python, go]", "warn_file_lines", 1200)})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert ("error", "rules file .headrace/rules.yaml: " + _entry_said("size.overrides item 1 ('**/*.go')",
                                                                       "warn_file_lines", limit("python", FILE))) in findings
    assert code == 1
    root = _write(tmp_path / "kept", {**files, ".headrace/rules.yaml": _entry_rules("[python, go]", "warn_file_lines",
                                                                                    900)})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not [message for level, message in findings if level == "error"]
    assert [message for _, message in findings if "warn_file_lines (900)" in message] == [
        f"size.overrides item 1 ('**/*.go'): warn_file_lines (900) is not below max_file_lines ({limit('go', FILE)}) "
        "for the family go, so it is ignored for that family's files"]


def test_an_entry_s_soft_threshold_that_is_no_integer_names_the_primary_family_s_limit(tmp_path, monkeypatch, capsys):
    """F4: a value that is no positive integer names the shared level's limit, the primary family's in effect (Go,
    listed first)"""
    root = _write(tmp_path, {**_GO, **_PY, ".headrace/rules.yaml": _entry_rules("[go, python]", "warn_function_lines",
                                                                                "abc")})
    findings, _ = _rules_check(root, monkeypatch, capsys)
    assert _refused(findings, _refusal("warn_function_lines", limit("go", FUNCTION),
                                       "size.overrides[1].warn_function_lines")), findings


def test_an_entry_that_writes_its_own_limit_is_judged_against_it(tmp_path, monkeypatch, capsys):
    """F4: an entry that writes the limit of the same kind is judged against that limit, as before"""
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": _entry_rules("go", "warn_file_lines", 700,
                                                                         "      max_file_lines: 600\n")})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert ("error", "rules file .headrace/rules.yaml: " + _entry_said("size.overrides item 1 ('**/*.go')",
                                                                       "warn_file_lines", 600)) in findings
    assert code == 1


# ---------- ruling 6 after the fourth look: the note per family over the families whose files are read ----------

def _js_note(key, value):
    return _FOR_FAMILY.format(key=key, limit_key=_LIMIT_KEY[key], limit=value, family="js = JavaScript + TypeScript")


@pytest.mark.parametrize("language, key, value", [("", "warn_function_lines", 60),
                                                   ("language: python\n", "warn_file_lines", 700)])
def test_a_python_project_s_typescript_files_get_the_note(tmp_path, monkeypatch, capsys, language, key, value):
    """review4 H1, probes nt60 and pt700: a Python project (named or detected) with TypeScript files keeps the shared
    soft threshold for its Python files and notes, for the family js whose files are read, that they do not read it
    (main: an error and a failing rules check)"""
    root = _write(tmp_path, {"pyproject.toml": "", **_PY, "src/b.ts": "export const x = 1;\n",
                             ".headrace/rules.yaml": f"{language}size:\n  {key}: {value}\n"})
    said = _js_note(key, limit("js", _LIMIT_KEY[key]))
    guard = Headrace(str(root))
    assert guard.config["size"][key] == value
    assert said in guard.check_new_code("a.py", "x = 1\n").skipped_checks
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, key) == [("warning", said)]
    assert ("info", JUDGED_SETS_LINE.format(soft=key, differ="in the second set only: js = JavaScript + TypeScript")
            ) in findings  # design D, ruling 10: the two sets differ by js
    assert code == 0


def test_a_threshold_kept_for_a_project_language_with_no_file_is_noted_for_the_family_read(tmp_path, monkeypatch,
                                                                                          capsys):
    """review4 H1, probe gr1050: Go and Rust named, Go files only; 1050 lies below Rust's limit, so the load keeps it
    (the project's languages), and the note says that the Go files, the ones read, do not read it"""
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": "language: [go, rust]\nsize:\n  warn_file_lines: 1050\n"})
    said = _FOR_FAMILY.format(key="warn_file_lines", limit_key=FILE, limit=limit("go", FILE), family="go")
    guard = Headrace(str(root))
    assert guard.config["size"]["warn_file_lines"] == 1050
    assert said in guard.check_new_code("src/a.go", "package p\n").skipped_checks
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, "warn_file_lines") == [("warning", said)]
    assert code == 0


def test_rules_check_warns_on_an_entry_only_for_the_families_read(tmp_path, monkeypatch, capsys):
    """review4 low, probe enf: Python and Go named, Python files only: no warning of the entry for the family go"""
    rules = "language: [python, go]\nsize:\n  overrides:\n    - pattern: 'src/**'\n      warn_file_lines: 600\n"
    root = _write(tmp_path, {"src/a.py": "x = 1\n", ".headrace/rules.yaml": rules})
    findings, _ = _rules_check(root, monkeypatch, capsys)
    assert not [message for _, message in findings if "for the family go" in message]


# ---------- ruling 7 after the fourth look: the loader's words in the order of the rules' sections ----------

def _loader_order(root, monkeypatch, capsys, *keys):
    findings, _ = _rules_check(root, monkeypatch, capsys)
    said = [message for _, message in findings if any(key in message for key in keys)]
    notes = [note for note in Headrace(str(root)).check_new_code("a.py", "x = 1\n").skipped_checks
             if any(key in note for key in keys)]
    return said, notes


@pytest.mark.parametrize("rules, first, then", [
    # pord2: the shared soft threshold's words come before those of the later section (exemptions; a later section
    # of the wrong shape that holds a key that loosens would be a refusal, design K1, line A1), as on main
    ("size:\n  max_file_lines: 400\n  warn_file_lines: 450\nexemptions: 5\n", "size.warn_file_lines", "exemptions"),
    # pe2: before an entry's words, as the size section's keys come before its overrides
    ("size:\n  warn_file_lines: 700\n  max_file_lines: 400\n  overrides:\n    - pattern: 'src/**'\n"
     "      max_file_lines: 600\n      warn_file_lines: 650\n", "size.warn_file_lines", "size.overrides item 1"),
])
def test_the_judgement_s_words_come_where_the_normalizing_said_them(tmp_path, monkeypatch, capsys, rules, first, then):
    """review4 M1: the order of the loader's words is main's, in rules check, on standard error and in the notes"""
    root = _write(tmp_path, {**_PY, "pyproject.toml": "", ".headrace/rules.yaml": "language: python\n" + rules})
    said, notes = _loader_order(root, monkeypatch, capsys, first, then)
    for found in (said, notes):
        assert len(found) >= 2 and first in found[0] and then in found[1], found
    Headrace(str(root))
    err = [line for line in capsys.readouterr().err.splitlines() if first in line or then in line]
    assert first in err[0] and then in err[1], err


# ---------- ruling 9 after the fifth look: main's verdicts at both levels, each level over its own set ----------

def _lines(n):
    return "export function f() {\n" + "".join(f"  let x{i} = 1;\n" for i in range(n - 2)) + "}\n"


_RW1_WORDS = ("size.overrides item 1 ('{pattern}'): warn_function_lines should be a positive integer less than "
              "max_function_lines ({limit}){others}, using the value of size")


def test_an_entry_kept_by_a_family_s_written_limit_outside_the_project_languages(tmp_path, monkeypatch, capsys):
    """review5 H1, probe ts_en_root: a Python project (detected) whose rules give JS/TS a function limit of 100; an
    entry for web/** with warn_function_lines 80 and no limit of its own lies below that written limit, so it is kept
    and the TS files read it, as on main (rules check passes, with main's warning for python)"""
    rules = ("size:\n  overrides:\n    - pattern: 'web/**'\n      warn_function_lines: 80\n"
             "languages:\n  js:\n    size:\n      max_function_lines: 100\n")
    root = _write(tmp_path, {"pyproject.toml": "", "package.json": "{}\n", "src/a.py": "x = 1\n",
                             "web/b.ts": _lines(85), ".headrace/rules.yaml": rules})
    guard = Headrace(str(root))
    assert guard.config["size"]["overrides"][0].get("warn_function_lines") == 80
    assert guard.check_file("web/b.ts").thresholds["warn_function_lines"] == 80
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not [message for level, message in findings if level == "error"]
    assert code == 0


def test_a_top_level_entry_kept_by_python_s_written_limit_in_a_go_project(tmp_path, monkeypatch, capsys):
    """review5 H1, probe go_py: a Go project whose rules give Python a function limit of 100; the top-level overrides
    entry for scripts/** with warn_function_lines 80 is kept and the Python files read it, as on main"""
    rules = ("language: go\noverrides:\n  - pattern: 'scripts/**'\n    warn_function_lines: 80\n    reason: tooling\n"
             "languages:\n  python:\n    size:\n      max_function_lines: 100\n")
    root = _write(tmp_path, {**_GO, "scripts/t.py": "x = 1\n", ".headrace/rules.yaml": rules})
    thresholds = Headrace(str(root)).check_file("scripts/t.py").thresholds
    assert (thresholds["max_function_lines"], thresholds["warn_function_lines"]) == (100, 80)
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not [message for level, message in findings if level == "error"]
    assert code == 0


@pytest.mark.parametrize("family_file", [False, True])
def test_an_entry_kept_by_a_family_the_project_does_not_have(tmp_path, monkeypatch, capsys, family_file):
    """review5 H1, probes rw3 and rw2 (the RW1 inputs): only Python files; Go's rules (a section, or a family file)
    write a function limit of 80 above the entry's 30, so rules check passes as on main"""
    files = {"src/a.py": "x = 1\n"}
    go = "size:\n  max_function_lines: 80\n"
    rules = "size:\n  max_function_lines: 20\n  overrides:\n    - pattern: 'svc/**'\n      warn_function_lines: 30\n"
    if family_file:
        files[".headrace/rules.go.yaml"] = go
    else:
        rules += "languages:\n  go:\n    size:\n      max_function_lines: 80\n"
    root = _write(tmp_path, {**files, ".headrace/rules.yaml": rules})
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not [message for level, message in findings if level == "error"]
    assert code == 0


def test_an_entry_dropped_names_the_shared_level_s_limit_or_a_family_s_written_one(tmp_path, monkeypatch, capsys):
    """Ruling 9: main's two-part words: the shared level's limit (the shared limit written here) "or than a family's"
    written limits, sorted"""
    rules = ("size:\n  max_function_lines: 50\n  overrides:\n    - pattern: 'svc/**'\n      warn_function_lines: 90\n"
             "languages:\n  go:\n    size:\n      max_function_lines: 40\n  python:\n    size:\n"
             "      max_function_lines: 80\n")
    root = _write(tmp_path, {"src/a.py": "x = 1\n", ".headrace/rules.yaml": rules})
    findings, code = _rules_check(root, monkeypatch, capsys)
    said = _RW1_WORDS.format(pattern="svc/**", limit=50, others=" or than a family's max_function_lines (40, 80)")
    assert ("error", f"rules file .headrace/rules.yaml: {said}") in findings
    assert code == 1


@pytest.mark.parametrize("shape, files, rules, family, key", [
    # ts_sh: a Python project with JS/TS's written limit 100 and a shared 80: dropped naming Python's 70
    ("ts_sh", {"pyproject.toml": "", "src/a.py": "x = 1\n", "web/b.ts": "export const x = 1;\n"},
     "size:\n  warn_function_lines: 80\nlanguages:\n  js:\n    size:\n      max_function_lines: 100\n",
     "python", None),
    # go_py: a Go project with Python's written limit 100 and a shared 80: dropped naming Go's 65
    ("go_py", {**_GO, "scripts/t.py": "x = 1\n"},
     "language: go\nsize:\n  warn_function_lines: 80\nlanguages:\n  python:\n    size:\n      max_function_lines: 100\n",
     "go", None),
    # rw3: a shared limit 20, Go's written 80, a shared 30: dropped naming the shared 20
    ("rw3", {"src/a.py": "x = 1\n"},
     "size:\n  max_function_lines: 20\n  warn_function_lines: 30\nlanguages:\n  go:\n    size:\n"
     "      max_function_lines: 80\n", None, 20),
    # rw2: a shared limit 50, a Go family file 80, a shared 60: dropped naming the shared 50
    ("rw2", {"src/a.py": "x = 1\n", ".headrace/rules.go.yaml": "size:\n  max_function_lines: 80\n"},
     "size:\n  max_function_lines: 50\n  warn_function_lines: 60\n", None, 50),
])
def test_the_shared_level_keeps_main_s_verdict_over_the_project_languages(tmp_path, monkeypatch, capsys, shape, files,
                                                                          rules, family, key):
    """Ruling 9: the shared level is judged over the project's languages, as on main, so the four shapes main drops
    are dropped (an error, rules check fails), naming design A's number"""
    root = _write(tmp_path, {**files, ".headrace/rules.yaml": rules})
    said = _said("warn_function_lines", key if key is not None else limit(family, FUNCTION),
                 ".headrace/rules.yaml" if key is not None else f"built-in defaults of {family}")
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert _soft_messages(findings, "warn_function_lines") == [("error", f"rules file .headrace/rules.yaml: {said}")]
    assert code == 1


def test_a_dropped_soft_threshold_leaves_another_entry_with_the_same_pattern_alone(tmp_path):
    """review5 L1: two entries whose pattern is one YAML alias; the first entry's threshold is dropped, the second's
    (below its own limit) stays"""
    from headrace.config import ConfigManager
    rules = ("language: go\nsize:\n  overrides:\n    - pattern: &p 'src/**'\n      warn_file_lines: 5000\n"
             "    - pattern: *p\n      max_file_lines: 900\n      warn_file_lines: 800\n")
    root = _write(tmp_path, {**_GO, ".headrace/rules.yaml": rules})
    manager = ConfigManager(str(root))
    manager.language, manager.languages = "go", ("go",)
    entries = manager.config["size"]["overrides"]
    assert "warn_file_lines" not in entries[0] and entries[1].get("warn_file_lines") == 800


def test_the_reserved_words_are_said_when_the_load_fails_after_the_normalizing(tmp_path, monkeypatch, caplog):
    """review5 L2: a load that raises after the normalizing and before the judgement still says a wrong soft
    threshold's words (in the flush), as main said them before"""
    from headrace import config as config_module
    from headrace.config import ConfigManager

    def broken(*args, **kwargs):
        raise RuntimeError("stopped")

    monkeypatch.setattr(config_module, "normalize_languages_section", broken)
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": "size:\n  warn_file_lines: abc\n"})
    with pytest.raises(RuntimeError):
        ConfigManager(str(root)).config
    assert any("(size.warn_file_lines at line 2 is 'abc'; a right value is a positive integer less than "
               "max_file_lines" in record.getMessage() for record in caplog.records)  # a refusal (line A1)


def test_an_entry_s_wrong_words_are_said_when_the_load_fails_after_the_normalizing(tmp_path, monkeypatch, caplog):
    """review5 L2, an entry's: its words of a wrong soft threshold are said in the flush too"""
    from headrace import config as config_module
    from headrace.config import ConfigManager

    def broken(*args, **kwargs):
        raise RuntimeError("stopped")

    monkeypatch.setattr(config_module, "normalize_languages_section", broken)
    rules = "size:\n  overrides:\n    - pattern: 'src/**'\n      warn_file_lines: abc\n"
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": rules})
    with pytest.raises(RuntimeError):
        ConfigManager(str(root)).config
    assert any("(size.overrides[1].warn_file_lines at line 4 is 'abc'; a right value is a positive integer less than "
               "max_file_lines" in record.getMessage() for record in caplog.records)  # a refusal (line A1)


# ---------- ruling 10 after the sixth look: main's load-time rule with design A's built-in values ----------

def _fn(lines, ext):
    if ext == "py":
        return "def f():\n" + "".join("    x = 1\n" for _ in range(lines - 2)) + "    return x\n"
    if ext == "go":
        return "package main\n\nfunc f() {\n" + "".join("\tprintln()\n" for _ in range(lines - 2)) + "}\n"
    return _lines(lines)


def test_an_entry_kept_where_the_primary_family_s_own_limit_lies_below_it(tmp_path, monkeypatch, capsys):
    """review6 H1, probe pygosec: Python and Go; Python's rules write a function limit of 40, an entry for ** writes
    45 and no limit: main judged it against its default and the written 40, kept it (a warning for python) and the Go
    files read it; so does the head, against Python's built-in value"""
    rules = ("language: [python, go]\nsize:\n  overrides:\n    - pattern: '**'\n      warn_function_lines: 45\n"
             "languages:\n  python:\n    size:\n      max_function_lines: 40\n")
    root = _write(tmp_path, {"src/a.py": _fn(30, "py"), "go.mod": "module x\n\ngo 1.21\n", "main.go": _fn(48, "go"),
                             ".headrace/rules.yaml": rules})
    guard = Headrace(str(root))
    assert guard.config["size"]["overrides"][0].get("warn_function_lines") == 45
    assert guard.check_file("main.go").thresholds["warn_function_lines"] == 45
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not [message for level, message in findings if level == "error"]
    assert ("warning", "size.overrides item 1 ('**'): warn_function_lines (45) is not below max_function_lines (40) for "
                       "the family python, so it is ignored for that family's files") in findings
    assert code == 0


def test_a_shared_soft_threshold_kept_where_the_family_s_own_limit_lies_below_it(tmp_path, monkeypatch, capsys):
    """review6 H2, probe pytssh: a Python project with TypeScript files; Python's rules write 40, the shared 45: main
    kept it (a warning for python) and the TS files read it; so does the head (Python's built-in value 70)"""
    rules = "language: python\nsize:\n  warn_function_lines: 45\nlanguages:\n  python:\n    size:\n      max_function_lines: 40\n"
    root = _write(tmp_path, {"package.json": "{}\n", "src/a.py": _fn(30, "py"), "web/b.ts": _lines(48),
                             ".headrace/rules.yaml": rules})
    guard = Headrace(str(root))
    assert guard.config["size"].get("warn_function_lines") == 45
    assert guard.check_file("web/b.ts").thresholds["warn_function_lines"] == 45
    findings, code = _rules_check(root, monkeypatch, capsys)
    assert not [message for level, message in findings if level == "error"]
    assert _soft_messages(findings, "warn_function_lines") == [("warning", _FOR_FAMILY.format(
        key="warn_function_lines", limit_key=FUNCTION, limit=40, family="python"))]
    assert code == 0


def test_an_entry_s_wrong_value_names_the_primary_family_s_built_in_and_the_written_limit(tmp_path, monkeypatch,
                                                                                         capsys):
    """review6 H1's words: a wrong entry value names the primary family's built-in value "or than a family's" written
    limit, as main named its default and the written one"""
    rules = ("language: python\nsize:\n  overrides:\n    - pattern: '**'\n      warn_function_lines: abc\n"
             "languages:\n  python:\n    size:\n      max_function_lines: 40\n")
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": rules})
    findings, _ = _rules_check(root, monkeypatch, capsys)
    assert _refused(findings, _refusal("warn_function_lines", limit("python", FUNCTION),
                                       "size.overrides[1].warn_function_lines",
                                       " or than a family's max_function_lines (40)")), findings


@pytest.mark.parametrize("rules, words", [
    ("size:\n  warn_file_lines: 5000\n", "size.warn_file_lines should be a positive integer less than max_file_lines"),
    ("size:\n  overrides:\n    - pattern: 'src/**'\n      warn_file_lines: 5000\n",
     "size.overrides item 1 ('src/**'): warn_file_lines should be a positive integer less than max_file_lines"),
])
def test_a_valid_value_the_judgement_drops_is_said_when_the_load_fails(tmp_path, monkeypatch, caplog, rules, words):
    """review6 L2: a load that raises after the normalizing still says the words of a valid value the judgement would
    drop, shared and of an entry, as main said them before the raise"""
    from headrace import config as config_module
    from headrace.config import ConfigManager

    def broken(*args, **kwargs):
        raise RuntimeError("stopped")

    monkeypatch.setattr(config_module, "normalize_languages_section", broken)
    root = _write(tmp_path, {**_PY, ".headrace/rules.yaml": rules})
    with pytest.raises(RuntimeError):
        ConfigManager(str(root)).config
    assert any(words in record.getMessage() for record in caplog.records)
