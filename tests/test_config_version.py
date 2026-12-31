"""The version key of the rules file (the designer's consolidated reply of 2026-11-24, Q7 a and c): the integer
version of the file's format, a key of the shared rules file only. Missing, it is read as 1, silently; a version newer
than the program knows is a warning, and the file is read as the newest version known, the keys that version does not
know reported as unknown keys are; a value that is no positive integer is an error, and the file is read as the
current version. It never stops a check: in every entry point that reads the rules file the check runs, with the
rules of the file, and its result is the one without the key, the message apart, in the place each entry point gives
the rules file's problems (rules check's findings; the log, standard error, elsewhere)."""
import json
import sys

import pytest

from headrace import Headrace, mcp_sections, mcp_server
from headrace.config_keys import FORMAT_VERSION, RULES_FILE, SHARED, children, row
from headrace.tools import get_all_tools

RULES = "size:\n  max_file_lines: 2\n"  # a rule the check must still apply: app.py has three lines
APP = "A = 1\nB = 2\nC = 3\n"
NEWER = ("rules file .headrace/rules.yaml: version 2 is newer than the newest format of the rules file this Headrace "
         "reads (1); the file is read as version 1, and a key it does not know has no effect (headrace rules check names "
         "each)")
WRONG = ("rules file .headrace/rules.yaml: version should be a positive integer, the version of the format of the rules "
         "file; the file is read as version 1")
# (the version as written, the message: None for none)
READINGS = [(None, None), ("1", None), ("2", NEWER), ("'2'", WRONG), ("1.5", WRONG), ("true", WRONG), ("0", WRONG),
            ("-1", WRONG), ("null", WRONG), ("[1]", WRONG)]
IDS = ["missing", "one", "newer", "string", "float", "bool", "zero", "negative", "null", "list"]


def _project(root, version):
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "app.py").write_text(APP, encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    head = "" if version is None else f"version: {version}\n"
    (root / ".headrace" / "rules.yaml").write_text(head + RULES, encoding="utf-8")
    return root


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    capsys.readouterr()
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _logged(err, message):
    """Whether the log (standard error) holds the message once, the rules file named as the loader opened it"""
    lines = [line for line in err.splitlines() if "version" in line]
    if message is None:
        return lines == []
    lead, tail = "[headrace] WARNING: rules file ", message.split(": ", 1)[1]
    return len(lines) == 1 and lines[0].startswith(lead) and lines[0].endswith(f"/.headrace/rules.yaml: {tail}")


# ---------- the key table ----------

def test_the_row_of_version_is_a_key_of_the_shared_rules_file_only():
    key = row("version")
    assert (key.kind, key.default, key.scope, key.files) == ("positive int", 1, SHARED, (RULES_FILE,))
    assert key.doc == "The format version (`version`)"
    assert "version" in children("") and FORMAT_VERSION == 1


# ---------- rules check ----------

@pytest.mark.parametrize("version,message", READINGS, ids=IDS)
def test_rules_check_reports_each_reading(version, message, tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, version)
    code, out, _ = _cli(root, monkeypatch, capsys, "rules", "check", "--format", "json")
    findings = [f for f in json.loads(out) if "version" in f["message"] and not f["message"].startswith("Headrace ")]
    expected = [] if message is None else [{"level": "warning" if message == NEWER else "error", "message": message,
                                            "file": ".headrace/rules.yaml"}]
    assert findings == expected
    assert code == (1 if message == WRONG else 0)


def test_a_newer_version_s_unknown_keys_are_reported_as_unknown_keys(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, "2")
    with open(root / ".headrace" / "rules.yaml", "a", encoding="utf-8") as f:
        f.write("reviews:\n  enabled: true\nsize_extra: 3\n")
    _, out, _ = _cli(root, monkeypatch, capsys, "rules", "check", "--format", "json")
    findings = json.loads(out)
    assert {"level": "warning", "message": NEWER, "file": ".headrace/rules.yaml"} in findings
    for key in ("reviews", "size_extra"):
        assert {"level": "warning",
                "message": f"unknown top-level key '{key}' in .headrace/rules.yaml has no effect",
                "file": ".headrace/rules.yaml"} in findings


# ---------- the check: the command line, the API, the MCP server ----------

def _note(message: str) -> str:
    """The message as a result's note says it: without the rules file's name, which the result names already"""
    return message.removeprefix("rules file .headrace/rules.yaml: ")


def _without_volatile(result):
    return {key: value for key, value in result.items() if key not in ("timestamp", "duration", "elapsed")}


@pytest.mark.parametrize("version,message", READINGS, ids=IDS)
def test_check_runs_with_the_rules_and_logs_the_message(version, message, tmp_path_factory, monkeypatch, capsys):
    plain = _project(tmp_path_factory.mktemp("plain"), None)
    code0, out0, _ = _cli(plain, monkeypatch, capsys, "check", "app.py", "--format", "json")
    root = _project(tmp_path_factory.mktemp("versioned"), version)
    code, out, err = _cli(root, monkeypatch, capsys, "check", "app.py", "--format", "json")
    assert code == code0
    result = json.loads(out)
    assert result["thresholds"]["max_file_lines"] == 2  # the rules of the file apply, not the built-in defaults
    # the same result, but for the message, said in skipped_checks as well (the designer's answer 1c of 2026-12-07:
    # a setting not read is said in the result; tests/test_not_read_notes.py)
    expected = _without_volatile(json.loads(out0))
    for entry in [expected, *expected.get("files", [])] if message else ():
        entry["skipped_checks"] = [*entry["skipped_checks"], _note(message)]
    assert _without_volatile(result) == expected
    assert _logged(err, message)


@pytest.mark.parametrize("version,message", READINGS, ids=IDS)
def test_the_api_reads_the_file_as_the_version_in_effect(version, message, tmp_path, capsys):
    root = _project(tmp_path, version)
    capsys.readouterr()
    guard = Headrace(str(root))
    result = guard.check_file("app.py")
    assert result.thresholds["max_file_lines"] == 2 and [v.type for v in result.violations][0] == "size"
    assert guard._config_manager.format_version == FORMAT_VERSION
    assert _logged(capsys.readouterr().err, message)


@pytest.mark.parametrize("version,message", READINGS, ids=IDS)
def test_the_mcp_server_answers_as_without_the_key(version, message, tmp_path_factory, capsys):
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_file")
    plain = _project(tmp_path_factory.mktemp("plain"), None)
    expected = mcp_sections.with_rules_note("check_file", mcp_server._guard_at(str(plain)),
                                            tool.execute(mcp_server._guard_at(str(plain)), {"file_path": "app.py"}))
    root = _project(tmp_path_factory.mktemp("versioned"), version)
    capsys.readouterr()
    guard = mcp_server._guard_at(str(root))
    answer = mcp_sections.with_rules_note("check_file", guard, tool.execute(guard, {"file_path": "app.py"}))
    assert "rules_file_note" not in answer and answer["thresholds"]["max_file_lines"] == 2
    expected = _without_volatile(expected)  # but for the message, said in skipped_checks (as the check above)
    if message:
        expected["skipped_checks"] = [*expected["skipped_checks"], _note(message)]
        expected["skipped_checks_count"] += 1  # the MCP answer counts its notes (design K6, C2c)
    assert _without_volatile(answer) == expected
    assert _logged(capsys.readouterr().err, message)


def test_without_a_rules_file_the_version_is_the_first(tmp_path):
    from headrace.config import ConfigManager
    (tmp_path / "app.py").write_text(APP, encoding="utf-8")
    manager = ConfigManager(tmp_path)
    manager.config
    assert manager.format_version == 1


# ---------- the family rules: a key not allowed there (Q7 a) ----------

@pytest.mark.parametrize("place", ["family file", "languages entry"])
def test_a_version_in_family_rules_is_a_refusal(place, tmp_path, monkeypatch, capsys):
    """A key of the shared rules written in family rules refuses the file that holds it, whatever its value (the
    designer's letter 3 (b) of 2026-12-23, unqualified), version among them (Q7 a had it not read; the lead is told)"""
    root = _project(tmp_path, None)
    if place == "family file":
        (root / ".headrace" / "rules.python.yaml").write_text("version: 1\nsize:\n  max_file_lines: 2\n",
                                                            encoding="utf-8")
    else:
        (root / ".headrace" / "rules.yaml").write_text(RULES + "languages:\n  python:\n    version: 1\n",
                                                     encoding="utf-8")
    code, out, _ = _cli(root, monkeypatch, capsys, "rules", "check", "--format", "json")
    errors = [f["message"] for f in json.loads(out) if f["level"] == "error"]
    place_words = "version at line 1 is 1" if place == "family file" else "languages.python.version at line "
    assert len(errors) == 1 and "rules file cannot be loaded: " in errors[0] and place_words in errors[0], errors
    assert not any("unknown top-level key 'version'" in f["message"] for f in json.loads(out))
    assert code == 1


def test_config_md_quotes_both_messages_as_the_program_words_them():
    """The review's L3: the two messages CONFIG.md quotes in backticks are the program's"""
    from pathlib import Path
    from headrace import config_version
    text = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    lead = "rules file .headrace/rules.yaml: "
    newer = lead + config_version._NEWER.format(version=2, newest=FORMAT_VERSION)
    wrong = lead + config_version._WRONG.format(newest=FORMAT_VERSION)
    assert (newer, wrong) == (NEWER, WRONG)
    assert f"`{newer}`" in text and f"`{wrong}`" in text
