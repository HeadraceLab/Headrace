"""Test support for the oracles of the baseline's identities (design "what the baseline takes a finding to be",
section 7): a generated project per language family whose files hold copies of function bodies, the runs of the
gates on it, and the comparisons the oracles make.

A project is a mapping stem -> the functions of the file, each (name, body number): two functions of one body number
have the same body. The same generator writes every language, so a case is stated once and run per family."""
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from headrace import cli
from headrace.guard import Headrace

BASELINE = ".headrace/baseline.json"
RULES = "language: {language}\nduplication:\n  content:\n    severity: warning\n"
# The operators of a body's statements: a body number selects its own sequence, so two numbers never hash alike
_OPERATORS = ("+", "-", "*")


class Family:
    """How one language writes a file of functions: the extension, the head of a file, a function with its statements
    (value and step are its two numbers), and the line that leaves a bracket open"""

    def __init__(self, language: str, extension: str, head: str, start: str, statement: str, end: str,
                 unclosed: str = "void broken( {\n", directory: str = "src"):
        self.language, self.extension, self.head, self.directory = language, extension, head, directory
        self.start, self.statement, self.end, self.unclosed = start, statement, end, unclosed

    def function(self, name: str, body: int) -> str:
        operators = [_OPERATORS[(body + index * (body + 1)) % 3] for index in range(11 + body)]
        lines = [self.statement.format(op=op, n=index + 2) for index, op in enumerate(operators)]
        return self.start.format(name=name) + "".join(lines) + self.end

    def source(self, functions: Sequence[Tuple[str, int]]) -> str:
        return self.head + "\n".join(self.function(name, body) for name, body in functions)

    def path(self, stem: str) -> str:
        return f"{self.directory}/{stem}{self.extension}"


FAMILIES: Dict[str, Family] = {family.language: family for family in (
    Family("python", ".py", "", "def {name}(value, step):\n", "    value = value {op} step * {n}\n",
           "    return value\n", unclosed="def broken(:\n"),
    Family("javascript", ".js", "", "function {name}(value, step) {{\n", "  value = value {op} step * {n};\n",
           "  return value;\n}\n", unclosed="function broken( {\n"),
    Family("go", ".go", "package src\n\n", "func {name}(value int, step int) int {{\n",
           "\tvalue = value {op} step*{n}\n", "\treturn value\n}\n", unclosed="func broken( {\n"),
    Family("java", ".java", "", "class Holder_{name} {{\n  static int {name}(int value, int step) {{\n",
           "    value = value {op} step * {n};\n", "    return value;\n  }\n}\n"),
    Family("kotlin", ".kt", "", "fun {name}(start: Int, step: Int): Int {{\n    var value = start\n",
           "    value = value {op} step * {n}\n", "    return value\n}\n", unclosed="fun broken( {\n"),
    Family("rust", ".rs", "", "pub fn {name}(start: i32, step: i32) -> i32 {{\n    let mut value = start;\n",
           "    value = value {op} step * {n};\n", "    value\n}\n", unclosed="/* unclosed\n"),
    Family("php", ".php", "<?php\n", "function {name}($value, $step) {{\n", "    $value = $value {op} $step * {n};\n",
           "    return $value;\n}\n", unclosed="function broken( {\n"),
    Family("csharp", ".cs", "", "class Holder_{name} {{\n  static int {name}(int value, int step) {{\n",
           "    value = value {op} step * {n};\n", "    return value;\n  }\n}\n"),
    Family("swift", ".swift", "", "func {name}(start: Int, step: Int) -> Int {{\n    var value = start\n",
           "    value = value {op} step * {n}\n", "    return value\n}\n", unclosed="func broken( {\n"),
    Family("cpp", ".cpp", "", "int {name}(int value, int step) {{\n", "    value = value {op} step * {n};\n",
           "    return value;\n}\n"),
    Family("r", ".R", "", "{name} <- function(value, step) {{\n", "    value <- value {op} step * {n}\n",
           "    value\n}\n", unclosed="broken <- function( {\n", directory="R"),
)}
LANGUAGES = sorted(FAMILIES)


def write_project(root: Path, language: str, files: Dict[str, Sequence[Tuple[str, int]]], rules: str = "") -> Path:
    """Write the project: its rules (RULES for the language, then rules) and each file (stem -> functions)"""
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(RULES.format(language=language) + rules, encoding="utf-8")
    for stem, functions in files.items():
        write_file(root, language, stem, functions)
    return root


def write_file(root: Path, language: str, stem: str, functions: Sequence[Tuple[str, int]]) -> str:
    family = FAMILIES[language]
    path = root / family.path(stem)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(family.source(functions), encoding="utf-8")
    return family.path(stem)


def run(monkeypatch, capsys, root: Path, *argv) -> Tuple[int, str, str]:
    """A run of the command line in root: (exit code, standard output, standard error)"""
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def check_json(monkeypatch, capsys, root: Path, target: str = ".", *options) -> Dict:
    return json.loads(run(monkeypatch, capsys, root, "check", "--format", "json", *options, target)[1])


def check_text(monkeypatch, capsys, root: Path, target: str = ".", *options) -> str:
    return run(monkeypatch, capsys, root, "check", *options, target)[1]


def document(root: Path) -> Dict:
    return json.loads((root / BASELINE).read_text(encoding="utf-8"))


def entries(root: Path) -> List[Dict]:
    return document(root)["findings"]


def findings(root: Path, language: str, stem: str) -> List:
    """The findings of a file as the API's check_file gives them (a fresh checker)"""
    return Headrace(str(root)).check_file(FAMILIES[language].path(stem)).violations


def tree_sitter() -> bool:
    from headrace import tree_sitter_parser
    return bool(tree_sitter_parser.TREE_SITTER_AVAILABLE)


def finds_bodies(language: str) -> bool:
    """Whether this environment measures the functions of the language, so that it finds duplicate bodies there
    (Python and R functions are measured without the tree-sitter extra)"""
    return tree_sitter() or language in ("python", "r")


def take_baseline(monkeypatch, capsys, root: Path, *options) -> str:
    code, out, err = run(monkeypatch, capsys, root, "baseline", *options)
    assert code == 0, out + err
    return out


def not_known(answer: Dict) -> List[Tuple[str, str, str]]:
    """(file, type, message) of each finding of a check --format json answer that the baseline does not know"""
    return sorted((v["file"], v["type"], v["message"]) for v in answer["violations"] if v.get("baseline") != "known")


def counts(answer: Dict) -> Dict[str, int]:
    """The baseline counts of an answer: known, new, worsened and fixed"""
    return {key: answer["baseline"][key] for key in ("known", "new", "worsened", "fixed")}


def git_env(monkeypatch, tmp_path: Path) -> None:
    """Git as a test runs it: no configuration of the machine, a fixed author"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def git_repository(monkeypatch, tmp_path: Path, root: Path) -> None:
    """root as a git repository with everything committed"""
    git_env(monkeypatch, tmp_path)
    if not (root / ".git").exists():
        git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "project")


def pre_commit_lines(monkeypatch, capsys, tmp_path: Path, root: Path) -> List[str]:
    """The lines of headrace pre-commit --staged over every file of root"""
    git_env(monkeypatch, tmp_path)
    if not (root / ".git").exists():
        git(root, "init", "-q")
    git(root, "add", "-A")
    return run(monkeypatch, capsys, root, "pre-commit", "--staged")[1].splitlines()


def pre_commit_untagged(monkeypatch, capsys, tmp_path: Path, root: Path) -> List[str]:
    """The finding lines of headrace pre-commit --staged over every file of root that carry no [baseline] tag (the
    findings the hook counts)"""
    lines = pre_commit_lines(monkeypatch, capsys, tmp_path, root)
    return [line.strip() for line in lines if line.startswith("   - ") and "[baseline]" not in line]


def tool_answers(root: Path, language: str, stem: str) -> Tuple[Dict, Dict]:
    """The answers of the MCP tools check_file and check_new_code for the file as it is on disk"""
    from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool
    rel = FAMILIES[language].path(stem)
    on_disk = CheckFileTool().execute(Headrace(str(root)), {"file_path": rel})
    code = (root / rel).read_text(encoding="utf-8")
    as_new = CheckNewCodeTool().execute(Headrace(str(root)), {"file_path": rel, "code": code})
    return on_disk, as_new


def tool_findings(root: Path, language: str, stem: str) -> List[Tuple[str, str]]:
    """(type, message) of the findings the MCP tools check_file and check_new_code count for the file as it is on
    disk (the two lists, which must be equal, joined)"""
    return sorted((v["type"], v["message"]) for answer in tool_answers(root, language, stem)
                  for v in answer["violations"])


def unreadable(path: Path) -> Optional[str]:
    """Make the file unreadable (no permission); the reason it cannot be done here, or None"""
    if os.name == "nt" or os.geteuid() == 0:
        return "the permission bits are not read here"
    path.chmod(0)
    return None
