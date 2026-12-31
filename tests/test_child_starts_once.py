"""The guard of line K8 L1 (the design of 2026-12-22, F1 and F3): every child process of the package is started in one
place, headrace.children, so that how it is waited on and ended is decided once.

1. No `subprocess.Popen`, `run`, `call`, `check_output` or `check_call` in `src/headrace` outside `children.py`, but
   the closed list GIT_STARTS, which the git line (K8 L2) emptied: git is started by its runner (git_runs), on children.
   A start that is not listed fails, and so does a listed one that is gone.
2. The in-process road of tree-sitter (`TreeSitterParser(use_worker=False)`, `parse_in_process`, and
   `_parse_for_answer`, the same parse without the old texts given back, line K8 L3), which parses with no
   limit, is taken in `src` by the worker itself only: in the script the worker process runs (`ts_worker.WORKER_SCRIPT`).
   Outside `tree_sitter_parser.py`, which defines it, no other module names it.

Blind to it: a start through a name bound at run time (`getattr`), and a library that starts a process itself."""
import ast
import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
STARTERS = {"Popen", "run", "call", "check_output", "check_call"}
ONE_PLACE = "children.py"
# The starts of git outside children: line K8 L2 moved them all onto its runner (git_runs, on children), and none is left
GIT_STARTS = set()
IN_PROCESS = re.compile(r"use_worker\s*=\s*False|\bparse_in_process\b|\b_parse_for_answer\b")
DEFINES_IN_PROCESS = "tree_sitter_parser.py"


class _Starts(ast.NodeVisitor):
    def __init__(self, module: str):
        self.module, self.stack, self.found = module, [], []

    def _scope(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def visit_Call(self, node):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in STARTERS and isinstance(func.value, ast.Name) \
                and func.value.id == "subprocess":
            self.found.append((self.module, ".".join(self.stack) or "<module>"))
        self.generic_visit(node)


def starts_in(source: str, module: str) -> list:
    finder = _Starts(module)
    finder.visit(ast.parse(source))
    return finder.found


def _modules():
    for path in sorted(PACKAGE.rglob("*.py")):
        yield path.relative_to(PACKAGE).as_posix(), path.read_text(encoding="utf-8")


def test_every_child_is_started_by_children_but_the_closed_list_of_git_starts():
    starts = {site for module, source in _modules() for site in starts_in(source, module)}
    own = {site for site in starts if site[0] == ONE_PLACE}
    assert own == {(ONE_PLACE, "start")}, "children.start is the one start of a process"
    others = starts - own
    assert sorted(others - GIT_STARTS) == [], "start a child with headrace.children, not with subprocess"
    assert sorted(GIT_STARTS - others) == [], "these git starts are gone: take them off GIT_STARTS"


def test_the_finder_finds_a_start_and_a_start_elsewhere_fails():
    source = ("import subprocess\n"
              "def a():\n    subprocess.run(['x'])\n"
              "class B:\n    def c(self):\n        subprocess.Popen(['x']); subprocess.check_output(['x'])\n"
              "def d():\n    children.start(['x']); other.run(['x'])\n")
    assert starts_in(source, "m.py") == [("m.py", "a"), ("m.py", "B.c"), ("m.py", "B.c")]


def _worker_script_lines(source: str) -> range:
    """The lines of ts_worker.WORKER_SCRIPT's value"""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(getattr(target, "id", "") == "WORKER_SCRIPT" for target in node.targets):
            return range(node.value.lineno, node.value.end_lineno + 1)
    return range(0)


def in_process_uses(source: str) -> list:
    """The numbers of the lines that name the in-process road"""
    return [number for number, line in enumerate(source.splitlines(), 1) if IN_PROCESS.search(line)]


def test_the_in_process_road_is_taken_by_the_worker_alone():
    uses = {module: in_process_uses(source) for module, source in _modules() if module != DEFINES_IN_PROCESS}
    uses = {module: lines for module, lines in uses.items() if lines}
    assert set(uses) == {"ts_worker.py"}, uses
    script = _worker_script_lines((PACKAGE / "ts_worker.py").read_text(encoding="utf-8"))
    assert uses["ts_worker.py"] and all(line in script for line in uses["ts_worker.py"]), uses


def test_the_in_process_road_is_found_when_named():
    assert in_process_uses("p = TreeSitterParser(use_worker = False)\nx = 1\np.parse_in_process('a', 'b')\n") == [1, 3]
    assert in_process_uses("TreeSitterParser(use_worker=True)\n") == []
