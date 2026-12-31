"""The files Headrace loads as settings, the causes that keep one from loading, the spellings a named file may take, and
the entry points with what each must answer while a file cannot be loaded (stream three-files; the designer's answers
1.3, Q1, Q2, Q3 and the note on R11; guard 5 of the plan of 2026-11-30): the grid of tests/test_loaded_files_grid.py
walks every row x every cause x every entry point. A file added to this table gets every cause and every entry point
for free; the program's own table is headrace.config_loaded_files.LOADED_FILES, which the grid checks against this one."""
import errno
import json
import os
from typing import Callable, Dict, NamedTuple, Optional, Tuple
import sys
import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

# The project every row is made in: Python files, Go files, a Go marker, the rules file naming both languages, a
# readable enforcement file at a strict threshold (10: lib.py's warning and info, 15 points, do not pass under it)
RULES = "language: [python, go]\nsize:\n  max_file_lines: 400\n"
ENFORCEMENT = {"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write", "threshold": 10,
                                          "blocking": True}]}}
GO_RULES = "size:\n  max_function_lines: 5\n"
FILES = {
    "app.py": "def main():\n    return 1\n",
    "lib.py": "def BadName():\n    return 2\n",
    "go.mod": "module example.com/demo\n\ngo 1.21\n",
    "main.go": "package main\n\nfunc main() {\n\tprintln(1)\n}\n",
}
CODE = "def other():\n    return 2\n"
GO_CODE = "package main\n\nfunc other() int {\n\treturn 2\n}\n"


class LoadedFile(NamedTuple):
    """A file Headrace loads as settings: its place in the project, its format, its readable content, the words its
    finding starts with, the kind of file the finding and the session's note name, the family whose files it blocks
    (None: every file), a file whose result carries it and one whose result does not (None: none)"""
    path: str
    format: str
    content: str
    words: str
    kind: str
    family: Optional[str]
    blocked: str
    free: Optional[str]


LOADED_FILES: Dict[str, LoadedFile] = {
    "rules": LoadedFile(".headrace/rules.yaml", "yaml", RULES,
                        "the rules file .headrace/rules.yaml cannot be loaded (", "rules file", None, "app.py", None),
    "family": LoadedFile(".headrace/rules.go.yaml", "yaml", GO_RULES,
                         "the rules file .headrace/rules.go.yaml cannot be loaded (", "rules file", "go", "main.go",
                         "app.py"),
    "enforcement": LoadedFile(".headrace/enforcement.json", "json", json.dumps(ENFORCEMENT),
                              "the enforcement file .headrace/enforcement.json cannot be loaded (", "enforcement file",
                              None, "app.py", None),
}

# The causes: how each is made at a path (the row's format decides the text of the parse and shape causes), and the
# words of its reason
_INVALID = {"yaml": "size: [\n", "json": '{"enforcement": {'}
_NOT_MAPPING = {"yaml": "- a\n- b\n", "json": "[1, 2]"}
_INVALID_REASON = {"yaml": "while parsing a flow node", "json": "Expecting property name enclosed in double quotes"}


def _link(target: str) -> Callable:
    return lambda path, row: os.symlink(target if target != "@self" else path.name, path)


def _text(by_format: Dict[str, str]) -> Callable:
    return lambda path, row: path.write_text(by_format[row.format], encoding="utf-8")


def _mode_0(path, row):
    path.write_text(row.content, encoding="utf-8")
    path.chmod(0)


def _loop2(path, row):
    os.symlink("other" + path.suffix, path)
    os.symlink(path.name, path.parent / ("other" + path.suffix))


def _large(path, row):
    pad = "x" * (1024 * 1024 + 10)
    path.write_text(json.dumps({"pad": pad}) if row.format == "json" else f"# {pad}\n{row.content}", encoding="utf-8")


def _not_utf8(path, row):
    path.write_bytes(b'{"a": "\xff"}' if row.format == "json" else b"size:\n  max_file_lines: 400 \xff\n")


class Cause(NamedTuple):
    make: Callable
    reason: Callable  # the words of the reason, by the row's format


CAUSES: Dict[str, Cause] = {
    "permission": Cause(_mode_0, lambda fmt: os.strerror(errno.EACCES)),
    "dangling": Cause(_link("missing.file"), lambda fmt: os.strerror(errno.ENOENT)),
    "self_link": Cause(_link("@self"), lambda fmt: os.strerror(errno.ELOOP)),
    "loop2": Cause(_loop2, lambda fmt: os.strerror(errno.ELOOP)),
    "invalid": Cause(_text(_INVALID), lambda fmt: _INVALID_REASON[fmt]),
    "not_mapping": Cause(_text(_NOT_MAPPING), lambda fmt: "top level should be a mapping"),
    "too_large": Cause(_large, lambda fmt: "file exceeds 1048576 bytes"),
    "directory": Cause(lambda path, row: path.mkdir(), lambda fmt: "not a regular file"),
    "pipe": Cause(lambda path, row: os.mkfifo(path), lambda fmt: "not a regular file"),
    "not_utf8": Cause(_not_utf8, lambda fmt: "'utf-8' codec can't decode byte 0xff"),
}

# The spellings of the rules file a person names (--config of check, HEADRACE_CONFIG of the server): (how check is
# given it, the name its finding gives); the file itself lies at cfg/custom.yaml, made unloadable by the cause
SPELLINGS: Dict[str, Tuple[str, str]] = {
    "relative": ("cfg/custom.yaml", "cfg/custom.yaml"),
    "dot": ("./cfg/custom.yaml", "cfg/custom.yaml"),
    "parent": ("cfg/../cfg/custom.yaml", "cfg/custom.yaml"),
    "absolute": ("@root/cfg/custom.yaml", "cfg/custom.yaml"),
    "link": ("cfg/alias.yaml", "cfg/alias.yaml"),  # a link to the file that cannot be loaded
    # what these two name is what the file system makes of them: a trailing separator names no file (ENOTDIR), so the
    # named file does not exist and falls back as one that does not exist; another case names the file on a file
    # system that does not tell case apart, and nothing on one that does (the grid computes it)
    "trailing": ("cfg/custom.yaml/", "cfg/custom.yaml"),
    "case": ("cfg/CUSTOM.yaml", "cfg/CUSTOM.yaml"),
}


def make_project(root, row_name: str, cause: Optional[str]):
    """The project at root with the row's file in the state cause (None: readable); every other file readable"""
    (root / ".headrace").mkdir(parents=True)
    for name, text in FILES.items():
        (root / name).write_text(text, encoding="utf-8")
    for name, row in LOADED_FILES.items():
        path = root / row.path
        if name != row_name or cause is None:
            path.write_text(row.content, encoding="utf-8")
        else:
            CAUSES[cause].make(path, row)
    return root


def restore_modes(root):
    """The modes a cause took away given back, so that the temporary directory can be removed"""
    for row in LOADED_FILES.values():
        path = root / row.path
        if not path.is_symlink() and path.is_file():
            path.chmod(0o600)
    custom = root / "cfg" / "custom.yaml"
    if not custom.is_symlink() and custom.is_file():
        custom.chmod(0o600)
