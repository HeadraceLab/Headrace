"""The names of a Python package and the cost of the layer rule after review round 2 of 2026-11-12 (Addendum 20,
rework RFB).

RF9: the files read for a package's names are checked for change (size, modification time, existence) once per check
operation (one CLI command, one MCP tool call, one check of a file, one scan snapshot such as the directory mode of
`headrace check`, one call of the dependency checker), not at every lookup; a file that no longer exists counts as
changed, and a package whose `__init__.py` no longer exists gives no names (the next operation sees it).

Each docstring names the finding of lens A and the mutant the test catches.
"""
import io
import json
import os
import sys
from pathlib import Path

import pytest

from headrace import Headrace, mcp_server
from headrace.checkers import dependency_classify
from headrace.checkers.base import parse_python
from headrace.tools.check_tools import CheckDependencyTool, CheckFileTool, PreFlightCheckTool
from _timing import fastest


def _project(root: Path, rules, files: dict) -> Path:
    for rel, text in {**({".headrace/rules.yaml": rules} if rules else {}), **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _forbidden(source: str, target: str, statement: str) -> str:
    return f"dependency from the '{source}' layer on the '{target}' layer is forbidden ({statement})"


# ---------- RF9: once per check operation ----------

# Lens A's built tree (tools/star_cost.py): app/pkg/__init__.py star-imports K modules (each binds five names), and
# the files of app/imp import names from app.pkg, ten per file
STAR_RULES = """layers:
  - {name: pkg, pattern: 'app/pkg/**'}
  - {name: imp, pattern: 'app/imp/**', forbidden_dependencies: [other]}
  - {name: other, pattern: 'app/other/**'}
"""


def _star_tree(root: Path, modules: int, imports: int) -> list:
    """Write the tree; the importers' paths"""
    files = {"app/__init__.py": "", "app/imp/__init__.py": "", "app/other/x.py": "X = 1\n",
             "app/pkg/__init__.py": "".join(f"from .m{i} import *\n" for i in range(modules))}
    names = []
    for i in range(modules):
        files[f"app/pkg/m{i}.py"] = "".join(f"n{i}_{j} = {j}\n" for j in range(5))
        names += [f"n{i}_{j}" for j in range(5)]
    importers = []
    for k in range(imports // 10):
        importers.append(f"app/imp/f{k}.py")
        files[importers[-1]] = "".join(f"from app.pkg import {names[(k * 10 + j) % len(names)]}\n" for j in range(10))
    _project(root, STAR_RULES, files)
    return importers


@pytest.fixture
def stamps(monkeypatch):
    """The paths checked for change (_DependencyClassify._stamp) and the paths stat'ed (_file_stamp)"""
    calls = {"checked": [], "stat": []}
    real_stamp, real_file_stamp = dependency_classify._DependencyClassify._stamp, dependency_classify._file_stamp

    def checked(self, ctx, path):
        calls["checked"].append(path)
        return real_stamp(self, ctx, path)

    def stat(root, path):
        calls["stat"].append(path)
        return real_file_stamp(root, path)
    monkeypatch.setattr(dependency_classify._DependencyClassify, "_stamp", checked)
    monkeypatch.setattr(dependency_classify, "_file_stamp", stat)
    return calls


def _server_call(guard, tool, args):
    """One tool call through the MCP server's handler; the result's JSON"""
    saved = sys.stdout
    sys.stdout = buffer = io.StringIO()
    try:
        mcp_server._handle_tool_call(1, {"name": tool.get_name(), "arguments": args}, guard, {tool.get_name(): tool})
    finally:
        sys.stdout = saved
    return json.loads(json.loads(buffer.getvalue())["result"]["content"][0]["text"])


def test_the_files_read_for_a_package_are_stamped_once_per_operation(tmp_path, stamps):
    """Lens A, A7: 21 files are read for app.pkg's names and 300 imports name it; layer_edges, the check of every
    importer within one scan snapshot (the directory mode of headrace check), and one MCP tool call each check those
    files for change once, not once per imported name; after a change, the files are stat'ed once and the changed
    one read again. Mutants: the stamps compared at every lookup (e62d1e7a: 6,300 calls); a stat per check of a file
    and per read (42 after the change)"""
    importers = _star_tree(tmp_path, 20, 300)
    guard = Headrace(str(tmp_path))
    dep = guard._checker.dep_checker
    files_read = 21

    def once(operation):
        stamps["checked"].clear(), stamps["stat"].clear()
        operation()
        assert len(stamps["checked"]) <= files_read, len(stamps["checked"])
        assert len(stamps["stat"]) <= files_read, len(stamps["stat"])

    project_map = guard.project_map

    def edges():
        assert dep.layer_edges(project_map) == [("imp", "pkg")]
    once(edges)

    def directory():
        with guard.scan_snapshot():
            assert not [v for rel in importers for v in guard.check_file(rel).violations if v.type == "dependency"]
    once(directory)

    def tool_call():
        found = _server_call(guard, CheckFileTool(), {"file_path": importers[0]})
        assert found["file"] == importers[0] and not [v for v in found["violations"] if v["type"] == "dependency"]
    once(tool_call)
    _apply(tmp_path, ("write", "app/pkg/m3.py", "n3_0 = 0\nn3_1 = 1\nn3_2 = 2\nn3_3 = 3\nn3_4 = 4\nextra = 5\n"))
    stamps["checked"].clear(), stamps["stat"].clear()
    assert dep.layer_edges(project_map) == [("imp", "pkg")]
    assert len(stamps["stat"]) <= files_read and len(stamps["checked"]) <= 2 * files_read, stamps


def test_one_cli_command_and_one_tool_call_are_one_check_operation(tmp_path, monkeypatch):
    """RF9: a check operation is in progress for the whole of one CLI command and of one MCP tool call (and none
    outside them, so the next one checks the files again). Mutant: the command or the tool call left without one"""
    from headrace import cli
    from headrace.checkers.package_names import current_operation
    seen = []

    def command(args):
        seen.append(current_operation())
        return 0
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(tmp_path)])
    monkeypatch.setitem(cli.main.__globals__, "cmd_check", command)
    assert cli.main() == 0

    class Recording(CheckFileTool):
        def execute(self, guard, args):
            seen.append(current_operation())
            return {"ok": True}
    guard = Headrace(str(_project(tmp_path, None, {"app/x.py": "X = 1\n"})))
    assert _server_call(guard, Recording(), {"file_path": "app/x.py"}) == {"ok": True}
    assert len(seen) == 2 and None not in seen and seen[0] is not seen[1]
    assert current_operation() is None


def _best_of_five(modules: int, imports: int, root: Path):
    """(seconds of layer_edges, seconds of the layer check of every importer in one scan snapshot), each the fastest
    of five runs on a new resolution context"""
    importers = _star_tree(root, modules, imports)
    guard = Headrace(str(root))
    dep, project_map = guard._checker.dep_checker, guard.project_map
    sources = {}
    for rel in importers:
        code = (root / rel).read_text(encoding="utf-8")
        sources[rel] = (code, parse_python(code, rel)[0])

    def reset():
        dep._context_cache = None

    def edges(_):
        assert dep.layer_edges(project_map) == [("imp", "pkg")]

    def checks(_):
        with guard.scan_snapshot() as scan:
            assert not any(dep.check(rel, code, scan, tree) for rel, (code, tree) in sources.items())
    return fastest(edges, setup=reset), fastest(checks, setup=reset)


def test_the_layer_rule_on_a_star_import_facade_is_linear(tmp_path):
    """Lens A, A7 (RF9): a package that star-imports K modules and N imports of its names; four times K and N cost at
    most eight times as much (fastest of five, 100 ms floor) in layer_edges and in the layer check of a directory.
    Mutant: the stamps compared at every lookup (imports x files: sixteen times)"""
    small = _best_of_five(50, 2000, tmp_path / "small")
    large = _best_of_five(200, 8000, tmp_path / "large")
    for what, before, after in zip(("layer_edges", "layer check"), small, large):
        assert after < 8 * max(before, 0.1), f"{what}: {before:.3f}s for 2,000 imports, {after:.3f}s for 8,000"


SCOPED = """scope:
  - app/low_*.py
layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
UNSCOPED = SCOPED.split("\n", 2)[2]
LIFECYCLE_FILES = {"app/__init__.py": "", "app/lowpkg/__init__.py": "", "app/lowpkg/names.py": "g = 1\n",
                   "app/low_b.py": "from .lowpkg import f\n", "tests/test_low_b.py": ""}
INIT, NAMES = "app/lowpkg/__init__.py", "app/lowpkg/names.py"
# Lens A's sequence (cases/s04_scope_lifecycle.py, s06_noscope_lifecycle.py): (what is done on disk, the verdict of the
# next tool calls); "keep" writes at the same size and modification time, which a stamp cannot see, so no verdict is
# asked there
LIFECYCLE = [
    (None, "error"),
    (("write", INIT, "def f():\n    return 1\n"), "pass"),
    (("write", INIT, "def g():\n    return 1\n"), "error"),
    (("keep", INIT, "def f():\n    return 1\n"), None),
    (("delete", INIT), "error"),
    (("write", INIT, ""), "error"),
    (("write", INIT, "from .names import *\n"), "error"),
    (("write", NAMES, "f = 1\n"), "pass"),
    (("delete", NAMES), "pass"),
    (("write", NAMES, "g = 1\n"), "error"),
]


def _apply(root: Path, change) -> None:
    """A change on disk; a write moves the modification time on by a second (a same-size edit is seen at any clock
    resolution), "keep" keeps size and modification time"""
    kind, path = change[0], root / change[1]
    if kind == "delete":
        path.unlink()
        return
    held = path.stat() if path.exists() else None
    path.write_text(change[2], encoding="utf-8")
    if kind == "keep":
        os.utime(path, ns=(held.st_atime_ns, held.st_mtime_ns))
    elif held is not None:
        moved = max(held.st_mtime_ns, path.stat().st_mtime_ns) + 10 ** 9
        os.utime(path, ns=(moved, moved))


@pytest.mark.parametrize("rules", [SCOPED, UNSCOPED], ids=["scope", "no-scope"])
def test_the_long_lived_server_follows_each_change_of_the_package_files(tmp_path, rules):
    """Lens A, A3 (RF9): one MCP server (one Headrace object, each step through the server's tool-call handler); after
    every change of app/lowpkg/__init__.py or of the module it star-imports, check_file, check_dependency and
    pre_flight_check give the verdict of a new process; a deleted __init__.py outside the scope gives no names (the
    error again). Mutant: a file that no longer exists read as one that cannot be read (any name)"""
    root = _project(tmp_path, rules, LIFECYCLE_FILES)
    guard = Headrace(str(root))
    error = [_forbidden("low", "rest", "from .lowpkg import f")]
    for step, (change, want) in enumerate(LIFECYCLE, 1):
        if change is not None:
            _apply(root, change)
        found = _server_call(guard, CheckFileTool(), {"file_path": "app/low_b.py"})
        target = _server_call(guard, CheckDependencyTool(), {"source": "app/low_b.py", "target": ".lowpkg.f"})
        gate = _server_call(guard, PreFlightCheckTool(), {"file_path": "app/low_b.py",
                                                          "code": "from .lowpkg import f\n"})
        if want is None:
            continue
        messages = [v["message"] for v in found["violations"] if v["type"] == "dependency"]
        assert messages == (error if want == "error" else []), step
        assert target["is_forbidden"] is (want == "error"), step
        assert gate["go_ahead"] is (want == "pass"), step



# ---------- RF10: layer_edges judges the same candidates from the same directory once ----------

def test_layer_edges_judges_the_same_candidates_from_one_directory_once(tmp_path, monkeypatch):
    """Lens A, A8 (RF10): 30 files of app/imp import the same ten names from app.pkg; layer_edges judges each of
    the ten candidate lists once for that directory, not once per file (e62d1e7a: 300 judgements). Mutant: every
    import judged"""
    _star_tree(tmp_path, 2, 300)
    for k in range(30):
        (tmp_path / f"app/imp/f{k}.py").write_text("".join(f"from app.pkg import n{j % 2}_{j // 2}\n"
                                                            for j in range(10)), encoding="utf-8")
    guard = Headrace(str(tmp_path))
    dep, project_map = guard._checker.dep_checker, guard.project_map
    judged = []
    real = dependency_classify._DependencyClassify._classify_choices

    def counted(self, ctx, importer, choices, language):
        judged.append((importer, tuple(choices)))
        return real(self, ctx, importer, choices, language)
    monkeypatch.setattr(dependency_classify._DependencyClassify, "_classify_choices", counted)
    assert dep.layer_edges(project_map) == [("imp", "pkg")]
    assert len([item for item in judged if item[0].startswith("app/imp/")]) == 10


TWO_DIRECTORIES = """layers:
  - {name: am, pattern: app/a/sub/m.py}
  - {name: bm, pattern: app/b/sub/m.py}
  - {name: a, pattern: 'app/a/**'}
  - {name: b, pattern: 'app/b/**'}
"""


def test_the_same_relative_import_in_two_directories_is_judged_in_each(tmp_path):
    """RF10: `from .sub.m import n` in app/a/ and in app/b/ names two files; each directory's import has its own
    layer edge. Mutant: the judgements kept by the candidates alone, without the importer's directory"""
    files = {"app/__init__.py": "", "app/a/__init__.py": "", "app/b/__init__.py": "",
             "app/a/sub/__init__.py": "", "app/b/sub/__init__.py": "",
             "app/a/sub/m.py": "n = 1\n", "app/b/sub/m.py": "n = 2\n",
             "app/a/x.py": "from .sub.m import n\n", "app/b/y.py": "from .sub.m import n\n"}
    guard = Headrace(str(_project(tmp_path, TWO_DIRECTORIES, files)))
    assert guard._checker.dep_checker.layer_edges(guard.project_map) == [("a", "am"), ("b", "bm")]


# ---------- RF12: an __all__ changed after its literal assignment is not a complete list ----------

# The package's __init__.py is a layer of its own (with the importers), ahead of a catch-all: a name the package
# gives is judged by app/lowpkg/__init__.py (low, allowed), a name it does not give by the path app/lowpkg/<name>.py
# (rest, forbidden)
PACKAGE_FILE = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
DEFINED = "\n\ndef f():\n    return 1\n\n\ndef g():\n    return 2\n\n\ndef _f():\n    return 3\n"


def _star_verdict(tmp_path, init: str, impl: str, name: str) -> list:
    """The dependency findings of app/low_b.py (`from .lowpkg import <name>`) when app/lowpkg/__init__.py is init and
    app/lowpkg/impl.py is impl"""
    statement = f"from .lowpkg import {name}"
    files = {"app/__init__.py": "", "app/lowpkg/__init__.py": init, "app/lowpkg/impl.py": impl,
             "app/low_b.py": statement + "\n"}
    guard = Headrace(str(_project(tmp_path, PACKAGE_FILE, files)))
    return [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]


@pytest.mark.parametrize("impl, name, bound", [
    ("__all__ = ['g']\n__all__.append('f')\n" + DEFINED, "f", True),
    ("__all__ = ['g']\n__all__.extend(['f'])\n" + DEFINED, "f", True),
    ("__all__ = ['g']\n__all__.append('h')\n" + DEFINED, "missing", True),
    ("__all__ = ['g']\n__all__ += ['_f']\n" + DEFINED, "_f", True),
    ("__all__ = ['g']\n__all__ = sorted(__all__)\n" + DEFINED, "_f", True),
    ("__all__ = ['g']\nif True:\n    __all__.insert(0, '_f')\n" + DEFINED, "_f", True),
    ("__all__ = ['g']\n" + DEFINED, "f", False),
    ("__all__ = ['g']\n" + DEFINED, "_f", False),
    ("names = ['g']\n__all__ = names + ['f']\n" + DEFINED, "_f", False),
    ("names = ['g']\n__all__ = names + ['f']\n" + DEFINED, "f", True),
], ids=["append", "extend", "append-any-name", "augmented", "second-not-literal", "insert-in-if", "literal",
        "literal-private", "no-literal-private", "no-literal-public"])
def test_an_all_changed_after_its_literal_assignment_gives_any_name(tmp_path, impl, name, bound):
    """Lens A, A4 (RF12): a star-imported module whose literal __all__ is then changed (+=, .append, .extend, any
    method call on it, a second assignment that is not a literal) is not read as a complete list: it gives any name,
    so __init__.py decides; a literal __all__ left alone gives exactly its names, and a module without a literal
    __all__ its names without a leading underscore, as before. Mutant: the change of __all__ not seen"""
    found = _star_verdict(tmp_path, "from .impl import *\n", impl, name)
    assert found == ([] if bound else [_forbidden("low", "rest", f"from .lowpkg import {name}")])


# ---------- RF11: a relative target of check_dependency is the from form the check judges ----------

RELATIVE_TARGET = """layers:
  - name: facade
    pattern: app/__init__.py
  - name: top
    pattern: app/top*.py
    forbidden_dependencies: [facade, x]
  - name: x
    pattern: app/x/**
"""
RELATIVE_FILES = {"app/__init__.py": "", "app/core/x.py": "X = 1\n", "app/sub/__init__.py": "",
                  "app/sub/top_deep.py": "from .. import core\n", "app/top_rel.py": "from . import core\n",
                  "app/top_abs.py": "from app import core\n"}


@pytest.mark.parametrize("source, target, verdict", [
    ("app/top_rel.py", ".core", ("facade", True)),
    ("app/sub/top_deep.py", "..core", ("facade", False)),
    ("app/top_abs.py", "app.core", ("unknown", False)),
], ids=["dot", "two-dots", "absolute-unchanged"])
def test_a_relative_target_naming_a_namespace_directory_is_the_from_form(tmp_path, source, target, verdict):
    """Lens A, A2 (RF11): app/core/ is a directory without __init__.py; a relative target has no `import` form, so
    `.core` is judged as `from . import core` (and `..core` as `from .. import core`), the statement the check reports
    as forbidden; an absolute target keeps the import form (RL6). Mutant: the import form for a relative target"""
    guard = Headrace(str(_project(tmp_path, RELATIVE_TARGET, RELATIVE_FILES)))
    found = CheckDependencyTool().execute_tool(guard, {"source": source, "target": target})
    assert (found["target_layer"], found["is_forbidden"]) == verdict
    if source == "app/top_rel.py":
        assert [v.message for v in guard.check_file(source).violations if v.type == "dependency"] == [
            _forbidden("top", "facade", "from . import core")]


# ---------- RF13: the sentences lens A's surviving mutants could break unnoticed (A9) ----------

@pytest.mark.parametrize("impl, name, bound", [
    ("from . import f\n__all__ = ['f', 'g']\n\n\ndef g():\n    return 2\n", "f", False),
    ("__all__ = ['g']\n__all__ = ['g', 'f']\n" + DEFINED, "f", True),
    ("__all__ = ('g',)\n" + DEFINED, "f", False),
    ("__all__ = ('g', '_f')\n" + DEFINED, "_f", True),
], ids=["all-names-the-submodule", "all-bound-twice", "tuple-all", "tuple-all-private"])
def test_what_the_all_of_a_star_imported_module_gives(tmp_path, impl, name, bound):
    """Lens A, A9: a name the star-imported module's __all__ lists but binds only as the package's own submodule
    (`from . import f`) is no member; an __all__ bound twice by literals is no literal __all__ (the public names);
    a tuple __all__ is a literal one. Mutants: `- (submodules - given)` removed; `== 1` read as `>= 1`; a tuple not
    taken as literal"""
    found = _star_verdict(tmp_path, "from .impl import *\n", impl, name)
    assert found == ([] if bound else [_forbidden("low", "rest", f"from .lowpkg import {name}")])


def test_an_underscore_name_bound_in_the_init_file_itself_is_a_member(tmp_path):
    """Lens A, A9 (rl1_forms case private-direct): `_f` defined in app/lowpkg/__init__.py is a member, whatever its
    leading underscore (only a star import leaves underscore names out). Mutant: underscore names of __init__.py
    dropped"""
    assert _star_verdict(tmp_path, "def _f():\n    return 1\n", "", "_f") == []


@pytest.mark.parametrize("kind", ["size", "mtime"])
def test_a_change_of_size_alone_or_of_modification_time_alone_is_seen(tmp_path, kind):
    """Lens A, A9 (RL3: size and modification time): with a scope that leaves app/lowpkg/__init__.py out (so no scan
    sees it change), an edit that keeps the modification time but changes the size, and a same-size edit that moves
    the modification time, are each seen by the next check. Mutants: the stamp is the size alone; the stamp is the
    modification time alone"""
    root = _project(tmp_path, SCOPED, {"app/__init__.py": "", "app/lowpkg/__init__.py": "def g():\n    return 1\n",
                                              "app/low_b.py": "from .lowpkg import f\n"})
    guard = Headrace(str(root))
    error = [_forbidden("low", "rest", "from .lowpkg import f")]
    assert [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"] == error
    if kind == "size":
        _apply(root, ("keep", "app/lowpkg/__init__.py", "def f():\n    return 11\n"))
    else:
        _apply(root, ("write", "app/lowpkg/__init__.py", "def f():\n    return 1\n"))
    assert [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"] == []


NAMESPACE_DIRECTORY = """layers:
  - name: facade
    pattern: app/__init__.py
  - name: top
    pattern: app/top*.py
    forbidden_dependencies: [facade]
"""


def test_check_dependency_reads_a_namespace_directory_of_a_namespace_package_as_its_import(tmp_path):
    """Lens A, A9 (`_names_a_directory`, the branch of the derived forms): app/ and app/core/ have no __init__.py;
    `check_dependency app.core` is answered as `import app.core` (its directory form app/core/__init__.py, in no
    layer), not as `from app import core`, whose directory form app/__init__.py is the forbidden facade. Mutant: that
    branch answers False"""
    root = _project(tmp_path, NAMESPACE_DIRECTORY, {"app/core/x.py": "X = 1\n", "app/top.py": "import app.core\n"})
    guard = Headrace(str(root))
    verdict = CheckDependencyTool().execute_tool(guard, {"source": "app/top.py", "target": "app.core"})
    assert (verdict["target_layer"], verdict["is_forbidden"]) == ("unknown", False)
    assert [v for v in guard.check_file("app/top.py").violations if v.type == "dependency"] == []


SECOND_DIRECTORY_FORM = """layers:
  - name: core
    pattern: src/app/core/__init__.py
  - name: top
    pattern: app/top.py
    forbidden_dependencies: [core]
"""


def test_step_d_tries_every_directory_form(tmp_path):
    """Lens A, A9 (step d, `_classify_choices`): `import app.core` where both app/core/ and src/app/core/ are
    directories without __init__.py derives two directory forms; the first in no layer, the second in `core`, which
    decides. Mutant: only the first directory form tried"""
    root = _project(tmp_path, SECOND_DIRECTORY_FORM, {"app/core/x.py": "X = 1\n", "src/app/core/y.py": "Y = 1\n",
                                                      "app/top.py": "import app.core\n"})
    guard = Headrace(str(root))
    assert [v.message for v in guard.check_file("app/top.py").violations if v.type == "dependency"] == [
        _forbidden("top", "core", "import app.core")]


# ---------- RF14: the CHANGELOG says what the code does about star imports ----------

def test_the_changelog_does_not_say_that_any_star_import_gives_every_name():
    """Lens A, A6 (RF14): the D1 line of the unreleased section says a name a star import gives is judged by
    `pkg/__init__.py`, not that a star import in `__init__.py` makes every name its own (a star import of a project
    module that does not give the name leaves it unbound). Mutant: the old wording"""
    text = (Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "binds the name (or has a star import or a module-level `__getattr__`)" not in text
    assert ("its `__init__.py` binds the name or gives it through a star import (or has a module-level `__getattr__`), "
            "it has the layer of `pkg/__init__.py`") in text
