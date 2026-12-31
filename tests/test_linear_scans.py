"""Scans of the recognizers that went over the rest of the file again for every head, or counted a line from the
file's start for every item (line R-D of the repair of 2026-12-12, branch repair/rd3: the parts of a scan that the
designer's answer 6 names as not linear; findings C05a-4, 14-12, 17-13, C10-4).

Each scan is held by the work it does at two sizes of one crafted input, counted without a clock: the tokens a walk
reads (tests/_steps.py Counted), the characters a string method reads (Scanned), or the Python lines a scan runs in
its module (lines_run). Linear work grows four times when the input does, quadratic work sixteen times; each test
allows six. The answers of the scans are held by the tests of their recognizers, which this branch does not change.
"""
import ast
import json
import os

import pytest

from _steps import Counted, Scanned, lines_run

SMALL = 200


def _linear(work, make):
    """(work at SMALL, work at four times SMALL, whether the larger is at most six times the smaller and the smaller
    is above zero)"""
    a, b = work(make(SMALL)), work(make(4 * SMALL))
    return a, b, a > 0 and b <= 6 * a


# ---------- Swift: the head of a property (C05a-4) ----------

def _swift_reads(monkeypatch):
    from headrace import core_shapes_swift

    tokens = core_shapes_swift._tokens
    monkeypatch.setattr(core_shapes_swift, "_tokens", lambda masked: Counted(tokens(masked)))

    def work(code):
        core_shapes_swift.swift_shapes.cache_clear()
        Counted.reads = 0
        core_shapes_swift.swift_shapes(code)
        return Counted.reads
    return work


@pytest.mark.parametrize("make", [
    lambda n: "var a )\n" * n,  # C05a-4: a closing ) with none open, so no line break ends the head
    lambda n: "struct S { var a ( }\n" * n,  # an ( never closed: every later head is read to the file's end
    lambda n: "protocol P {\n" + "var a { get throws( }\n" * n + "}\n)}\n",  # typed throws: its ) far away
], ids=["closing", "opening", "typed-throws"])
def test_the_swift_property_heads_are_read_linearly(monkeypatch, make):
    """Mutant: the head read token by token to its end again (the walk before the repair)"""
    small, large, linear = _linear(_swift_reads(monkeypatch), make)
    assert linear, (small, large)


# ---------- C++: the section heads of a test body (14-12) ----------

def _cpp_reads(monkeypatch):
    from headrace import cpp_symbols, cpp_walk_state

    tokens = cpp_walk_state._tokens
    monkeypatch.setattr(cpp_walk_state, "_tokens", lambda masked, spans: Counted(tokens(masked, spans)))

    def work(code):
        cpp_symbols.clear_cpp_symbols_cache()
        Counted.reads = 0
        cpp_symbols.cpp_symbols(code)
        return Counted.reads
    return work


@pytest.mark.parametrize("make", [
    lambda n: 'TEST_CASE("t") {\n' + "SECTION(;\n" * n + "}\n",  # 14-12: the ( of every head never closes
    lambda n: 'TEST_CASE("t") {\n' + "SECTION(;\n" * n + ")" * n + "\n}\n",  # each closes, with no { after it
    lambda n: "int f(" * n + "\n",  # an ( never closed at declaration level
], ids=["unclosed", "closed-late", "declarations"])
def test_the_cpp_brackets_are_matched_linearly(monkeypatch, make):
    """Mutant: balanced reads to the closing bracket again for every head (no memo of the pairs)"""
    small, large, linear = _linear(_cpp_reads(monkeypatch), make)
    assert linear, (small, large)


def test_the_section_heads_are_recorded_as_before():
    """A section whose ( closes is recorded after sections whose ( does not, and the reading of an #if in a head is
    unchanged by the memo"""
    from headrace.cpp_symbols import clear_cpp_symbols_cache, cpp_symbols
    clear_cpp_symbols_cache()
    code = ('TEST_CASE("t") {\nSECTION(;\nSECTION("a") {\n}\nSECTION("b") {\nSECTION("c") {\n}\n}\n}\n'
            'TEST_CASE("u") {\n#if A\nSECTION("d") {\n#else\nSECTION("e") {\n#endif\n}\n}\n')
    names = [(f.name, f.kind) for f in cpp_symbols(code).functions]
    assert names == [("t", "test"), ("a", "section"), ("b", "section"), ("c", "section"), ("u", "test"),
                     ("d", "section")], names


# ---------- R: the directives of a NAMESPACE (17-13) ----------

@pytest.mark.parametrize("make", [
    lambda n: "a(" * n,  # 17-13: every directive's ( never closes, and its argument holds a (
    lambda n: "export(a)\n" + "if (getRversion() >= 1) S3method(f, a)\n" * n,
], ids=["unclosed", "conditions"])
def test_the_namespace_directives_are_read_linearly(make):
    """Mutant: the depth of each directive counted to the file's end again"""
    from headrace import r_manifests
    small, large, linear = _linear(lambda text: lines_run(r_manifests.parse_namespace, r_manifests, text), make)
    assert linear, (small, large)


def test_the_namespace_directives_are_read_as_before():
    """The directives inside a condition, a nested call skipped, an unclosed directive at the end"""
    from headrace.r_manifests import parse_namespace
    text = ('export(a, "b")\nif (getRversion() >= "4.3.0") S3method(print, foo)\nimportFrom(x, y(z), w)\n'
            "exportPattern(\"^p\")\nimport(q)\nexport(c(\n")
    facts = parse_namespace(text)
    assert facts["exports"] == ["a", "b"]
    assert facts["s3_methods"] == [["print", "foo"]]
    assert facts["imports"] == ["q"]  # importFrom with a nested call is skipped, as a condition is
    assert facts["export_patterns"] == ["^p"]
    assert parse_namespace("export(abc")["exports"] == ["ab"]  # unclosed at the end: its last character left out


# ---------- Go: the line of each import (C10-4) ----------

def test_the_go_import_lines_are_found_linearly():
    """C10-4: each import's line was counted from the file's start. Mutant: content.count back"""
    from headrace.file_info import FileInfo
    from headrace.scan_entries.go import _GoEntries

    class Scanner(_GoEntries):
        _use_tree_sitter = False

    def work(text):
        info = FileInfo(path="a.go")
        Scanned.steps = 0
        Scanner()._extract_go(info, Scanned(text))
        assert info.import_lines[-1] == text.count("\n")  # the line of the last import
        return Scanned.steps

    make = lambda n: "package a\n" + 'import "x"\n' * n  # noqa: E731
    small, large = work(make(SMALL)), work(make(4 * SMALL))
    assert large <= 6 * max(small, len(make(SMALL))), (small, large)


# ---------- the class: a line counted from the file's start ----------

ALLOWED = os.path.join(os.path.dirname(__file__), "_line_from_start_allowed.json")
SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "headrace")


def _counts_from_start(node):
    """Whether node is a call text.count(<one character>, 0, ...): the line of an offset counted from the start"""
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "count" \
        and len(node.args) >= 2 and isinstance(node.args[0], ast.Constant) and node.args[0].value == "\n" \
        and isinstance(node.args[1], ast.Constant) and node.args[1].value == 0


def _in_functions(node, function):
    """(the innermost function that holds it, node) for every node below node"""
    for child in ast.iter_child_nodes(node):
        yield function, child
        inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else function
        yield from _in_functions(child, inner)


def test_no_line_is_counted_from_the_start_but_the_reviewed_ones():
    """A count of the line breaks from the file's start is linear once and quadratic for every item of a file; each
    one left is reviewed (once a file, or once a finding of a kind that is rare), the reason beside it. A new one needs
    a line index (source_masking.newline_offsets and line_at) or a review"""
    with open(ALLOWED, encoding="utf-8") as handle:
        allowed = {(entry["module"], entry["function"]) for entry in json.load(handle)["allowed"]}
    found = set()
    for folder, _, files in os.walk(SOURCE):
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            module = os.path.relpath(path, SOURCE)[:-3].replace(os.sep, ".")
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for function, node in _in_functions(tree, "<module>"):
                if _counts_from_start(node):
                    found.add((module, function))
    assert found <= allowed, sorted(found - allowed)
    assert allowed <= found, sorted(allowed - found)  # an entry whose count is gone leaves the list


# ---------- C++: NOLINTBEGIN / NOLINTEND regions (14-16) ----------

def _cpp_lines(module_name):
    import importlib
    from headrace import cpp_symbols
    module = importlib.import_module("headrace." + module_name)

    def work(code):
        cpp_symbols.clear_cpp_symbols_cache()
        return lines_run(cpp_symbols.cpp_symbols, module, code)
    return work


@pytest.mark.parametrize("module, make", [
    ("cpp_declarators", lambda n: "// NOLINTBEGIN(a)\n" * n + "// NOLINTEND(b)\n" * n),  # ENDs that match no BEGIN
    ("cpp_symbols", lambda n: "// NOLINTBEGIN\n// NOLINTEND\n" * n + "int f();\n" * n),  # records after regions
], ids=["unmatched-ends", "records-and-regions"])
def test_the_nolint_regions_are_read_linearly(module, make):
    """Mutant: each END scanning every open BEGIN; each record tested against every region before it"""
    small, large, linear = _linear(_cpp_lines(module), make)
    assert linear, (small, large)


def test_the_nolint_regions_allow_as_before():
    """Nested regions, an END of another list, a region never closed, NEXTLINE and a record before every region"""
    from headrace.cpp_symbols import clear_cpp_symbols_cache, cpp_symbols
    clear_cpp_symbols_cache()
    code = ("int Aa();\n// NOLINTBEGIN(readability-identifier-naming)\n// NOLINTBEGIN(x)\nint Bb();\n"
            "// NOLINTEND(x)\nint Cc();\n// NOLINTEND(readability-identifier-naming)\nint Dd();\n"
            "// NOLINTNEXTLINE\nint Ee();\n// NOLINTEND(y)\n// NOLINTBEGIN\nint Ff();\n// NOLINTEND(z)\nint Gg();\n")
    allowed = [(f.name, f.allowed) for f in cpp_symbols(code).functions]
    assert allowed == [("Aa", False), ("Bb", True), ("Cc", True), ("Dd", False), ("Ee", True), ("Ff", True),
                       ("Gg", True)], allowed


# ---------- rules check: the directories close to a glob component that names nothing (C07-12) ----------

def _old_distance(a, b):
    rows = [list(range(len(b) + 1))] + [[i] + [0] * len(b) for i in range(1, len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            rows[i][j] = min(rows[i - 1][j] + 1, rows[i][j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                rows[i][j] = min(rows[i][j], rows[i - 2][j - 2] + 1)
    return rows[len(a)][len(b)]


def test_a_close_directory_is_found_with_work_linear_in_the_name(tmp_path):
    """C07-12: the edit distance was computed in full for every directory entry, though only one or two edits
    matter. Mutant: the full table back"""
    from headrace.checkers import path_globs

    def work(n):
        folder = tmp_path / str(n)
        folder.mkdir()
        (folder / ("a" * n)).mkdir()
        return lines_run(path_globs._close_directories, path_globs, folder, "b" * n)
    small, large = work(50), work(200)
    assert small > 0 and large <= 6 * small, (small, large)


def test_a_close_directory_is_the_one_the_full_distance_found(tmp_path):
    """Every pair of names of a small alphabet up to five long, at limits 1 and 2: within the limit exactly when the
    full table says so"""
    import itertools
    from headrace.checkers.path_globs import _within
    names = ["".join(letters) for length in range(6) for letters in itertools.product("abc", repeat=length)]
    for a in names:
        for b in names:
            for limit in (1, 2):
                assert _within(a, b, limit) == (_old_distance(a, b) <= limit), (a, b, limit)


# ---------- the baseline: the owners of Kotlin and C# functions (C05b-14) ----------

def test_the_kotlin_owners_are_found_linearly():
    """Every function was tested against every type body of the file. Mutant: the scan of every body back"""
    from headrace import core_baseline
    make = lambda n: "class A {\n    fun f() {}\n}\n" * n  # noqa: E731
    small, large, linear = _linear(lambda code: lines_run(core_baseline._kotlin_owners, core_baseline, code), make)
    assert linear, (small, large)


def test_the_kotlin_owners_are_as_before():
    from headrace.core_baseline import _kotlin_owners
    code = ("class A {\n    fun f() {}\n    class B {\n        fun g() {}\n    }\n    companion object {\n"
            "        fun h() {}\n    }\n}\nfun top() {}\nobject C { fun i() {} }\n")
    assert _kotlin_owners(code) == [("f", 2, "A"), ("g", 4, "A.B"), ("h", 7, "A.Companion"), ("top", 10, ""),
                                    ("i", 11, "C")]


def test_the_csharp_owner_paths_are_found_linearly():
    """The lines of the types of a name were listed again for every look-up. Mutant: the list built per call"""
    from headrace import core_baseline

    def work(n):
        types = [(line, "T", "") for line in range(1, n + 1)]
        path = core_baseline._nested_paths(types)
        return lines_run(lambda: [path(line, "T") for line in range(1, n + 1)], core_baseline)
    small, large = work(SMALL), work(4 * SMALL)
    assert small > 0 and large <= 6 * small, (small, large)


# ---------- C++: two headers that include each other under exclusive #if stacks (14-5) ----------

def _gate_pairs_map(k):
    def kinds(own, other):
        return [["include", "local", [[1, 0, own], [2, 0, f"defined({other}{i})"]]] for i in range(k)]
    files = [{"path": "a.hpp", "include_kinds": kinds("defined(A)", "X"), "imports": ["b.hpp"] * k},
             {"path": "b.hpp", "include_kinds": kinds("!defined(A)", "Y"), "imports": ["a.hpp"] * k}]
    return {"files": files, "imports": {}}


def test_exclusive_include_stacks_are_compared_linearly():
    """14-5: a.hpp includes b.hpp K times under #ifdef A and its own #ifdef Xi, b.hpp includes a.hpp K times under
    #ifndef A and its own #ifdef Yj: every stack of one against every stack of the other, each frame normalized again
    for each pair. One condition negated in every stack of one side and held by every stack of the other decides the
    pair at once. Mutant: the K x K comparison back"""
    from headrace import cpp_gates
    from headrace.cpp_cycles import exclusive_include_pairs

    def work(k):
        return lines_run(exclusive_include_pairs, cpp_gates, _gate_pairs_map(k), lambda path, include: [include])
    assert exclusive_include_pairs(_gate_pairs_map(3), lambda path, include: [include]) == {("a.hpp", "b.hpp"),
                                                                                           ("b.hpp", "a.hpp")}
    small, large = work(50), work(200)
    assert small > 0 and large <= 6 * small, (small, large)


def test_exclusive_include_stacks_without_a_shared_condition_are_compared_as_before():
    """Every pair exclusive through two different conditions, and one pair that is not: the pairs as before"""
    from headrace.cpp_cycles import exclusive_include_pairs
    targets = lambda path, include: [include]  # noqa: E731
    split = {"files": [
        {"path": "a.hpp", "include_kinds": [["i", "l", [[1, 0, "defined(A)"]]], ["i", "l", [[2, 0, "defined(C)"]]]],
         "imports": ["b.hpp", "b.hpp"]},
        {"path": "b.hpp", "include_kinds": [["i", "l", [[1, 0, "!defined(A)"], [2, 0, "!defined(C)"]]]],
         "imports": ["a.hpp"]}], "imports": {}}
    assert exclusive_include_pairs(split, targets) == {("a.hpp", "b.hpp"), ("b.hpp", "a.hpp")}
    split["files"][1]["include_kinds"][0][2] = [[1, 0, "!defined(A)"]]
    assert exclusive_include_pairs(split, targets) == set()
    crossed = {"files": [
        {"path": "a.hpp", "include_kinds": [["i", "l", [[1, 0, "defined(A)"]]]], "imports": ["b.hpp"]},
        {"path": "b.hpp", "include_kinds": [["i", "l", [[1, 0, "!defined(A)"]]], ["i", "l", [[2, 0, "!defined(C)"]]]],
         "imports": ["a.hpp", "a.hpp"]}], "imports": {}}
    assert exclusive_include_pairs(crossed, targets) == set()  # one negation of a side is not in all its stacks


# ---------- R: nested eval() (17-14) ----------

def test_nested_evals_are_read_linearly():
    """17-14: every eval( collected up to 10,001 tokens of its argument, so eval(eval(...)) nested D deep read about D
    times its text. Mutant: the token list collected again"""
    from headrace import r_calls
    from headrace.r_symbols import r_symbols
    make = lambda n: "f <- function() " + "eval(" * n + "x" + ")" * n + "\n"  # noqa: E731
    small, large, linear = _linear(lambda code: lines_run(r_symbols, r_calls, code), make)
    assert linear, (small, large)


def test_an_eval_of_parse_is_opaque_as_before():
    """The first token of eval's argument decides; an argument over 10,000 tokens decides nothing"""
    from headrace.r_symbols import r_symbols
    assert r_symbols("f <- function() eval(parse(text = s))\n").opaque_from == 1
    assert r_symbols("f <- function() eval(base::parse(text = s))\n").opaque_from == 1
    assert r_symbols("f <- function() eval(quote(x))\n").opaque_from is None
    long = "f <- function() eval(parse(text = c(" + ", ".join(["1"] * 5001) + ")))\n"
    assert r_symbols(long).opaque_from is None
    assert r_symbols(long.replace("5001", "4999").replace(", ".join(["1"] * 5001), ", ".join(["1"] * 4990))
                     ).opaque_from == 1


def test_blanks_that_end_a_range_give_no_token():
    """The R reader's tokens of a text that ends in blanks: the blanks end the range in one match (r_records._TOKEN's
    end alternative) and give no token. Mutant: the end match kept as a token"""
    from headrace.r_reader import _Reader
    reader = _Reader.__new__(_Reader)
    reader._tokenize("x <- 1   ", [(0, 9)])
    assert reader.K == ["id", "op", "num"] and reader.T == ["x", "<-", "1"], (reader.K, reader.T)
