"""The data tools carry the finding of a rules file that cannot be loaded as a note (the designer's answer 1.3 B, the
lead's Q2 of 2026-11-30, stream rules-unloadable, milestone 6): the nine tools whose answer the rules file shapes give
`notes`, a list of strings holding the finding's message word for word (generate_rules adds it to the notes it always
gives); the key is absent when there is nothing to say, so a project whose rules load sees no change; the other
tools give none."""
import json

import pytest

from conformance.entry_calls import tool

DATA_TOOLS = {
    "check_naming": {"code": "def BadName():\n    return 1\n", "file_path": "new.py"},
    "check_dependency": {"source": "app.py", "target": "lib.py"},
    "suggest_refactoring": {},
    "analyze_architecture": {},
    "dependency_report": {},
    "scan_project": {},
    "visualize_dependencies": {},
    "visualize_cycles": {},
    "generate_rules": {},
}
OTHER_TOOLS = {"explain_violation": {"violation_type": "naming", "message": "x"}, "enforcement_status": {},
               "scan_trend": {}, "sync_status": {}}


def _project(root, rules):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "app.py").write_text("from lib import f\n\n\ndef main():\n    return f()\n", encoding="utf-8")
    (root / "lib.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def broken(tmp_path):
    return _project(tmp_path / "broken", "- a\n")


@pytest.fixture
def loading(tmp_path):
    return _project(tmp_path / "loading", "size:\n  max_file_lines: 400\n")


def _message(root):
    found = [v for v in tool(root, "check_file", {"file_path": "app.py"})["violations"] if v["type"] == "rules_file"]
    return found[0]["message"]


@pytest.mark.parametrize("name", sorted(DATA_TOOLS))
def test_each_data_tool_carries_the_finding_s_words_as_a_note(broken, name):
    answer = tool(broken, name, DATA_TOOLS[name])
    assert answer["notes"][-1] == _message(broken) and list(answer)[-1] == "notes", json.dumps(answer)[:600]
    assert answer["notes"].count(_message(broken)) == 1


@pytest.mark.parametrize("name", sorted(DATA_TOOLS))
def test_a_project_whose_rules_load_sees_no_note(loading, name):
    answer = tool(loading, name, DATA_TOOLS[name])
    if name == "generate_rules":  # its own notes, always given
        assert not [note for note in answer["notes"] if "cannot be loaded" in note], answer["notes"]
    else:
        assert "notes" not in answer, answer


@pytest.mark.parametrize("name", sorted(OTHER_TOOLS))
def test_the_other_tools_give_no_note(broken, name):
    answer = tool(broken, name, OTHER_TOOLS[name])
    assert "notes" not in answer, answer
