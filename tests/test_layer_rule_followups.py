"""The Python layer rule after the follow-up round of 2026-11-13 (cluster P, rulings P1-P6).

P1: within one check operation the resolution of a module to a project file (by the importer's directory and the
module) and the layer of a path are each worked out once; the memos live exactly as long as the operation.

Each docstring names the ruling and the mutant the test catches.
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.checkers import dependency_classify
from headrace.checkers.base import parse_python
from headrace.checkers.package_names import check_operation, current_operation
from _timing import fastest as _best


def _project(root: Path, rules, files: dict) -> Path:
    for rel, text in {**({".headrace/rules.yaml": rules} if rules else {}), **files}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- P1: two memos within one check operation ----------

FACADE_RULES = """layers:
  - {name: pkg, pattern: 'app/pkg/**'}
  - {name: imp, pattern: 'app/imp/**', forbidden_dependencies: [other]}
  - {name: other, pattern: 'app/other/**'}
"""


def _facade_tree(root: Path, directories: int, per_directory: int) -> list:
    """app/pkg/__init__.py binds many names; each importer of app/imp/d<i>/ imports a name of its own from app.pkg
    (so no two importers judge the same candidates) and app.other.x; the importers' paths"""
    count = directories * per_directory
    files = {"app/__init__.py": "", "app/other/__init__.py": "", "app/other/x.py": "X = 1\n",
             "app/pkg/__init__.py": "".join(f"n{k} = {k}\n" for k in range(count))}
    importers = []
    for d in range(directories):
        files[f"app/imp/d{d}/__init__.py"] = ""
        for f in range(per_directory):
            k = d * per_directory + f
            importers.append(f"app/imp/d{d}/f{f}.py")
            files[importers[-1]] = f"from app.pkg import n{k}\nimport app.other.x\n"
    _project(root, FACADE_RULES, files)
    return importers


class _Counted:
    """A compiled layer glob that counts its matches"""

    def __init__(self, compiled, counts):
        self.compiled, self.counts = compiled, counts

    def match(self, text):
        self.counts["layer"] += 1
        return self.compiled.match(text)


@pytest.fixture
def counted(tmp_path):
    """A facade tree of 4 directories x 25 importers; (guard, checker, importers, counts): counts["resolve"] are the
    resolver's lookups, counts["layer"] the glob matches of the layer patterns"""
    importers = _facade_tree(tmp_path, 4, 25)
    guard = Headrace(str(tmp_path))
    dep = guard._checker.dep_checker
    # The scan (and the trend record it writes, which takes the layer edges) runs before anything is counted
    ctx = dep._context(guard.project_map)
    counts = {"resolve": 0, "layer": 0}
    dep._layer_globs = [(_Counted(compiled, counts), name) for compiled, name in dep._layer_globs]
    real = ctx.resolver.resolve

    def resolve(importer, module):
        counts["resolve"] += 1
        return real(importer, module)
    ctx.resolver.resolve = resolve
    return guard, dep, importers, counts


def test_one_operation_resolves_a_module_from_one_directory_once(counted):
    """P1: 100 importers in 4 directories import 100 different names from app.pkg and app.other.x; within one
    layer_edges call each (directory, module) is resolved once: app.pkg.n<k> 100 times (one per name), app.pkg and
    app.other.x 4 times each (one per directory), not 100 times each. Mutant: the resolution memo off"""
    guard, dep, importers, counts = counted
    assert dep.layer_edges(guard.project_map) == [("imp", "other"), ("imp", "pkg")]
    assert counts["resolve"] <= 100 + 4 + 4, counts


def test_one_operation_matches_the_layer_of_a_path_once(counted):
    """P1: within one layer_edges call the layer patterns are matched once per path: the 100 importers and the two
    files they reach, not once per import. Mutant: the layer memo off"""
    guard, dep, importers, counts = counted
    dep.layer_edges(guard.project_map)
    paths = len(importers) + 2
    assert counts["layer"] <= paths * len(dep._layer_globs), counts


def test_the_check_of_every_file_in_one_operation_shares_the_memos(counted):
    """P1: the check of each importer within one operation (a scan snapshot, as the directory mode of headrace check)
    shares the two memos: the same counts as one layer_edges call. Mutant: a memo kept per call of the checker"""
    guard, dep, importers, counts = counted
    with guard.scan_snapshot():
        found = [v.message for rel in importers for v in guard.check_file(rel).violations if v.type == "dependency"]
    assert found == ["dependency from the 'imp' layer on the 'other' layer is forbidden (import app.other.x)"] * 100
    assert counts["resolve"] <= 100 + 4 + 4, counts
    assert counts["layer"] <= (len(importers) + 2) * len(dep._layer_globs), counts


def test_the_memos_live_exactly_as_long_as_the_operation(counted):
    """P1: a memo is not used after its operation ends: two layer_edges calls, each its own operation, resolve and
    match as much as one does twice; two calls within one operation as much as one. Mutant: the memos kept beyond
    the operation"""
    guard, dep, importers, counts = counted
    dep.layer_edges(guard.project_map)
    once = dict(counts)
    assert once["resolve"] >= 100 and once["layer"] >= 100, once
    dep.layer_edges(guard.project_map)
    assert counts == {key: 2 * value for key, value in once.items()}, (once, counts)
    counts.update(resolve=0, layer=0)
    with check_operation():
        dep.layer_edges(guard.project_map)
        dep.layer_edges(guard.project_map)
    assert counts == once, (once, counts)


def test_outside_every_operation_nothing_is_memoized(counted):
    """P1: outside every check operation (the classification called directly) each lookup resolves and matches
    again. Mutant: a memo kept without an operation"""
    guard, dep, importers, counts = counted
    ctx = dep._context(guard.project_map)
    for _ in range(2):
        assert dep._classify_choices(ctx, importers[0], ["app.pkg.n0", "app.pkg"], "python") == "pkg"
        assert dep._get_layer("app/pkg/__init__.py") == "pkg"
    first = dict(counts)
    assert dep._classify_choices(ctx, importers[0], ["app.pkg.n0", "app.pkg"], "python") == "pkg"
    assert counts["resolve"] > first["resolve"] and counts["layer"] > first["layer"], (first, counts)


def test_the_resolution_memo_keeps_the_directory_and_the_module_apart(tmp_path):
    """P1: the memo's key is the importer's directory and the module: a relative import from two directories reaches
    two files, and two modules from one directory two files. Mutant: the key without the directory or the module"""
    _project(tmp_path, """layers:
  - {name: one, pattern: 'app/one/**'}
  - {name: two, pattern: 'app/two/**'}
  - {name: low, pattern: 'app/low/**', forbidden_dependencies: [one, two]}
""", {"app/__init__.py": "", "app/one/__init__.py": "", "app/one/m.py": "from .n import X\n",
      "app/one/n.py": "X = 1\n", "app/two/__init__.py": "", "app/two/m.py": "from .n import X\n",
      "app/two/n.py": "X = 2\n", "app/low/__init__.py": "",
      "app/low/a.py": "from app.one.n import X\nfrom app.two.n import X\n"})
    guard = Headrace(str(tmp_path))
    dep = guard._checker.dep_checker
    with check_operation():
        assert dep.layer_of_import("app/one/m.py", ".n.X", guard.project_map) == "one"
        assert dep.layer_of_import("app/two/m.py", ".n.X", guard.project_map) == "two"
        assert dep.layer_of_import("app/low/a.py", "app.one.n.X", guard.project_map) == "one"
        assert dep.layer_of_import("app/low/a.py", "app.two.n.X", guard.project_map) == "two"
        found = guard.check_file("app/low/a.py").violations
    assert sorted(v.message for v in found if v.type == "dependency") == [
        "dependency from the 'low' layer on the 'one' layer is forbidden (from app.one.n import X)",
        "dependency from the 'low' layer on the 'two' layer is forbidden (from app.two.n import X)"]


def test_the_layer_edges_of_a_facade_tree_are_linear(tmp_path):
    """P1, the house rule: layer_edges and the check of every importer within one operation on a facade tree four
    times as large take at most 8 times as long (fastest of five, floor 100 ms)"""
    def costs(root, directories):
        importers = _facade_tree(root, directories, 25)
        guard = Headrace(str(root))
        dep, project_map = guard._checker.dep_checker, guard.project_map

        def edges():
            dep._context_cache = None
            dep.layer_edges(project_map)

        def directory():
            with guard.scan_snapshot():
                for rel in importers:
                    guard.check_file(rel)
        return _best(edges), _best(directory)
    small = costs(tmp_path / "small", 8)
    large = costs(tmp_path / "large", 32)
    for before, after in zip(small, large):
        assert after <= 8 * max(before, 0.1), (small, large)


# ---------- P5: the two surviving mutants of RF9 (final check of RFB, R2) ----------

def test_one_check_of_a_file_by_the_checker_alone_is_one_operation(tmp_path, monkeypatch):
    """P5 (R2, m6): DependencyChecker.check called with nothing around it is one check operation: the six files read
    for app.pkg's names are stat'ed once for the ten names one file imports from it, not once per name (60). Mutant:
    @one_operation removed from the checker's check"""
    files = {"app/__init__.py": "", "app/imp/__init__.py": "", "app/other/x.py": "X = 1\n",
             "app/pkg/__init__.py": "".join(f"from .m{i} import *\n" for i in range(5))}
    for i in range(5):
        files[f"app/pkg/m{i}.py"] = "".join(f"n{i}_{j} = {j}\n" for j in range(2))
    code = "".join(f"from app.pkg import n{i}_{j}\n" for i in range(5) for j in range(2))
    files["app/imp/f.py"] = code
    _project(tmp_path, FACADE_RULES, files)
    guard = Headrace(str(tmp_path))
    dep, project_map = guard._checker.dep_checker, guard.project_map
    seen, stats, real = [], [], dependency_classify._file_stamp
    monkeypatch.setattr(dependency_classify, "_file_stamp", lambda root, path: stats.append(path) or real(root, path))
    real_check = dep._check_python
    monkeypatch.setattr(dep, "_check_python", lambda *args: seen.append(current_operation()) or real_check(*args))
    assert current_operation() is None
    assert dep.check("app/imp/f.py", code, project_map, parse_python(code, "app/imp/f.py")[0]) == []
    assert seen and seen[0] is not None
    assert len(stats) <= 6, stats


def test_outside_every_operation_each_lookup_sees_a_change_of_the_package(tmp_path):
    """P5 (R2, m7): outside every check operation (the classification called directly) the stamps are not kept, so
    each lookup sees a change of app/pkg/__init__.py: `f` not bound (the derived path app/pkg/f.py decides: sub),
    then bound (the package decides: pkg), then not bound again. Mutant: the stamps kept outside an operation (the
    names used there would never see a change)"""
    _project(tmp_path, """layers:
  - {name: sub, pattern: 'app/pkg/f.py'}
  - {name: pkg, pattern: 'app/pkg/__init__.py'}
""", {"app/__init__.py": "", "app/pkg/__init__.py": "", "app/imp.py": "from app.pkg import f\n"})
    guard = Headrace(str(tmp_path))
    dep = guard._checker.dep_checker
    ctx = dep._context(guard.project_map)
    init = tmp_path / "app/pkg/__init__.py"
    found = []
    for text in ("", "def f():\n    return 1\n", "G = 1\n"):
        init.write_text(text, encoding="utf-8")
        assert current_operation() is None
        found.append(dep._classify_choices(ctx, "app/imp.py", ["app.pkg.f", "app.pkg"], "python"))
    assert found == ["sub", "pkg", "sub"]


# ---------- P2: a public operation scope for Python API callers ----------

def _star_package(root: Path, importers: int) -> list:
    """app/pkg/__init__.py star-imports five modules; each importer imports two names from app.pkg; their paths"""
    files = {"app/__init__.py": "", "app/imp/__init__.py": "", "app/other/x.py": "X = 1\n",
             "app/pkg/__init__.py": "".join(f"from .m{i} import *\n" for i in range(5))}
    for i in range(5):
        files[f"app/pkg/m{i}.py"] = "".join(f"n{i}_{j} = {j}\n" for j in range(2))
    paths = []
    for k in range(importers):
        paths.append(f"app/imp/f{k}.py")
        files[paths[-1]] = f"from app.pkg import n{k % 5}_0\nfrom app.pkg import n{k % 5}_1\n"
    _project(root, FACADE_RULES, files)
    return paths


def test_the_calls_inside_one_operation_check_the_package_files_once(tmp_path, monkeypatch):
    """P2: twenty checks of a file (Headrace.check_file, and the checker's check as RFB's loop calls it) inside one
    Headrace.operation() stat the six files read for app.pkg's names once in all; without it each check is an operation
    of its own and stats them again. Mutant: operation() without a check operation"""
    paths = _star_package(tmp_path, 20)
    guard = Headrace(str(tmp_path))
    dep, project_map = guard._checker.dep_checker, guard.project_map
    sources = {rel: (tmp_path / rel).read_text(encoding="utf-8") for rel in paths}
    stats, real = [], dependency_classify._file_stamp
    monkeypatch.setattr(dependency_classify, "_file_stamp", lambda root, path: stats.append(path) or real(root, path))

    def checks():
        for rel, code in sources.items():
            assert dep.check(rel, code, project_map, parse_python(code, rel)[0]) == []
            assert not [v for v in guard.check_file(rel).violations if v.type == "dependency"]
    checks()
    alone = len(stats)
    assert alone >= 20 * 6, alone
    stats.clear()
    with guard.operation():
        checks()
    assert len(stats) <= 6, stats


def test_a_nested_operation_joins_the_outer_one(tmp_path, monkeypatch):
    """P2: inside Headrace.operation() every call runs in one operation, a nested operation() and a scan_snapshot()
    included; after the outermost block none is in progress, and without the block two calls are two operations.
    Mutants: a nested block starting an operation of its own; the operation left open after the block"""
    paths = _star_package(tmp_path, 2)
    guard = Headrace(str(tmp_path))
    dep = guard._checker.dep_checker
    seen, real = [], dep._check_python
    monkeypatch.setattr(dep, "_check_python", lambda *args: seen.append(current_operation()) or real(*args))
    with guard.operation():
        outer = current_operation()
        assert outer is not None
        guard.check_file(paths[0])
        with guard.operation():
            assert current_operation() is outer
            guard.check_file(paths[1])
            with guard.scan_snapshot():
                guard.check_file(paths[0])
        assert current_operation() is outer
    assert current_operation() is None
    assert seen == [outer] * 3
    seen.clear()
    guard.check_file(paths[0]), guard.check_file(paths[1])
    assert len(seen) == 2 and None not in seen and seen[0] is not seen[1]


def test_a_file_changed_inside_the_operation_is_seen_when_it_ends(tmp_path):
    """P2: a package file outside the rules' scope (so the scan results stay as they are) changed inside
    Headrace.operation(): the checks inside it answer for the names of its first lookup; the first check after it sees
    the change. Mutant: the operation left open after the block"""
    _project(tmp_path, """scope: [app/low_*.py]
layers:
  - {name: low, pattern: ['app/pkg/__init__.py', 'app/low_*.py'], forbidden_dependencies: [rest]}
  - {name: rest, pattern: 'app/**'}
""", {"app/__init__.py": "", "app/pkg/__init__.py": "", "app/low_b.py": "from .pkg import f\n"})
    guard = Headrace(str(tmp_path))

    def errors():
        return [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]
    error = ["dependency from the 'low' layer on the 'rest' layer is forbidden (from .pkg import f)"]
    with guard.operation():
        assert errors() == error
        (tmp_path / "app/pkg/__init__.py").write_text("def f():\n    return 1\n", encoding="utf-8")
        assert errors() == error
    assert errors() == []


def test_the_api_reference_documents_the_operation_scope():
    """P2: docs/API.md documents Headrace.operation() in one paragraph, with the sentence that a file changed inside
    the scope is seen when the scope ends, and that the scope is shared by every Headrace call made inside the block
    (the lead's condition on P2)"""
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| `operation()`")]
    assert len(rows) == 1, rows
    assert "A file that is changed inside the scope is seen when the scope ends" in rows[0]
    # The scope is per thread of execution: the calls of another Headrace object inside the block join it as well
    assert "every `Headrace` call made inside the block shares one check operation" in rows[0]


def test_the_api_reference_sends_many_checks_over_one_state_to_the_scan_snapshot():
    """RP-2 (review 1, lens 1, F2): where docs/API.md presents operation(), it says that scan_snapshot() is the way for
    many checks over one state of the project (it is one check operation as well), and that operation() is for calls
    whose scan results must stay live, sharing only the package names and the memos; no number in either row"""
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    operation = [line for line in text.splitlines() if line.startswith("| `operation()`")]
    snapshot = [line for line in text.splitlines() if line.startswith("| `scan_snapshot()`")]
    assert len(operation) == 1 and len(snapshot) == 1, (operation, snapshot)
    assert ("A context manager for Python API callers whose calls must each see the project's current scan results"
            in operation[0])
    assert ("For many checks over one state of the project, use `scan_snapshot()`: it is one check operation as "
            "well, and it walks the project tree once") in operation[0]
    assert "each access of `project_map` still looks for changes in the project tree" in operation[0]
    assert ("the block is one check operation as well (see `operation()`), so it is the way to make many checks "
            "over one state of the project") in snapshot[0]
    assert not any(character.isdigit() for character in operation[0] + snapshot[0])


# ---------- P4: the other module-level changes of a literal __all__ ----------

# app/lowpkg/__init__.py is a layer of its own (with the importers), ahead of a catch-all: a name the package gives
# is judged by it (low, allowed), a name it does not give by the path app/lowpkg/<name>.py (rest, forbidden)
PACKAGE_FILE = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""
DEFINED = "\n\ndef f():\n    return 1\n\n\ndef g():\n    return 2\n\n\ndef _f():\n    return 3\n"


def _star_findings(root: Path, impl: str) -> list:
    """The dependency findings of app/low_b.py (`from .lowpkg import _f`) when app/lowpkg/__init__.py star-imports
    app/lowpkg/impl.py, which is impl: none when the package gives `_f` (any name), one when it does not"""
    files = {"app/__init__.py": "", "app/lowpkg/__init__.py": "from .impl import *\n", "app/lowpkg/impl.py": impl,
             "app/low_b.py": "from .lowpkg import _f\n"}
    guard = Headrace(str(_project(root, PACKAGE_FILE, files)))
    return [v.message for v in guard.check_file("app/low_b.py").violations if v.type == "dependency"]


NOT_GIVEN = ["dependency from the 'low' layer on the 'rest' layer is forbidden (from .lowpkg import _f)"]


@pytest.mark.parametrize("change", [
    "__all__[0] = 'f'", "__all__[1:] = ['f']", "__all__[0] += 'x'", "del __all__[0]", "del __all__[:]",
    "del __all__", "__all__.insert(0, 'f')", "__all__.remove('g')", "__all__.pop()", "__all__.clear()",
    "__all__.sort()", "__all__.reverse()", "if True:\n    __all__[0] = 'f'", "try:\n    del __all__[0]\nexcept IndexError:\n    pass",
], ids=["item", "slice", "item-augmented", "del-item", "del-slice", "del-name", "insert", "remove", "pop", "clear",
        "sort", "reverse", "item-in-if", "del-in-try"])
def test_a_module_level_change_of_a_literal_all_gives_any_name(tmp_path, change):
    """P4 (R1): a module-level statement on __all__ itself that changes the literal list (item or slice assignment,
    del of the name or a part of it, insert, remove, pop, clear, sort, reverse) makes it no complete list: the module
    gives any name, so __init__.py decides (`_f`, in neither list, is given). Mutants: item and slice assignments not
    seen; del not seen"""
    assert _star_findings(tmp_path, "__all__ = ['g', '_p']\n" + change + "\n" + DEFINED) == []


@pytest.mark.parametrize("other", [
    "", "first = __all__[0]", "names = list(__all__)", "other = ['a']\nother[0] = 'b'\ndel other[0]\ndel other",
    "def grow():\n    __all__.append('_f')\n    __all__[0] = '_f'\n    del __all__[0]",
    "alias = __all__\nalias.append('_f')\nalias[0] = '_f'", "copied = [name for name in __all__ if name]",
], ids=["alone", "item-read", "list-of-it", "another-list", "inside-a-function", "through-another-name",
        "comprehension"])
def test_reads_of_a_literal_all_and_changes_not_on_it_at_module_level_keep_it_complete(tmp_path, other):
    """P4: reading __all__, changing another list, and a change inside a function body or through another name
    leave a literal __all__ complete (as on main): `_f` is not given. Mutant: any subscript or name of __all__ read as
    a change"""
    assert _star_findings(tmp_path, "__all__ = ['g', '_p']\n" + other + "\n" + DEFINED) == NOT_GIVEN


def test_config_says_a_module_level_statement_on_all_itself():
    """P4: CONFIG.md names the changes of a literal __all__ that are followed: a module-level statement on `__all__`
    itself"""
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("when a module-level statement on `__all__` itself changes the literal `__all__` of a star-imported "
            "module after it is assigned (`+=`, an assignment that is not a literal, an item or slice assignment, "
            "`del`, or a list method that changes it, such as `.append`, `.extend`, `.insert`, `.remove`, `.pop`, "
            "`.clear`, `.sort` and `.reverse`)") in text


# ---------- P6: the package's own submodule by its dotted name under a nested root ----------

def _nested_findings(root: Path, prefix: str, init: str, parent_init: bool) -> list:
    """The dependency findings of <prefix>app/low_b.py (`from .lowpkg import f`) when <prefix>app/lowpkg/__init__.py
    is init and <prefix>app/ has an __init__.py when parent_init (lens A, A5: tools/rl1_roots.py)"""
    rules = f"""layers:
  - name: low
    pattern: [{prefix}app/lowpkg/__init__.py, {prefix}app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: {prefix}app/**
"""
    files = {prefix + "app/lowpkg/__init__.py": init, prefix + "app/lowpkg/impl.py": "def f():\n    return 1\n",
             prefix + "app/other.py": "def f():\n    return 1\n", prefix + "app/low_b.py": "from .lowpkg import f\n"}
    if parent_init:
        files[prefix + "app/__init__.py"] = ""
    guard = Headrace(str(_project(root, rules, files)))
    return [v.message for v in guard.check_file(prefix + "app/low_b.py").violations if v.type == "dependency"]


NOT_BOUND = ["dependency from the 'low' layer on the 'rest' layer is forbidden (from .lowpkg import f)"]


@pytest.mark.parametrize("prefix", ["backend/", "a/b/"])
@pytest.mark.parametrize("parent_init", [False, True], ids=["namespace-app", "app-init"])
@pytest.mark.parametrize("init, bound", [
    ("from app.lowpkg import f\n", False), ("import app.lowpkg.f as f\n", False), ("from . import f\n", False),
    ("from app.lowpkg import impl as f\n", True), ("from app.other import f\n", True),
    ("from app.lowpkg.impl import *\n", True), ("from lowpkg import f\n", "app-init"),
], ids=["from-dotted", "import-as", "relative", "renamed", "another-module", "star-binds", "from-package-name"])
def test_the_own_submodule_by_its_dotted_name_under_a_nested_root(tmp_path, prefix, parent_init, init, bound):
    """P6 (lens A, A5): in <root>app/lowpkg/__init__.py, `from app.lowpkg import f` and `import app.lowpkg.f as f`
    name the package's own submodule f, also when <root>app/ has no __init__.py (a namespace top package, where the
    dotted name does not resolve): the name is not bound, so the derived path of f (rest) decides, as main reports
    before the submodule is written. A renamed import, an import from another module and a star import of a module
    that binds f still bind it. `from lowpkg import f` names the submodule only where app/ is no package (with an
    app/__init__.py the root the package path gives is above app/), as before. Mutants: the dotted name not resolved
    against the package path's root; a root inside a package accepted"""
    bound = parent_init if bound == "app-init" else bound
    found = _nested_findings(tmp_path, prefix, init, parent_init)
    assert found == ([] if bound else NOT_BOUND)


@pytest.mark.parametrize("parent_init", [False, True], ids=["namespace-app", "app-init"])
@pytest.mark.parametrize("init", ["from app.lowpkg import f\n", "import app.lowpkg.f as f\n"],
                         ids=["from-dotted", "import-as"])
def test_the_dotted_name_matches_whole_directory_names_only(tmp_path, parent_init, init):
    """P6, RP-3 (review 1, lens 1, F4): the package path's root is found at a directory boundary: in
    backend/xapp/lowpkg/__init__.py, `app.lowpkg` is not the package itself (xapp ends with "app" but is another
    directory), so the import binds f as a member, as for any other module. Mutant: the directory's name matched by
    its end (`endswith(tail)`), not by whole directory names"""
    assert _nested_findings(tmp_path, "backend/x", init, parent_init) == []
