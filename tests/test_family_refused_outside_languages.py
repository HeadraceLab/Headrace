"""A family file of Python or JavaScript/TypeScript that cannot be loaded blocks the files of its family in every
project, whatever its languages: those families' files are checked in every project (config_family.families_checked,
which checkers.base.language_for_path follows), so their rules file is read for them (finding k1a1-20 of the look at
line A1: in a project of `language: go` a refused rules.python.yaml lost all its rules and a Python file passed with no
word; for a file that cannot be parsed it was main's own hole)."""

import json
from pathlib import Path

import pytest

from conformance.entry_calls import cli, git_staged, tool

WORDS = "the rules file .headrace/rules.python.yaml cannot be loaded ("
# a refused file (a wrong value of a key that loosens) and a file that cannot be parsed
FAMILY_FILES = {"refused": "size:\n  max_function_lines: 5\n  severity: loud\n",
                "unparsed": "size:\n  max_function_lines: [5\n"}
GEN = "def gen():\n" + "".join(f"    x{n} = {n}\n" for n in range(30)) + "    return 0\n"


def _project(root: Path, language: str, family_file: str) -> Path:
    (root / ".headrace").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(f"language: {language}\n", encoding="utf-8")
    (root / ".headrace" / "rules.python.yaml").write_text(FAMILY_FILES[family_file], encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    (root / "tools" / "gen.py").write_text(GEN, encoding="utf-8")
    return root


def _found(violations, file=None):
    return [v for v in violations if v["type"] == "rules_file" and (file is None or v.get("file") in (None, file))]


@pytest.mark.parametrize("family_file", sorted(FAMILY_FILES))
@pytest.mark.parametrize("language", ("go", "python"))
def test_check_of_the_file_carries_the_finding(tmp_path, language, family_file):
    code, out = cli(_project(tmp_path, language, family_file), "check", "tools/gen.py", "--format", "json")
    answer = json.loads(out)
    found = _found(answer["violations"])
    assert (code, answer["go_ahead"], answer["risk_score"], len(found)) == (1, False, 100, 1), answer
    assert found[0]["message"].startswith(WORDS), found[0]


@pytest.mark.parametrize("family_file", sorted(FAMILY_FILES))
def test_check_of_the_project_fails_the_python_file_only(tmp_path, family_file):
    code, out = cli(_project(tmp_path, "go", family_file), "check", ".", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), answer["summary"]
    assert [v["file"] for v in _found(answer["violations"])] == ["tools/gen.py"], answer["violations"]
    assert {entry["file"]: entry["go_ahead"] for entry in answer["files"]} == {"main.go": True,
                                                                                "tools/gen.py": False}, answer["files"]


@pytest.mark.parametrize("family_file", sorted(FAMILY_FILES))
def test_the_hook_refuses_the_python_file(tmp_path, family_file):
    root = _project(tmp_path, "go", family_file)
    git_staged(root, "tools/gen.py")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and WORDS in out, out


@pytest.mark.parametrize("family_file", sorted(FAMILY_FILES))
def test_an_mcp_tool_carries_the_finding_and_the_note(tmp_path, family_file):
    root = _project(tmp_path, "go", family_file)
    answer = tool(root, "pre_flight_check", {"file_path": "tools/new.py", "code": GEN})
    found = _found(answer["violations"])
    assert (answer["go_ahead"], len(found)) == (False, 1) and found[0]["message"].startswith(WORDS), answer
    data = tool(root, "check_naming", {"code": "def other():\n    return 2\n", "file_path": "tools/new.py"})
    assert [note for note in data.get("notes", []) if note.startswith(WORDS)], data
    go = tool(root, "pre_flight_check", {"file_path": "new.go", "code": "package main\n\nfunc other() {}\n"})
    assert (go["go_ahead"], _found(go["violations"])) == (True, []), go


# The JS/TS family alike (the join of part A with part A2: on A2's own branch a refused rules.js.yaml gave a .ts file
# no rules_file finding): a project of `language: go`, a refused rules.js.yaml, a .js and a .ts file
JS_WORDS = "the rules file .headrace/rules.js.yaml cannot be loaded ("
JS_FILES = {"web/a.js": "export function a() {\n  return 1;\n}\n",
            "web/b.ts": "export function b(): number {\n  return 2;\n}\n"}


def _js_project(root: Path) -> Path:
    (root / ".headrace").mkdir(parents=True)
    (root / "web").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("language: go\n", encoding="utf-8")
    (root / ".headrace" / "rules.js.yaml").write_text(FAMILY_FILES["refused"], encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    for name, text in JS_FILES.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("name", sorted(JS_FILES))
def test_a_refused_js_family_file_blocks_js_and_ts_files_in_a_go_project(tmp_path, name):
    root = _js_project(tmp_path)
    code, out = cli(root, "check", name, "--format", "json")
    answer = json.loads(out)
    found = _found(answer["violations"])
    assert (code, answer["go_ahead"], answer["risk_score"], len(found)) == (1, False, 100, 1), answer
    assert found[0]["message"].startswith(JS_WORDS), found[0]
    data = tool(root, "check_naming", {"code": JS_FILES[name], "file_path": name.replace("/", "/new_")})
    assert [note for note in data.get("notes", []) if note.startswith(JS_WORDS)], data
