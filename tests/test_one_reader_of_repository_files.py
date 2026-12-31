"""The guard of line R-C (2026-12-12): a file whose path the repository can shape is read through the one reader,
headrace.repository_files.read_repository_file, which looks before it opens, refuses what is no regular file once
links are resolved, opens non-blocking, checks that the open file is the one it looked at, reads up to the cap of the
file's kind and records its refusals. A search of the source (AST) finds every direct open or read of a file outside
that module: the calls `open(...)`, `io.open`, `os.open`, `FileIO` (bare, or as an attribute of any name), the methods
`.read_text()`, `.read_bytes()` and `.open()`, and safe_io's readers `read_small_file`, `read_small_file_within`,
`safe_read_text`, `read_text_in_dir` (by name or as `safe_io.<name>` or `utils.<name>`). Each site is allowed by name, with its reason, keyed by (module.function, the
call, its place among the calls of that kind in the function); a new site fails, and so does a stale entry.

What it does NOT see (read, not guarded): a read through a name bound elsewhere (`reader = open`), `getattr`, a
subprocess that reads a file, and a file object handed in by a caller."""
import ast
from pathlib import Path
from typing import Set, Tuple

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
OWN = ("repository_files", "safe_io")  # the one reader, and the reads it is built on
SAFE_READERS = {"read_small_file", "read_small_file_within", "safe_read_text", "read_text_in_dir"}
METHODS = {"read_text", "read_bytes", "open"}

KEY = ("the cache key, kept outside the project (the user's cache directory or the one the environment names), not a "
       "file of the repository: opened without following a link and without blocking, its owner, mode and fixed "
       "length checked on the descriptor")
NOT_REPOSITORY = "not a file of the repository"
WRITE = "a write Headrace makes"

ALLOWED = {
    ('cache_keys._read_key', 'os.open', 1): KEY,
    ('cache_keys._create_key', 'os.open', 1): WRITE,
    ('cli_init._editable_holds', '.read_text()', 1): NOT_REPOSITORY + ": the installed distribution's metadata",
    ('derived._read', 'open', 1): NOT_REPOSITORY + ": Headrace's own source files and the RECORD of its installation, for "
                                                   "the token of the program (design K15, D2)",
    ('children.resident_bytes', 'open', 1): NOT_REPOSITORY + ": /proc of a child process",
    ('cli_git_revision._holds_an_entry', 'read_small_file', 1): NOT_REPOSITORY + ": git's own record of a branch (its "
        "reflog), at the place git itself names; whether it holds an entry is what no question of git gives without "
        "taking locks",
    ('cli_output_file.write_output', 'open', 1): WRITE + ": the output file the person names",
    **{('cli_output_file._opened', 'os.open', n): WRITE + ": the output file the person names, opened for writing "
                                                         "without following a link (line R-B)" for n in (1, 2)},
    ('cli_pipe_closed.quiet_stdout', 'os.open', 1): NOT_REPOSITORY + ": the null device",
    ('mcp_server.protocol_input', 'os.open', 1): NOT_REPOSITORY + ": the null device, put on descriptor 0",
    ('swift_pbxproj._objects', '.open()', 1): NOT_REPOSITORY + ": a bracket stack, not a file",
    ('r_reader._Reader.token', '.open()', 1): NOT_REPOSITORY + ": a bracket of the R reader, not a file",
    **{('checkers/dangerous_calls/local_values.LocalValues._build', '.open()', n): NOT_REPOSITORY + ": a bracket or a "
       "parenthesis group of the masked source (_Nesting.open), not a file" for n in (1, 2)},
}


def _kind(call: ast.Call) -> str:
    func = call.func
    if isinstance(func, ast.Name):
        if func.id == "open":
            return "open"
        if func.id == "FileIO":
            return "FileIO"
        return func.id if func.id in SAFE_READERS else ""
    if not isinstance(func, ast.Attribute):
        return ""
    owner = func.value
    if isinstance(owner, ast.Name) and owner.id in ("os", "io") and func.attr == "open":
        return f"{owner.id}.open"
    if func.attr == "FileIO":  # io.FileIO, also on io reached another way (__import__("io").FileIO)
        return "io.FileIO"
    if isinstance(owner, ast.Name) and owner.id in ("safe_io", "utils") and func.attr in SAFE_READERS:
        return func.attr
    if func.attr in METHODS:
        return f".{func.attr}()"
    return ""


class _Reads(ast.NodeVisitor):
    def __init__(self, module: str, found: Set[Tuple[str, str, int]]):
        self.module, self.found, self.stack, self.counts = module, found, [], {}

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()
    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Call(self, node):
        kind = _kind(node)
        if kind:
            where = ".".join([self.module, *self.stack])
            self.counts[(where, kind)] = self.counts.get((where, kind), 0) + 1
            self.found.add((where, kind, self.counts[(where, kind)]))
        self.generic_visit(node)


def sites() -> Set[Tuple[str, str, int]]:
    found: Set[Tuple[str, str, int]] = set()
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).with_suffix("").as_posix()
        if module not in OWN:
            _Reads(module, found).visit(ast.parse(path.read_text(encoding="utf-8")))
    return found


def test_no_module_opens_a_file_but_the_one_reader_unless_it_is_listed():
    assert sorted(sites() - set(ALLOWED)) == [], \
        "read a file of the repository with repository_files.read_repository_file, or list the site with its reason"


def test_no_entry_of_the_list_is_stale():
    assert sorted(set(ALLOWED) - sites()) == [], "a site that no longer reads: remove its line"


def test_every_entry_has_a_reason():
    assert all(reason.strip() for reason in ALLOWED.values())
