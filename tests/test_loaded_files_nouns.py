"""Each row of the loaded files (config_loaded_files.LOADED_FILES) names its own file by its own noun (the lead's ruling
(d) of 2026-12-03 on IT-1): the finding written when a row's file cannot be loaded says "the <noun> <path>", the noun
the documents use for that file. The enforcement section read from the project's rules file while --config names
another (the row enforcement-section) is "the enforcement section of the rules file .headrace/rules.yaml", in the words
of CONFIG.md ("the `enforcement` section of `.headrace/rules.yaml`"), never "the enforcement file". A new row must name
its noun here: no row can borrow another's."""
import json

import pytest

from conformance.entry_calls import cli
from headrace.config_loaded_files import LOADED, LOADED_FILES

# row -> the noun of its file, as the documents name it (README.md and CONFIG.md, section 1 and section 8)
NOUNS = {"rules": "rules file", "family": "rules file", "enforcement": "enforcement file",
         "enforcement-section": "enforcement section of the rules file"}
RULES = "naming:\n  function: snake_case\n"
UNLOADABLE = "- not a mapping\n"


def _project(root, row):
    """A project whose file of row cannot be loaded (its top level is a list), and the argv that reads it"""
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "lib.py").write_text("def lib_value():\n    return 1\n", encoding="utf-8")
    argv = ("check", "lib.py", "--format", "json")
    if row == "family":
        (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
        return ".headrace/rules.python.yaml", argv
    if row == "enforcement-section":
        (root / "cfg").mkdir()
        (root / "cfg" / "custom.yaml").write_text(RULES, encoding="utf-8")
        return LOADED[row].path, argv + ("--config", "cfg/custom.yaml")
    if row == "enforcement":
        (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    return LOADED[row].path, argv


def test_every_row_names_its_noun_here_and_carries_it():
    assert sorted(NOUNS) == sorted(row.name for row in LOADED_FILES)
    assert {row.name: row.kind for row in LOADED_FILES} == NOUNS


@pytest.mark.parametrize("row", [row.name for row in LOADED_FILES])
def test_the_finding_of_a_row_names_its_own_file_by_its_own_noun(tmp_path, row):
    root = tmp_path / "p"
    path, argv = _project(root, row)
    (root / path).write_text(UNLOADABLE, encoding="utf-8")
    code, out = cli(root, *argv)
    found = [v["message"] for v in json.loads(out)["violations"] if v["type"] == "rules_file"]
    assert code == 1 and len(found) == 1, out
    assert found[0].startswith(f"the {NOUNS[row]} {path} cannot be loaded ("), found


def test_a_session_tries_the_enforcement_section_s_file_again(tmp_path, monkeypatch):
    """An MCP session that could not load the file of the enforcement section (the project's rules file, read for
    that section while HEADRACE_CONFIG names another) tries that file again at each check, as it tries the enforcement
    file, and checks without the finding from the first call after the repair (the review's mutant r-1)"""
    from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload
    root = tmp_path / "p"
    _project(root, "enforcement-section")
    (root / ".headrace" / "rules.yaml").write_text(UNLOADABLE, encoding="utf-8")
    monkeypatch.setenv("HEADRACE_CONFIG", str(root / "cfg" / "custom.yaml"))
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    try:
        client = Client()
        client.send(initialize(roots=False))
        client.recv()
        client.send(INITIALIZED)
        answers = []
        for index in (1, 2):
            client.send(call(index, "check_file", {"file_path": "lib.py"}))
            answers.append(tool_payload(client.recv(timeout=60)))
            (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    finally:
        close_all()
    found = [[v["message"] for v in answer["violations"] if v["type"] == "rules_file"] for answer in answers]
    assert len(found[0]) == 1 and found[0][0].startswith(f"the {NOUNS['enforcement-section']} "), answers[0]
    assert found[1] == [], answers[1]
    assert answers[1].get("notes") == [f"The {NOUNS['enforcement-section']} .headrace/rules.yaml now loads, and this session "
                                       "uses it from now on."], answers[1]
