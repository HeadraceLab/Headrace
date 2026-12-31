"""The arguments of the MCP tools for the conformance tests (stage S0, brief b; since stage S3 read from the program's
table, headrace.tools.argument_rows): the rows, their kinds and unusable cases, and how each case is answered today are
the table's; this module keeps only test support (the usable values, the trial project, the value of each case, the
calls that take code with a path).

How S0 gathered the list (b324e59d), which S3 moved into the table cell for cell: the tools and their arguments were
the tools' own input schemas, the kinds read from each schema's description and the tool's execute_tool, and the
answers observed by calling every tool through the server with each unusable value in a trial project."""
import sys
import pytest
from typing import Dict, Optional, Tuple

from headrace.tools.argument_kinds import (  # noqa: F401  (the names the tests read through this module)
    ABOVE, ACCEPTED, ARGUMENT_ERROR, BELOW, CHOICE, CONTENT, DATA, DATA_FILE, DIRECTORY, EMPTY, FILE, FLAG,
    LANGUAGE_NAME, MISSING, NAME, NAME_OR_PATH, NAMES, NO_LANGUAGE, NOT_A_CHOICE, NOT_CHECKED, NUL, NUMBER, OUTSIDE,
    OUTSIDE_ABSOLUTE, OUTSIDE_RELATIVE, PATH, PATH_KINDS, PATH_VIOLATION, PROJECT_DIRECTORY, PROJECT_FILE, REFUSALS,
    REFUSED_NAME, TEXT, TOOL_ERROR, VERDICT, WRONG_TYPE, A_DIRECTORY, INVALID_PATH, Argument,
)
from headrace.tools.argument_rows import BY_KEY, ROWS, TOOL_BY_NAME, TOOLS  # noqa: F401  (read through this module)

NUL_PATH = "src/a\x00b.py"
# A name the file system refuses (AZL-34): a component longer than macOS and Linux take, under a directory so that
# check_dependency.target reads it as a path
REFUSED_PATH = "src/" + "x" * 300 + ".py"
TOOL_NAMES: Tuple[str, ...] = tuple(tool.name for tool in TOOLS)
KINDS: Dict[str, str] = {row.key: row.kind for row in ROWS}
# A file of the trial project that no language of the project reads (S0 B-7)
NO_LANGUAGE_FILE = "notes.txt"


def answered_today(row: Argument, case: str) -> str:
    """How the case of the row is answered today: the form of its cell"""
    return row.answer(case).form


# A usable value of each argument name, for the arguments around the one under test
GOOD: Dict[str, object] = {
    "file_path": "src/app/a.py", "code": "x = 1\n", "content": "x = 1\n", "source": "src/app/a.py",
    "target": "src/app/b.py", "violation_type": "naming", "message": "m", "action": "get", "path": "src",
    "graph_json_path": "g.json", "output_path": ".headrace/out.json", "template": "strict", "layers_from": "auto",
    "detail": "summary", "limit": 5, "max_nodes": 10, "iterations": 1, "title": "T", "show_edge_types": True,
    "relations": ["imports"], "known": True, "force": False, "proposals": False}
# The usable values of a tool's own (writing to the file under check would change the trial project)
TOOL_GOOD: Dict[str, object] = {"safe_write.file_path": "src/app/new.py"}


def good(tool: str, name: str):
    return TOOL_GOOD.get(f"{tool}.{name}", GOOD[name])


# The files of the trial project the calls run in
PROJECT = {"pyproject.toml": "[project]\nname = 'app'\n", "src/app/__init__.py": "",
           "src/app/a.py": "from app import b\n\n\ndef run():\n    return b.value()\n",
           "src/app/b.py": "def value():\n    return 1\n",
           "g.json": '{"nodes": [{"id": "a"}, {"id": "b"}], "links": [{"source": "a", "target": "b", '
                     '"relation": "imports"}]}\n', NO_LANGUAGE_FILE: "notes\n"}


def unusable(row: Argument, case: str, outside: str) -> Optional[object]:
    """The value of a case for a row (outside: an existing file outside the project, absolute); None for MISSING"""
    typ = row.schema.get("type")
    values = {WRONG_TYPE: 5 if typ == "string" else "x", OUTSIDE_RELATIVE: "../outside/x.py",
              OUTSIDE_ABSOLUTE: outside, NUL: NUL_PATH, REFUSED_NAME: REFUSED_PATH, DIRECTORY: "src", NO_LANGUAGE: NO_LANGUAGE_FILE,
              NOT_A_CHOICE: "zz", EMPTY: [],
              BELOW: row.schema.get("minimum", 0) - 1, ABOVE: row.schema.get("maximum", 0) + 1, MISSING: None}
    return values[case]


# ---------- The calls that take code together with a path (review finding 8) ----------
# Gathered from the tools' schemas (a content-kind argument beside a file_path) and the API that serves them
# (guard_checks.py: check_new_code, check_naming, auto_check; enforcement.py: check_before_write, safe_write)

CODE_PATH_TOOLS = tuple(sorted({row.tool for row in ROWS if row.kind == CONTENT}))
CODE_PATH_API = ("Headrace.check_new_code", "Headrace.check_naming", "Headrace.auto_check",
                 "EnforcementLayer.check_before_write", "EnforcementLayer.safe_write")
# Code with a name against Python's default style, and the paths it is given with in a Python project: a file of the
# project's language (the control: the bad name is found), and paths of no language of the project
BAD_NAME_CODE = "def BadName():\n    return 1\n"
CONTROL_PATH = "src/new.py"
NO_LANGUAGE_PATHS = {"a directory": "src", "a directory written with /": "nosuchdir/",
                     "an extension no language reads": "notes.txt", "no extension": "src/Makefile",
                     "a language outside the project": "src/new.go"}


# ---------- The further unusable paths (Q6 of 2026-11-24, review finding F4 of the stopped branch) ----------
# Blanks, the parent directory (twice), a symlink out of the project (a file under it, and itself), a symlink loop, a
# path over its length limit, a path under a file; and a backslash with the same path written with /
# The over-long path has components of 50 bytes and is over 4,096 bytes in all, so every file system the tests run on
# refuses it for its length (Linux's PATH_MAX is 4,096 bytes; macOS refuses from 1,024, and a path of 1,126 bytes, the
# earlier value, is a name Linux takes)
OVER_LONG_PATH = "/".join(["d" * 50] * 82) + "/x.py"
FURTHER = (" ", "..", "../", "src/link_out/x.py", "src/link_out", "src/loop.py", OVER_LONG_PATH,
           "src/app/a.py/x.py")
BACKSLASHED = {PROJECT_FILE: ("src\\app\\a.py", "src/app/a.py"), LANGUAGE_NAME: ("src\\app\\a.py", "src/app/a.py"),
               PROJECT_DIRECTORY: ("src\\app", "src/app")}


def make_trial(base, links: bool = False):
    """The trial project under base/project and a file outside it, base/outside/x.py; with links (POSIX only) a symlink
    src/link_out to the outside directory and a symlink src/loop.py to itself"""
    if sys.platform == "win32":
        pytest.skip("symbolic links")
    import os
    for rel, text in PROJECT.items():
        path = base / "project" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    outside = base / "outside" / "x.py"
    outside.parent.mkdir()
    outside.write_text("x = 1\n", encoding="utf-8")
    if links:
        os.symlink(base / "outside", base / "project" / "src" / "link_out")
        os.symlink(base / "project" / "src" / "loop.py", base / "project" / "src" / "loop.py")
    return base / "project", outside
