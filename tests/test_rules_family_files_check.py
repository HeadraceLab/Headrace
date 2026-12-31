"""rules check with family files (step D2 of rules per language; the brief's list, line "rules check"; design 0.3,
section 6 and test 7): the shared file and every family source linted with the same rules; the infos name every
file in use; the lints D1 built for the section hold for a family file as the source, each message naming the file
(ruling F6); none of the findings stops a check"""
import json
import re
import sys

import yaml

from _size_limits import recorded as family_record
from headrace.cli_rules import lint_rules

FILES = {"src/core.py": "def f():\n    return 1\n", "svc/svc.go": "package svc\n\nfunc F() int {\n\treturn 1\n}\n"}
SHARED = {"language": ["python", "go"], "naming": {"ignore": ["legacy_*", "old_*"]},
          "size": {"max_function_lines": 50,
                   "overrides": [{"pattern": "svc/**", "max_function_lines": 30, "reason": "small"}]}}
# (a wrong style, which was here, is a refusal of the file that holds it, the shared file for the section and the
# family file for the file: design K1, line A1)
FAMILY = {
    "go": {"naming": {"ignore": ["x/y", "keep_*"]}, "unused_imports": {"enabled": True},
           "size": {"warn_function_lines": 40, "nope": 1}, "extra": 1},
    "js": {"naming": {"files": "kebab-case"}},
    "jvm": {"size": {"max_file_lines": 90}},
}


def _project(root, shared, family=None):
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(shared, sort_keys=False), encoding="utf-8")
    for name, rules in (family or {}).items():
        (root / ".headrace" / f"rules.{name}.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _as_file(finding: dict) -> dict:
    message = re.sub(r"in the languages\.(\w+)\.(\S+) section of \.headrace/rules\.yaml", r"in the \2 section of .headrace/rules.\1.yaml",
                     finding["message"])
    for family in FAMILY:
        message = (message.replace(f"rules file .headrace/rules.yaml: languages.{family}.",
                                   f"rules file .headrace/rules.{family}.yaml: ")
                   .replace(f"unknown key 'extra' in languages.{family} of .headrace/rules.yaml",
                            f"unknown top-level key 'extra' in .headrace/rules.{family}.yaml")
                   .replace(f"languages.{family}.", f".headrace/rules.{family}.yaml: ")
                   .replace(f"languages.{family}:", f".headrace/rules.{family}.yaml:"))
    # its file: the family file its message now names, else the file of the section's finding (answer 11)
    named = [f".headrace/rules.{family}.yaml" for family in FAMILY if f".headrace/rules.{family}.yaml" in message]
    return {**finding, "message": message, "file": named[0] if named else finding["file"]}


def test_a_family_file_draws_every_finding_the_same_section_draws_naming_the_file(tmp_path):
    section = lint_rules(_project(tmp_path / "section", {**SHARED, "languages": FAMILY}))
    files = lint_rules(_project(tmp_path / "file", SHARED, FAMILY))
    infos = [f"rules file of the family {label}: .headrace/rules.{name}.yaml"
             for name, label in (("js", "js = JavaScript + TypeScript"), ("go", "go"), ("jvm", "jvm = Java + Kotlin"))]
    assert [f["message"] for f in files[:4]] == ["rules file: .headrace/rules.yaml", *infos]
    # the findings, the view per family of step D3 aside (its source strings are those of thresholds.sources, held by
    # tests/test_rules_family_files_sources.py; tests/test_cli_rules_families.py holds the view)
    from test_cli_rules_families import _is_view
    assert [f for f in files[4:] if not _is_view(f["message"])] == [
        _as_file(f) for f in section[1:] if not _is_view(f["message"])]
    messages = "\n".join(f["message"] for f in files)
    for expected in (  # one of each kind, as the file run words it
            ".headrace/rules.go.yaml: unused_imports has no effect for the files of the family go",
            "unknown top-level key 'extra' in .headrace/rules.go.yaml has no effect",
            "unknown key 'nope' in the size section of .headrace/rules.go.yaml has no effect",
            ".headrace/rules.go.yaml: naming.ignore replaces the shared list and drops 'legacy_*', 'old_*' for the "
            "family go",
            ".headrace/rules.go.yaml: naming.ignore pattern 'x/y' contains '/' and never matches a name",
            ".headrace/rules.js.yaml: no scanned source file belongs to the family js = JavaScript + TypeScript, its "
            "rules are unused",
            ".headrace/rules.jvm.yaml: the files of the family jvm = Java + Kotlin are not checked in this project",
            ".headrace/rules.go.yaml: size.warn_function_lines (40) is not below max_function_lines (30) of "
            "size.overrides item 1 ('svc/**')"):
        assert expected in messages, expected


def test_the_infos_name_the_family_files_also_without_a_shared_file(tmp_path):
    root = _project(tmp_path, {}, {"go": {"size": {"max_file_lines": 90}}})
    (root / ".headrace" / "rules.yaml").unlink()
    infos = [f["message"] for f in lint_rules(root) if f["level"] == "info"]
    assert infos[:2] == ["no shared rules file; family files: go; the built-in defaults apply wherever the family "
                         "files set nothing (headrace init creates one)",  # R3-11; Part B 2
                         "rules file of the family go: .headrace/rules.go.yaml"]


def test_a_family_file_that_cannot_be_read_has_no_info_and_an_error(tmp_path):
    root = _project(tmp_path, {}, {"js": {"size": {"max_file_lines": 90}}})
    (root / ".headrace" / "rules.go.yaml").write_text("- 1\n", encoding="utf-8")
    findings = lint_rules(root)
    assert [f["message"] for f in findings if f["message"].startswith("rules file")] == [
        "rules file: .headrace/rules.yaml", "rules file of the family js = JavaScript + TypeScript: .headrace/rules.js.yaml",
        "rules file top level should be a mapping, using the built-in defaults: .headrace/rules.go.yaml"]  # R3-12


def _cli(root, capsys, monkeypatch, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    try:
        code = main()
    except SystemExit as exit_:
        code = exit_.code
    return code, capsys.readouterr().out


def test_none_of_the_new_findings_stops_a_check(tmp_path, capsys, monkeypatch):
    """Test 7 for the files: a conflict, a reserved and an unknown name, unused family rules, an unreadable family
    file; rules check reports them (exit 1 for the errors), check runs to its end and checks every file"""
    root = _project(tmp_path, {"language": ["python", "go"], "languages": {"go": {"size": {"max_file_lines": 1}}}},
                    {"go": {"size": {"max_file_lines": 2}}, "java": {}, "old": {}, "js": {"size": {}}})
    (root / ".headrace" / "rules.rust.yaml").write_text("a: [\n", encoding="utf-8")
    code, out = _cli(root, capsys, monkeypatch, "rules", "check", "--format", "json")
    levels = {f["message"].split(" (")[0]: f["level"] for f in json.loads(out)}
    assert code == 1
    assert levels["rules file .headrace/rules.yaml: languages.go is not read: rules.go.yaml is used"] == "error"
    assert levels["rules file .headrace/rules.java.yaml is reserved, not read"] == "error"
    assert levels["rules file .headrace/rules.old.yaml is not named for a language family, ignored"] == "warning"
    assert levels["rules file cannot be parsed, using the built-in defaults: .headrace/rules.rust.yaml"] == "error"
    code, out = _cli(root, capsys, monkeypatch, "check", ".", "--no-baseline", "--format", "json")
    result = json.loads(out)
    assert "file exceeds 2 lines (5 lines)" in [v["message"] for v in result["violations"] if v["file"] == "svc/svc.go"]
    assert "summary" in result and "1 file passes" not in result["summary"]


def test_the_baseline_records_a_family_file_s_limits_and_rules_check_notes_their_change(tmp_path, capsys,
                                                                                       monkeypatch):
    """As built in D1 for the section (V9), the same for a family file as the source"""
    root = _project(tmp_path, {"language": ["python", "go"]}, {"go": {"size": {"max_file_lines": 400}}})
    _cli(root, capsys, monkeypatch, "baseline")
    recorded = json.loads((root / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["thresholds"]
    assert recorded["by_family"]["go"] == family_record("go", max_file_lines=400)  # over Go's built-ins (A)
    other = "the baseline was taken under other size limits of the family go; headrace baseline --force takes a new one"
    assert other not in [f["message"] for f in lint_rules(root)]
    (root / ".headrace" / "rules.go.yaml").write_text("size: {max_file_lines: 450}\n", encoding="utf-8")
    assert other in [f["message"] for f in lint_rules(root) if f["level"] == "warning"]
    (root / ".headrace" / "rules.go.yaml").unlink()
    assert other in [f["message"] for f in lint_rules(root) if f["level"] == "warning"]
