"""The four modules of the view of a side of git ask the disk at named sites of host.py and nowhere else (design K1
line B, shape V: "A side's view answers from git's objects and, for a path outside the repository, from the host; it
never answers from a file of the working tree"). Read from the syntax tree, not from the text:

- file_view.py is the interface and its records: it imports no module that can reach the system;
- cli_side_view.py asks git (through cli_side_objects: its reader of objects, and asked_of_git for every other
  question) and the host (host.py, and the view of the host it is handed); of `os` it uses only names that ask
  nothing; cli_side_objects.py asks the one runner of git (git_runs), starts nothing itself, and asks nothing of the
  disk;
- host.py asks the disk at the sites listed here, each with what it is for: the directories above the repository's
  top, and the top's own real path. The top's identity it asks of safe_io (the one identity function), and the
  current directory of unsearchable (the one place that says where the process stands).

The whole guard of the line (no module of the loader reaches the disk but through the view) is line G's, which takes
this one over."""
import ast
from pathlib import Path

from headrace import config_files, file_view

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
# Names of os that ask nothing of the system: texts, and how a text path is taken apart and put together
PURE = {"os.sep", "os.strerror", "os.fspath", "os.fsencode", "os.fsdecode", "os.path.join", "os.path.dirname",
        "os.path.basename", "os.path.isabs", "os.curdir", "os.pardir"}
# What each module imports, whole: a module that could reach a file, a directory or a program is none of them, but
# subprocess (for the name of git's failure) and git_runs, the one runner of git, in cli_side_objects, the one module of
# the four that asks git: its two cat-file processes are git_runs.Fed, and every other question goes through
# cli_git.run_git there, in asked_of_git
IMPORTS = {
    "file_view": {"typing"},
    "host": {"errno", "os", "stat", "sys", "typing", "headrace.safe_io", "headrace.unsearchable"},
    "cli_side_view": {"errno", "os", "re", "unicodedata", "typing", "headrace", "headrace.budgets",
                      "headrace.cli_git", "headrace.cli_git_revision", "headrace.cli_side_objects",
                      "headrace.file_view", "headrace.safe_io"},
    "cli_side_objects": {"os", "subprocess", "typing", "headrace.budgets", "headrace.cli_git",
                         "headrace.cli_git_revision", "headrace.git_runs"},
}
# Every site of host.py that asks this machine: (function, what it calls) -> what it is for
HOST_SITES = {
    ("places_from", "os.path.realpath"): "the real path of the repository's top, once a run",
    ("_entry", "os.lstat"): "one directory entry above the top or outside the repository, not followed",
    ("_entry", "os.access"): "whether that entry, a directory, may be entered: the system refuses every name after one "
                             "that may not, `..` too",
    ("_entry", "os.X_OK"): "the permission that is asked about (a number)",
    ("_entry", "os.readlink"): "the text of a link above the top or outside the repository",
}


def _tree(module: str) -> ast.AST:
    return ast.parse((SRC / f"{module}.py").read_text(encoding="utf-8"))


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""


def _asks(tree: ast.AST) -> set:
    """(the function, the name of os it uses) for every use of os that is not a pure name, and "open" for a call of it"""
    found = set()

    def visit(node, where):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            where = node.name
        if isinstance(node, ast.Attribute):
            name = _dotted(node)
            if name.split(".")[0] == "os" and name != "os.path":
                if name not in PURE and not any(name.startswith(pure + ".") for pure in PURE):
                    found.add((where, name))
                return  # the names below it are parts of this one
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            found.add((where, "open"))
        for child in ast.iter_child_nodes(node):
            visit(child, where)
    visit(tree, "")
    return found


def _imports(tree: ast.AST) -> set:
    """The modules a module imports; "<module> under another name" for a name of os, or a module, brought in so that
    the search of uses above would not see it"""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name if alias.asname is None else f"{alias.name} under another name"
                         for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = "." * node.level + (node.module or "")
            hidden = module.split(".")[0] in ("os", "subprocess") or any(
                alias.name in ("os", "subprocess") for alias in node.names)
            found.add(f"{module} under another name" if hidden else module)
    return found


def _uses_of(tree: ast.AST, module: str) -> set:
    return {_dotted(node) for node in ast.walk(tree) if isinstance(node, ast.Attribute)
            and _dotted(node).split(".")[0] == module} | {
        node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == module} - {module}


def test_the_interface_imports_nothing_that_reaches_the_system():
    assert _imports(_tree("file_view")) == IMPORTS["file_view"]
    assert _asks(_tree("file_view")) == set()


def test_the_view_of_a_side_asks_git_and_the_host_and_never_the_disk():
    tree = _tree("cli_side_view")
    assert _asks(tree) == set()
    assert _imports(tree) == IMPORTS["cli_side_view"]
    assert _uses_of(tree, "subprocess") == set()


def test_the_reader_of_gits_objects_asks_git_and_never_the_disk():
    """The look's k1bs-8, its last point: the fourth module is held too. It asks git through the one runner and asks
    nothing of the disk; of subprocess it uses the name of git's failure alone, and children, the one start of a
    process, not at all"""
    tree = _tree("cli_side_objects")
    assert _asks(tree) == set()
    assert _imports(tree) == IMPORTS["cli_side_objects"]
    assert _uses_of(tree, "subprocess") == {"subprocess.CalledProcessError"}
    assert _uses_of(tree, "children") == set()


def test_the_host_asks_this_machine_at_its_named_sites_only():
    tree = _tree("host")
    assert _asks(tree) == set(HOST_SITES)
    assert _imports(tree) == IMPORTS["host"]


def test_the_names_a_loader_may_ask_a_listing_for_are_the_family_files_names():
    """One form of a family file's name, and one reading of it: file_view holds both, the loader (config_files) takes
    them from there, and the closed table of what a listing keeps takes a name exactly where the reading gives an
    answer, an empty one (rules..yaml) included"""
    assert config_files.family_name is file_view.family_name
    assert config_files.FAMILY_FILE is file_view.FAMILY_FILE
    for name, family in (("rules.go.yaml", "go"), ("rules..yaml", ""), ("rules.yaml", None), ("rules.a.b.yaml", "a.b"),
                         ("Rules.go.yaml", None), ("rules.go.yml", None), ("", None), ("rules.\u00e9.yaml", "\u00e9"),
                         ("xrules.go.yaml", None)):
        assert file_view.family_name(name) == family, name
        assert file_view.FAMILY_FILE_NAMES.takes(name) is (family is not None), name
    assert file_view.EVERY_NAME.takes("anything")
    assert file_view.KEEPS == (file_view.EVERY_NAME, file_view.FAMILY_FILE_NAMES)
    assert file_view.kept(["rules.go.yaml", "notes"], file_view.FAMILY_FILE_NAMES) == ("rules.go.yaml",)
    try:
        file_view.kept(["x"], file_view.Keep("another", lambda name: True))
    except ValueError:
        pass
    else:
        raise AssertionError("a listing kept names by a row that is not of the closed table")
