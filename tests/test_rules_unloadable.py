"""A rules file that exists and cannot be loaded as a whole lets no file pass (the designer's answer 1.3 B of
2026-11-29, stream rules-unloadable): no permission to read it, a symbolic link that leads nowhere or to itself, not
valid YAML, not a mapping, too large. Every check result carries one error-level finding that names the rules file and
the reason, a finding no rule makes; `check` exits 1. A wrong value inside a readable file keeps its per-key fallback,
and `rules check` is unchanged."""
import errno
import json
import os
import sys

import pytest

from headrace.cli import main

RULES = "size:\n  max_file_lines: 400\n"
CAUSES = ("permission", "dangling", "self_link", "invalid_yaml", "not_mapping", "too_large")
# The same path's other causes (the lead's Q4): a loop of two links, a directory or a pipe named as the rules file, a
# file that is not UTF-8
MORE_CAUSES = ("loop2", "directory", "pipe", "not_utf8")
# The reason each cause gives today in the warning of `check` and the error of `rules check`
REASONS = {"permission": os.strerror(errno.EACCES), "dangling": os.strerror(errno.ENOENT),
           "self_link": os.strerror(errno.ELOOP), "invalid_yaml": "while parsing a flow node",
           "not_mapping": "top level should be a mapping", "too_large": "file exceeds 1048576 bytes",
           "loop2": os.strerror(errno.ELOOP), "directory": "not a regular file", "pipe": "not a regular file",
           "not_utf8": "'utf-8' codec can't decode byte 0xff"}
# The first words of the error `rules check` gives for each cause (unchanged by the answer)
RULES_CHECK_ERRORS = {"permission": "error: rules file cannot be read, using the default rules: .headrace/rules.yaml",
                      "dangling": "error: rules file cannot be read, using the default rules: .headrace/rules.yaml",
                      "self_link": "error: rules file cannot be read, using the default rules: .headrace/rules.yaml",
                      "invalid_yaml": "error: rules file cannot be parsed, using the default rules: .headrace/rules.yaml",
                      "not_mapping": "error: rules file top level should be a mapping, using the default rules: "
                                     ".headrace/rules.yaml",
                      "too_large": "error: rules file cannot be read, using the default rules: .headrace/rules.yaml"}

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links and a mode that keeps the owner out (POSIX, not root)")


def _project(tmp_path, cause):
    root = tmp_path / cause
    (root / ".headrace").mkdir(parents=True)
    (root / ".git").mkdir()
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    rules = root / ".headrace" / "rules.yaml"
    if cause == "permission":
        rules.write_text(RULES, encoding="utf-8")
        rules.chmod(0)
    elif cause == "dangling":
        os.symlink("missing.yaml", rules)
    elif cause == "self_link":
        os.symlink("rules.yaml", rules)
    elif cause == "invalid_yaml":
        rules.write_text("size: [\n", encoding="utf-8")
    elif cause == "not_mapping":
        rules.write_text("- a\n- b\n", encoding="utf-8")
    elif cause == "too_large":
        rules.write_text("# " + "x" * (1024 * 1024 + 10) + "\n" + RULES, encoding="utf-8")
    elif cause == "loop2":
        os.symlink("other.yaml", rules)
        os.symlink("rules.yaml", root / ".headrace" / "other.yaml")
    elif cause == "directory":
        rules.mkdir()
    elif cause == "pipe":
        os.mkfifo(rules)
    elif cause == "not_utf8":
        rules.write_bytes(b"size:\n  max_file_lines: 400 \xff\n")
    elif cause == "wrong_value":  # of a key whose fallback checks as much
        rules.write_text("size:\n  max_file_lines: 400\nnaming:\n  ignore: 5\n", encoding="utf-8")
    elif cause == "loosening_value":  # of a key whose fallback could check less (design K1, line A1)
        rules.write_text("size:\n  max_file_lines: lots\n", encoding="utf-8")
    return root


@pytest.fixture
def project(tmp_path):
    made = []

    def make(cause):
        made.append(_project(tmp_path, cause))
        return made[-1]
    yield make
    for root in made:
        rules = root / ".headrace" / "rules.yaml"
        if not rules.is_symlink() and rules.is_file():
            rules.chmod(0o600)


def _cli(root, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    try:
        code = main()
    except SystemExit as stop:
        code = stop.code
    printed = capsys.readouterr()
    return code, printed.out, printed.err


@pytest.mark.parametrize("cause", CAUSES)
def test_check_file_fails_with_one_error_that_names_the_rules_file_and_the_reason(project, monkeypatch, capsys, cause):
    code, out, _ = _cli(project(cause), monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if ".headrace/rules.yaml" in v["message"]]
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100)
    assert len(found) == 1 and found[0]["severity"] == "error", answer["violations"]
    assert REASONS[cause] in found[0]["message"] and "person" in found[0]["message"], found[0]["message"]
    assert "rule_id" not in found[0] and "rule_source" not in found[0], found[0]  # a finding no rule makes


@pytest.mark.parametrize("cause", CAUSES)
def test_check_file_text_exits_1(project, monkeypatch, capsys, cause):
    code, out, _ = _cli(project(cause), monkeypatch, capsys, "check", "app.py")
    assert code == 1 and "Verdict: ❌" in out, out


def test_a_wrong_value_inside_a_readable_rules_file_keeps_its_per_key_fallback(project, monkeypatch, capsys):
    code, out, err = _cli(project("wrong_value"), monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["thresholds"]["source"]) == (0, True, ".headrace/rules.yaml")
    assert "naming.ignore should be a string or a list of strings, ignored" in err
    assert not [v for v in answer["violations"] if v["severity"] == "error"], answer["violations"]


def test_a_wrong_value_that_would_loosen_the_gate_makes_the_rules_file_cannot_be_loaded(project, monkeypatch, capsys):
    """Design K1, line A1: the file fails as one that cannot be parsed does, with the key's place and line"""
    code, out, err = _cli(project("loosening_value"), monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["go_ahead"], answer["thresholds"]["source"], len(found)) == (1, False, "built-in defaults", 1)
    assert found[0]["message"].startswith("the rules file .headrace/rules.yaml cannot be loaded (size.max_file_lines "
                                          "at line 2 is 'lots'; a right value is "), found[0]["message"]
    assert "rules file cannot be loaded, a mistake in it would loosen the gate: " in err


@pytest.mark.parametrize("cause", CAUSES)
def test_rules_check_is_unchanged(project, monkeypatch, capsys, cause):
    code, out, _ = _cli(project(cause), monkeypatch, capsys, "rules", "check")
    errors = [line for line in out.splitlines() if line.startswith("error: rules file")]
    assert code == 1 and errors and errors[0].startswith(RULES_CHECK_ERRORS[cause]), out
    assert REASONS[cause] in errors[0], errors[0]


@pytest.mark.parametrize("cause", MORE_CAUSES)
def test_the_same_path_s_other_causes_fail_alike(project, monkeypatch, capsys, cause):
    code, out, _ = _cli(project(cause), monkeypatch, capsys, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    found = [v for v in answer["violations"] if v["type"] == "rules_file"]
    assert (code, answer["go_ahead"], answer["risk_score"], len(found)) == (1, False, 100, 1), answer["violations"]
    assert REASONS[cause] in found[0]["message"], found[0]["message"]


def _named_file(root, text):
    (root / "custom.yaml").write_text(text, encoding="utf-8")
    return "custom.yaml"


def test_a_file_config_names_that_cannot_be_loaded_fails_and_is_named(project, monkeypatch, capsys):
    root = project("wrong_value")  # the project's own file loads: the named one decides
    named = _named_file(root, "- a\n")
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json", "--config", named)
    found = [v for v in json.loads(out)["violations"] if v["type"] == "rules_file"]
    assert code == 1 and len(found) == 1, out
    assert found[0]["message"].startswith("the rules file custom.yaml cannot be loaded (top level should be a "
                                          "mapping)"), found[0]["message"]


def test_a_file_outside_the_project_is_named_as_given(project, monkeypatch, capsys, tmp_path):
    root = project("wrong_value")
    outside = tmp_path / "outside.yaml"
    outside.write_text("- a\n", encoding="utf-8")
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json", "--config", str(outside))
    found = [v for v in json.loads(out)["violations"] if v["type"] == "rules_file"]
    assert code == 1 and found[0]["message"].startswith(f"the rules file {outside} cannot be loaded"), out


def test_an_empty_rules_file_loads_as_today(project, monkeypatch, capsys):
    root = project("wrong_value")
    (root / ".headrace" / "rules.yaml").write_text("", encoding="utf-8")
    code, out, _ = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    assert code == 0 and not [v for v in json.loads(out)["violations"] if v["type"] == "rules_file"], out
