"""The designer's answer A5 (design 0.3.3, 9.5 and 9.6c): every project-level output shows the shared values, also
when the primary family's rules set a limit of their own: the thresholds of check <directory> (with source alone),
Headrace.thresholds, the size line of the MCP instructions, the trend snapshot and the limits a baseline records. The
primary family then appears in by_family and in the text lines like any other family."""
import json

from _size_limits import CLASS, limit
from headrace import Headrace
from headrace.config_family import BY_FAMILY
from headrace.mcp_server import server_instructions
from test_rules_per_language_baseline import _cli
from test_rules_per_language_sources import _guard

# Python is the primary family (the first language given) and sets limits of its own; where the shared rules write
# none, the project-level outputs show the primary family's built-in value (design A)
PY_FILE, PY_CLASS = limit("python"), limit("python", CLASS)
PRIMARY_LIMITS = {"size": {"max_function_lines": 50},
                  "languages": {"python": {"size": {"max_file_lines": 300, "max_function_lines": 30}},
                                "go": {"size": {"max_file_lines": 400}}}}


def test_a_directory_shows_the_shared_values_and_the_primary_family_in_by_family(tmp_path, monkeypatch, capsys):
    _guard(tmp_path, PRIMARY_LIMITS)
    thresholds = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline", "--format",
                                 "json"))["thresholds"]
    assert (thresholds["max_file_lines"], thresholds["max_function_lines"]) == (PY_FILE, 50)
    assert thresholds["source"] == ".headrace/rules.yaml" and "sources" not in thresholds
    assert (thresholds[BY_FAMILY]["python"]["max_file_lines"], thresholds[BY_FAMILY]["python"]["max_function_lines"]) \
        == (300, 30)
    lines = [line for line in _cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline").splitlines()
             if not line.startswith("Analysis:")]  # step 5b's line without tree-sitter (test_core_analysis_mode.py)
    assert lines[-4].startswith(f"Thresholds: file {PY_FILE} lines, function 50 lines, class {PY_CLASS} methods, range "
                                "10 % (")
    assert lines[-3].startswith(f"Thresholds of python: file 300 lines, function 30 lines, class {PY_CLASS} methods, "
                                "range 10 % (")
    # js: its built-in values differ from the project's (design A, ruling 13)
    assert lines[-2].startswith(f"Thresholds of js = JavaScript + TypeScript: file {limit('js')} lines, function 50 "
                                "lines")
    assert lines[-1].startswith("Thresholds of go: file 400 lines, function 50 lines")


def test_the_other_project_level_outputs_show_the_shared_values(tmp_path, monkeypatch, capsys):
    guard = _guard(tmp_path, PRIMARY_LIMITS)
    assert (guard.thresholds["max_file_lines"], guard.thresholds["max_function_lines"]) == (PY_FILE, 50)
    # the size line gives the primary family's limits in effect, its family rules included (the lead's ruling 1 after
    # the second look at design A), named as python's since the families read have other limits (M1); the languages
    # whose methods per class is off are not named (the designer's 11f)
    assert (f"Size limits (python): 300 lines per file, 30 lines per function, {PY_CLASS} methods per class; up to 10 % "
            "over a limit is an info finding.") in server_instructions(
        Headrace(str(tmp_path), language="python,go,javascript"))
    guard.scan_project()
    history = (tmp_path / ".headrace" / "cache" / "history.jsonl").read_text(encoding="utf-8").splitlines()
    snapshot = json.loads(history[-1])
    assert (snapshot["max_file_lines"], snapshot["max_function_lines"]) == (PY_FILE, 50)
    _cli(tmp_path, monkeypatch, capsys, "baseline")
    recorded = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["thresholds"]
    assert (recorded["max_file_lines"], recorded["max_function_lines"]) == (PY_FILE, 50)
    assert recorded[BY_FAMILY]["python"]["max_file_lines"] == 300


def test_a_family_s_entry_and_line_hold_only_the_limits_with_an_effect_for_it(tmp_path, monkeypatch, capsys):
    """The designer's answer E-f: read from the key table's column of the families a key has an effect for (Go's
    entry has no max_class_methods); the per-file thresholds stay as they are"""
    from headrace.cli_check_output import family_lines
    from headrace.config_keys import THRESHOLD_KEYS, row
    guard = _guard(tmp_path, PRIMARY_LIMITS)
    entries = guard.directory_thresholds()[BY_FAMILY]
    for name, entry in entries.items():
        assert [key for key in entry if key != "sources"] == [  # max_nesting only where a limit is in effect
            key for key in THRESHOLD_KEYS if name in row(f"size.{key}").families and key != "max_nesting"], name
    assert "max_class_methods" not in entries["go"] and "max_class_methods" in entries["python"]
    lines = family_lines({BY_FAMILY: entries})
    assert "class" not in lines[-1] and f"class {PY_CLASS} methods" in lines[0]
    assert "max_class_methods" in guard.check_file("internal/svc/svc.go").thresholds
    _cli(tmp_path, monkeypatch, capsys, "baseline")
    recorded = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["thresholds"]
    assert "max_class_methods" not in recorded[BY_FAMILY].get("go", {})


def test_every_value_of_a_family_s_entry_has_the_source_a_file_of_the_family_reports(tmp_path):
    """The designer's answer G2: sources lists every value of the entry, as thresholds.sources of a file of that
    family (not under an override) gives it; the project's source stays one string"""
    rules = {**PRIMARY_LIMITS, "size": {**PRIMARY_LIMITS["size"], "warn_file_lines": 200,
                                        "overrides": [{"pattern": "internal/gen/**", "max_function_lines": 100}]}}
    guard = _guard(tmp_path, rules)
    entries = guard.directory_thresholds()[BY_FAMILY]
    files = {"python": "src/core.py", "go": "internal/svc/svc.go"}  # the families whose rules set a limit
    assert set(entries) == set(files) | {"js"}  # js: its built-in limits differ (design A), no file sources of its own
    for family, entry in ((family, entries[family]) for family in files):
        file_sources = guard.check_file(files[family]).thresholds["sources"]
        assert set(entry["sources"]) == {key for key in entry if key != "sources"}, family
        assert all(entry["sources"][key] == file_sources[key] for key in entry["sources"]), family
    assert entries["go"]["sources"]["max_function_lines"] == ".headrace/rules.yaml"
    assert entries["go"]["sources"]["warn_function_lines"] == "built-in defaults"
    assert guard.directory_thresholds()["source"] == ".headrace/rules.yaml"


def test_a_written_limit_counts_as_set_and_an_invalid_one_is_a_refusal(tmp_path, monkeypatch, capsys):
    """The designer's answer G5 gave an invalid value and its correction the same shape of output; an invalid limit
    could check less, so it is a refusal now (design K1, line A1): the rules file is not used, the PHP file fails with
    its finding, and rules check names the key's place; the correction counts as set"""
    from test_rules_per_language_baseline import _rules_check
    (tmp_path / "php").mkdir()
    (tmp_path / "php" / "a.php").write_text("<?php\nfunction f() { return 1; }\n", encoding="utf-8")
    shapes = []
    for value in (0, 80):
        rules = {"language": ["python", "php"], "languages": {"php": {"size": {"max_function_lines": value}}}}
        _guard(tmp_path, rules)
        if value == 0:
            answer = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", "php/a.php", "--format", "json"))
            assert [v for v in answer["violations"] if v["type"] == "rules_file"] and not answer["go_ahead"]
            assert answer["thresholds"]["source"] == "built-in defaults"
            assert [m for m in _rules_check(tmp_path, "error") if "a mistake in it would loosen the gate" in m
                    and "(languages.php.size.max_function_lines at line " in m]
            continue
        directory = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline", "--format",
                                    "json"))["thresholds"]
        one = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", "php/a.php", "--format", "json"))["thresholds"]
        lines = [line for line in _cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline").splitlines()
                 if line.startswith("Thresholds of")]
        shapes.append((sorted(directory[BY_FAMILY]), sorted(directory[BY_FAMILY]["php"]), sorted(one["sources"]),
                       len(lines)))
        assert directory[BY_FAMILY]["php"]["sources"]["max_function_lines"] == ".headrace/rules.yaml: languages.php"
    assert len(shapes) == 1 and shapes[0][3] == 2  # php's line and js's (its built-in limits, design A)


# ---------- After the independent check of round 3 ----------

def test_a_family_read_without_being_a_project_language_has_its_entry_line_and_baseline_record(
        tmp_path, monkeypatch, capsys):
    """Finding 1 (answers C8 and G6): Python and JS/TS files are always checked, so in a Go project their family's
    limits are read like any other: the entry, the line, the baseline's record, and its note when they change"""
    from test_rules_per_language_baseline import _rules_check, _write_rules
    rules = {"language": ["go"], "languages": {"python": {"size": {"max_file_lines": 10}},
                                               "js": {"size": {"max_function_lines": 3}},
                                               "go": {"size": {"max_file_lines": 400}}}}
    _guard(tmp_path, rules)
    thresholds = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline", "--format",
                                 "json"))["thresholds"]
    assert list(thresholds[BY_FAMILY]) == ["python", "js", "go"]
    lines = [line for line in _cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline").splitlines()
             if line.startswith("Thresholds of")]
    assert [line.split(":")[0] for line in lines] == [
        "Thresholds of python", "Thresholds of js = JavaScript + TypeScript", "Thresholds of go"]
    _cli(tmp_path, monkeypatch, capsys, "baseline")
    recorded = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["thresholds"]
    assert list(recorded[BY_FAMILY]) == ["python", "js", "go"]
    assert not [m for m in _rules_check(tmp_path, "warning") if "other size limits" in m]
    _write_rules(tmp_path, {**rules, "languages": {**rules["languages"],
                                                   "python": {"size": {"max_file_lines": 300}}}})
    assert [m for m in _rules_check(tmp_path, "warning") if "other size limits" in m] == [
        "the baseline was taken under other size limits of the family python; headrace baseline --force takes a new "
        "one"]


def test_a_project_language_without_a_file_is_unused_and_has_no_entry_and_no_line(tmp_path, monkeypatch, capsys):
    """Finding 8 (G6): the same function from the other side: a family with no file in the project is not read"""
    from test_rules_per_language_baseline import _rules_check
    rules = {"language": ["python", "go", "swift"], "languages": {"swift": {"size": {"max_file_lines": 400}},
                                                                  "go": {"size": {"max_file_lines": 300}}}}
    _guard(tmp_path, rules)
    thresholds = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline", "--format",
                                 "json"))["thresholds"]
    assert list(thresholds[BY_FAMILY]) == ["js", "go"]  # js: its built-in limits differ (design A); no swift
    assert not [line for line in _cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline").splitlines()
                if line.startswith("Thresholds of swift")]
    assert "languages.swift: no scanned source file belongs to the family swift, its rules are unused" in \
        _rules_check(tmp_path, "info")


def test_a_limit_written_with_no_value_is_a_refusal(tmp_path, monkeypatch, capsys):
    """Finding 2 (G5: the key is present) gave null the shape of a valid value, with the fallback and its source; null
    is no limit, which could check less: a refusal (design K1, line A1), the rules file is not used"""
    from test_rules_per_language_baseline import _rules_check
    (tmp_path / "php").mkdir()
    (tmp_path / "php" / "a.php").write_text("<?php\nfunction f() { return 1; }\n", encoding="utf-8")
    shapes = []
    for value in ("null", "80"):
        _guard(tmp_path, None)
        (tmp_path / ".headrace" / "rules.yaml").write_text(
            f"language: [python, php]\nlanguages:\n  php:\n    size: {{max_function_lines: {value}}}\n",
            encoding="utf-8")
        directory = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", ".", "--no-baseline", "--format",
                                    "json"))["thresholds"]
        one = json.loads(_cli(tmp_path, monkeypatch, capsys, "check", "php/a.php", "--format", "json"))["thresholds"]
        shapes.append((sorted(directory.get(BY_FAMILY) or {}), sorted(one.get("sources") or {})))
        if value == "null":
            assert one["source"] == "built-in defaults" and not one.get("sources")
            assert any(m.startswith("rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/"
                                    "rules.yaml (languages.php.size.max_function_lines at line 4 is null (or missing)")
                       for m in _rules_check(tmp_path, "error"))
    assert shapes[1][0] == ["js", "php"] and shapes[1][1]  # js: its built-in limits differ (design A)
