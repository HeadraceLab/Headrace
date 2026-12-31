"""C++ function length with tree-sitter-cpp, and the C++ lengths of the scan results (design 2.10, D16, P5, R1-R4,
R38).

- The extra holds tree-sitter-cpp (>= 0.23.4), wired in the same commit as the tree-sitter wiring of _extract_cpp.
- _TS_LANGUAGE_RULES["cpp"] reads function_definition nodes only (R1): a prototype in a declaration or a
  field_declaration is never measured, and = default, = delete and = 0 give no record (bodiless). A
  function_definition counts at the declaration level (namespaces, class bodies, templates, extern "C", #if
  branches and friend declarations); lambdas and local classes count toward their holder (every C++ function is a
  leaf).
- Records are keyed on the line of the name node (the innermost declarator: an identifier, a field_identifier, a
  destructor_name with its ~, an operator_name as operator plus the operator with whitespace removed, an
  operator_cast as operator plus its type text with whitespace collapsed, the last part of a qualified_identifier, the
  name of a template_function), from that line to the end of the node: a template <...> line, attributes and
  specifiers on the lines before are not part of it. A function-try-block (try_statement in place of the body
  field) has a body.
- The pre-parse hook (_PRE_PARSE["cpp"]) applies cpp_symbols.blank_macro_words and then rewrite_test_heads to the
  bytes the grammar parses, so FMT_CONSTEXPR, ABSL_NAMESPACE_BEGIN, WINAPI and SAL annotations leave no error, and
  a test head (TEST(Suite, Name) {) is read as a function named by its head (TEST); _measure matches it to the
  recognizer's test record by (macro, line), so its length is reported under the recognizer's name (Suite.Name).
- A function with an error node that is not confined to one line of its body is unread, and the file lists
  "function length for C++ (tree-sitter could not read N functions of this file)". A function_definition that holds
  no error is measured whatever its ancestors hold (container recovery): below an ERROR node or a container that
  holds an error, but never inside a function body.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.core import CoreChecker
from headrace.scanner import FUNCTION_LENGTH_FAMILIES
from _timing import fastest
from _cpp_sizes import (SOURCE, RECORDS, DECLARED, MACROS, MACRO_RECORDS, TESTS, TWO_ERROR_LINES, ONE_LINE_ERROR, _func,
                        _guard, _parse, _records, _regex)


@pytest.fixture
def cpp_grammar(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    pytest.importorskip("tree_sitter")
    pytest.importorskip("tree_sitter_cpp")
    if "cpp" not in tree_sitter_parser.get_tree_sitter_parser().get_supported_languages():
        pytest.skip("the tree-sitter grammar for C++ cannot be loaded")


def test_samples_have_the_sizes_they_claim():
    assert len(SOURCE.splitlines()) == 50
    assert len(MACROS.splitlines()) == 12
    assert len(TESTS.splitlines()) == 25
    assert len(_func("run", 60).splitlines()) == 60
    assert len(ONE_LINE_ERROR.splitlines()) == 59


def test_the_project_is_a_cpp_project(tmp_path):
    assert _guard(tmp_path).language == "cpp"


# ---------- 1. Packaging, names and language lists ----------

def test_the_extra_holds_the_cpp_grammar_with_its_floor():
    """The floor joins the extra and the matrix's tree-sitter environment (design 2.10)"""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    extra = (root / "pyproject.toml").read_text(encoding="utf-8")
    assert '"tree-sitter-cpp>=0.23.4,<0.24"' in extra and '"tree-sitter>=0.25,<0.27"' in extra
    assert '"tree-sitter-cpp>=0.23.4,<0.24"' in (root / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")


def test_every_cpp_suffix_uses_the_cpp_grammar():
    """Module units included (R1). Mutant: a suffix left out of LANGUAGE_MAP is never measured"""
    from headrace.languages import CPP_SUFFIXES
    for suffix in CPP_SUFFIXES:
        assert tree_sitter_parser.LANGUAGE_MAP[suffix] == "cpp", suffix
    assert tree_sitter_parser.TS_LANGUAGE_PACKS["cpp"] == ("tree_sitter_cpp", ("language",))


def test_cpp_joins_the_function_length_families():
    from headrace.core import CPP_FUNCTION_LENGTH_SKIPS, FUNCTION_LENGTH_LABELS, FUNCTION_LENGTH_SKIPS
    assert "cpp" in FUNCTION_LENGTH_FAMILIES
    assert FUNCTION_LENGTH_LABELS["cpp"] == "C++"
    assert CPP_FUNCTION_LENGTH_SKIPS is FUNCTION_LENGTH_SKIPS["C++"]
    assert tree_sitter_parser.counts_unread_functions("cpp")


def test_the_cpp_rule_reads_function_definitions_only():
    """R1. Mutants: declarator_holders kept measures prototypes; imports kept records includes the recognizer
    already gives; bodiless missing measures = default as a function"""
    rules = tree_sitter_parser._TS_LANGUAGE_RULES["cpp"]
    assert rules["functions"] == {"function_definition"}
    assert "declarator_holders" not in rules
    assert rules["imports"] == {} and rules["bodiless"] is True
    from headrace.language_table import GRAMMAR_ROW
    assert GRAMMAR_ROW["cpp"].record_from_name_line
    assert GRAMMAR_ROW["cpp"].error_functions_unread
    assert tree_sitter_parser._FUNCTION_BODIES["cpp"] == "compound_statement"


def test_the_pre_parse_hook_blanks_and_then_rewrites():
    from headrace import cpp_symbols
    hook = tree_sitter_parser._PRE_PARSE["cpp"]
    source = b"FMT_CONSTEXPR int f() {\n}\nTEST(A, B) {\n}\n"
    assert hook(source) == cpp_symbols.rewrite_test_heads(cpp_symbols.blank_macro_words(source))
    assert len(hook(source)) == len(source)


# ---------- 2. Records ----------

def test_cpp_records_are_keyed_on_the_line_of_the_name(cpp_grammar):
    """R1, R38: the template line and the attribute line are not part of the function; the prototype and = default
    give no record; the lambda and the local class count toward get. Mutants: no C++ branch in _name_node keys the
    templated function on line 9; no try_statement in _has_body drops the function-try-block"""
    assert not _parse(SOURCE).has_error
    assert _records(SOURCE) == RECORDS


def test_every_cpp_record_matches_a_function_of_the_recognizer(cpp_grammar):
    assert _regex(SOURCE) == DECLARED


def test_declared_cpp_functions_come_from_cpp_symbols():
    """Functions with a body, operators included, sections left out, a test by its head (macro). Mutant: handing
    the prototypes over counts them as unread"""
    assert CoreChecker._declared_functions(SOURCE, "cpp") == DECLARED


@pytest.mark.parametrize("code, expected", [
    ("int f();\n", []),
    ("struct S {\n  void m();\n  S() = default;\n  ~S() = delete;\n  virtual void v() = 0;\n};\n", []),
    ("extern \"C\" int c_api(int);\n", []),
])
def test_declarations_without_a_body_have_no_record(cpp_grammar, code, expected):
    """R1: a prototype is never measured. Mutant: declarator_holders kept records every prototype"""
    assert _records(code) == expected


def test_a_template_line_of_its_own_is_not_part_of_the_function(cpp_grammar):
    code = "template <typename T,\n          typename U>\nT pick(T a, U b) {\n  return a;\n}\n"
    assert _records(code) == [("pick", 3, 3)]


def test_a_destructor_keeps_its_tilde_and_an_out_of_line_member_its_last_name(cpp_grammar):
    code = "a::b::Widget::~Widget() {\n}\nvoid a::b::Widget::run() {\n}\ntemplate <> void f<int>() {\n}\n"
    assert _records(code) == [("~Widget", 1, 2), ("run", 3, 2), ("f", 5, 2)]


@pytest.mark.parametrize("code, name", [
    ("bool operator==(A a, A b) {\n}\n", "operator=="),
    ("void* operator new [] (size_t n) {\n}\n", "operator new[]"),
    ("void operator delete(void* p) {\n}\n", "operator delete"),
    ("int A::operator()(int x) {\n}\n", "operator()"),
    ("A& operator<<(A& a, int x) {\n}\n", "operator<<"),
    ("int operator \"\" _km(unsigned long long x) {\n}\n", "operator\"\"_km"),
    ("A::operator bool() const {\n}\n", "operator bool"),
    ("A::operator std::string() const {\n}\n", "operator std::string"),
    # item 22: a specifier before an out-of-line conversion (abseil's status_builder.h and int128.h)
    ("inline A::operator bool() const {\n}\n", "operator bool"),
    ("constexpr A::operator bool() const {\n}\n", "operator bool"),
    ("inline StatusBuilder::operator absl::Status() && {\n}\n", "operator absl::Status"),
    ("inline A::B<T>::operator T() {\n}\n", "operator T"),
    ("inline A::operator const char*() {\n}\n", "operator const char*"),
])
def test_operators_and_conversions_are_named_as_the_recognizer_names_them(cpp_grammar, code, name):
    """D16: operators are measured. Mutant: _plain_name returning "" for operator_name or operator_cast"""
    assert _records(code) == [(name, 1, 2)]
    assert _regex(code) == [(name, 1)]


PARENTHESIZED = ("struct R {\n  static int (min)();\n  result_type(max)() const { return 0; }\n"
                 "  static constexpr result_type(min)() {\n    return 1;\n  }\n};\nint (R::min)() {\n  return 0;\n}\n")


def test_a_parenthesized_declarator_is_measured_under_its_name(cpp_grammar):
    """behaviour-C 3: int (R::min)() is a parenthesized_declarator inside the function_declarator, and
    result_type(max)() reads as a function_declarator around a call-like one whose single parameter is the name;
    both are named as the recognizer names them. Mutant: no unwrapping leaves the three functions unread"""
    assert not _parse(PARENTHESIZED).has_error
    assert _records(PARENTHESIZED) == [("max", 3, 1), ("min", 4, 3), ("min", 8, 3)]
    assert _records(PARENTHESIZED) == [(name, line, length) for (name, line), (_, _, length) in
                                       zip(_regex(PARENTHESIZED), _records(PARENTHESIZED))]


MACRO_NAMED = ('extern "C" void ABSL_INTERNAL_C_SYMBOL(\n    AbslFoo)(int x) {\n  return;\n}\n'
               "void after() {\n}\n")


def test_a_macro_made_name_is_measured_under_the_macro_text(cpp_grammar):
    """N2 (round 2): MACRO(x)(...) reads as a function_declarator inside another; the inner one, a macro call, names
    the function by its text as the recognizer writes it, on the line of the macro. Mutant: the argument names it
    (AbslFoo on line 2) and the function stays unread"""
    assert not _parse(MACRO_NAMED).has_error
    assert _records(MACRO_NAMED) == [("ABSL_INTERNAL_C_SYMBOL(AbslFoo)", 1, 4), ("after", 5, 2)]
    assert _regex(MACRO_NAMED) == [("ABSL_INTERNAL_C_SYMBOL(AbslFoo)", 1), ("after", 5)]


def test_both_function_try_block_forms_are_measured(cpp_grammar):
    """R1: a function-try-block has no body field. Mutant: _has_body reading the body field only"""
    code = ("A::A(int x) try : y(x) {\n} catch (...) {\n}\n"
            "void run() try {\n  work();\n} catch (const std::exception& e) {\n}\n")
    assert _records(code) == [("A", 1, 3), ("run", 4, 4)]


def test_ifdef_branches_are_each_measured(cpp_grammar):
    code = "#ifdef _WIN32\nvoid platform() {\n}\n#else\nvoid platform() {\n  x();\n}\n#endif\n"
    assert _records(code) == [("platform", 2, 2), ("platform", 5, 3)]


def test_an_extern_c_block_and_a_namespace_hold_measured_functions(cpp_grammar):
    code = "extern \"C\" {\nint c_api(int x) {\n  return x;\n}\n}\nnamespace a { namespace b {\nvoid f() {\n}\n} }\n"
    assert _records(code) == [("c_api", 2, 3), ("f", 7, 2)]


def test_macro_words_are_blanked_before_the_parse(cpp_grammar):
    """R3, R4: FMT_CONSTEXPR, ABSL_NAMESPACE_BEGIN, WINAPI, CALLBACK and SAL annotations leave no error; MAX_SIZE * 2
    in a body is untouched. Mutant: an empty _PRE_PARSE leaves the three functions unread"""
    assert not _parse(MACROS).has_error
    assert _records(MACROS) == MACRO_RECORDS
    assert _regex(MACROS) == [(name, line) for name, line, _ in MACRO_RECORDS]


def test_test_heads_are_measured_by_their_head(cpp_grammar):
    """R2: every test head reads as a function named by its head on the head's line; sections count toward their
    test; BENCHMARK and the head in a #define give no record. The grammar reads the code under #if 0 (its head is
    not rewritten, so TEST(Dead, Code) reads as a function with two parameters): the recognizer records nothing
    there, so that record is never matched"""
    assert not _parse(TESTS).has_error
    assert _records(TESTS) == [("TEST", 1, 3), ("TEST_F", 4, 5), ("TEST_CASE", 9, 7), ("TEST", 18, 2),
                               ("TEST_CASE", 22, 2), ("helper", 24, 2)]
    assert _regex(TESTS) == [("TEST", 1), ("TEST_F", 4), ("TEST_CASE", 9), ("TEST_CASE", 22), ("helper", 24)]


def test_an_error_on_two_lines_drops_the_record_of_its_function(cpp_grammar):
    """Mutant: without cpp in the unread languages bad keeps a record whose length the error recovery decides"""
    assert _parse(TWO_ERROR_LINES).has_error
    assert _records(TWO_ERROR_LINES) == [("good", 1, 3), ("after", 8, 3)]


def test_a_one_line_error_inside_a_function_keeps_its_length(cpp_grammar):
    """Mutant: no compound_statement for cpp in _FUNCTION_BODIES drops the record"""
    assert _parse(ONE_LINE_ERROR).has_error
    assert _records(ONE_LINE_ERROR) == [("big", 1, 59)]


# Container recovery (decisions, Addendum 5 item 1): an error elsewhere makes the grammar read a whole class as the
# type of a function_definition (fmt's args.h: if FMT_CONSTEXPR20 (...) in a member), so its methods sit below a node
# that is no container
CLASS_READ_AS_A_TYPE = (
    "template <typename C> class store {\n"            # 1
    " public:\n"                                       # 2
    "  int good() {\n"                                 # 3
    "    return 1;\n"                                  # 4
    "  }\n"                                            # 5
    "  template <typename T> void push(const T& arg) {\n"  # 6
    "    if FMT_CONSTEXPR20 (need<T>::value) {\n"      # 7
    "      y(arg);\n"                                  # 8
    "    } else {\n"                                   # 9
    "      z(arg);\n"                                  # 10
    "    }\n"                                          # 11
    "  }\n"                                            # 12
    "  void clear() {\n"                               # 13
    "    data_.clear();\n"                             # 14
    "  }\n"                                            # 15
    "};\n"                                             # 16
    "void after() {\n"                                 # 17
    "}\n"                                              # 18
)
# ... and an #if branch that opens a head of its own leaves an ERROR node holding the functions after it
FUNCTIONS_INSIDE_AN_ERROR = (
    "int first() {\n  return 1;\n}\n"
    "#ifdef A\nvoid g() {\n#else\nvoid g(int) {\n#endif\n  x();\n}\n"
    "int second() {\n  return 2;\n}\n"
)


def test_a_function_without_an_error_is_measured_below_an_errored_container(cpp_grammar):
    """A function_definition that holds no error is measured whatever its ancestors hold: good, a method of a class
    the grammar reads as the type of a function_definition, is measured; push holds the error and clear is swallowed
    by it, so both stay unread. Mutant: children of an errored node not at the declaration level drop good"""
    assert _records(CLASS_READ_AS_A_TYPE) == [("good", 3, 3), ("after", 17, 2)]


def test_a_function_without_an_error_is_measured_inside_an_error_node(cpp_grammar):
    """The visitor descends into ERROR nodes: second, a sibling of the error, is measured. Mutant: an ERROR node is
    no container and second stays unread"""
    records = _records(FUNCTIONS_INSIDE_AN_ERROR)
    assert ("first", 1, 3) in records and ("second", 11, 3) in records


def test_a_function_body_is_no_container_even_when_it_holds_an_error(cpp_grammar):
    """A local class's method inside an errored function body stays part of its holder: the recovery does not turn
    function bodies into declaration levels. Mutant: descending into every errored node records local"""
    code = ("void holder() {\n  int a = ) ;\n  int b = ) ;\n  struct L {\n    void local() {\n    }\n  };\n}\n"
            "void after() {\n}\n")
    assert _records(code) == [("after", 9, 2)]


@pytest.mark.parametrize("code, name", [
    ("void run() try {\n  int a = ) ;\n  x();\n} catch (...) {\n}\n", "run"),
    ("A::A(int x) try : y(x) {\n  int a = ) ;\n  x();\n} catch (...) {\n}\n", "A"),
])
def test_a_one_line_error_inside_a_function_try_block_keeps_its_length(cpp_grammar, code, name):
    """_error_is_local reads the try_statement (in the body field, or a child of its own after an initializer list,
    R1): the function ends with the brace of its last handler. Mutant: the plain body rule drops both records"""
    assert _parse(code).has_error
    assert _records(code) == [(name, 1, 5)]


# ---------- 5. Timing ----------

def _fastest(make, size):
    code = make(size)
    declared = CoreChecker._declared_functions(code, "cpp")
    runs = iter(range(5))

    def unique():
        return code + f"// run {next(runs)}\n"  # item 28: the worker's memo of the pre-parse walk never hits
    return fastest(lambda text: tree_sitter_parser.declared_function_report("a.cc", text, declared), setup=unique)


@pytest.mark.parametrize("shape", ["functions", "tests", "macros"])
def test_a_file_of_thousands_of_functions_is_measured_in_linear_time(cpp_grammar, shape):
    """Four times the functions in at most eight times the time (fastest of five, the baseline at least 100 ms);
    the file stays under the 256 KB limit (section 4: lengths, the head rewrite and the blanking)"""
    lines = {"functions": "void f() { x += 1; }\n", "tests": "TEST(S, N) { x += 1; }\n",
             "macros": "FMT_CONSTEXPR int f(_In_ int a) { x += 1; }\n"}[shape]

    def make(count):
        return lines * count
    assert len(make(4800).encode()) < 256 * 1024
    small, large = _fastest(make, 1200), _fastest(make, 4800)
    assert large < 8 * max(small, 0.1), (small, large)
