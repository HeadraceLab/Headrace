"""The facts of JSX and of the second parses, which nine sites asked by comparing a language or a grammar with a
literal, now ask the table of languages (stream lang-guard-family, cluster C7: JSX and second parses).

Four facts that are not one (the plan's risk 3; the designer, 2026-12-14: "keep the three TSX facts three"; the
fourth, JSX whatever the extension, by the lead's ruling on the look's M1), and one fact of C#'s grammar:
- may_hold_jsx, a column of the language rows (language_table.LanguageRow): a file of the language may hold JSX, whose
  text the counter of brackets and quotes cannot tell from code (JavaScript and TypeScript):
  core_unclosed._counter_decides and core_unclosed._tree_may_have_lost;
- jsx_in_any_extension, a column of the language rows: a file of the language may hold JSX whatever its extension, so
  where no tree decides a tag in its text means JSX (JavaScript; TypeScript's JSX is in its .tsx files alone):
  core_unclosed._counter_decides;
- tsx_second_parse, a column of the grammar rows (language_table.GrammarRow, keyed by tree-sitter's name of the
  grammar, the designer's small table inside the table module): a file read by the grammar may hold Flow the grammar
  cannot read, and where the grammar's tree holds an error the TSX grammar reads it again (the javascript grammar
  alone; D11.3): tree_sitter_parser.declared_function_report, ts_report._first_parse_details,
  ts_class_report.class_method_report, and for a language (language_table.read_again_by_tsx: any of the row's
  grammars has it) core_unclosed.tree_reads_cleanly;
- bodiless_by_text, a column of the grammar rows: a declaration the grammar's tree measures may be one without a body
  by its text (`declare function`, ruling P1b: ts_report._drop_declared): the javascript, typescript and tsx grammars,
  tree_sitter_parser.declared_function_report;
- directive_second_parse, a column of the grammar rows: a class the grammar's first tree leaves with an error or
  incomplete is read again from the copy with the preprocessor directive lines blanked (ts_directives): the c_sharp
  grammar, ts_class_report.class_method_report.

The grammar sites compare tree-sitter's names (tree_sitter_parser.LANGUAGE_MAP by suffix: a .tsx file is the tsx
grammar, a C# file c_sharp), not the names of languages; so they ask the grammar rows, never a language row.

For each site, two halves (the pattern of tests/test_marker_manifest_scan_facts_ask_the_table.py): the answer is the
one main 28f5b6af's comparison gave, for every name of the table (languages, families, grammars, titles) and values
outside it (the _main_* functions below are main's literals, written once here); and a row changed at run time changes
the answer, for every language or grammar by itself (the table decides, not a literal beside the code).

What runs where: every site is driven here through stand-ins (a parser whose availability, parses and results the
test sets; the helpers the site calls replaced by recorders), so both halves of every site run in every environment,
with tree-sitter installed or not. The tests marked "real parser" at the end read actual code with tree-sitter and are
skipped where it is not installed (the py3.x environments); they show the stand-ins' cases on real trees.
"""
import types

import pytest

from headrace import core_unclosed, language_table, ts_class_report, ts_report, tree_sitter_parser
from headrace.language_table import FAMILY_ROWS, GRAMMARS, ROWS
from headrace.source_closure import BRACKETS, LINE, OPEN
from headrace.ts_languages import HAS_ERROR

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
GRAMMAR_LANGUAGES = tuple(row.name for row in ROWS if row.grammars)
# Every language, family and grammar name, the titles, and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + GRAMMARS + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "JavaScript", "TSX", "C_SHARP", "Javascript")))
# Values of no hash
UNHASHABLE = ([], {}, ["javascript"], ["typescript"])


def _replace_language(monkeypatch, language: str, **columns) -> None:
    """The language row of language with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.ROW, language, language_table.ROW[language]._replace(**columns))


def _replace_grammar(monkeypatch, grammar: str, **columns) -> None:
    """The grammar row of grammar with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.GRAMMAR_ROW, grammar, language_table.GRAMMAR_ROW[grammar]._replace(**columns))


def _flip_tsx_second_parse(monkeypatch, grammar: str) -> None:
    """The grammar row of grammar with tsx_second_parse the other way, for the test's duration"""
    _replace_grammar(monkeypatch, grammar, tsx_second_parse=not language_table.GRAMMAR_ROW[grammar].tsx_second_parse)


# ---------- main's literals, written once ----------

def _main_may_hold_jsx(language) -> bool:
    """main's `language in JS_TS_LANGUAGES` (core_unclosed:73 and :93; JS_TS_LANGUAGES the tuple of js's languages)"""
    return language in ("javascript", "typescript")


def _main_language_tsx(language) -> bool:
    """main's `language == "javascript"` of core_unclosed:80 and :108 (a language; the two facts there are
    jsx_in_any_extension and the TSX re-read, whose languages are both JavaScript)"""
    return language == "javascript"


def _main_grammar_tsx(grammar) -> bool:
    """main's `language == "javascript"` of tree_sitter_parser:475, ts_class_report:51, ts_report:53 (a grammar)"""
    return grammar == "javascript"


def _main_bodiless_by_text(grammar) -> bool:
    """main's `result.language in _JS_TS_LANGUAGES` of tree_sitter_parser:484 (ts_languages._JS_TS_LANGUAGES)"""
    return grammar in frozenset({"javascript", "typescript", "tsx"})


def _main_directive_second_parse(grammar) -> bool:
    """main's `language == "c_sharp"` of ts_class_report:54 (a grammar)"""
    return grammar == "c_sharp"


# ---------- stand-ins ----------

class _Result:
    """A parse's result with the fields the sites read"""

    def __init__(self, language, has_error=True, functions=(), class_records=None):
        self.language = language
        self.has_error = has_error
        self.functions = list(functions)
        self.class_records = class_records
        self.unmeasured_kinds = ()
        self.bodiless_functions = []


class _Parser:
    """A parser that is available (or not), records the paths it parses and returns results with an error node"""

    def __init__(self, available=True, language="javascript"):
        self.available = available
        self.language = language
        self.paths = []

    def is_available(self):
        return self.available

    def parse_file(self, path, content, **_):
        self.paths.append(path)
        return _Result(self.language)


def _stand_in_parser(monkeypatch, parser) -> None:
    """tree_sitter_parser's global parser is parser, and it can read every file"""
    monkeypatch.setattr(tree_sitter_parser, "get_tree_sitter_parser", lambda: parser)
    monkeypatch.setattr(tree_sitter_parser, "function_lengths_unavailable", lambda *_args, **_kw: None)


# ---------- core_unclosed._counter_decides (sites :73 may_hold_jsx, :80 read again by TSX) ----------

_JSX_CODE = "const a = <div/>;\n"
_PLAIN_CODE = "const a = 1;\n"
_COUNTER_CASES = (("a.js", _PLAIN_CODE), ("a.js", _JSX_CODE), ("a.jsx", _PLAIN_CODE), ("a.ts", _PLAIN_CODE),
                  ("a.ts", _JSX_CODE), ("a.tsx", _PLAIN_CODE), ("a.go", _JSX_CODE), ("", _JSX_CODE))


def _main_counter_decides(rel, code, language) -> bool:
    """main's _counter_decides without tree-sitter"""
    if not _main_may_hold_jsx(language):
        return True
    suffix = ("." + rel.rsplit(".", 1)[1].lower()) if "." in rel else ""
    return suffix not in (".jsx", ".tsx") and not (_main_language_tsx(language) and "/>" in code)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_counter_decides_gives_main_s_answer_without_tree_sitter(monkeypatch, language):
    _stand_in_parser(monkeypatch, _Parser(available=False))
    for rel, code in _COUNTER_CASES:
        assert core_unclosed._counter_decides(rel, code, language) is _main_counter_decides(rel, code, language), (
            rel, code)


@pytest.mark.parametrize("language", NAMES)
def test_counter_decides_asks_may_hold_jsx(monkeypatch, language):
    _stand_in_parser(monkeypatch, _Parser(available=False))
    before = core_unclosed._counter_decides("a.tsx", _PLAIN_CODE, language)
    _replace_language(monkeypatch, language, may_hold_jsx=not language_table.ROW[language].may_hold_jsx)
    assert core_unclosed._counter_decides("a.tsx", _PLAIN_CODE, language) is not before


@pytest.mark.parametrize("language", NAMES)
def test_counter_decides_asks_jsx_in_any_extension(monkeypatch, language):
    # a .js file with a self-closing tag: the counter is silenced only for a language whose files may hold JSX
    # whatever their extension
    _stand_in_parser(monkeypatch, _Parser(available=False))
    _replace_language(monkeypatch, language, may_hold_jsx=True)
    before = core_unclosed._counter_decides("a.js", _JSX_CODE, language)
    _replace_language(monkeypatch, language,
                      jsx_in_any_extension=not language_table.ROW[language].jsx_in_any_extension)
    assert core_unclosed._counter_decides("a.js", _JSX_CODE, language) is not before


@pytest.mark.parametrize("language", GRAMMAR_LANGUAGES)
def test_counter_decides_does_not_ask_the_tsx_re_read(monkeypatch, language):
    # the re-read is the grammar's fact for its trees; the counter without a tree does not follow it
    _stand_in_parser(monkeypatch, _Parser(available=False))
    _replace_language(monkeypatch, language, may_hold_jsx=True)
    before = core_unclosed._counter_decides("a.js", _JSX_CODE, language)
    for grammar in language_table.ROW[language].grammars:
        _flip_tsx_second_parse(monkeypatch, grammar)
    assert core_unclosed._counter_decides("a.js", _JSX_CODE, language) is before


@pytest.mark.parametrize("language", VALUES)
def test_counter_decides_with_tree_sitter_asks_the_tree_where_the_language_may_hold_jsx(monkeypatch, language):
    _stand_in_parser(monkeypatch, _Parser())
    monkeypatch.setattr(core_unclosed, "tree_reads_cleanly", lambda *_args: True)
    assert core_unclosed._counter_decides("a.js", _PLAIN_CODE, language) is not _main_may_hold_jsx(language)


# ---------- core_unclosed._tree_may_have_lost (site :93 may_hold_jsx) ----------

@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_tree_may_have_lost_gives_main_s_answer(monkeypatch, language):
    _stand_in_parser(monkeypatch, _Parser())
    monkeypatch.setattr(core_unclosed, "tree_reads_cleanly", lambda *_args: True)
    for shape in (OPEN, BRACKETS, LINE):
        expected = shape == OPEN and not _main_may_hold_jsx(language)
        assert core_unclosed._tree_may_have_lost("a.x", "x", language, shape) is expected, shape


@pytest.mark.parametrize("language", NAMES)
def test_tree_may_have_lost_asks_may_hold_jsx(monkeypatch, language):
    _stand_in_parser(monkeypatch, _Parser())
    monkeypatch.setattr(core_unclosed, "tree_reads_cleanly", lambda *_args: True)
    before = core_unclosed._tree_may_have_lost("a.x", "x", language, OPEN)
    _replace_language(monkeypatch, language, may_hold_jsx=not language_table.ROW[language].may_hold_jsx)
    assert core_unclosed._tree_may_have_lost("a.x", "x", language, OPEN) is not before


# ---------- core_unclosed.tree_reads_cleanly (site :108 read again by TSX) ----------

def _paths_read(language, rel="src/A.JS"):
    parser = tree_sitter_parser.get_tree_sitter_parser()
    parser.paths.clear()
    assert core_unclosed.tree_reads_cleanly(rel, "x", language) is False  # every stand-in tree holds an error
    return parser.paths


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_tree_reads_cleanly_reads_main_s_paths(monkeypatch, language):
    _stand_in_parser(monkeypatch, _Parser())
    expected = ["src/A.js"] + (["src/A.tsx"] if _main_language_tsx(language) else [])
    assert _paths_read(language) == expected


# Every grammar of every language by itself: any of the row's grammars with the re-read makes the language's (the
# look's L2: TypeScript's second grammar, tsx, alone counts too)
_LANGUAGE_GRAMMARS = tuple((row.name, grammar) for row in ROWS for grammar in row.grammars)


@pytest.mark.parametrize("language, grammar", _LANGUAGE_GRAMMARS)
def test_tree_reads_cleanly_asks_whether_the_language_is_read_again_by_tsx(monkeypatch, language, grammar):
    _stand_in_parser(monkeypatch, _Parser())
    for other in language_table.ROW[language].grammars:  # the row's other grammars without the re-read
        _replace_grammar(monkeypatch, other, tsx_second_parse=False)
    assert len(_paths_read(language)) == 1
    _replace_grammar(monkeypatch, grammar, tsx_second_parse=True)
    assert len(_paths_read(language)) == 2


# ---------- tree_sitter_parser.declared_function_report (sites :475 tsx_second_parse, :484 bodiless_by_text) ----------

def _declared_calls(monkeypatch, grammar) -> list:
    """Which of the TSX second parse and the text rule for declarations without a body declared_function_report calls
    for a first parse whose result is of the grammar (None: no result), the helpers replaced by recorders"""
    calls = []
    monkeypatch.setattr(tree_sitter_parser, "function_lengths_unavailable", lambda *_args, **_kw: None)
    monkeypatch.setattr(tree_sitter_parser, "_bodiless", lambda *_args: set())
    monkeypatch.setattr(tree_sitter_parser, "_first_parse_details", lambda *_args: ({}, {}, {}))
    monkeypatch.setattr(tree_sitter_parser, "_tsx_details",
                        lambda *_args: calls.append("tsx") or ({}, set(), []))
    monkeypatch.setattr(tree_sitter_parser, "_drop_declared", lambda *_args: calls.append("declared") or set())
    monkeypatch.setattr(tree_sitter_parser, "directive_details", lambda *_args: {})
    monkeypatch.setattr(tree_sitter_parser, "_with_unread", lambda _result, _content, _wanted, details, *_rest:
                        (details, None, 0))
    parser = types.SimpleNamespace(parse_file=lambda *_args, **_kw: None if grammar is None else _Result(grammar))
    tree_sitter_parser.declared_function_report("a.js", "declare function f(): void;\n", [("f", 1)], parser)
    return calls


# No value of no hash: a result's language is tree-sitter's name of a grammar (main's `in` of a frozenset would raise)
@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_declared_function_report_gives_main_s_answer(monkeypatch, grammar):
    expected = (["tsx"] if _main_grammar_tsx(grammar) else []) + (
        ["declared"] if _main_bodiless_by_text(grammar) else [])
    assert _declared_calls(monkeypatch, grammar) == expected


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_declared_function_report_asks_tsx_second_parse(monkeypatch, grammar):
    before = "tsx" in _declared_calls(monkeypatch, grammar)
    _replace_grammar(monkeypatch, grammar, tsx_second_parse=not before)
    assert ("tsx" in _declared_calls(monkeypatch, grammar)) is not before


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_declared_function_report_asks_bodiless_by_text(monkeypatch, grammar):
    before = "declared" in _declared_calls(monkeypatch, grammar)
    _replace_grammar(monkeypatch, grammar, bodiless_by_text=not before)
    assert ("declared" in _declared_calls(monkeypatch, grammar)) is not before


def test_declared_function_report_without_a_result_asks_nothing(monkeypatch):
    assert _declared_calls(monkeypatch, None) == []


# ---------- ts_report._first_parse_details (site :53 tsx_second_parse) ----------

def _first_parse(grammar):
    """(details, fallback) of a first parse of the grammar with one record holding an error node"""
    record = {"name": "f", "line": 1, "length": 3, HAS_ERROR: True}
    details, fallback, _ = ts_report._first_parse_details(_Result(grammar, functions=[record]), {("f", 1)})
    return set(details), set(fallback)


@pytest.mark.parametrize("grammar", VALUES + UNHASHABLE, ids=repr)
def test_first_parse_details_gives_main_s_answer(grammar):
    expected = (set(), {("f", 1)}) if _main_grammar_tsx(grammar) else ({("f", 1)}, set())
    assert _first_parse(grammar) == expected


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_first_parse_details_asks_tsx_second_parse(monkeypatch, grammar):
    before = _first_parse(grammar)
    _replace_grammar(monkeypatch, grammar, tsx_second_parse=not language_table.GRAMMAR_ROW[grammar].tsx_second_parse)
    assert _first_parse(grammar) == (before[1], before[0])


def test_first_parse_details_without_a_result():
    assert ts_report._first_parse_details(None, {("f", 1)}) == ({}, {}, {})


# ---------- ts_class_report.class_method_report (sites :51 tsx_second_parse, :54 directive_second_parse) ----------

def _class_calls(monkeypatch, grammar, has_error=True, incomplete=False) -> list:
    """Which second parses class_method_report makes for a file whose grammar (tree_sitter_parser.LANGUAGE_MAP by its
    suffix) is grammar and whose first parse is remembered with has_error and a record incomplete or not"""
    calls = []
    monkeypatch.setattr(tree_sitter_parser, "function_lengths_unavailable", lambda *_args, **_kw: None)
    monkeypatch.setattr(tree_sitter_parser, "LANGUAGE_MAP", {".zz": grammar})
    first = ([{"name": "A", "incomplete": incomplete}], has_error, None)
    monkeypatch.setattr(ts_class_report, "remembered_classes", lambda *_args: first)
    monkeypatch.setattr(ts_class_report, "_tsx_parse", lambda _p, _path, _c, parse: calls.append("tsx") or parse)
    monkeypatch.setattr(ts_class_report, "_second_parse",
                        lambda _p, _path, _c, records, _e: calls.append("directives") or (records, False))
    ts_class_report.class_method_report("a.zz", "class A {}\n", parser=object())
    return calls


_CLASS_CASES = ((True, False), (False, True), (False, False), (True, True))


@pytest.mark.parametrize("grammar", VALUES + UNHASHABLE, ids=repr)
def test_class_method_report_gives_main_s_answer(monkeypatch, grammar):
    for has_error, incomplete in _CLASS_CASES:
        expected = (["tsx"] if _main_grammar_tsx(grammar) and has_error else []) + (
            ["directives"] if _main_directive_second_parse(grammar) and (has_error or incomplete) else [])
        assert _class_calls(monkeypatch, grammar, has_error, incomplete) == expected, (has_error, incomplete)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_class_method_report_asks_tsx_second_parse(monkeypatch, grammar):
    before = "tsx" in _class_calls(monkeypatch, grammar)
    _replace_grammar(monkeypatch, grammar, tsx_second_parse=not before)
    assert ("tsx" in _class_calls(monkeypatch, grammar)) is not before


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_class_method_report_asks_directive_second_parse(monkeypatch, grammar):
    before = "directives" in _class_calls(monkeypatch, grammar, has_error=False, incomplete=True)
    _replace_grammar(monkeypatch, grammar, directive_second_parse=not before)
    assert ("directives" in _class_calls(monkeypatch, grammar, has_error=False, incomplete=True)) is not before


# ---------- the table: one row per grammar, and the four facts kept apart ----------

def test_the_grammar_rows_are_the_grammars_of_the_language_rows():
    assert tuple(row.name for row in language_table.GRAMMAR_ROWS) == GRAMMARS
    assert set(language_table.GRAMMAR_ROW) == set(GRAMMARS)


def test_the_four_tsx_facts_and_c_sharp_s_are_main_s_sets():
    rows = language_table.GRAMMAR_ROWS
    assert {row.name for row in ROWS if row.may_hold_jsx} == {"javascript", "typescript"}
    assert {row.name for row in ROWS if row.jsx_in_any_extension} == {"javascript"}
    assert {row.name for row in rows if row.tsx_second_parse} == {"javascript"}
    assert {row.name for row in rows if row.bodiless_by_text} == {"javascript", "typescript", "tsx"}
    assert {row.name for row in rows if row.directive_second_parse} == {"c_sharp"}


@pytest.mark.parametrize("grammar", VALUES + UNHASHABLE, ids=repr)
def test_grammar_row_is_none_outside_the_grammars(grammar):
    row = language_table.grammar_row(grammar)
    assert (row is not None) is (isinstance(grammar, str) and grammar in GRAMMARS)


@pytest.mark.parametrize("language", VALUES + UNHASHABLE, ids=repr)
def test_read_again_by_tsx_gives_main_s_answer(language):
    assert language_table.read_again_by_tsx(language) is _main_language_tsx(language)


# ---------- real parser (tree-sitter installed: ts3.12; skipped elsewhere) ----------

_FLOW = "function f(x: number): string {\n  return '' + x;\n}\nclass A {\n  m(x: number): void {\n    return;\n  }\n}\n"


def _real_parser():
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not parser.is_available():
        pytest.skip("tree-sitter is not installed in this environment")
    return parser


def test_real_parser_a_flow_file_reads_cleanly_by_the_tsx_grammar_as_the_table_says(monkeypatch):
    _real_parser()
    assert core_unclosed.tree_reads_cleanly("a.js", _FLOW, "javascript") is True
    _replace_grammar(monkeypatch, "javascript", tsx_second_parse=False)
    assert core_unclosed.tree_reads_cleanly("a.js", _FLOW, "javascript") is False


def test_real_parser_a_flow_function_is_measured_by_the_tsx_parse_as_the_table_says(monkeypatch):
    parser = _real_parser()
    # a Flow generic the JavaScript grammar gives no record for
    code = "function f<T>(x: T): T {\n  return x;\n}\n"
    assert tree_sitter_parser.declared_function_report("a.js", code, [("f", 1)], parser) == (
        {("f", 1): (3, 0, 3)}, None, 0)
    _replace_grammar(monkeypatch, "javascript", tsx_second_parse=False)
    assert tree_sitter_parser.declared_function_report("b.js", code, [("f", 1)], parser) == (
        {}, tree_sitter_parser.UNREADABLE, 1)


def test_real_parser_a_flow_class_is_read_by_the_tsx_parse_as_the_table_says(monkeypatch):
    parser = _real_parser()
    report = ts_class_report.class_method_report("c.js", _FLOW, parser)
    assert [record["name"] for record in report.records] == ["A"] and not report.has_error
    _replace_grammar(monkeypatch, "javascript", tsx_second_parse=False)
    assert ts_class_report.class_method_report("d.js", _FLOW, parser).has_error
