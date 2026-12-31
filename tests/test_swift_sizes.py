"""Swift function length with tree-sitter-swift, and the Swift lengths of the scan results.

- The extra holds tree-sitter-swift (>= 0.7.4, a grammar of ABI 15, which the extra's floor tree-sitter>=0.25 reads),
  and the grammar is wired in the same commit as the tree-sitter wiring of _extract_swift.
- Tree-sitter records of Swift functions (function_declaration, init_declaration, deinit_declaration and
  subscript_declaration) are keyed on the line of their name, the line swift_symbols records: the name of a func, the
  init, deinit or subscript keyword (a subscript_declaration's name field is its return type and is not read), and
  run from there to the end of the node; the attributes and modifiers on the lines before are not part of it. A
  backticked name loses its backticks; an operator function is named by its operator, which the regex side never
  hands over, so operators are not measured. A declaration without a body (a protocol requirement, a protocol
  subscript, whose braces hold only accessor specifiers) gets no record.
- Every declaration counts at any depth (no container rule): local functions inside function bodies, closures,
  accessors and the members of local types are measured on their own, and a local function also counts toward the
  function that holds it (every Swift function is a leaf); closures count toward their holder; accessors and
  computed properties are not measured.
- An attribute wrapped in #if hasAttribute(...) leaves error nodes on the directive lines and the declaration is
  measured; a function with an error node that is not confined to one line of its body is unread, and the file lists
  "function length for Swift (tree-sitter could not read N functions of this file)".
- check_file / check_new_code apply max_function_lines and warn_function_lines to Swift with tree-sitter; without
  it, for a file larger than HEADRACE_TREE_SITTER_MAX_KB, or when the worker cannot parse it, the check is listed in
  skipped_checks with the Go note's wording and the label Swift; a grammar that is installed but cannot be loaded
  lists the load-failure note.
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.core import CoreChecker
from headrace.scanner import FUNCTION_LENGTH_FAMILIES, ProjectScanner
from headrace.scanning import ProjectScanning
from _timing import fastest as _fastest
from _swift_sizes import (SWIFT_FILE, SOURCE, RECORDS, DECLARED, FUNCTIONS, MEASURED, UNMEASURED, ONE_LINE_ERROR,
                          HAS_ATTRIBUTE, MODERN, _NoTreeSitter, _project, _entry, _func, _type, _sizes,
                          _guard, _records, _regex)
from _swift_sizes import no_tree_sitter  # noqa: F401  (a pytest fixture)


@pytest.fixture
def swift_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_swift")
    if "swift" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for Swift cannot be loaded")


def test_samples_have_the_sizes_they_claim():
    assert len(SOURCE.splitlines()) == 46
    assert len(_func("run", 60).splitlines()) == 60
    assert len(ONE_LINE_ERROR.splitlines()) == 2 + 57 + 2
    assert len(HAS_ATTRIBUTE.splitlines()) == 60
    assert len(MODERN.splitlines()) == 57


def test_the_project_is_a_swift_project(tmp_path):
    assert _guard(tmp_path).language == "swift"


# ---------- 1. Packaging, names and language lists ----------

def test_the_extra_holds_the_swift_grammar():
    """The grammar joins the extra (and the matrix's tree-sitter environment) with its floor"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    extra = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert '"tree-sitter-swift>=0.7.4,<0.7.5"' in extra and '"tree-sitter>=0.25,<0.27"' in extra
    assert '"tree-sitter-swift>=0.7.4,<0.7.5"' in (root / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")


def test_the_swift_grammar_package_is_named():
    assert tree_sitter_parser.TS_LANGUAGE_PACKS["swift"] == ("tree_sitter_swift", ("language",))
    assert tree_sitter_parser.LANGUAGE_MAP[".swift"] == "swift"


def test_swift_joins_the_function_length_families():
    from headrace.core import FUNCTION_LENGTH_LABELS
    assert "swift" in FUNCTION_LENGTH_FAMILIES
    assert FUNCTION_LENGTH_LABELS["swift"] == "Swift"


def test_the_headrace_and_tree_sitter_names_are_the_same():
    """The tree-sitter name is swift, as the Headrace name, so the name table is unchanged"""
    assert tree_sitter_parser.tree_sitter_language("swift") == "swift"
    assert "swift" not in tree_sitter_parser._TREE_SITTER_NAMES
    assert tree_sitter_parser.counts_unread_functions("swift")


def test_swift_reads_names_and_unreadable_functions_as_csharp_does():
    """Mutants: swift left out of the name-line languages keys an attributed function on its first attribute; left
    out of the unread languages, a function holding an error keeps the length the error recovery gives it"""
    from headrace.language_table import GRAMMAR_ROW
    assert GRAMMAR_ROW["swift"].record_from_name_line
    assert GRAMMAR_ROW["swift"].error_functions_unread
    assert tree_sitter_parser._FUNCTION_BODIES["swift"] == "function_body"
    rules = tree_sitter_parser._TS_LANGUAGE_RULES["swift"]
    assert rules["functions"] == {"function_declaration", "init_declaration", "deinit_declaration",
                                  "subscript_declaration"}
    assert rules["imports"] == {} and rules["bodiless"] is True and not rules.get("anywhere")
    assert "swift" not in tree_sitter_parser._TS_CONTAINER_TYPES


# ---------- 2. Records ----------

def test_swift_records_are_keyed_on_the_line_of_the_name(swift_grammar):
    assert _records(SOURCE) == RECORDS


def test_every_swift_record_matches_a_function_of_the_regex_rules(swift_grammar):
    assert _regex(SOURCE) == DECLARED


def test_swift_records_carry_no_nesting(swift_grammar):
    result = tree_sitter_parser.get_tree_sitter_parser().parse_file("a.swift", SOURCE)
    assert all("nested_functions" not in f and "own_lines" not in f for f in result.functions)


def test_an_attributed_function_is_keyed_on_its_name_line(swift_grammar):
    """Mutant: the node's first line (the first attribute) as the key matches no declaration"""
    code = "struct C {\n    @MainActor\n    @available(iOS 15, *)\n    public static\n    func split() {\n    }\n}\n"
    assert _records(code) == [("split", 5, 2)]
    assert _regex(code) == [("split", 5)]


def test_deinit_and_subscript_are_named_after_their_keyword_on_its_line(swift_grammar):
    """Mutant: the subscript's name field (its return type, Int) or the deinit's missing name field gives no record
    the regex side can match"""
    code = ("class C {\n    @objc\n    deinit {\n    }\n    @inlinable\n    subscript(i: Int) -> Int {\n"
            "        return i\n    }\n    static subscript(k: Int) -> Int { k }\n}\n")
    assert _records(code) == [("deinit", 3, 2), ("subscript", 6, 3), ("subscript", 9, 1)]
    assert _regex(code) == [("deinit", 3), ("subscript", 6), ("subscript", 9)]


def test_a_get_set_subscript_is_measured_with_its_accessors(swift_grammar):
    code = "class C {\n    subscript(j: Int) -> Int {\n        get { j }\n        set { }\n    }\n}\n"
    assert _records(code) == [("subscript", 2, 4)]
    assert _regex(code) == [("subscript", 2)]


def test_a_backticked_name_loses_its_backticks(swift_grammar):
    """Mutant: the name kept as written (`default`) matches no declaration"""
    assert _records("struct C {\n    func `default`() {\n    }\n}\n") == [("default", 2, 2)]


def test_init_forms_are_named_init(swift_grammar):
    code = "struct C {\n    init?(x: Int) {\n    }\n    init!(y: Int) {\n    }\n    convenience init() { }\n}\n"
    assert _records(code) == [("init", 2, 2), ("init", 4, 2), ("init", 6, 1)]
    assert _regex(code) == [("init", 2), ("init", 4), ("init", 6)]


@pytest.mark.parametrize("code", [
    "protocol P {\n    func f()\n    init(x: Int)\n}\n",
    "protocol P {\n    subscript(i: Int) -> Int { get }\n}\n",
    "protocol P {\n    subscript(i: Int) -> Int { get set }\n}\n",
    "protocol P {\n    static func make() -> Self\n    deinit\n}\n",
    "@_silgen_name(\"swift_x\")\nfunc native() -> Int\n",
])
def test_declarations_without_a_body_have_no_record(swift_grammar, code):
    """Mutant: without bodiless (or with the subscript's computed_property taken as a body under a protocol), each
    gets a record of one line the regex side never declares"""
    assert _records(code) == []
    assert _regex(code) == []


def test_a_stray_protocol_subscript_record_is_never_matched(swift_grammar, tmp_path):
    """C-8: in a one-line protocol body mixing separators tree-sitter may give the protocol subscript a record; the
    regex side declares no body there, so the scan measures nothing and reports nothing for it"""
    code = "protocol P { func r(); subscript(i: Int) -> Int { get } ; init() }\n"
    assert _regex(code) == []
    root = _project(tmp_path, {"Sources/App/P.swift": code})
    guard = Headrace(str(root))
    assert not _entry(guard.scan_project(), "Sources/App/P.swift").get("function_lines")
    assert _sizes(guard.check_file("Sources/App/P.swift")) == []


@pytest.mark.parametrize("code", [
    "struct C {\n    var p: Int {\n        get {\n            return 1\n        }\n    }\n}\n",
    "struct C {\n    var p: Int = 0 {\n        didSet {\n            print(p)\n        }\n    }\n}\n",
    "let f = { (x: Int) -> Int in\n    return x\n}\n",
    "struct V: View {\n    var body: some View {\n        Text(\"a\")\n    }\n}\n",
])
def test_accessors_computed_properties_and_closures_have_no_record(swift_grammar, code):
    assert _records(code) == []


def test_operator_functions_are_named_by_their_operator_and_never_declared(swift_grammar):
    """Operators keep a record named by the operator, which no declaration matches (the regex side hands none over)"""
    code = ("prefix operator √\nprefix func √ (x: Double) -> Double { x }\n"
            "struct V {\n    static func + (a: V, b: V) -> V { a }\n}\n")
    assert _records(code) == [("√", 2, 1), ("+", 4, 1)]
    assert _regex(code) == []
    assert CoreChecker._declared_functions(code, "swift") == []


def test_local_functions_are_read_at_any_depth(swift_grammar):
    """Mutant: a container rule (declarations only in type bodies) misses each local function"""
    code = (
        "struct S {\n"                                  # 1
        "    func g() -> Int {\n"                       # 2
        "        func inner() {\n"                      # 3
        "            print(2)\n"                        # 4
        "        }\n"                                   # 5
        "        let c = { () -> Void in\n"             # 6
        "            func inClosure() {}\n"             # 7
        "        }\n"                                   # 8
        "        struct Local {\n"                      # 9
        "            init() {\n"                        # 10
        "                print(3)\n"                    # 11
        "            }\n"                               # 12
        "        }\n"                                   # 13
        "        if true {\n"                           # 14
        "            func inIf() { func deeper() {} }\n"  # 15
        "        }\n"                                   # 16
        "        return 1\n"                            # 17
        "    }\n"                                       # 18
        "    var body: Int {\n"                         # 19
        "        func inAccessor() {}\n"                # 20
        "        return 1\n"                            # 21
        "    }\n"                                       # 22
        "}\n"                                           # 23
        "func n() { func a() {}; func b() {} }\n"       # 24
    )
    assert _records(code) == [("g", 2, 17), ("inner", 3, 3), ("inClosure", 7, 1), ("init", 10, 3), ("inIf", 15, 1),
                              ("deeper", 15, 1), ("inAccessor", 20, 1), ("n", 24, 1), ("a", 24, 1), ("b", 24, 1)]
    assert _regex(code) == [(name, line) for name, line, _ in _records(code)]


def test_signature_shapes_match_on_both_sides(swift_grammar):
    """Generic parameters with nested <>, typed throws, async rethrows, tuple and function return types, some View, a
    where clause, a closure as a default value, function-typed parameters"""
    code = (
        "func g<T: Equatable, U: Collection<Array<Int>>>(_ a: T) async throws(MyError) -> (Int, String)\n"  # 1
        "    where T: Hashable {\n"                     # 2
        "    return (1, \"\")\n"                        # 3
        "}\n"                                           # 4
        "func h(_ f: (Int) -> Void = { _ in }) -> some View { EmptyView() }\n"  # 5
        "func r(_ f: () throws -> Void) rethrows -> (Int) -> Void {\n"  # 6
        "    return { _ in }\n"                         # 7
        "}\n"                                           # 8
        "func o() -> Int? {\n    nil\n}\n"               # 9-11
    )
    assert _records(code) == [("g", 1, 4), ("h", 5, 1), ("r", 6, 3), ("o", 9, 3)]
    assert _regex(code) == [("g", 1), ("h", 5), ("r", 6), ("o", 9)]


def test_has_attribute_is_measured(swift_grammar):
    """SE-0367: the grammar leaves error nodes on the #if hasAttribute lines and reads the function itself; the regex
    side reads its head after the #endif line. Mutant: an error anywhere in the file dropping the record"""
    assert tree_sitter_parser.get_tree_sitter_parser().parse_file("a.swift", HAS_ATTRIBUTE).has_error
    assert _records(HAS_ATTRIBUTE) == [("run", 5, 55)]
    assert _regex(HAS_ATTRIBUTE) == [("run", 5)]


def test_the_members_of_an_extension_are_measured(swift_grammar):
    code = "extension Array where Element == Int {\n    func total() -> Int {\n        reduce(0, +)\n    }\n}\n"
    assert _records(code) == [("total", 2, 3)]
    assert _regex(code) == [("total", 2)]


# ---------- 3. Declared functions ----------

def test_declared_swift_functions_come_from_swift_symbols():
    """Base names with a body, no operator. Mutant: handing the operators over counts them as unread when the
    grammar keys them differently, and handing the protocol requirements over counts them as unread"""
    assert CoreChecker._declared_functions(SOURCE, "swift") == DECLARED


def test_a_language_without_function_lengths_still_declares_no_functions():
    code = "function js() {\n}\nconst arrow = () => {\n};\n"
    for language in ("zig", "ruby"):
        assert CoreChecker._declared_functions(code, language) == [], language


# ---------- 4. Scan entries ----------

def test_scan_without_tree_sitter_gives_the_swift_functions_and_no_lengths(tmp_path, no_tree_sitter):  # noqa: F811  (the fixture)
    root = _project(tmp_path, {SWIFT_FILE: SOURCE})
    entry = _entry(ProjectScanner(root, "swift", gitignore=None).scan(), SWIFT_FILE)
    assert entry["functions"] == FUNCTIONS
    assert entry["function_lines"] == UNMEASURED


def test_scan_with_tree_sitter_measures_the_functions(tmp_path, swift_grammar):
    """Mutant: _extract_swift without the _measure call leaves every length 0"""
    root = _project(tmp_path, {SWIFT_FILE: SOURCE})
    project_map = ProjectScanner(root, "swift", gitignore=None).scan()
    entry = _entry(project_map, SWIFT_FILE)
    assert entry["functions"] == FUNCTIONS
    assert entry["function_lines"] == MEASURED
    assert "warning" not in entry
    assert entry["nested_functions"] == {} and entry["own_function_lines"] == {}
    assert project_map["functions"]["serve"]["function_kind"] == "leaf"


def test_the_entry_is_the_same_with_and_without_tree_sitter_apart_from_the_lengths(tmp_path, swift_grammar,
                                                                                    monkeypatch):
    root = _project(tmp_path, {SWIFT_FILE: SOURCE})
    measured = _entry(ProjectScanner(root, "swift", gitignore=None).scan(), SWIFT_FILE)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())
    scanner = ProjectScanner(root, "swift", gitignore=None)
    scanner._use_tree_sitter = False
    plain = _entry(scanner.scan(), SWIFT_FILE)
    # tree-sitter gives the lengths and, from their ranges, the body hashes
    ignored = ("function_lines", "content_hashes", "test_code")
    assert {k: v for k, v in measured.items() if k not in ignored} == \
        {k: v for k, v in plain.items() if k not in ignored}


def test_a_name_declared_twice_is_judged_by_its_longest_function(tmp_path, swift_grammar):
    code = _type(_func("close", 4), name="A") + _type(_func("close", 9), name="B")
    root = _project(tmp_path, {SWIFT_FILE: code})
    entry = _entry(ProjectScanner(root, "swift", gitignore=None).scan(), SWIFT_FILE)
    assert entry["functions"] == ["close", "close"] and entry["function_lines"] == {"close": 9}


def test_the_functions_of_a_generated_swift_file_are_not_measured(tmp_path, swift_grammar):
    """Mutant: measuring generated files gives encode its 60 lines"""
    code = "// DO NOT EDIT\n" + _type(_func("encode", 60))
    root = _project(tmp_path, {"Sources/App/Proto.swift": code})
    entry = _entry(ProjectScanner(root, "swift", gitignore=None).scan(), "Sources/App/Proto.swift")
    assert entry["generated"] is True and entry["function_lines"] == {"encode": 0}


def test_scan_caches_keep_the_swift_lengths(tmp_path, swift_grammar):
    root = _project(tmp_path, {SWIFT_FILE: SOURCE})
    for _ in range(2):  # the second scan of each kind reads the cache the first one wrote
        for project_map in (ProjectScanning(root, "swift", gitignore=None).project_map,
                            ProjectScanning(root, "swift", gitignore=None).scan_parallel()):
            entry = _entry(project_map, SWIFT_FILE)
            assert entry["functions"] == FUNCTIONS and entry["function_lines"] == MEASURED


def test_the_zero_lengths_of_a_scan_are_the_unmeasured_kinds_only(tmp_path, swift_grammar):
    root = _project(tmp_path, {SWIFT_FILE: SOURCE, "Sources/App/Mod.swift": MODERN})
    project_map = ProjectScanner(root, "swift", gitignore=None).scan()
    for path in (SWIFT_FILE, "Sources/App/Mod.swift"):
        assert all(length > 0 for length in _entry(project_map, path)["function_lines"].values()), path


# ---------- 9. Timing ----------


def test_a_file_of_thousands_of_local_functions_is_measured_in_linear_time(swift_grammar):
    """Four times the local functions in at most eight times the time (fastest of five, the baseline at least 100
    ms); the file stays under the 256 KB limit"""
    def make(count):
        return "func outer() {\n" + "    func f() { x += 1 }\n" * count + "}\n"
    assert len(make(8000).encode()) < 256 * 1024
    small, large = _fastest(make, 2000), _fastest(make, 8000)
    assert large < 8 * max(small, 0.1), (small, large)
