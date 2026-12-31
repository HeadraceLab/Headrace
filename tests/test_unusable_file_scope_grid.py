"""A file no check ran for while a settings file cannot be used (the designer's note on reading 19 of 2026-12-03,
with his rule of 2026-12-01, reading 5): every file Headrace loads as settings (conformance.loaded_files.LOADED_FILES)
x every cause that keeps it from loading (CAUSES) x a file in the scope, an exempt file and a file outside the scope,
of the blocked file's family and of another family x every entry point that answers for one file or for the project.

For the shared rules file and the enforcement file no file passes and every file carries the `rules_file` finding,
exempt and outside the scope included. For a family's file the files of that family in the scope and the exempt ones
carry it and do not pass, while a file outside the scope stays outside (the scope is the shared file's statement, and
the shared file loaded); the files of another family are judged as usual. "As usual" is what the same entry point
answers for the same file while every settings file is readable."""
import json
import os
import subprocess
import sys

import pytest

from conformance.entry_calls import cli, inside, quiet, tool
from conformance.loaded_files import CAUSES, LOADED_FILES, ENFORCEMENT
from headrace import Headrace

pytestmark = pytest.mark.skipif(sys.platform == "win32" or getattr(os, "geteuid", lambda: 1)() == 0,
                                reason="symbolic links, pipes and a mode that keeps the owner out (POSIX, not root)")

SCOPE, EXEMPT = "src/**", "src/gen/**"
RULES = f'language: [python, go]\nscope:\n  - "{SCOPE}"\nexemptions:\n  - pattern: "{EXEMPT}"\n    reason: generated\n'
PYTHON, GO = "def main():\n    return 1\n", "package main\n\nfunc main() {\n\tprintln(1)\n}\n"
CODE = {".py": PYTHON, ".go": GO}
# the places of a file, each with one existing file and one new name per family (the writers' path)
PLACES = {"in the scope": "src", "exempt": "src/gen", "outside the scope": "tools"}
FAMILY_OF = {".py": "python", ".go": "go"}
FILES = {f"{folder}/{stem}{suffix}": suffix for folder in PLACES.values() for stem, suffix in
         (("app", ".py"), ("main", ".go"))}
NEW = {f"{folder}/new{suffix}": suffix for folder in PLACES.values() for suffix in (".py", ".go")}
FILE_ENTRIES = ("cli check <file>", "cli check <dir>", "cli pre-commit", "mcp check_file", "mcp check_project",
                "api check_file")
WRITE_ENTRIES = ("mcp pre_flight_check", "mcp check_new_code", "mcp enforcement_check", "mcp safe_write")
CELLS = [(row, cause) for row in LOADED_FILES for cause in CAUSES]


def _content(row) -> str:
    """The readable content of a row's file in this project: the shared rules with a scope and an exemption, the
    family's and the enforcement file's own"""
    return {"rules": RULES, "enforcement": json.dumps(ENFORCEMENT)}.get(row, LOADED_FILES[row].content)


def make(root, row_name, cause):
    """The project at root with the row's file in the state cause (None: every file readable)"""
    (root / ".headrace").mkdir(parents=True)
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    for rel, suffix in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(CODE[suffix], encoding="utf-8")
    for name, row in LOADED_FILES.items():
        path = root / row.path
        if name == row_name and cause is not None:
            CAUSES[cause].make(path, row._replace(content=_content(name)))
        else:
            path.write_text(_content(name), encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    return root


def place_of(rel: str) -> str:
    return next(place for place, folder in PLACES.items() if rel.rsplit("/", 1)[0] == folder)


def _carries(violations, words, rel=None) -> bool:
    return any(v.get("type") == "rules_file" and v.get("message", "").startswith(words)
               and (rel is None or v.get("file") in (None, rel)) for v in violations or [])


def _entry(answer, rel):
    return next(entry for entry in answer["files"] if entry["file"] == rel)


def readings(root, words: str) -> dict:
    """(entry point, file) -> (passes, carries the finding with words) for every entry point and file"""
    found = {}
    code, out = cli(root, "check", ".", "--format", "json")
    directory = json.loads(out)
    project = tool(root, "check_project", {"path": ".", "detail": "full"})
    for rel in FILES:
        code, out = cli(root, "check", rel, "--format", "json")
        answer = json.loads(out)
        found["cli check <file>", rel] = (answer["go_ahead"], _carries(answer["violations"], words))
        entry = _entry(directory, rel)
        found["cli check <dir>", rel] = (entry["go_ahead"], _carries(directory["violations"], words, rel)
                                         or _carries(entry.get("violations"), words))
        subprocess.run(["git", "-C", str(root), "add", rel], check=True, capture_output=True)
        code, out = cli(root, "pre-commit", "--staged")
        subprocess.run(["git", "-C", str(root), "reset", "-q"], check=True, capture_output=True)
        found["cli pre-commit", rel] = (code == 0, words in out)
        answer = tool(root, "check_file", {"file_path": rel})
        found["mcp check_file", rel] = (answer["go_ahead"], _carries(answer["violations"], words))
        entry = _entry(project, rel)
        found["mcp check_project", rel] = (entry["go_ahead"], _carries(entry.get("violations"), words)
                                           or _carries(project.get("violations"), words, rel))
        with inside(root):
            result = quiet(quiet(Headrace, str(root)).check_file, rel)
        found["api check_file", rel] = (result.go_ahead, any(
            v.type == "rules_file" and v.message.startswith(words) for v in result.violations))
    for rel, suffix in NEW.items():
        code = CODE[suffix]
        for name, key in (("pre_flight_check", "go_ahead"), ("check_new_code", "go_ahead")):
            answer = tool(root, name, {"file_path": rel, "code": code})
            found[f"mcp {name}", rel] = (answer[key], _carries(answer["violations"], words))
        answer = tool(root, "enforcement_check", {"file_path": rel, "content": code})
        found["mcp enforcement_check", rel] = (answer["passed"], _carries(answer["violations"], words))
        answer = tool(root, "safe_write", {"file_path": rel, "content": code})
        written = (root / rel).exists()
        if written:
            (root / rel).unlink()
        found["mcp safe_write", rel] = (answer.get("success") is True and written, words in json.dumps(answer))
    return found


def reached(row_name: str, rel: str) -> bool:
    """Whether the row's finding reaches the file: every file for the shared rules file and the enforcement file; for
    a family's file the files of that family, exempt ones included, and not one outside the scope"""
    row = LOADED_FILES[row_name]
    if row.family is None:
        return True
    return FAMILY_OF["." + rel.rsplit(".", 1)[1]] == row.family and place_of(rel) != "outside the scope"


@pytest.fixture(scope="module")
def usual(tmp_path_factory):
    """The readings of the project with every settings file readable"""
    return readings(make(tmp_path_factory.mktemp("readable"), None, None), "\0")


def restore(root):
    for row in LOADED_FILES.values():
        path = root / row.path
        if not path.is_symlink() and path.is_file():
            path.chmod(0o600)


def mismatches(found: dict, usual: dict, row_name: str) -> list:
    """The cells whose reading is not the expected one: (no pass, the finding) where the finding reaches the file,
    else the usual answer without the finding"""
    wrong = []
    for (entry, rel), reading in sorted(found.items()):
        expected = (False, True) if reached(row_name, rel) else (usual[entry, rel][0], False)
        if reading != expected:
            wrong.append((entry, rel, place_of(rel), reading, expected))
    return wrong


def test_the_grid_reaches_every_entry_point_place_and_family(usual):
    assert {entry for entry, _rel in usual} == set(FILE_ENTRIES + WRITE_ENTRIES)
    assert {(place_of(rel), FAMILY_OF["." + rel.rsplit(".", 1)[1]]) for _entry, rel in usual} == {
        (place, family) for place in PLACES for family in FAMILY_OF.values()}
    assert {row.family for row in LOADED_FILES.values()} == {None, "go"}  # the family row is one of the two here


def test_as_usual_the_files_outside_and_exempt_pass(usual):
    """The readable project: every file passes at every entry point (so that "no pass" below is the state's)"""
    assert [cell for cell, reading in usual.items() if reading != (True, False)] == []


@pytest.mark.parametrize("row_name,cause", CELLS, ids=[f"{row}-{cause}" for row, cause in CELLS])
def test_every_file_place_and_entry_point(tmp_path, usual, row_name, cause):
    root = make(tmp_path / "p", row_name, cause)
    try:
        found = readings(root, LOADED_FILES[row_name].words)
    finally:
        restore(root)
    assert mismatches(found, usual, row_name) == []
