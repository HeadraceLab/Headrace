"""The lead's ruling H1 on the review of stream q31 (2026-11-29), which replaces the design's F5 and the reach with
scan.detect_by_files true: the key adds project languages; it does not change which files the shared rules reach,
except to give a reach to a project whose primary language has no file. The property: every file checked with the
key off is checked with the key on with the same findings. Each test names the mutant it kills."""
import json
import sys

import pytest

from headrace import Headrace, cli
from headrace.cli_rules import lint_rules
from test_cli_init_families import _write

ON = "scan:\n  detect_by_files: true\n"
SNAKE = "naming:\n  functions: snake_case\n"
CAMEL = "naming:\n  functions: camelCase\n"
GO_SUB = {"svc/go.mod": "module m\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc myFunc() {}\n"}
# The reviewer's projects (q31-review.md, H1) and more of the same shape
MIXED = {
    "m1": ({"app/a.py": "def my_func():\n    return 1\n", "app/b.py": "def my_other():\n    return 2\n",
            **{f"cmd/c{i}.go": f"package main\n\nfunc Run{i}() {{}}\n" for i in range(3)}}, CAMEL),
    "m2": ({"pyproject.toml": "[project]\nname = 'x'\n", **GO_SUB, "lib/x.rs": "pub fn my_fn() {}\n"}, SNAKE),
    "m3": ({"a.R": "my_fun <- function() 1\n", "b.R": "other_fun <- function() 2\n",
            **{f"pkg/x/y/p{i}.py": f"def fun_{i}():\n    return {i}\n" for i in range(3)}}, CAMEL),
    "m6": ({**{f"src/s{i}.js": f"function load{i}() {{ return {i}; }}\n" for i in range(3)},
            "tools/x.py": "def my_func():\n    return 1\n"}, CAMEL),
    "py-marker-go-stray": ({"pyproject.toml": "", "app/a.py": "def loadItems():\n    return 1\n",
                            "tools/gen.go": "package main\n\nfunc gen_x() {}\n"}, SNAKE),
    "js-marker-rust-stray": ({"package.json": "{}\n", "src/a.js": "function load_items() { return 1; }\n",
                              "native/x.rs": "pub fn loadX() {}\n", "native/y.cpp": "int load_y() { return 1; }\n"},
                             SNAKE),
}


def _check(monkeypatch, capsys, root):
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json", "--no-baseline"])
    monkeypatch.chdir(root)
    capsys.readouterr()
    cli.main()
    result = json.loads(capsys.readouterr().out)
    found = {entry["file"]: [] for entry in result["files"]}
    for violation in result["violations"]:
        found.setdefault(violation["file"], []).append((violation["type"], violation["severity"],
                                                        violation["message"], violation["line"]))
    return {file: sorted(items) for file, items in found.items()}


@pytest.mark.parametrize("name", sorted(MIXED))
def test_the_key_adds_files_and_changes_no_finding_of_a_file_checked_without_it(tmp_path, monkeypatch, capsys, name):
    """Mutants: the primary taken from the files beside a primary that has files (m1, m6, m3); the reach computed over
    the families the key added (m2)"""
    files, rules = MIXED[name]
    off = _check(monkeypatch, capsys, _write(tmp_path / "off", files, {".headrace/rules.yaml": rules}))
    on = _check(monkeypatch, capsys, _write(tmp_path / "on", files, {".headrace/rules.yaml": rules + ON}))
    assert {file: on.get(file) for file in off} == off


def test_m2_keeps_the_reach_on_go(tmp_path):
    root = _write(tmp_path / "p", MIXED["m2"][0], {".headrace/rules.yaml": SNAKE + ON})
    guard = Headrace(str(root))
    assert guard.languages == ("python", "go", "rust") and guard.reach_language == "go"
    assert guard.language_marks == {"python": "named", "go": "named", "rust": "detected"}


@pytest.mark.parametrize("name, primary, marks", [
    ("m1", "python", {"python": "detected", "go": "detected"}),
    ("m6", "python", {"python": "detected"}),
    ("m3", "r", {"r": "detected"}),
])
def test_a_primary_with_files_stays(tmp_path, name, primary, marks):
    root = _write(tmp_path / "p", MIXED[name][0], {".headrace/rules.yaml": MIXED[name][1] + ON})
    guard = Headrace(str(root))
    assert guard.language == primary and guard.language_marks == marks


REACH_LINE = ("the primary language python has no source file: shared naming reaches go, by its own files (1 file; "
              "scan.detect_by_files); name the language in language to fix it")


def test_a_marked_primary_without_files_gets_its_reach_from_the_files(tmp_path):
    """pyproject.toml without a .py file and one stray Go file: with the key off the shared naming reaches no file;
    with it on it reaches the Go file, and rules check says so. Mutant: no reach from the files; no line"""
    files = {"pyproject.toml": "", "tools/gen.go": "package main\n\nfunc genX() {}\n"}
    root = _write(tmp_path / "p", files, {".headrace/rules.yaml": SNAKE + ON})
    guard = Headrace(str(root))
    assert guard.language == "python" and guard.reach_language == "go"
    assert [v.message for v in guard.check_file("tools/gen.go").violations if v.type == "naming"] == [
        "function name 'genX' does not follow the naming convention"]
    assert REACH_LINE in [f["message"] for f in lint_rules(root)]
    off = _write(tmp_path / "q", files, {".headrace/rules.yaml": SNAKE})
    assert Headrace(str(off)).reach_language == "python"
