"""The class walk's records through the parse, the worker and the parser's report (the design of methods per class,
step 2: W3, W4; test T-reader): the records ride on the parse result that measures the functions (the same parser, the
C++ pre-parse, the C# second parse of #if regions), through the worker process and back; class_method_report reads a
file whatever the regex rules declare in it, and says why where tree-sitter cannot read it. Nothing reads them for a
check yet, so nothing is visible."""
import pytest

from headrace import tree_sitter_parser
from headrace.ts_languages import TSFileResult

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
needs_tree_sitter = pytest.mark.skipif(not HAS_TREE_SITTER, reason="the records come from the tree-sitter tree")

TS_CLASS = "export class A {\n  a() {}\n  b(): void;\n  c() {}\n}\n"


def _shape(records):
    return [(record["keyword"], record["name"], record["members"], record["bodies"], record["incomplete"])
            for record in records]


def test_an_answer_without_records_says_nothing_of_them():
    """W3: the worker's answer carries the records (TSFileResult.answer); an answer without them gives None, which a
    reader must not take for a file without classes"""
    result = TSFileResult(path="a.ts", language="typescript", class_records=[{"keyword": "class"}])
    assert TSFileResult.from_answer("a.ts", result.answer()).class_records == [{"keyword": "class"}]
    assert TSFileResult.from_answer("a.ts", {"language": "typescript"}).class_records is None


@needs_tree_sitter
def test_the_parse_that_measures_a_file_carries_its_records():
    result = tree_sitter_parser.TreeSitterParser(use_worker=False).parse_in_process("src/a.ts", TS_CLASS)
    assert _shape(result.class_records) == [("class", "A", 3, 2, False)]


@needs_tree_sitter
@pytest.mark.parametrize("path,code", [("src/a.go", "package a\n"), ("src/a.rs", "struct A {}\n")])
def test_a_language_without_the_walk_has_no_records(path, code):
    result = tree_sitter_parser.TreeSitterParser(use_worker=False).parse_in_process(path, code)
    assert result.class_records is None


@needs_tree_sitter
def test_the_records_come_back_from_the_worker_process():
    parser = tree_sitter_parser.TreeSitterParser()
    assert _shape(parser.parse_file("src/a.ts", TS_CLASS).class_records) == [("class", "A", 3, 2, False)]


@needs_tree_sitter
def test_t_reader_a_header_of_prototypes_is_read():
    """T-reader (F16): a file whose regex rules declare no function to measure (a C++ header of prototypes) is read
    all the same: the report parses whatever the rules declare. Mutant M-no-parse: skip the parse when nothing is
    declared"""
    from headrace.checkers.duplication_content import declared_functions
    from headrace.ts_class_report import class_method_report
    code = "class H {\npublic:\n    H();\n    void a();\n    int b() const;\n};\n"
    assert not declared_functions(code, "cpp")
    report = class_method_report("src/h.hpp", code)
    assert report.reason is None and _shape(report.records) == [("class", "H", 3, 0, False)]


@needs_tree_sitter
def test_t_reader_the_cpp_pre_parse_is_the_function_length_one():
    """T-reader (RD1): C++ is read through the pre-parse function length reads through (cpp_symbols.blank_macro_words):
    a member after a macro word the grammar cannot read is counted, and the class is complete"""
    from headrace.ts_class_report import class_method_report
    code = "class M {\n    FMT_CONSTEXPR void a() {}\n    FMT_CONSTEXPR void b() {}\n    void c() {}\n};\n"
    assert _shape(class_method_report("src/m.cpp", code).records) == [("class", "M", 3, 3, False)]


CS_DIRECTIVE = ("class C\n{\n    int A(int x)\n    {\n        return x\n#if DEBUG\n            + 1\n#endif\n            ;\n    }\n"
                "    void B() { }\n}\n")


@needs_tree_sitter
def test_t_reader_the_csharp_second_parse_reads_a_class_the_first_could_not():
    """T-reader (RD1): a C# class whose #if lies inside an expression holds an error node in the first parse; the
    second parse function length makes (ts_directives: the directive lines blanked, the group rule) reads it whole"""
    from headrace.ts_class_report import class_method_report
    first = tree_sitter_parser.TreeSitterParser(use_worker=False).parse_in_process("src/C.cs", CS_DIRECTIVE)
    assert _shape(first.class_records) == [("class", "C", 2, 2, True)]
    assert _shape(class_method_report("src/C.cs", CS_DIRECTIVE).records) == [("class", "C", 2, 2, False)]


@needs_tree_sitter
def test_the_csharp_second_parse_is_refused_by_the_group_rule():
    """An #if without its #endif inside the class: the copy reads the class whole, but the group rule refuses a record
    that holds a group it cannot close, so the first parse's record stays"""
    from headrace.ts_class_report import class_method_report
    from headrace.ts_directives import blank_directives
    code = CS_DIRECTIVE.replace("#endif\n", "")
    first = tree_sitter_parser.TreeSitterParser(use_worker=False).parse_in_process("src/C.cs", code)
    copy = tree_sitter_parser.TreeSitterParser(use_worker=False).parse_in_process("src/C.cs", blank_directives(code))
    assert _shape(copy.class_records) == [("class", "C", 2, 2, False)]
    assert class_method_report("src/C.cs", code).records == first.class_records != copy.class_records


@needs_tree_sitter
def test_the_csharp_second_parse_reads_an_if_in_a_switch_expression():
    from headrace.ts_class_report import class_method_report
    code = ("class C\n{\n    int A(int x) => x switch\n    {\n#if DEBUG\n        1 => 2,\n#endif\n        _ => 3,\n    };\n"
            "    void B() { }\n}\n")
    first = tree_sitter_parser.TreeSitterParser(use_worker=False).parse_in_process("src/C.cs", code)
    assert [record["incomplete"] for record in first.class_records] == [True]
    assert _shape(class_method_report("src/C.cs", code).records) == [("class", "C", 2, 2, False)]


@needs_tree_sitter
def test_the_csharp_second_parse_adds_a_class_the_first_lost_whole():
    """A class the first parse's error recovery lost whole (no record) is taken from the second parse"""
    from headrace.ts_class_report import _second_parse
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)
    records, error_left = _second_parse(parser, "src/C.cs", CS_DIRECTIVE, [], True)
    assert _shape(records) == [("class", "C", 2, 2, False)] and error_left is False  # NS3 B: the second tree is clean


@needs_tree_sitter
def test_a_file_tree_sitter_cannot_read_gives_the_reason_and_no_records(monkeypatch):
    from headrace.ts_class_report import class_method_report
    monkeypatch.setenv(tree_sitter_parser.TREE_SITTER_MAX_KB_ENV, "0.01")
    report = class_method_report("src/a.ts", TS_CLASS)
    assert (report.records, report.reason) == (None, tree_sitter_parser.TOO_LARGE)


class NoGrammar:
    """A stand-in parser of an installation without the extra (no grammar for any file), in both environments"""

    def supports_file(self, file_path):
        return False


def test_without_the_extra_the_report_says_not_installed():
    from headrace.ts_class_report import class_method_report
    report = class_method_report("src/a.ts", TS_CLASS, NoGrammar())
    assert (report.records, report.reason) == (None, tree_sitter_parser.NOT_INSTALLED)


@needs_tree_sitter
def test_the_report_of_a_file_already_parsed_costs_no_parse(monkeypatch):
    """The parse that measured a file leaves its records, as it leaves its kinds (ts_kinds.remember_kinds): the report
    asks for no parse of its own"""
    from headrace.ts_class_report import class_method_report
    parser = tree_sitter_parser.get_tree_sitter_parser()
    code = TS_CLASS.replace("A", "Remembered")
    parser.parse_file("src/r.ts", code)
    calls = []
    original = tree_sitter_parser.TreeSitterParser.parse_file
    monkeypatch.setattr(tree_sitter_parser.TreeSitterParser, "parse_file",
                        lambda self, *args, **kwargs: calls.append(args) or original(self, *args, **kwargs))
    assert _shape(class_method_report("src/r.ts", code).records) == [("class", "Remembered", 3, 2, False)]
    assert calls == []


@needs_tree_sitter
def test_the_report_tells_a_tree_with_an_error():
    from headrace.ts_class_report import class_method_report
    report = class_method_report("src/e.ts", "class A {\n  a() {}\n}\nconst x = (;\n")
    assert report.has_error and _shape(report.records) == [("class", "A", 1, 1, False)]


# The look at js-kinds (its note on _tsx_parse): a JavaScript file whose tree holds an error is read by the TSX parse
# (as function length's second parse) where that tree holds no error that ts_visit.holds_unread_error calls unread, the
# one place since 252356f0, not where it holds no error node at all: a generator overload signature is a form it reads
_SIGNATURE = ("function* go(): Generator<number>;\nfunction* go() {\n  yield 1;\n}\nclass A {\n  m() {}\n}\n"
              "[1].map(function (x) { return x; });\n")


@needs_tree_sitter
def test_a_js_file_whose_only_error_is_a_generator_signature_keeps_the_tsx_parse_s_kinds():
    from headrace.ts_class_report import class_method_report
    from headrace.ts_kinds import UNREAD_TREE
    if not {"javascript", "tsx"} <= set(tree_sitter_parser.get_tree_sitter_parser().get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TSX are not installed")
    tsx = class_method_report("src/sig.tsx", _SIGNATURE)
    assert tsx.kinds == ("callback at module level",) and _shape(tsx.records) == [("class", "A", 1, 1, False)]
    report = class_method_report("src/sig.js", _SIGNATURE)
    assert (report.kinds, report.records) == (tsx.kinds, tsx.records)
    # a real error beside the signature: the TSX tree holds an unread error, and the JavaScript parse stays
    broken = class_method_report("src/broken.js", _SIGNATURE + "const x = (;\n")
    assert broken.kinds == (UNREAD_TREE,)
    assert broken.records == []  # the JavaScript parse's (it loses the class); the TSX tree would give class A (L2)


# H1 of the review: the memo of a parse's class records holds every input of what it stores. The records depend on the
# text, the grammar (the path's suffix) and whether the path is a declaration file (rule T2: none for a .d.ts); the
# report reads nothing else of the path. One text under each pair of paths, in both orders, gives each path the records
# a fresh report gives it
_PATHS = ("src/y.ts", "src/y.d.ts", "src/y.mts", "src/y.d.mts", "src/y.cts", "src/y.d.cts")
_SHAPE = "export abstract class Shape {\n" + "".join(f"  m{i}(): void;\n" for i in range(25)) + "}\n"


@needs_tree_sitter
@pytest.mark.parametrize("first,second", [(a, b) for a in _PATHS for b in _PATHS if a != b])
def test_one_text_under_two_paths_gets_each_path_s_own_records(first, second):
    from headrace import ts_class_walk
    from headrace.ts_class_report import class_method_report
    parser = tree_sitter_parser.TreeSitterParser(use_worker=False)
    ts_class_walk._RECENT.clear()
    fresh = class_method_report(second, _SHAPE, parser).records
    ts_class_walk._RECENT.clear()
    class_method_report(first, _SHAPE, parser)
    assert class_method_report(second, _SHAPE, parser).records == fresh
    assert fresh == ([] if ".d." in second else [{"keyword": "class", "name": "Shape", "line": 1, "end_line": 27,
                                                 "members": 25, "bodies": 0, "incomplete": False}])
