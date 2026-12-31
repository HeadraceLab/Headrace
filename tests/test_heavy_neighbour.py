"""A file too heavy to walk, read for the check of ANOTHER file, harms no check but its own (H1 of the second look of
2026-12-18 at line R-E; the lead's ruling 1 of the work order w69).

A C++ part file (.ipp, .inl, .tpp, .tcc) is read for the check of its header: whether the header, with no body of its
own, has a part with one and so needs a test. A part too heavy to walk (budgets.QualifiedWeight) made that check, and
the check of the whole project, an internal error. The mend is in the structure: a reader of another file's symbols
asks for them in one place (budgets.symbols_of_another_file), which answers "too heavy" as a value; the check in hand
goes on without that file and says so; the heavy file itself is refused when it is checked (its scan entry's verdict).
The guard below holds that no other call of the walkers reaches another file's text."""
import ast
import json
import sys
from pathlib import Path

import pytest

import headrace
from headrace import Headrace, cli

PACKAGE = Path(headrace.__file__).resolve().parent
HEAVY_CPP = "namespace " + "a" * 400 + " {\n" + "".join(f"void f{i}();\n" for i in range(100)) + "}\n"
NOT_USED = "its function bodies are not used to tell whether src/a.h needs a test"
FILES = {"CMakeLists.txt": "project(x)\n", "src/a.h": "int f0();\n", "src/a.ipp": HEAVY_CPP,
         "src/b.cpp": "int light_value() { return 1; }\n",
         "tests/test_b.cpp": '#include <gtest/gtest.h>\nTEST(B, X) { EXPECT_EQ(1, 1); }\n'}


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _cli(monkeypatch, capsys, caplog, *args):
    """(exit code, standard output, standard error and the warnings logged): the warnings are read from the log
    records, which another test's logging set-up does not hide"""
    import logging
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    with caplog.at_level(logging.WARNING, logger="headrace"):
        code = cli.main()
    out, err = capsys.readouterr()
    return code, out, err + "\n".join(record.getMessage() for record in caplog.records)


def _parse_errors(violations, rel):
    return [v for v in violations if (v["type"] if isinstance(v, dict) else v.type) == "parse_error"
            and (v["file"] if isinstance(v, dict) else v.file) == rel]


@pytest.mark.parametrize("args", [(".",), (".", "--format", "json"), ("src/a.h",), ("src/a.h", "--format", "json")],
                         ids=["directory", "directory-json", "header", "header-json"])
def test_the_command_line_checks_on_without_the_heavy_part(project, monkeypatch, capsys, caplog, args):
    """No internal error on any road; the header passes; the heavy part is not used for it, and said"""
    code, out, err = _cli(monkeypatch, capsys, caplog, *args)
    assert "internal error" not in err and "Traceback" not in err, err
    assert code in (0, 1), (code, err)
    assert "src/a.ipp: code too complex" in err and NOT_USED in err, err
    if "json" in args:
        result = json.loads(out)
        if args[0] == "src/a.h":
            assert (code, result["go_ahead"]) == (0, True), result


def test_the_heavy_part_itself_is_refused_when_the_directory_is_checked(project, monkeypatch, capsys, caplog):
    code, out, err = _cli(monkeypatch, capsys, caplog, ".", "--format", "json")
    result = json.loads(out)
    assert code == 1 and result["go_ahead"] is False, (code, result)
    assert "code too complex" in json.dumps(result), result


def _tools():
    from headrace.tools import get_all_tools
    return {tool.get_name(): tool for tool in get_all_tools()}


def test_the_mcp_check_project_answers_and_refuses_only_the_heavy_part(project):
    answer = _tools()["check_project"].execute(Headrace(str(project)), {"detail": "full"})
    text = json.dumps(answer, default=str)
    assert "src/a.ipp" in text and "code too complex" in text, answer
    assert "1 of 4 files does not pass" in answer["summary"], answer["summary"]


def test_the_mcp_check_file_of_the_header_answers_and_passes(project):
    answer = _tools()["check_file"].execute(Headrace(str(project)), {"file_path": "src/a.h"})
    assert answer["go_ahead"] is True, answer


def test_the_heavy_part_checked_itself_is_code_too_complex(project):
    result = Headrace(str(project)).check_file("src/a.ipp")
    assert result.go_ahead is False and _parse_errors(result.violations, "src/a.ipp"), result.violations


def test_the_json_of_the_header_names_the_part_not_used(project, monkeypatch, capsys, caplog):
    """The designer: "a file not used must be named in the result, never dropped in silence" """
    code, out, err = _cli(monkeypatch, capsys, caplog, "src/a.h", "--format", "json")
    notes = json.loads(out)["skipped_checks"]
    assert sum("src/a.ipp" in note and NOT_USED in note for note in notes) == 1, notes


def test_the_mcp_check_file_of_the_header_names_the_part_not_used(project):
    answer = _tools()["check_file"].execute(Headrace(str(project)), {"file_path": "src/a.h"})
    said = {key: value for key, value in answer.items() if key != "skips"}  # and its record, once (design K3)
    assert json.dumps(said, default=str).count(NOT_USED) == 1, answer
    assert sum(record["note"].count(NOT_USED) for record in answer["skips"]) == 1, answer


# ---------- The guard: no reader reaches another file's symbols but through the one place ----------
# The walkers are derived from the code, never listed (the lead's ruling 1 of brief w76, option (C)): the functions
# that build a weight of budgets and every function that hands its own text to one (tests/_walker_closure.py); the
# languages come from the table's column recognizer (language_table), tied to the walkers by a test below.

from _walker_closure import Closure, Package  # noqa: E402

_CLOSURE = []


def _closure() -> Closure:
    if not _CLOSURE:
        _CLOSURE.append(Closure(Package(PACKAGE)))
    return _CLOSURE[0]


def test_no_reader_reaches_another_files_symbols_but_through_the_one_place():
    assert _closure().strays() == []


def _toy(tmp_path, files):
    root = tmp_path / "headrace"
    for rel, text in {"__init__.py": "", "budgets.py": "class NameWeight:\n    pass\n"
                      "def symbols_of_another_file(walk, text, shown, consequence):\n    return walk(text)\n",
                      "c_symbols.py": "from .budgets import NameWeight\ndef c_symbols(code):\n    NameWeight(None)\n",
                      "s_walk.py": "from .budgets import NameWeight\nclass _State:\n    def __init__(self, code):\n"
                                   "        self.weight = NameWeight(None)\n"
                                   "class _Walk(_State):\n    pass\n"
                                   "def s_symbols(code):\n    return _Walk(code)\n",
                      "s_symbols.py": "from .s_walk import s_symbols  # noqa\n",
                      "reader.py": "from .repository_files import read_repository_file\n"
                                   "def _code_in_hand(root, rel, code):\n"
                                   "    return read_repository_file(root, rel) if code is None else code\n",
                      "repository_files.py": "def read_repository_file(root, rel):\n    return open(rel).read()\n",
                      **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Closure(Package(root)).strays()


_HEAD = "from .c_symbols import c_symbols\nfrom .s_symbols import s_symbols\nfrom .reader import _code_in_hand\n" \
        "from .budgets import symbols_of_another_file\nfrom .repository_files import read_repository_file\n"


@pytest.mark.parametrize("body, caught", [
    ("def f(code):\n    return c_symbols(code)\n", False),
    ("def f(code):\n    masked = code.lower()\n    return c_symbols(masked)\n", False),
    # a parameter re-bound to another file's text (the look's first shape)
    ("def f(rel, code=None):\n    code = open(rel).read()\n    return c_symbols(code)\n", True),
    ("def f(rel):\n    text = read_repository_file(None, rel)\n    return c_symbols(text)\n", True),
    ("def f(rel):\n    return c_symbols(open(rel).read())\n", True),
    # a helper handed another file's text (the look's second shape): the helper is a walker of its parameter
    ("def g(text):\n    return c_symbols(text)\ndef f(rel):\n    return g(open(rel).read())\n", True),
    ("def g(text):\n    return bool(c_symbols(text))\ndef f(paths):\n    return [g(open(p).read()) for p in paths]\n",
     True),
    # the walker of another language, found by its weight, through a class built in a base's __init__
    ("def f(rel):\n    return s_symbols(open(rel).read())\n", True),
    ("def f(rel):\n    return s_symbols(code=open(rel).read())\n", True),
    ("walk = c_symbols\ndef f(rel):\n    return walk(open(rel).read())\n", True),
    ("def f(rel):\n    walk = c_symbols\n    return walk(open(rel).read())\n", True),
    ("from .c_symbols import c_symbols as walk\ndef f(rel):\n    return walk(open(rel).read())\n", True),
    # a walker held in a table of hooks is followed where the table's item is called
    ("HOOKS = {'c': c_symbols}\ndef f(rel):\n    return HOOKS['c'](open(rel).read())\n", True),
    ("HOOKS = {'c': c_symbols}\ndef f(rel):\n    hook = HOOKS.get('c')\n    return hook(open(rel).read())\n", True),
    ("HOOKS = {'c': c_symbols}\ndef f(code):\n    hook = HOOKS.get('c')\n    return hook(code)\n", False),
    ("def f(rel, shown):\n    return symbols_of_another_file(c_symbols, open(rel).read(), shown, 'x')\n", False),
    ("def f(rel, shown):\n    return symbols_of_another_file(s_symbols, open(rel).read(), shown, 'x')\n", False),
    # the file in hand, read when the caller gave no code: rel is the caller's
    ("def f(root, rel, code=None):\n    code = _code_in_hand(root, rel, code)\n    return c_symbols(code)\n", False),
    ("def f(root, paths):\n    for rel in paths:\n        c_symbols(_code_in_hand(root, rel, None))\n", True),
], ids=lambda value: value if isinstance(value, bool) else "")
def test_the_guard_sees_what_it_is_meant_to_see(tmp_path, body, caught):
    found = _toy(tmp_path, {"site.py": _HEAD + body})
    assert bool([line for line in found if line.startswith("headrace.site:")]) is caught, found


def _recognized(package: Package, closure: Closure):
    """{language: the functions of the package its recognizer module reaches}: the module <recognizer>_symbols of
    each row of the table that names one, every function defined or imported in it, and all they call"""
    from headrace.language_table import ROWS
    reached = {}
    for row in ROWS:
        if not row.recognizer:
            continue
        module = f"headrace.{row.recognizer}_symbols"
        assert module in package.trees, (row.name, module)
        names = [node.name for node in package.trees[module].body if isinstance(node, (ast.FunctionDef, ast.ClassDef))]
        names += [alias.asname or alias.name for node in ast.walk(package.trees[module])
                  if isinstance(node, ast.ImportFrom) for alias in node.names]
        todo = [key for key in (package.resolve(module, name) for name in names) if key in package.functions]
        seen = set()
        while todo:
            key = todo.pop()
            if key in seen:
                continue
            seen.add(key)
            function = package.functions[key]
            for node in ast.walk(function.node):
                if isinstance(node, ast.Call):
                    todo += [callee for callee in package.callees(function, node) if callee in package.functions]
        reached[row.name] = seen
    return reached


def test_every_walker_that_can_refuse_belongs_to_a_language_of_the_table():
    """Each function that builds a weight (a walker that can refuse a text as too heavy) is reached by the recognizer
    the table names for some language: the column and the code cannot fall apart"""
    closure = _closure()
    reached = _recognized(closure.package, closure)
    roots = [key for key in closure.walkers if any(
        isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("NameWeight", "QualifiedWeight")
        for node in ast.walk(closure.package.functions[key].node))]
    assert roots
    assert [key for key in roots if not any(key in seen for seen in reached.values())] == []


def _languages_read_as_another_file():
    """The languages whose walker the one place is asked with somewhere in the package (each call of
    symbols_of_another_file: its walk, resolved, is the recognizer of which rows)"""
    closure = _closure()
    package = closure.package
    found = set()
    for key, function in package.functions.items():
        for node in ast.walk(function.node):
            if isinstance(node, ast.Call) and package.name_of(function, node) == "symbols_of_another_file" \
                    and node.args and isinstance(node.args[0], ast.Name):
                walker = package.resolve(function.module, node.args[0].id)
                from headrace.language_table import ROWS
                found |= {row.name for row in ROWS if row.recognizer and package.resolve(
                    f"headrace.{row.recognizer}_symbols", node.args[0].id) == walker}
    return found


# ---------- Every reader of another file's symbols, per language, with a heavy neighbour on every road ----------

_SWIFT_HEAVY = "@main struct M {\n    static func main() {}\n}\nextension " + ".".join(["A"] * 300) + " {}\n"
_RUST_HEAVY = "pub mod a { pub mod " + "b" * 400 + " {\n" + "".join(f"pub fn f{i}() {{}}\n" for i in range(100)) + "} }\n"
# (language, the project, the file checked, the neighbour too heavy to walk, the words of what is not used)
READERS = {
    "cpp": ({"CMakeLists.txt": "project(x)\n", "src/a.h": "int f0();\n", "src/a.ipp": HEAVY_CPP,
             "tests/test_b.cpp": '#include <gtest/gtest.h>\nTEST(B, X) { EXPECT_EQ(1, 1); }\n'},
            "src/a.h", "src/a.ipp", NOT_USED),
    "cpp-own-definitions": ({"CMakeLists.txt": "project(x)\n", ".headrace/rules.yaml":
                             "scope: ['src/a.cpp']\nforbidden_patterns:\n  dangerous_calls: true\n",
                             "src/a.cpp": "#include <cstdlib>\nint main() { system(\"ls\"); return 0; }\n",
                             "src/h.cpp": HEAVY_CPP},
                            "src/a.cpp", "src/h.cpp", "its definitions are not used to tell the project's own"),
    "rust": ({"Cargo.toml": '[package]\nname = "x"\nversion = "0.1.0"\n', "src/lib.rs": _RUST_HEAVY,
              "src/main.rs": "fn main() {}\n", "src/b.rs": "pub fn Bad_Name() {}\n"},
             "src/b.rs", "src/lib.rs", "its lint attributes are not used"),
    "swift": ({"Package.swift": "// swift-tools-version:5.5\nimport PackageDescription\n"
                                'let package = Package(name: "App")\n',
               "Sources/App/a.swift": "func work() -> Int {\n    return 1\n}\n", "Sources/App/b.swift": _SWIFT_HEAVY},
              "Sources/App/a.swift", "Sources/App/b.swift", "its types are not used to tell whether the module of"),
}


def test_the_languages_read_as_another_file_are_those_walked_here():
    """The test below walks every language whose walker the one place is asked with: a new reader of another
    language's files comes with its case here"""
    assert _languages_read_as_another_file() == {case.split("-")[0] for case in READERS}


def _write_project(root, files, neighbour, light):
    (root / ".git").mkdir(parents=True)
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("" if (light and rel == neighbour) else text, encoding="utf-8")


def _roads(root, checked, monkeypatch, capsys, caplog):
    """{road: (no internal error, the verdict of every file but the neighbour, the whole answer as text)}"""
    monkeypatch.chdir(root)
    answers = {}
    for name, args in (("directory", (".", "--format", "json")), ("file", (checked, "--format", "json")),
                       ("file-text", (checked,))):
        code, out, err = _cli(monkeypatch, capsys, caplog, *args)
        caplog.clear()
        answers[name] = (code in (0, 1) and "internal error" not in err, code if name != "directory" else None,
                         out + err)
    tools = _tools()
    for name, tool, arguments in (("check_project", "check_project", {"detail": "full"}),
                                  ("check_file", "check_file", {"file_path": checked})):
        answer = tools[tool].execute(Headrace(str(root)), arguments)
        answers[name] = (True, answer.get("go_ahead") if name == "check_file" else None,
                         json.dumps(answer, default=str))
    return answers


def _verdict(text, checked, neighbour):
    """The findings of the checked file in a JSON answer (type and severity), whatever the neighbour is"""
    try:
        result = json.loads(text[:text.rindex("}") + 1]) if text.lstrip().startswith("{") else None
    except ValueError:
        result = None
    if result is None:
        return None
    found = result.get("violations") or [v for f in result.get("files", []) for v in f.get("violations", [])]
    return sorted((v.get("type"), v.get("severity")) for v in found if v.get("file") == checked)


@pytest.mark.parametrize("case", list(READERS))
def test_a_heavy_neighbour_on_every_road(case, tmp_path, monkeypatch, capsys, caplog):
    """For each language with a reader of another file's symbols: a heavy neighbour gives a result on every road (the
    command line on the directory and on the file, text and JSON, MCP check_project and check_file), the same verdict
    for the checked file as a neighbour that gives no symbols (an empty file), and names the neighbour not used"""
    import headrace.rust_lints as rust_lints
    files, checked, neighbour, words = READERS[case]
    heavy, light = tmp_path / "heavy", tmp_path / "light"
    _write_project(heavy, files, neighbour, False)
    _write_project(light, files, neighbour, True)
    monkeypatch.setattr(rust_lints, "_FILE_LINTS", {})
    with_heavy = _roads(heavy, checked, monkeypatch, capsys, caplog)
    without = _roads(light, checked, monkeypatch, capsys, caplog)
    for road, (answered, verdict, text) in with_heavy.items():
        assert answered, (road, text[-600:])
        assert verdict == without[road][1], (road, verdict, without[road][1])
        assert _verdict(text, checked, neighbour) == _verdict(without[road][2], checked, neighbour), road
        assert neighbour in text and words in text, (road, text[-600:])


def test_the_one_place_answers_too_heavy_as_a_value_and_says_it(caplog):
    import logging
    from headrace.budgets import symbols_of_another_file
    from headrace.cpp_symbols import cpp_symbols
    with caplog.at_level(logging.WARNING, logger="headrace"):
        from headrace.budgets import NotUsed
    assert isinstance(symbols_of_another_file(cpp_symbols, HEAVY_CPP, "src/a.ipp", "it is not used",
                                              checks=("pattern",)), NotUsed)
    assert any(r.getMessage().startswith("src/a.ipp: code too complex") for r in caplog.records), caplog.records
    found = symbols_of_another_file(cpp_symbols, "void g() {}\n", "src/g.cpp", "x", checks=("pattern",))
    assert found.functions[0].name == "g"


def test_a_crate_file_too_heavy_is_walked_once_and_named_at_every_asking(tmp_path, monkeypatch):
    """rust_lints keeps the refusal of a file too heavy to walk with its words in its memo: a second asking walks
    nothing and hands the words to its own check in hand (the lead's word on the memo, principle A)"""
    from headrace import rust_lints
    from headrace.result_notes import check_in_hand
    rel = "src/lib.rs"
    (tmp_path / "src").mkdir()
    (tmp_path / rel).write_text("pub mod a { pub mod " + "b" * 400 + " {\n" + "".join(
        f"pub fn f{i}() {{}}\n" for i in range(100)) + "} }\n", encoding="utf-8")
    walked = []
    original = rust_lints.rust_symbols
    monkeypatch.setattr(rust_lints, "rust_symbols", lambda text: walked.append(1) or original(text))
    monkeypatch.setattr(rust_lints, "_FILE_LINTS", {})
    for _ in range(2):
        with check_in_hand() as collector:
            assert rust_lints._file_lints(str(tmp_path), rel) is None
        assert [note for note in collector.notes() if note.startswith("src/lib.rs: code too complex")], collector.notes()
    assert walked == [1]


def test_a_crate_file_mended_after_its_refusal_is_walked_again_and_named_no_more(tmp_path, monkeypatch):
    """A memo's entry holds only while the file is as it was when the entry was made, for a refusal exactly as for data
    (one key, one rule of freshness; the lead's ruling 4 of brief w76, y01 of the third look): once the heavy crate
    root is mended, the next asking gives its lints and names nothing"""
    import os
    from headrace import rust_lints
    from headrace.result_notes import check_in_hand
    rel = "src/lib.rs"
    (tmp_path / "src").mkdir()
    (tmp_path / rel).write_text("pub mod a { pub mod " + "b" * 400 + " {\n" + "".join(
        f"pub fn f{i}() {{}}\n" for i in range(100)) + "} }\n", encoding="utf-8")
    monkeypatch.setattr(rust_lints, "_FILE_LINTS", {})
    with check_in_hand():
        assert rust_lints._file_lints(str(tmp_path), rel) is None
    (tmp_path / rel).write_text("#![allow(dead_code)]\npub fn f() {}\n", encoding="utf-8")
    status = os.stat(tmp_path / rel)
    os.utime(tmp_path / rel, ns=(status.st_atime_ns, status.st_mtime_ns + 1_000_000_000))  # a new time, whatever the clock
    with check_in_hand() as collector:
        assert rust_lints._file_lints(str(tmp_path), rel) == (("dead_code",), ())
    assert not [note for note in collector.notes() if "src/lib.rs" in note], collector.notes()


@pytest.mark.parametrize("args", [("src/a.h",), (".",)], ids=["header", "directory"])
def test_a_heavy_part_is_not_used_so_its_header_has_no_finding_of_it(project, monkeypatch, capsys, caplog, args):
    """A part too heavy to walk is NOT USED: it is not counted as a part with a body, so its header (no body of its
    own) needs no test and has no finding (the lead's ruling 4 of brief w76, y02 of the third look)"""
    code, out, err = _cli(monkeypatch, capsys, caplog, *args, "--format", "json")
    result = json.loads(out)
    found = result.get("violations", []) or [v for f in result.get("files", []) for v in f.get("violations", [])]
    assert [v for v in found if v.get("file") == "src/a.h"] == [], found


@pytest.mark.parametrize("case", ["swift", "cpp-own-definitions"])
def test_a_memo_of_another_files_refusal_names_it_at_every_asking(case, tmp_path):
    """The memo of a reader of another file's symbols keeps the refusal with what it kept, and says it again at every
    later asking (one instance, as an MCP server asks): the second check names the heavy neighbour as the first did
    (the third look at line R-E, F4's principle for every memo)"""
    files, checked, neighbour, words = READERS[case]
    _write_project(tmp_path, files, neighbour, False)
    guard = Headrace(str(tmp_path))
    for asking in (1, 2, 3):
        result = guard.check_file(checked)
        assert [note for note in result.skipped_checks if neighbour in note and words in note], (asking,
                                                                                                result.skipped_checks)


@pytest.mark.parametrize("given, needs_a_test", [("TEST(A, B) {}\n", False), (None, True)])
def test_the_file_in_hand_is_read_from_disk_only_when_its_code_is_not_given(tmp_path, given, needs_a_test):
    """The one reading of the file in hand (checkers/coverage_languages._code_in_hand): the code the check is given
    (unsaved code, a test head in it), and the disk only when none is given (there, a function with a body)"""
    from headrace.checkers.coverage import TestCoverageChecker
    (tmp_path / ".git").mkdir()
    (tmp_path / "CMakeLists.txt").write_text("project(x)\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "x.cpp").write_text("int work() { return 1; }\n", encoding="utf-8")
    found = TestCoverageChecker(tmp_path, "cpp", gitignore=None).check("src/x.cpp", given)
    assert bool([v for v in found if v.type == "test_presence"]) is needs_a_test, found


def test_a_heavy_cpp_file_kept_in_the_file_memo_is_named_when_another_file_changes(tmp_path):
    """The C++ own definitions keep a memo per file besides the set: when another C++ file changes, the heavy file,
    unchanged, is not walked again and is still named"""
    files, checked, neighbour, words = READERS["cpp-own-definitions"]
    _write_project(tmp_path, files, neighbour, False)
    guard = Headrace(str(tmp_path))
    guard.check_file(checked)
    (tmp_path / "src" / "c.cpp").write_text("int other() { return 2; }\n", encoding="utf-8")
    result = guard.check_file(checked)
    assert [note for note in result.skipped_checks if neighbour in note and words in note], result.skipped_checks
