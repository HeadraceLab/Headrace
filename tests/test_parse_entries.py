"""Which parse of Python runs under the guard (design K8, F3; row C05b-16, line L3 step 1).

utils.parse_python_ast is the one entry of Python's parse: it asks parse_isolation.guard first, which refuses a
source whose parse would cost too much (a dotted import name of more segments than budgets.DOTTED_SEGMENTS, a name
or a file too heavy) and trial-parses a suspicious one in a child under limits. The shapes the function length check
does not measure (core_shapes_python: a lambda outside every def) were read by a bare ast.parse of the content when
the caller held no tree (on the road of skipped_checks, before that list was the check's own), so content the guard refuses was
parsed in this process all the same. After: the shapes ask parse_python_ast; refused or failed, the content holds no
shapes here (the file's own result holds the parse error), and a transient failure (machine state) is not
remembered. The guard: every place of src/headrace that turns text into Python's tree is one of a closed list
(tests/_parse_entries_allowed.json), each with its reason.
"""
import ast
import json
import os

import pytest

from headrace import Headrace, core_shapes_python, utils
from headrace.core_shapes_python import MODULE_LEVEL, python_shapes

SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "headrace")
ALLOWED = os.path.join(os.path.dirname(__file__), "_parse_entries_allowed.json")
MODE_ENV = "HEADRACE_PARSE_ISOLATION"

# A dotted import name of 300 segments: above budgets.DOTTED_SEGMENTS (256), which the guard refuses at every level
# but off; with a lambda at module level, the shape the check names
REFUSED = "import " + ".".join(["a"] * 300) + "\nkey = lambda x: x\n"
ACCEPTED = "import a.b\nkey = lambda x: x\n"


def _forget():
    """Empty the memo of the shapes of a source (its cached function: _shapes_of_source after the mend,
    _parsed_shapes before it)"""
    getattr(core_shapes_python, "_shapes_of_source", core_shapes_python._parsed_shapes).cache_clear()


def _shape_notes(notes):
    """The function length notes of unmeasured shapes (core_language_notes.ShapesNote)"""
    return [note for note in notes if getattr(note, "shapes", None) and note.check == "function length"]


def _guard(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("language: python\n", encoding="utf-8")
    return Headrace(str(tmp_path))


@pytest.fixture
def parses(monkeypatch):
    """The texts ast.parse is given while the test runs (each parsed as before)"""
    monkeypatch.setenv(MODE_ENV, "suspicious")  # the guard's default level, whatever the matrix runs at
    _forget()
    given, parse = [], ast.parse

    def recorded(source, *args, **kwargs):
        given.append(source)
        return parse(source, *args, **kwargs)
    monkeypatch.setattr(ast, "parse", recorded)
    yield given
    _forget()


def test_content_the_guard_refuses_is_not_parsed_by_another_road(tmp_path, parses):
    """C05b-16: skipped_checks of Python content whose parse the guard refuses gives no shape note, and ast.parse never
    reads the content (today the shapes parse it bare and name its lambda). Mutant: _parsed_shapes calls ast.parse"""
    notes = _guard(tmp_path).skipped_checks("m.py", REFUSED)
    assert not [source for source in parses if isinstance(source, str) and ".a.a.a.a" in source], \
        "ast.parse read content the guard refuses"
    assert _shape_notes(notes) == [], notes


def test_content_the_guard_lets_through_keeps_its_shape_note(tmp_path, parses):
    """The twin: the same lambda in content the guard lets through is named, as today"""
    notes = _shape_notes(_guard(tmp_path).skipped_checks("m.py", ACCEPTED))
    assert len(notes) == 1 and notes[0].shapes == (MODULE_LEVEL,), notes


def test_the_shapes_ask_the_one_entry_of_the_parse(monkeypatch):
    """The shapes of content with no tree are read from the tree utils.parse_python_ast gives. Mutant: ast.parse"""
    _forget()
    asked, entry = [], utils.parse_python_ast
    monkeypatch.setattr(utils, "parse_python_ast", lambda source, *a, **k: asked.append(source) or entry(source, *a, **k))
    assert python_shapes(ACCEPTED) == {MODULE_LEVEL}
    assert asked == [ACCEPTED]
    _forget()


def test_a_refused_parse_holds_no_shapes(monkeypatch):
    """A refusal of the guard (TooComplex, a MemoryError that does not depend on the machine): no shapes"""
    from headrace.parse_isolation import TooComplex
    _forget()

    def refuse(source, *args, **kwargs):
        raise TooComplex("code too complex", transient=False)
    monkeypatch.setattr(utils, "parse_python_ast", refuse)
    assert python_shapes(ACCEPTED) == frozenset()
    _forget()


def test_a_transient_failure_is_not_remembered(monkeypatch):
    """A failure that depends on the machine (transient: a trial parse over its time, the parse thread gone) gives no
    shapes for that call only; the next call parses again. Mutant: the failure is remembered by the cache"""
    _forget()
    entry, calls = utils.parse_python_ast, []

    def once_transient(source, *args, **kwargs):
        calls.append(source)
        if len(calls) == 1:
            error = MemoryError("the parse thread exited")
            error.transient = True
            raise error
        return entry(source, *args, **kwargs)
    monkeypatch.setattr(utils, "parse_python_ast", once_transient)
    assert python_shapes(ACCEPTED) == frozenset()
    assert python_shapes(ACCEPTED) == {MODULE_LEVEL}
    _forget()


# ---------- the guard: every place that turns text into Python's tree ----------

def _names(tree):
    """(the names that stand for the module ast, the names that stand for each of its parse functions, the names of
    the built-in compile): import ast [as x], from ast import parse [as p], literal_eval"""
    modules, functions = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {alias.asname or alias.name for alias in node.names if alias.name == "ast"}
        elif isinstance(node, ast.ImportFrom) and node.module == "ast":
            functions.update({alias.asname or alias.name: f"ast.{alias.name}" for alias in node.names
                              if alias.name in ("parse", "literal_eval")})
    return modules, functions


def _road(node, modules, functions):
    """The road a call takes into Python's tree ("ast.parse", "ast.literal_eval", "compile"), None for another call"""
    if not isinstance(node, ast.Call):
        return None
    func = node.func
    if isinstance(func, ast.Attribute) and func.attr in ("parse", "literal_eval") \
            and isinstance(func.value, ast.Name) and func.value.id in modules:
        return f"ast.{func.attr}"
    if isinstance(func, ast.Name):
        return functions.get(func.id) or ("compile" if func.id == "compile" else None)
    return None


def _places(tree, owner=""):
    """(the dotted owner, node) of every node below tree: the owner is the path of defs and classes that holds it, and
    at module level the variable an assignment gives its value to (a child script's text)"""
    for child in ast.iter_child_nodes(tree):
        inner = owner
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            inner = f"{owner}.{child.name}" if owner else child.name
        elif not owner and isinstance(child, ast.Assign) and len(child.targets) == 1 \
                and isinstance(child.targets[0], ast.Name):
            inner = child.targets[0].id
        yield inner, child
        yield from _places(child, inner)


def _found(tree, owner=""):
    """{(owner, road): calls} of a tree, with those of the program texts its string constants hold (a child script)"""
    modules, functions = _names(tree)
    found = {}
    for place, node in _places(tree, owner):
        road = _road(node, modules, functions)
        if road:
            found[(place or "<module>", road)] = found.get((place or "<module>", road), 0) + 1
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and "ast." in node.value:
            try:
                script = ast.parse(node.value)
            except (SyntaxError, ValueError):
                continue  # words about the parse (a docstring, a message), not a program
            for key, count in _found(script, place).items():
                found[key] = found.get(key, 0) + count
    return found


def test_python_s_tree_is_made_only_at_the_reviewed_places():
    """Python source of the repository reaches Python's parser only through utils.parse_python_ast, under the guard;
    each other place is reviewed, its reason beside it, and an entry whose place is gone leaves the list. A new place
    asks parse_python_ast or is reviewed. Mutant: core_shapes_python._parsed_shapes calls ast.parse"""
    with open(ALLOWED, encoding="utf-8") as handle:
        allowed = {(entry["module"], entry["function"], entry["road"]): entry["calls"]
                   for entry in json.load(handle)["allowed"]}
    found = {}
    for folder, _, files in os.walk(SOURCE):
        for name in sorted(files):
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            module = os.path.relpath(path, SOURCE)[:-3].replace(os.sep, ".")
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            found.update({(module, place, road): count for (place, road), count in _found(tree).items()})
    assert found == allowed, (sorted(set(found) - set(allowed)), sorted(set(allowed) - set(found)),
                              sorted(key for key in set(found) & set(allowed) if found[key] != allowed[key]))


def test_the_guard_sees_every_road():
    """The guard's own reading, on a sample: each road by each spelling, and a child script's text; words about the
    parse in a docstring are none"""
    sample = ast.parse(
        'import ast as a\nfrom ast import parse as p, literal_eval\n'
        'def f(x):\n    """ast.parse(x) is the entry"""\n    return a.parse(x), p(x), literal_eval(x), compile(x, "", "exec")\n'
        'SCRIPT = "import ast\\ndef run():\\n    ast.parse(data)\\n"\n'
        'class C:\n    def g(self, x):\n        return x.parse()\n')
    assert _found(sample) == {("f", "ast.parse"): 2, ("f", "ast.literal_eval"): 1, ("f", "compile"): 1,
                              ("SCRIPT.run", "ast.parse"): 1}


# ---------- a failed parse is said as the check says it (the look's k8l3-3) ----------

def _failing_for(monkeypatch, marker):
    """utils.parse_python_ast failing for a source that holds marker with a transient MemoryError (the parse thread
    gone, a trial parse over its time: machine state), as the guard does under load; the parses of it counted"""
    entry, failed = utils.parse_python_ast, []

    def failing(source, *args, **kwargs):
        if marker in source:
            failed.append(source)
            error = MemoryError("the parse thread exited unexpectedly")
            error.transient = True
            raise error
        return entry(source, *args, **kwargs)
    monkeypatch.setattr(utils, "parse_python_ast", failing)
    return failed


def test_a_failed_parse_is_said_in_skipped_checks_as_the_check_says_it(tmp_path, monkeypatch):
    """k8l3-3: where the parse of the content fails for the machine, skipped_checks and the check of the same
    content agree, since the one makes the other: it stops at a parse error and names no shape, from its one parse
    (core._readable_source); the content is parsed once by skipped_checks, not once for each shape. Mutant: the shapes
    parse again"""
    monkeypatch.setenv(MODE_ENV, "suspicious")
    _forget()
    guard = _guard(tmp_path)
    failed = _failing_for(monkeypatch, "key = lambda")
    notes = guard.skipped_checks("m.py", ACCEPTED)
    asked = len(failed)
    result = guard.check_new_code("m.py", ACCEPTED)
    assert [v for v in result.violations if v.type == "parse_error"], result.violations
    assert _shape_notes(notes) == _shape_notes(result.skipped_checks) == []
    assert asked == 1, asked
    _forget()


def test_a_failed_parse_is_made_once_in_a_project_with_rust_files_too(tmp_path, monkeypatch):
    """There other checks read the edges too; the check stops at the parse error before them, after one parse"""
    monkeypatch.setenv(MODE_ENV, "suspicious")
    _forget()
    _guard(tmp_path)
    (tmp_path / ".headrace" / "rules.yaml").write_text("language: [python, rust]\n", encoding="utf-8")
    guard = Headrace(str(tmp_path))
    failed = _failing_for(monkeypatch, "key = lambda")
    guard.skipped_checks("m.py", ACCEPTED)
    assert len(failed) == 1, len(failed)
    _forget()


@pytest.mark.parametrize("rules", ["language: python\n",
                                   "language: [python, rust]\nforbidden_packages: [requests]\n"],
                         ids=["python", "with rust and a rule"])
def test_content_that_parses_is_parsed_once_for_the_checks_and_once_for_its_scan_entry(tmp_path, monkeypatch, rules):
    """The second is the question whether the scan can read the content (core_cycles._unread_entry, ledger row N-17),
    which the check asks with the same entry; no step parses it again, the dependency check of a project with Rust
    files among them (it reads the tree it is handed)"""
    monkeypatch.setenv(MODE_ENV, "suspicious")
    _forget()
    _guard(tmp_path)
    (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    guard, entry, asked = Headrace(str(tmp_path)), utils.parse_python_ast, []

    def counted(source, *args, **kwargs):
        asked.append(source)
        return entry(source, *args, **kwargs)
    monkeypatch.setattr(utils, "parse_python_ast", counted)
    assert _shape_notes(guard.skipped_checks("m.py", ACCEPTED))
    assert len(asked) == 2, asked
    _forget()


def test_a_parse_that_succeeds_names_the_shape_on_both_roads(tmp_path, monkeypatch):
    """The twin: the parse succeeds, and skipped_checks and the check name the same shape note"""
    monkeypatch.setenv(MODE_ENV, "suspicious")
    _forget()
    guard = _guard(tmp_path)
    notes = _shape_notes(guard.skipped_checks("m.py", ACCEPTED))
    assert notes and notes == _shape_notes(guard.check_new_code("m.py", ACCEPTED).skipped_checks)
    _forget()
