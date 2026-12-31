"""The reader that runs is the reader the table names (queue row PD-1, class A: one fact in one place).

language_checks states for each cell the engine of a check (and of its parts where they differ) and the family whose
reader reads it; docs/LANGUAGES.md is printed from those cells. These tests run each family's sample file through
the checkers and record which reader function each part really calls:
- the forbidden patterns: the dangerous calls (Python's syntax tree, or a family's own reader of the masked source)
  and the lines the custom patterns read (Python's one lexer, python_syntax, or a family's own masking);
- the function checks (function length, nesting depth, duplicate bodies share one measurement,
  checkers/duplication.measured_function_report): tree-sitter, or R's own reader.
Each recorded reader must be of the engine the cell states and of the family the cell names, the recorded readers
are those of main 58d11be9 (a refactor changes none), and a cell changed at run time changes the reader that runs (so
the dispatch reads the table, and the table cannot say one engine while another runs)."""
import pytest

from headrace import language_checks
from headrace.checkers.patterns import PATTERN_LANGUAGES, ForbiddenPatternChecker
from headrace.language_checks import CELLS, PYTHON_LEXER, TREE_SITTER
from headrace.language_table import AST, OWN, ROW, ROWS

# The reader of the dangerous calls, by its function: its engine and its family
CALL_READERS = {"_python_calls": (AST, "python"), "_js_calls": (OWN, "js"), "_go_calls": (OWN, "go"),
                "_jvm_calls": (OWN, "jvm"), "_rust_calls": (OWN, "rust"), "_php_calls": (OWN, "php"),
                "_csharp_calls": (OWN, "csharp"), "_swift_calls": (OWN, "swift"), "_cpp_calls": (OWN, "cpp"),
                "_r_calls": (OWN, "r")}
# The reader of the lines the custom patterns read, by its module and function: its engine and its family (the
# shared lexicon of source_masking masks every family that has one: None, judged by the language's lexicon column)
LINE_READERS = {("headrace.checkers.dangerous_calls.python", "mask_python"): (PYTHON_LEXER, "python"),
                ("headrace.checkers.dangerous_calls.js", "_mask_js_comments"): (OWN, "js"),
                ("headrace.source_masking", "mask_source"): (OWN, None),
                ("headrace.masking_r", "mask_r_path"): (OWN, "r")}
PARTS = ("dangerous calls", "custom patterns")
# What each language's file ran on main 58d11be9: (the reader of the dangerous calls, the reader of the lines)
ON_MAIN = {"python": ("_python_calls", "mask_python"), "javascript": ("_js_calls", "_mask_js_comments"),
           "typescript": ("_js_calls", "_mask_js_comments"), "go": ("_go_calls", "mask_source"),
           "java": ("_jvm_calls", "mask_source"), "kotlin": ("_jvm_calls", "mask_source"),
           "rust": ("_rust_calls", "mask_source"), "php": ("_php_calls", "mask_source"),
           "csharp": ("_csharp_calls", "mask_source"), "swift": ("_swift_calls", "mask_source"),
           "cpp": ("_cpp_calls", "mask_source"), "r": ("_r_calls", "mask_r_path")}
CONFIG = {"dangerous_calls": True, "custom": [{"id": "any", "regex": "never-matches-anything"}]}


def _path(language: str) -> str:
    return "src/a" + sorted(ROW[language].extensions)[0]


def _record(monkeypatch, language: str) -> list:
    """The reader functions a forbidden-pattern check of a sample file of the language calls, in order"""
    import importlib
    called = []

    def spy(name, function):
        def wrapper(*args, **kwargs):
            called.append(name)
            return function(*args, **kwargs)
        return wrapper

    for name in CALL_READERS:
        monkeypatch.setattr(ForbiddenPatternChecker, name, spy(name, getattr(ForbiddenPatternChecker, name)))
    for module_name, name in LINE_READERS:
        module = importlib.import_module(module_name)
        monkeypatch.setattr(module, name, spy(name, getattr(module, name)))
    ForbiddenPatternChecker(CONFIG).check("x = 1\n", language, file_path=_path(language), project_map={"files": []})
    return called


def _readers(called: list) -> tuple:
    calls = [name for name in called if name in CALL_READERS]
    lines = [name for name in called if name in {line for _, line in LINE_READERS}]
    return (calls[0] if calls else None, lines[0] if lines else None)


@pytest.mark.parametrize("language", sorted(ON_MAIN))
def test_each_part_runs_the_reader_it_ran_on_main(monkeypatch, language):
    """A refactor: the reader of each part of each language is main's"""
    assert _readers(_record(monkeypatch, language)) == ON_MAIN[language]


def test_every_language_of_the_forbidden_patterns_is_recorded():
    assert set(ON_MAIN) == set(PATTERN_LANGUAGES) == {row.name for row in ROWS}


def _part_engines(language: str) -> dict:
    cell = CELLS[(language, "forbidden patterns")]
    return dict(cell.parts) if cell.parts else {part: cell.engine for part in PARTS}


@pytest.mark.parametrize("language", sorted(ON_MAIN))
def test_each_part_runs_a_reader_of_the_engine_and_the_family_the_cell_states(monkeypatch, language):
    """Mutant: the table says Headrace's own reader for Python's dangerous calls, or a family reads with another's"""
    calls, lines = _readers(_record(monkeypatch, language))
    cell = CELLS[(language, "forbidden patterns")]
    line_reader = next(value for (_, name), value in LINE_READERS.items() if name == lines)
    assert {"dangerous calls": CALL_READERS[calls][0], "custom patterns": line_reader[0]} == _part_engines(language)
    assert CALL_READERS[calls][1] == cell.reader == ROW[language].family
    assert line_reader[1] in (cell.reader, None) and (line_reader[1] is not None or ROW[language].lexicon)


def test_the_dispatch_asks_the_table_which_reader(monkeypatch):
    """A cell that names another family's reader runs that reader: the checker asks the table, not a chain of its own
    (mutant: the if-chain on the language comes back)"""
    monkeypatch.setitem(CELLS, ("go", "forbidden patterns"), CELLS[("go", "forbidden patterns")]._replace(reader="rust"))
    assert _readers(_record(monkeypatch, "go"))[0] == "_rust_calls"


def test_every_reader_a_cell_names_has_its_method_and_every_method_is_named():
    """The checker calls _found_<reader> for the reader a cell of the forbidden patterns names: a reader without that
    method would fail at the first file of its language (AttributeError), and a method no cell names reads nothing
    (the review's L3). Both sides are derived: the readers from the table, the methods from the class"""
    named = {cell.reader for (_, check), cell in CELLS.items() if check == "forbidden patterns" and cell.engine}
    methods = {name[len("_found_"):] for name in dir(ForbiddenPatternChecker) if name.startswith("_found_")
               and callable(getattr(ForbiddenPatternChecker, name))}
    assert "" not in named and named == methods


def test_a_language_without_a_cell_runs_no_reader(monkeypatch):
    """As on main: a family name or another word given as a language reaches no family's reader"""
    for name in ("jvm", "js", "Java", "cobol"):
        assert ForbiddenPatternChecker(CONFIG).check("x = 1\n", name, file_path="a.x") == []


# ---------- The function checks: tree-sitter or R's own reader ----------

FUNCTION_CHECKS = language_checks.FUNCTION_CHECKS


def _measured_by(monkeypatch, language: str) -> list:
    """(engine, language) of each measurement the file's functions went through: tree-sitter measures the functions
    the recognizer of the language it is asked for declares (duplication_content._declared_with_tests, whose language
    argument is recorded, not the test's own), R's own reader is R's"""
    from headrace import r_symbols, tree_sitter_parser
    from headrace.checkers import duplication
    called, recognized = [], []
    original_recognizer = duplication._declared_with_tests

    def recognizer(code, asked, *args, **kwargs):
        recognized.append(asked)
        return original_recognizer(code, asked, *args, **kwargs)
    monkeypatch.setattr(duplication, "_declared_with_tests", recognizer)
    for module, name, engine in ((tree_sitter_parser, "declared_function_report", TREE_SITTER),
                                 (r_symbols, "measured_r_functions", OWN)):
        original = getattr(module, name)

        def wrapper(*args, _original=original, _engine=engine, **kwargs):
            called.append((_engine, recognized.pop() if _engine == TREE_SITTER else "r"))
            return _original(*args, **kwargs)
        monkeypatch.setattr(module, name, wrapper)
    duplication.measured_function_report(_path(language), "f <- function() {}\n" if language == "r" else "x\n",
                                         language)
    return called


@pytest.mark.parametrize("language", [row.name for row in ROWS if row.name != "python"])
def test_the_functions_are_measured_by_the_engine_every_function_check_states(monkeypatch, language):
    """Python's functions are measured by Python's tree (the size checker, PD-2's); every other language's by the one
    measurement, whose engine is the cells'. Mutant: R measured by tree-sitter, or a grammar's language by R's reader"""
    engines = {CELLS[(language, check)].engine for check in FUNCTION_CHECKS}
    assert len(engines) == 1
    measured = _measured_by(monkeypatch, language)
    assert measured == [(engines.pop(), language)]  # the file's own language, so Kotlin is not read as Java
    assert {ROW[measured[0][1]].family} == {CELLS[(language, check)].reader for check in FUNCTION_CHECKS}


def test_python_s_function_checks_read_python_s_tree():
    assert {CELLS[("python", check)].engine for check in FUNCTION_CHECKS} == {AST}


def test_the_measurement_asks_the_table_which_engine(monkeypatch):
    """A function-length cell of Go that said R's own reader would run it: the measurement asks the table (mutant: the
    comparison with "r" comes back)"""
    monkeypatch.setitem(CELLS, ("go", "function length"), CELLS[("go", "function length")]._replace(engine=OWN))
    assert _measured_by(monkeypatch, "go") == [(OWN, "r")]


# ---------- A language outside the table: every function that asks a cell answers as main did ----------

# Names a caller may pass that are not a language of the table: a family, a grammar's name, a suffix's word, a title,
# a word of no language, nothing
OUTSIDE = ("cobol", "jsx", "tsx", "js", "jvm", "R", "Go", "", None)
# A file that closes, one of unclosed brackets, one of unclosed braces
CODES = ("x\n", "def f(:\n  (\n", "func f() {\n  if x {\n")


def _forbidden_patterns(tmp_path, monkeypatch, language, code):
    """Main: a language the checker does not support finds nothing"""
    assert ForbiddenPatternChecker(CONFIG).check(code, language, file_path="a.x") == []


def _measurement(tmp_path, monkeypatch, language, code):
    """Main: every language but "r" is measured by tree-sitter's measurement, which finds no function here"""
    from headrace import r_symbols, tree_sitter_parser
    from headrace.checkers import duplication
    asked = []
    for module, name, engine in ((tree_sitter_parser, "declared_function_report", TREE_SITTER),
                                 (r_symbols, "measured_r_functions", OWN)):
        original = getattr(module, name)
        monkeypatch.setattr(module, name, lambda *args, _original=original, _engine=engine, **kwargs:
                            asked.append(_engine) or _original(*args, **kwargs))
    assert duplication.measured_function_report("a.x", code, language)[0] == []
    assert asked == [TREE_SITTER]


def _duplicate_names(tmp_path, monkeypatch, language, code):
    """Main: no language outside the table runs a family's duplicate-name check, so the file has no finding (cluster C3
    of lang-guard-family: the check asks the cell of duplicate names for its reader)"""
    from headrace.checkers.duplication import DuplicationChecker
    project = {"files": [{"path": "b/y.x", "top_level_functions": ["f"]}]}
    assert DuplicationChecker(language).check(code, project, "a.x") == []


def _core_checker(tmp_path):
    from headrace.core import CoreChecker
    return CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)


def _unclosed(tmp_path, monkeypatch, language, code):
    """Main: no note where the file closes; where it does not, the language is looked up in the shapes each language's
    reading is affected by (AFFECTED), which holds the table's languages only: a KeyError of the language itself, not
    of a cell"""
    from headrace import core_unclosed
    if code == CODES[0]:
        assert core_unclosed.unclosed_notes(_core_checker(tmp_path), "a.x", code, language, False, [], {}) == []
        return
    with pytest.raises(KeyError) as raised:
        core_unclosed.unclosed_notes(_core_checker(tmp_path), "a.x", code, language, False, [], {})
    assert raised.value.args == (language,)


def _reading(tmp_path, monkeypatch, language, code):
    """Main: the checks of the r section run for "r" alone"""
    from headrace import core_unclosed
    asked = []
    monkeypatch.setattr(core_unclosed, "_r_section_checks", lambda *args: asked.append(args) or ["r section"])
    checks = core_unclosed._reading_checks(_core_checker(tmp_path), "a.x", code, language, False, [], {"files": []},
                                          False)  # the structure in doubt: brackets
    assert asked == [] and "r section" not in checks


def _class_methods_runs(tmp_path, monkeypatch, language, code):
    """A language outside the table: methods per class does not run off by default for it (no cell: False, no error;
    class-methods-check)"""
    from headrace.core_class_methods import runs_off_by_default
    assert runs_off_by_default(language) is False


def _extra_line(tmp_path, monkeypatch, language, code):
    """rules check's line without the extra reads the cells of the table's own languages, whatever language is asked
    about (class-methods-check, NS4)"""
    from headrace import tree_sitter_parser
    from headrace.cli_rules import extra_lines

    class _None:
        def is_available(self):
            return False
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _None())
    first = extra_lines()
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _None())
    assert extra_lines() == first and first[0]["message"].startswith("the tree-sitter extra is not installed: ")


def _dependency_check(tmp_path, monkeypatch, language, code):
    """Main: a language the cell of layer dependencies does not run for gets no finding, and no family's check runs
    (DependencyChecker.check asks the cell's reader since lang-guard-family cluster C1; in _check_content, the part
    without the note of a cut glob search, since line R-D)"""
    from headrace.checkers.dependency import DependencyChecker
    assert DependencyChecker([{"name": "a", "pattern": "**"}], language).check("a.x", code, {"files": []}) == []


# Every function of a checker that looks a language up in the table's cells, and what main answered for a language
# outside the table (the next such function fails test_every_function_that_asks_a_cell_is_asked_outside_the_table)
ASKERS = {("checkers/patterns.py", "ForbiddenPatternChecker.check"): _forbidden_patterns,
          ("checkers/duplication.py", "measured_function_report"): _measurement,
          ("checkers/duplication.py", "DuplicationChecker.check"): _duplicate_names,
          ("core_unclosed.py", "unclosed_notes"): _unclosed,
          ("core_unclosed.py", "_reading_checks"): _reading,
          ("core_class_methods.py", "runs_off_by_default"): _class_methods_runs,
          ("cli_rules.py", "extra_lines"): _extra_line,
          ("checkers/dependency.py", "DependencyChecker._check_content"): _dependency_check}
# The table itself and the document printed from it read every cell by the table's own languages
TABLE_MODULES = ("language_checks.py", "core_language_matrix.py")


def _cell_lookups() -> set:
    """(module, function) of every function under src/headrace that looks a cell up by a key it is given: CELLS[...] or
    R_SECTION_CELLS[...] with a tuple, or their .get with a tuple"""
    import ast
    from pathlib import Path
    root = Path(language_checks.__file__).parent
    found = set()
    for path in sorted(root.rglob("*.py")):
        rel = path.relative_to(root).as_posix()
        if rel in TABLE_MODULES:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))

        def visit(node, scope):
            for child in ast.iter_child_nodes(node):
                name = scope
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = f"{scope}.{child.name}" if scope else child.name
                    if isinstance(child, ast.ClassDef):
                        visit(child, name)
                        continue
                if scope and _looks_up(child):
                    found.add((rel, scope))
                visit(child, name)

        visit(tree, "")
    return found


def _looks_up(node) -> bool:
    import ast
    table = lambda value: isinstance(value, ast.Name) and value.id in ("CELLS", "R_SECTION_CELLS")  # noqa: E731
    if isinstance(node, ast.Subscript) and table(node.value) and isinstance(node.slice, ast.Tuple):
        return True
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
        and table(node.func.value) and bool(node.args) and isinstance(node.args[0], ast.Tuple)


def test_every_function_that_asks_a_cell_is_asked_outside_the_table():
    assert _cell_lookups() == set(ASKERS)


@pytest.mark.parametrize("language", OUTSIDE)
@pytest.mark.parametrize("asker", sorted(ASKERS), ids=lambda asker: asker[1])
def test_a_language_outside_the_table_is_answered_as_on_main(tmp_path, monkeypatch, asker, language):
    """Main 58d11be9 compared the language with a literal, so a name outside the table took the "else" side; a cell
    looked up by that name raises KeyError (the review's L1: measured_function_report("a.x", code, "jsx"))"""
    for code in CODES:
        with monkeypatch.context() as patched:
            ASKERS[asker](tmp_path, patched, language, code)
