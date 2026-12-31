"""The expansion budgets of repair line R-E (design-repair-re-20261212.md, its sections on one expansion budget and on
one table of budgets, rulings 2, 3, 4 and 6): what is built from a text that was read is never larger than what the text
could hold written out. A Swift manifest whose bound arrays, given to its targets, expand past the manifest's size cap
is read as one over the cap is (a warning naming it, its targets not used), through the one function that says an
over-budget refusal; a Rust use tree whose paths expand past the statement limit records nothing, as a statement over
the limit does; MSBuild conditions of nested groups are kept once each, not copied into every item below them.

Each test builds small texts and counts; nothing large is built."""
import ast
import gc
import types
import importlib
import inspect
import logging
from pathlib import Path

import pytest

import headrace

SRC = Path(headrace.__file__).parent


def _module(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        pytest.fail(f"no module {name}: the one table of build budgets does not exist")


def _swift_manifest(targets: int, names: int) -> str:
    deps = "let deps: [Target.Dependency] = [" + ", ".join(f'"Target{i:04d}"' for i in range(names)) + "]\n"
    calls = ",\n".join(f'    .target(name: "T{i}", dependencies: deps)' for i in range(targets))
    return ("// swift-tools-version:5.9\nimport PackageDescription\n" + deps +
            'let package = Package(name: "P", targets: [\n' + calls + "\n])\n")


def test_a_bound_array_given_to_many_targets_stops_at_the_budget(tmp_path, caplog):
    """1,000 names of 10 characters given to 120 targets: 1.2 M characters written out, from a 20 KB manifest"""
    from headrace.swift_package_files import _read_manifest
    text = _swift_manifest(120, 1000)
    assert len(text) < 30_000
    (tmp_path / "Package.swift").write_text(text, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        found = _read_manifest(str(tmp_path), "Package.swift")
    assert found["targets"] == {}, f"{len(found['targets'])} targets read from a manifest over its budget"
    assert [record.getMessage() for record in caplog.records if "bound arrays" in record.getMessage()] == [
        "Package.swift: its bound arrays, given to each target that names them, come to more than 1048576 "
        "characters, the size limit of the manifest; its targets are not used to resolve Swift imports"]


def test_a_bound_array_within_the_budget_reads_as_before():
    from headrace.swift_manifest import read_package_manifest
    found = read_package_manifest(_swift_manifest(3, 4))
    assert [target["dependencies"] for target in found["targets"].values()] == \
        [[f"Target{i:04d}" for i in range(4)]] * 3


def _use_tree(depth: int, width: int) -> str:
    """use a::{x0, x1, b::{x0, x1, c::{...}}}: every level repeats the whole path above it for each leaf"""
    tree = ""
    for level in reversed(range(depth)):
        leaves = ", ".join(f"leaf{i}" for i in range(width))
        tree = f"segment_{level:03d}::{{{leaves}{', ' + tree if tree else ''}}}"
    return tree


def test_a_use_tree_whose_paths_expand_past_the_statement_limit_records_nothing():
    from headrace.rust_walk import _STATEMENT_LIMIT, _expand_use
    tree = _use_tree(60, 3)
    assert len(tree) < _STATEMENT_LIMIT // 4
    paths = _expand_use(tree)
    assert sum(len(path) for path, _ in paths) <= _STATEMENT_LIMIT, \
        f"{len(paths)} paths, {sum(len(path) for path, _ in paths)} characters from a {len(tree)}-character tree"


def test_the_paths_of_a_wide_use_tree_count_against_the_statement_limit():
    """One long prefix and many leaves: the prefix is built once, the paths repeat it for every leaf"""
    from headrace.rust_walk import _STATEMENT_LIMIT, _expand_use
    tree = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
    assert len(tree) < _STATEMENT_LIMIT // 8
    assert _expand_use(tree) == [], "a use tree whose paths expand past the statement limit recorded paths"


def test_a_use_tree_that_expands_to_exactly_the_limit_is_read_and_one_more_is_not():
    """L1 of the look of 2026-12-18: the budget is "more than" its limit. The prefix a (1 character) and 195 paths
    a::<name>: 194 names of 100 characters (103 a path) and one of 14 (17): 1 + 194 x 103 + 17 = 20,000 exactly; one
    character more in the last name makes 20,001"""
    from headrace.rust_walk import _STATEMENT_LIMIT, _expand_use

    def tree(last: int) -> str:
        return "a::{" + ", ".join([f"n{i:03d}" + "x" * 96 for i in range(194)] + ["z" * last]) + "}"
    exact = _expand_use(tree(14))
    assert 1 + sum(len(path) for path, _ in exact) == _STATEMENT_LIMIT == 20_000 and len(exact) == 195
    assert _expand_use(tree(15)) == []


def test_a_use_tree_within_the_limit_expands_as_before():
    from headrace.rust_walk import _expand_use
    assert _expand_use("a::{b, c::{d, e}, self, *}") == [
        ("a::b", None), ("a::c::d", None), ("a::c::e", None), ("a", None), ("a::*", None)]


# What a walk over the objects the reader keeps does not follow: classes, and the modules and functions behind them
_OUTSIDE = (type, types.ModuleType, types.FunctionType, types.BuiltinFunctionType, types.MethodType)


def _held(root) -> int:
    """The tuple and list slots reachable from root, each object counted once"""
    seen, pending, slots = set(), [root], 0
    while pending:
        value = pending.pop()
        if id(value) in seen or isinstance(value, (str, bytes, int, float, bool, type(None)) + _OUTSIDE):
            continue
        seen.add(id(value))
        if isinstance(value, (tuple, list)):
            slots += len(value)
        pending.extend(gc.get_referents(value))
    return slots


def _nested_conditions(depth: int) -> bytes:
    body = '<ItemGroup Condition="true"><A Include="x" />' * depth + "</ItemGroup>" * depth
    return f'<Project Sdk="Microsoft.NET.Sdk"><ItemGroup>{body}</ItemGroup></Project>'.encode()


def test_nested_condition_groups_keep_linear_memory():
    """16-6: at depth d every item kept a tuple of all d conditions above it (d(d+1)/2 entries)"""
    from headrace.msbuild import msbuild_facts
    counts = [_held(msbuild_facts(_nested_conditions(depth)).items) for depth in (40, 80)]
    assert counts[1] < 3 * counts[0], f"slots held at depth 40 and 80: {counts}"


def test_nested_conditions_still_read_as_before():
    from headrace.csharp_projects import _condition_holds
    from headrace.msbuild import msbuild_facts
    facts = msbuild_facts(_nested_conditions(3))
    assert [len(item[2]) for item in facts.items] == [1, 2, 3]
    assert tuple(facts.items[2][2]) == ("true", "true", "true")
    assert all(_condition_holds(item[2], "P") for item in facts.items)
    falsy = msbuild_facts(b'<Project Sdk="S"><ItemGroup Condition="false"><ItemGroup Condition="true">'
                          b'<A Include="x" /></ItemGroup></ItemGroup></Project>')
    assert not _condition_holds(falsy.items[0][2], "P")



@pytest.mark.parametrize("items", [2, 3])
def test_items_under_one_conditioned_group_follow_the_group_in_each_project(items):
    """16-6's memo: the verdict of a group's condition is kept per project and read again for every item under it. The
    group holds for AppTests and not for App, asked in turn, so a verdict of one project never answers for the other
    and a kept verdict is never lost on the second item"""
    from headrace.csharp_projects import _condition_holds
    from headrace.msbuild import msbuild_facts
    references = "".join(f'<ProjectReference Include="p{i}.csproj" />' for i in range(items))
    facts = msbuild_facts(('<Project Sdk="Microsoft.NET.Sdk"><ItemGroup '
                           'Condition="$(MSBuildProjectName.EndsWith(\'Tests\'))">' + references +
                           "</ItemGroup></Project>").encode())
    for name, held in (("App", False), ("AppTests", True), ("App", False), ("AppTests", True)):
        assert [_condition_holds(item[2], name) for item in facts.items] == [held] * items, name


def test_a_use_tree_over_its_budget_is_said_through_the_one_function(tmp_path, monkeypatch):
    """The designer's recurring condition: a budget reached is named, never dropped in silence. The scan entry of a
    Rust file whose use tree expands past the statement limit says it through budgets.say_cut, the record of the cut
    naming the file and the line (the join with line R-C carries it into the result; design K3, the record of a cut)"""
    budgets = _module("headrace.budgets")
    said = []
    monkeypatch.setattr(budgets, "say_cut", lambda record: said.append(
        (record.file, record.rule, record.at, record.consequence)))
    from headrace import Headrace
    from headrace.rust_walk import _STATEMENT_LIMIT
    tree = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "a"\nversion = "0.1.0"\n', encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text(f"pub fn f() {{}}\n\nuse {tree};\n", encoding="utf-8")
    Headrace(str(tmp_path), language="rust").project_map  # noqa: B018 (the scan)
    assert [(shown, what, at) for shown, what, at, _ in said] == [("src/lib.rs", "rust use trees", 3)], said
    assert "import" in said[0][3], said[0][3]
    assert budgets.limit("rust use trees") == _STATEMENT_LIMIT

def test_every_budget_of_what_is_built_is_a_row_of_the_one_table():
    budgets = _module("headrace.budgets")
    names = {row.name for row in budgets.TABLE}
    assert {"yaml aliases", "swift bound arrays", "rust use trees", "names"} <= names, names
    for row in budgets.TABLE:
        assert row.limit and row.said, row
    made = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) \
                    == "ExpansionBudget":
                kind = node.args[0].value if node.args and isinstance(node.args[0], ast.Constant) else None
                made.append((str(path.relative_to(SRC)), node.lineno, kind))
    assert made, "the extractor found no budget: it finds nothing"
    assert all(kind in names for _, _, kind in made), f"budgets not named in the table: {made}"


def test_one_function_says_every_over_budget_refusal():
    """Ruling 2 and the lead's answer of 2026-12-12: every over-budget refusal of a manifest is said through one
    function (budgets.say_over_budget), so that the join with line R-C changes one place; a use tree's, a cut of the
    file's own content, is made by the function say_over_budget makes its record with (over_budget_cut)"""
    budgets = _module("headrace.budgets")
    assert callable(budgets.say_over_budget)
    callers = []
    for path in sorted(SRC.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        if ("say_over_budget(" in text or "over_budget_cut(" in text) and path.name != "budgets.py":
            callers.append(path.name)
        assert "expands to more than" not in text or path.name == "budgets.py", path
    assert {"swift_package_files.py", "js_workspaces.py", "rust_walk.py"} <= set(callers), callers


def test_a_reader_asks_the_table_for_its_limit_and_passes_no_number():
    """The lead's ruling on point 4 of the look of 2026-12-18: the limits are values of the one table that each reader
    asks; where a limit is a read cap, the row says where the cap is held and its holder passes it (the tests below).
    Every ExpansionBudget and
    every say_over_budget names a row (and a kind of file), never a number"""
    budgets = _module("headrace.budgets")
    from headrace import rust_walk
    assert budgets.limit("rust use trees") == rust_walk._STATEMENT_LIMIT
    assert budgets.limit("names", "file") == budgets.HEAVY_FILE_BUDGET
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if path.name != "budgets.py" and isinstance(node, ast.Call) and getattr(
                    node.func, "id", getattr(node.func, "attr", None)) in ("ExpansionBudget", "say_over_budget",
                                                                           "over_budget_cut"):
                named = node.args[0] if getattr(node.func, "id", None) == "ExpansionBudget" else node.args[1]
                assert isinstance(named, ast.Constant) and named.value in {row.name for row in budgets.TABLE}, (
                    path.name, node.lineno, ast.unparse(node))


def test_a_budget_reached_is_said_in_its_own_words(tmp_path, caplog):
    """L6 of the look of 2026-12-18: the file does not expand, its use tree does, and 20,000 is the limit of a
    statement, not the file's size limit"""
    import logging
    from headrace import Headrace
    tree = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
    (tmp_path / "Cargo.toml").write_text('[package]\nname = "a"\nversion = "0.1.0"\n', encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text(f"pub fn f() {{}}\n\nuse {tree};\n", encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        Headrace(str(tmp_path), language="rust").project_map  # noqa: B018 (the scan)
    said = [record.getMessage() for record in caplog.records if "use tree" in record.getMessage()]
    assert said == ["src/lib.rs: the use tree at line 3 expands to more than 20000 characters, the limit of a "
                    "statement; it records no import, as a statement longer than that limit does"], said


# ---------- Numbers flow down, never up (the lead's ruling of 2026-12-18 on the work order w69) ----------
# budgets is the leaf every recognizer imports: it imports nothing of the package but log.py, when it is loaded and
# when it is called; a file's read cap is passed by its holder (held=), and a bound that is no read cap has its number
# in the table. The dynamic import that followed a reference up into the holders hid a cycle from every guard.

def test_the_table_imports_nothing_of_the_package_but_the_log_when_loaded_or_called():
    """And the notes of the result (line R-C's result_notes, a leaf that imports only visible), through which a budget
    reached is named in the result (point 6 of the work order w69)"""
    from _split import headrace_imports
    path = SRC / "budgets.py"
    assert headrace_imports(path) == {"log", "result_notes"}  # every import, those inside functions too
    assert headrace_imports(path, top_level_only=True) == {"log", "result_notes"}  # all of them at the top
    assert headrace_imports(SRC / "result_notes.py") <= {"visible"}
    tree = ast.parse(path.read_text(encoding="utf-8"))
    by_name = [node.lineno for node in ast.walk(tree) if isinstance(node, (ast.Name, ast.Attribute)) and getattr(
        node, "id", getattr(node, "attr", "")) in ("importlib", "import_module", "__import__")]
    assert by_name == []


def test_a_read_cap_held_elsewhere_is_passed_by_its_holder_and_never_guessed():
    budgets = _module("headrace.budgets")
    with pytest.raises(ValueError, match="rules_file"):
        budgets.limit("yaml aliases", "rules file")
    with pytest.raises(ValueError, match="its holder passes it"):
        budgets.ExpansionBudget("swift bound arrays")
    with pytest.raises(ValueError, match="no value is passed"):
        budgets.limit("rust use trees", held=5)
    assert budgets.limit("swift bound arrays", held=7) == 7
    assert budgets.over_budget_words("yaml aliases", "pnpm-workspace.yaml", held=9).startswith(
        "its aliases, each replaced by what it names, give it more than 9 characters")


_PASSERS = ("limit", "ExpansionBudget", "say_over_budget", "over_budget_cut", "over_budget_words")


def _held_sites():
    """((row, kind), the name passed, the file, its tree) of every place of the package that passes a read cap to the
    table: a call with held= (the row and the kind as that function takes them), and a loader class that sets
    budget_kind and budget_cap (the row "yaml aliases")"""
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "budgets.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", None)) in _PASSERS:
                held = [k.value for k in node.keywords if k.arg == "held"]
                if not held:
                    continue
                if any(isinstance(a, ast.Attribute) and a.attr == "budget_kind" for a in node.args):
                    continue  # a loader asks for its own kind: its kind and cap are held by the class (below)
                first = 1 if getattr(node.func, "id", getattr(node.func, "attr", None)) in (
                    "say_over_budget", "over_budget_cut") else 0
                arguments = [a.value if isinstance(a, ast.Constant) else None for a in node.args]
                row = arguments[first]
                kind = next((k.value.value for k in node.keywords if k.arg == "kind"),
                            arguments[first + 2] if first and len(arguments) > 3 else
                            (arguments[1] if not first and len(arguments) > 1 else "")) or ""
                if isinstance(held[0], ast.Attribute) and getattr(held[0], "attr", "") == "budget_cap":
                    continue  # the loader's own attribute: its value is held by the class (below)
                yield (row, kind), held[0], path, tree
            elif isinstance(node, ast.ClassDef) or isinstance(node, ast.FunctionDef):
                for statement in node.body:
                    if isinstance(statement, ast.Assign) and any(
                            isinstance(t, ast.Tuple) and [getattr(e, "id", "") for e in t.elts] == [
                                "budget_kind", "budget_cap"] for t in statement.targets):
                        kind, cap = statement.value.elts
                        yield ("yaml aliases", kind.value), cap, path, tree


def _names_held(name: ast.AST, where: str, path, tree) -> bool:
    """Whether name is the cap where ('repository_files.FILE_KINDS["<kind>"]') names: that table's row, its cap, with
    the table imported from its module"""
    module, _, table = where.partition(".")
    if ast.unparse(name) != ast.unparse(ast.parse(f"{table}.cap", mode="eval").body):
        return False
    return any(isinstance(node, ast.ImportFrom) and node.level == 1 and node.module == module
               and table.split("[")[0] in [alias.name for alias in node.names] for node in ast.walk(tree))


def test_every_read_cap_held_elsewhere_is_the_constant_its_row_names_and_its_holders_pass():
    budgets = _module("headrace.budgets")
    held_rows = {(row.name, kind): budgets.held_at(row.name, kind) for row in budgets.TABLE
                 for kind in (row.limit if isinstance(row.limit, dict) else ("",))
                 if budgets.held_at(row.name, kind) is not None}
    assert set(held_rows) == {("yaml aliases", "rules file"), ("yaml aliases", "pnpm-workspace.yaml"),
                              ("swift bound arrays", "")}, held_rows
    for where in held_rows.values():
        module, _, table = where.partition(".")
        assert isinstance(eval(f"{table}.cap", vars(importlib.import_module(f"headrace.{module}"))), int), where
    passed = {}
    for key, name, path, tree in _held_sites():
        assert key in held_rows, (key, path.name)
        assert _names_held(name, held_rows[key], path, tree), (key, ast.unparse(name), path.name)
        passed.setdefault(key, []).append(path.name)
    assert set(passed) == set(held_rows), passed
    from headrace import repository_files, yaml_reading
    assert yaml_reading.BoundedSafeLoader.budget_cap == repository_files.FILE_KINDS["rules_file"].cap


def test_a_bound_that_is_no_read_cap_has_its_one_number_in_the_table():
    """The limit of a Rust statement is no file's read cap: its number is the row's, and rust_walk asks it once"""
    budgets = _module("headrace.budgets")
    row = next(row for row in budgets.TABLE if row.name == "rust use trees")
    assert row.limit == 20000
    tree = ast.parse((SRC / "rust_walk.py").read_text(encoding="utf-8"))
    assigned = [node.value for node in tree.body if isinstance(node, ast.Assign)
                and [getattr(t, "id", "") for t in node.targets] == ["_STATEMENT_LIMIT"]]
    assert len(assigned) == 1 and isinstance(assigned[0], ast.Call) and getattr(assigned[0].func, "id", "") == "limit"


# ---------- M2 of the second look: every refusal takes its words from its row, the one copy of them ----------

_SAYERS = ("over_budget_words", "_too_heavy", "say_over_budget", "over_budget_cut")


def _rows_said(root: Path = SRC):
    """(row, kind) of every call below root that says a row's words (_SAYERS), the kind "" where none is given as a
    constant; where each function takes the row (what) and the kind is asked of the function itself"""
    taken = {name: list(inspect.signature(getattr(_module("headrace.budgets"), name)).parameters) for name in _SAYERS}
    for path in sorted(root.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            name = getattr(node, "func", None) and getattr(node.func, "id", getattr(node.func, "attr", None))
            what = taken[name].index("what") if name in _SAYERS else 0
            if isinstance(node, ast.Call) and name in _SAYERS and len(node.args) > what and isinstance(
                    node.args[what], ast.Constant):
                index = taken[name].index("kind")
                kind = node.args[index].value if len(node.args) > index and isinstance(
                    node.args[index], ast.Constant) else next(
                    (k.value.value for k in node.keywords if k.arg == "kind" and isinstance(k.value, ast.Constant)), "")
                yield node.args[what].value, kind


def test_the_kind_a_call_gives_by_position_is_read_where_the_function_takes_it(tmp_path):
    """say_over_budget and over_budget_cut take the kind after the consequence: a reader of the calls that looked one
    argument further took the line for the kind, or found none (k16qtd-6)"""
    (tmp_path / "m.py").write_text(
        'over_budget_words("names", "segments")\n_too_heavy("names", "name", 3)\n'
        'say_over_budget(rel, "local values", C, "statements", 7)\n'
        'over_budget_cut("", "local values", C, "characters", at=7)\n'
        'budgets.over_budget_cut("", "#if depth", C, at=7, kind="cpp")\n'
        'over_budget_cut("", "rust use trees", C, at=7)\n', encoding="utf-8")
    assert sorted(_rows_said(tmp_path)) == [("#if depth", "cpp"), ("local values", "characters"),
                                            ("local values", "statements"), ("names", "name"), ("names", "segments"),
                                            ("rust use trees", "")]


def test_every_row_has_words_and_a_refusal_says_them():
    budgets = _module("headrace.budgets")
    said = set(_rows_said())
    for row in budgets.TABLE:
        assert row.words, row.name
        if isinstance(row.checks, budgets.OnTheRecord):
            continue  # said on the record it shortens, never by a refusal (tests/test_tree_sitter_record_text.py)
        if isinstance(row.words, dict):
            assert set(row.words) == set(row.limit), row.name
            assert all((row.name, kind) in said for kind in row.words), (row.name, said)
        else:
            assert any(name == row.name for name, _ in said), (row.name, said)


def test_no_refusal_carries_a_sentence_of_its_own():
    """The longest literal piece of each row's words appears in budgets.py only; every NameTooHeavy is made by the one
    function of the words of a row, and the YAML refusal of a size says its row's words"""
    import string
    budgets = _module("headrace.budgets")
    pieces = []
    for row in budgets.TABLE:
        for words in (row.words.values() if isinstance(row.words, dict) else (row.words,)):
            pieces.append(max((literal for literal, *_ in string.Formatter().parse(words)), key=len).strip(" ,("))
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "budgets.py":
            continue
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert [piece for piece in pieces if piece in text] == [], path.name
    tree = ast.parse((SRC / "budgets.py").read_text(encoding="utf-8"))
    makers = [function.name for function in ast.walk(tree) if isinstance(function, ast.FunctionDef) and any(
        isinstance(node, ast.Call) and getattr(node.func, "id", "") == "NameTooHeavy" for node in ast.walk(function))]
    assert makers == ["_too_heavy"], makers
    tree = ast.parse((SRC / "yaml_reading.py").read_text(encoding="utf-8"))
    refusals = [node for node in ast.walk(tree) if isinstance(node, ast.Call) and getattr(node.func, "id", "")
                == "ExpansionError"]
    assert refusals and all(any(isinstance(inner, ast.Call) and getattr(inner.func, "id", "") == "over_budget_words"
                                for inner in ast.walk(node)) for node in refusals)


def test_the_qualified_names_have_a_number_of_their_own():
    """L1 of the second look: the row "qualified names" holds its own constant, not the Xcode model's (two facts, one
    value by chance: a change of one must not move the other)"""
    tree = ast.parse((SRC / "budgets.py").read_text(encoding="utf-8"))
    rows = {node.args[0].value: node.args[2] for node in ast.walk(tree) if isinstance(node, ast.Call)
            and getattr(node.func, "id", "") == "Budget" and node.args and isinstance(node.args[0], ast.Constant)}
    assert ast.unparse(rows["qualified names"]) == "QUALIFIED_CHARS_PER_BYTE"
    assert ast.unparse(rows["xcode model"]) == "MODEL_OUTPUT_FACTOR"


@pytest.mark.parametrize("kind, verdict, estimate, total", [
    ("segments", "_NAME_LONG", 0, 0), ("name", "_NAME_HEAVY", 2 ** 30, 2 ** 30), ("file", "_NAME_HEAVY", 0, 2 ** 30)])
def test_pythons_refusal_of_a_heavy_name_says_the_words_of_the_row(monkeypatch, kind, verdict, estimate, total):
    """Python's own refusal on its road takes its words from the row "names" like every other refusal (the lead's
    ruling 5 of brief w76, F6 of the third look): the words written in the row are the words Python says"""
    from headrace import budgets, parse_isolation as iso
    row = budgets._NAMED["names"]
    marked = {name: f"code too complex: marked {name} {{limit}}" for name in row.words}
    monkeypatch.setitem(budgets._NAMED, "names", row._replace(words=marked))
    monkeypatch.setattr(iso, "current_mode", lambda: "on")
    monkeypatch.setattr(iso, "_measure_file", lambda source: (getattr(iso, verdict), estimate, total))
    with pytest.raises(iso.TooComplex) as refused:
        iso.guard("import a\n")
    assert str(refused.value).startswith(budgets.over_budget_words("names", kind, measure=estimate or total, where=iso._IMPORTS)), (
        str(refused.value))
    assert refused.value.transient is False


# The refusal of a name too heavy names what held the name (the lead's word on ruling 5 of brief w76): the row "names"
# has one sentence with one slot, which the walker that weighed the name fills, each with its own language's construct;
# Python's refusal reads as it did on main. (language, a text with a name too heavy, the kind of refusal, the words the
# slot must hold: what that language's walker weighs)
_PYTHON_ON_MAIN = {
    "segments": "code too complex: a name in the import statement has more than 256 segments (parsing memory grows "
                "with the square of the number of segments)",
}
_HEAVY_NAMES = {
    "swift": ("extension " + ".".join(["A"] * 300) + " {}\n", "segments", "a type or extension declaration"),
    "php": ("<?php\nnamespace " + "\\".join(["A"] * 300) + ";\n", "segments", "a namespace declaration"),
    "csharp": ("namespace " + ".".join(["A"] * 300) + " { class C {} }\n", "segments", "a namespace declaration"),
    "go": ('package x\nimport "' + "/".join(["a"] * 300) + '"\n', "segments", "an import declaration"),
    "cpp": ("namespace a { namespace " + "b" * 40_000 + " { namespace c { void f(); } } }\n", "name",
            "a namespace or class path"),
    "rust": ("mod a { mod " + "b" * 40_000 + " { mod c {} } }\n", "name", "a module path"),
}


def _walk(language, text):
    from headrace.language_table import ROW
    if language == "go":  # Go's weighed walker is the scan's reader of import paths, which go_symbols shares
        from headrace.scan_entries.go import parse_go_source
        return parse_go_source(text)
    module = importlib.import_module(f"headrace.{ROW[language].recognizer}_symbols")
    walker = getattr(module, f"{ROW[language].recognizer}_symbols")
    return walker(text, language) if ROW[language].recognizer == "jvm" else walker(text)


@pytest.mark.parametrize("language", list(_HEAVY_NAMES))
def test_a_refusal_of_a_heavy_name_names_what_held_it(language):
    from headrace import budgets
    text, kind, where = _HEAVY_NAMES[language]
    with pytest.raises(budgets.NameTooHeavy) as refused:
        _walk(language, text)
    words = str(refused.value)
    assert words.startswith({"segments": f"code too complex: a name in {where} has more than 256 segments",
                             "name": f"code too complex: the name in {where} is estimated"}[kind]), words
    assert "import statement" not in words or language == "python", words


def test_every_language_whose_walker_can_refuse_a_name_is_held_here():
    """The languages of the table whose recognizer builds a weight (the derived set of tests/test_heavy_neighbour.py)
    are those of _HEAVY_NAMES"""
    import test_heavy_neighbour as neighbour
    closure = neighbour._closure()
    reached = neighbour._recognized(closure.package, closure)
    roots = [key for key in closure.walkers if any(
        isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("NameWeight", "QualifiedWeight")
        for node in ast.walk(closure.package.functions[key].node))]
    refusing = {language for language, seen in reached.items() if any(root in seen for root in roots)}
    assert refusing == set(_HEAVY_NAMES)


def test_pythons_refusal_of_a_heavy_name_reads_as_on_main(monkeypatch):
    from headrace import parse_isolation as iso
    monkeypatch.setattr(iso, "current_mode", lambda: "on")
    monkeypatch.setattr(iso, "_measure_file", lambda source: (iso._NAME_LONG, 0, 0))
    with pytest.raises(iso.TooComplex) as refused:
        iso.guard("import a\n")
    assert str(refused.value) == _PYTHON_ON_MAIN["segments"]
