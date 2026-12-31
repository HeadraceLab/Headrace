"""The facts of a grammar's reading that sites of kind LEXICON asked by comparing a grammar with a subset kept outside
the table now ask the table of languages (stream lang-guard-family, the LEXICON stream's subset sites:
the stream's plan, its clusters G2, G1 and T).

Each fact is a column of the grammar rows (language_table.GrammarRow, keyed by tree-sitter's name of the grammar) or of
the language rows, named as the fact; no column is derived from another set that is equal only today (the plan's section
on the sets that are equal today and must not be merged), and the four facts that hold the JavaScript, TypeScript and
TSX grammars today stay four:
- bodiless_by_text (C7's column): tree_sitter_parser._with_unread's text rule for declarations without a body (RJ6);
- directive_second_parse (C7's column): ts_directives.directive_details, the second parse of a C# file without its
  directive lines;
- errored_tree_names_no_kind: a tree of the grammar with an error anywhere names no kind (ts_kinds.unmeasured_kinds,
  core_function_shapes.kinds_unread); its cells are main's literal, the JS grammars False (the plan's risk 3);
- unread_functions_counted: the files of the grammar say how many functions tree-sitter could not read
  (tree_sitter_parser._with_unread; ts_languages.counts_unread_functions, for a Headrace language);
- error_functions_unread: a function with an error node inside gets no record (ts_visit._visit_declarations);
- record_from_name_line: a function record is measured from the line of its name (ts_visit._declared_function_record);
- declared_functions_nest: the records of the declaration rules keep their spans and nest, an object expression ending
  their scope (ts_visit._declared_function_record and ts_visit._walk_tree);
- unread_counted_by_error_lines: the unread functions are counted by the tree's error lines (RJ5: ts_report.
  _unread_count; ts_visit._walk_tree records the error lines);
and two columns of the language rows (language_table.LanguageRow), two facts that hold C++ and C# today, kept apart by
the lead's ruling on S10 (a language could have one without the other):
- preprocessor_directive_lines: the text holds preprocessor directive lines, which are no statements
  (c_family.walk_c_family blanks them before the walk);
- textual_conditional_compilation: the conditional compilation is textual, each branch may leave brackets differently
  (source_closure.unclosed_structure reads the #if branches by the frame rule).

For each site, two halves (the pattern of tests/test_jsx_second_parse_facts_ask_the_table.py): the answer is the one
main 67abc555's comparison gave, for every name of the table (languages, families, grammars, titles) and values
outside it (the _main_* functions below are main's literals, written once here); and a row changed at run time
changes the answer, for every grammar (or language) by itself, and a change of another column of the row does not.
Every site is driven through stand-ins (results, nodes and the helpers the site calls replaced by recorders), so both
halves run with tree-sitter installed or not.
"""
import pytest

from headrace import (c_family, core_function_shapes, language_table, source_closure, ts_directives, ts_kinds,
                      ts_languages, ts_report, ts_visit, tree_sitter_parser)
from headrace.language_table import FAMILY_ROWS, GRAMMARS, ROWS

NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language, family and grammar name, the titles, and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + GRAMMARS + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "C_SHARP", "Swift", "TSX", "CSharp")))
# Values of no hash
UNHASHABLE = ([], {}, ["c_sharp"], ["swift"])
# The grammar columns this file holds, each flipped alone to show that a site does not ask the others
GRAMMAR_COLUMNS = ("bodiless_by_text", "directive_second_parse", "errored_tree_names_no_kind", "unread_functions_counted",
                   "error_functions_unread", "record_from_name_line", "declared_functions_nest",
                   "unread_counted_by_error_lines",
                   # the closing branch's step 1 (tests/test_kinds_reader_asks_the_table.py holds its site)
                   "kinds_by_js_reader")


# The language columns this file holds
LANGUAGE_COLUMNS = ("preprocessor_directive_lines", "textual_conditional_compilation")


def _flip_language(monkeypatch, language: str, column: str) -> None:
    """The language row of language with column the other way, for the test's duration"""
    row = language_table.ROW[language]
    monkeypatch.setitem(language_table.ROW, language, row._replace(**{column: not getattr(row, column)}))


def _replace_grammar(monkeypatch, grammar: str, **columns) -> None:
    """The grammar row of grammar with columns changed, for the test's duration"""
    monkeypatch.setitem(language_table.GRAMMAR_ROW, grammar, language_table.GRAMMAR_ROW[grammar]._replace(**columns))


def _flip(monkeypatch, grammar: str, column: str) -> None:
    """The grammar row of grammar with column the other way, for the test's duration"""
    _replace_grammar(monkeypatch, grammar, **{column: not getattr(language_table.GRAMMAR_ROW[grammar], column)})


# ---------- main's literals, written once ----------

def _main_bodiless_by_text(grammar) -> bool:
    """main's `result.language in _JS_TS_LANGUAGES` of tree_sitter_parser._with_unread (ts_languages)"""
    return grammar in frozenset({"javascript", "typescript", "tsx"})


def _main_directive_second_parse(grammar) -> bool:
    """main's `first.language != CSHARP` of ts_directives.directive_details (CSHARP = "c_sharp"), negated"""
    return grammar == "c_sharp"


def _main_errored_tree_names_no_kind(grammar) -> bool:
    """main's `in _WHOLE_TREE_ONLY` of ts_kinds.unmeasured_kinds and core_function_shapes.kinds_unread"""
    return grammar in frozenset({"swift", "c_sharp"})


def _main_error_functions_unread(grammar) -> bool:
    """main's `in _UNREAD_ERROR_LANGUAGES` of ts_visit._visit_declarations (ts_languages)"""
    return grammar in frozenset({"go", "java", "kotlin", "rust", "php", "c_sharp", "swift", "cpp"})


def _main_js_ts(grammar) -> bool:
    """main's `in _JS_TS_LANGUAGES` of ts_report._unread_count and ts_visit._walk_tree (ts_languages)"""
    return grammar in frozenset({"javascript", "typescript", "tsx"})


def _main_unread_functions_counted(grammar) -> bool:
    """main's `result.language in _UNREAD_COUNT_LANGUAGES` (ts_languages: _UNREAD_ERROR_LANGUAGES | _JS_TS_LANGUAGES)"""
    return grammar in frozenset({"go", "java", "kotlin", "rust", "php", "c_sharp", "swift", "cpp"}) | frozenset(
        {"javascript", "typescript", "tsx"})


def _main_counts_unread_functions(language) -> bool:
    """main's ts_languages.counts_unread_functions: `language not in _HEADRACE_NAMES and tree_sitter_language(language) in
    _UNREAD_COUNT_LANGUAGES` (_HEADRACE_NAMES {"c_sharp": "csharp"}; tree_sitter_language maps csharp to c_sharp)"""
    return language not in {"c_sharp": "csharp"} and _main_unread_functions_counted(
        {"csharp": "c_sharp"}.get(language, language))


def _main_branched(language) -> bool:
    """main's `language in ("cpp", "csharp")` of c_family.walk_c_family and `language in _BRANCHED` of
    source_closure.unclosed_structure (_BRANCHED = ("cpp", "csharp"))"""
    return language in ("cpp", "csharp")


def _main_record_from_name_line(grammar) -> bool:
    """main's `language not in _NAME_LINE_LANGUAGES` of ts_visit._declared_function_record, negated"""
    return grammar in frozenset({"java", "kotlin", "rust", "php", "c_sharp", "swift", "cpp"})


def _main_declared_functions_nest(grammar) -> bool:
    """main's `in _SPANNED_LANGUAGES` of ts_visit._walk_tree and ts_visit._declared_function_record"""
    return grammar in frozenset({"kotlin"})


# ---------- stand-ins ----------

class _Result:
    """A parse's result with the fields the sites read"""

    def __init__(self, language):
        self.language = language
        self.functions = []
        self.error_lines = []
        self.token_tree_lines = []


class _Node:
    """A tree-sitter node with the fields the sites read"""

    def __init__(self, type="x", has_error=True, children=(), is_error=False, start=(0, 0), end=(0, 1)):
        self.type = type
        self.has_error = has_error
        self.is_error = is_error
        self.is_missing = False
        self.is_named = True
        self.children = list(children)
        self.start_point, self.end_point = start, end
        self.start_byte, self.end_byte = 0, 1
        self.prev_named_sibling = None
        self.parent = None

    def child_by_field_name(self, _field):
        return None  # a node of no named field (a grammar nobody has read: the look's M1)


# ---------- tree_sitter_parser._with_unread (site :495, bodiless_by_text) ----------

def _counted(monkeypatch, grammar) -> None:
    """The unread functions of the grammar's files are counted (the grammar row), so that the site after that test is
    reached"""
    _replace_grammar(monkeypatch, grammar, unread_functions_counted=True)


def _with_unread(monkeypatch, grammar):
    """(the calls of the text rule for declarations without a body, the answer) of _with_unread for a result of the
    grammar (None: no result) with one declaration missing; the unread count is 1"""
    calls = []
    monkeypatch.setattr(tree_sitter_parser, "_declared_without_body",
                        lambda _content, _missing: calls.append("declared") or set())
    monkeypatch.setattr(tree_sitter_parser, "_unread_count", lambda *_args: 1)
    result = None if grammar is None else _Result(grammar)
    answer = tree_sitter_parser._with_unread(result, "x", {("f", 1)}, {}, set(), [])
    return calls, answer


# No value of no hash: a result's language is tree-sitter's name of a grammar (main's `in` of a frozenset would raise)
@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_with_unread_gives_main_s_answer(monkeypatch, grammar):
    counted = _main_unread_functions_counted(grammar)
    calls, answer = _with_unread(monkeypatch, grammar)
    assert calls == (["declared"] if counted and _main_bodiless_by_text(grammar) else [])
    assert answer == (({}, tree_sitter_parser.UNREADABLE, 1) if counted else ({}, None, 0))


def test_with_unread_without_a_result(monkeypatch):
    assert _with_unread(monkeypatch, None) == ([], ({}, None, 0))


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_with_unread_asks_bodiless_by_text(monkeypatch, grammar):
    _counted(monkeypatch, grammar)
    before = _with_unread(monkeypatch, grammar)[0]
    _flip(monkeypatch, grammar, "bodiless_by_text")
    assert bool(_with_unread(monkeypatch, grammar)[0]) is not bool(before)


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS
                                    if column not in ("bodiless_by_text", "unread_functions_counted")])
def test_with_unread_asks_no_other_column_for_the_text_rule(monkeypatch, grammar, column):
    _counted(monkeypatch, grammar)
    before = _with_unread(monkeypatch, grammar)
    _flip(monkeypatch, grammar, column)
    assert _with_unread(monkeypatch, grammar) == before


# ---------- ts_directives.directive_details (site :128, directive_second_parse) ----------

def _second_parse_tried(monkeypatch, first, missing=frozenset({("f", 1)})) -> bool:
    """Whether directive_details goes on to look for the directive lines of the file (the step after the site)"""
    calls = []
    monkeypatch.setattr(ts_directives, "_directives", lambda _content: calls.append("directives") or ("", []))
    assert ts_directives.directive_details(object(), "a.cs", "x", first, set(missing)) == {}
    return bool(calls)


@pytest.mark.parametrize("grammar", VALUES + UNHASHABLE, ids=repr)
def test_directive_details_gives_main_s_answer(monkeypatch, grammar):
    assert _second_parse_tried(monkeypatch, _Result(grammar)) is _main_directive_second_parse(grammar)
    assert _second_parse_tried(monkeypatch, _Result(grammar), missing=frozenset()) is False


def test_directive_details_without_a_result(monkeypatch):
    assert _second_parse_tried(monkeypatch, None) is False


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_directive_details_asks_directive_second_parse(monkeypatch, grammar):
    before = _second_parse_tried(monkeypatch, _Result(grammar))
    _flip(monkeypatch, grammar, "directive_second_parse")
    assert _second_parse_tried(monkeypatch, _Result(grammar)) is not before


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS if column != "directive_second_parse"])
def test_directive_details_asks_no_other_column(monkeypatch, grammar, column):
    before = _second_parse_tried(monkeypatch, _Result(grammar))
    _flip(monkeypatch, grammar, column)
    assert _second_parse_tried(monkeypatch, _Result(grammar)) is before


# ---------- ts_kinds.unmeasured_kinds (site :279, errored_tree_names_no_kind) ----------

def _kinds(monkeypatch, grammar, has_error=True):
    """unmeasured_kinds of a root that holds an error (or none) and no function; the JS/TS reader of kinds replaced by
    one that reads no kind in a tree with an error (its own rule)"""
    monkeypatch.setattr(ts_kinds, "js_kinds", lambda _root, _misreadings: None if has_error else [])
    return ts_kinds.unmeasured_kinds(_Node(has_error=has_error), grammar)


def _main_kinds(grammar, has_error=True):
    """main's answer of unmeasured_kinds for _kinds' root"""
    if grammar in frozenset({"javascript", "typescript", "tsx"}):
        return [ts_kinds.UNREAD_TREE] if has_error else []
    if grammar not in ("go", "java", "kotlin", "rust", "php", "cpp", "swift", "c_sharp"):
        return None
    return [ts_kinds.UNREAD_TREE] if has_error and _main_errored_tree_names_no_kind(grammar) else []


@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_unmeasured_kinds_gives_main_s_answer(monkeypatch, grammar):
    for has_error in (True, False):
        assert _kinds(monkeypatch, grammar, has_error) == _main_kinds(grammar, has_error), has_error


@pytest.mark.parametrize("grammar", UNHASHABLE, ids=repr)
def test_unmeasured_kinds_raises_for_a_value_of_no_hash_as_main_did(monkeypatch, grammar):
    # main's first test (the JS/TS reader's, `in _JS_TS_LANGUAGES`, a frozenset) raised; that site now asks the grammar
    # row (kinds_by_js_reader, None for such a value), and _HEADRACE.get after it raises
    with pytest.raises(TypeError):
        _kinds(monkeypatch, grammar)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_unmeasured_kinds_asks_errored_tree_names_no_kind(monkeypatch, grammar):
    # the column is read for the grammars whose kinds ts_kinds reads (a predicate of _KINDS); the JS/TS grammars'
    # kinds are read by ts_kinds_js before it, and Python has no kinds here: their cells are not read at this site
    before = _kinds(monkeypatch, grammar)
    _flip(monkeypatch, grammar, "errored_tree_names_no_kind")
    read_here = grammar in ts_kinds._HEADRACE
    assert (_kinds(monkeypatch, grammar) != before) is read_here
    assert read_here is (grammar not in ("python", "javascript", "typescript", "tsx"))


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS
                                    # kinds_by_js_reader: the site's own other column (the closing branch's step 1)
                                    if column not in ("errored_tree_names_no_kind", "kinds_by_js_reader")])
def test_unmeasured_kinds_asks_no_other_column(monkeypatch, grammar, column):
    before = _kinds(monkeypatch, grammar)
    _flip(monkeypatch, grammar, column)
    assert _kinds(monkeypatch, grammar) == before


# ---------- core_function_shapes.kinds_unread (site :369, errored_tree_names_no_kind) ----------

def _kinds_unread(monkeypatch, language):
    """kinds_unread of a file of the language whose tree's kinds are UNREAD_TREE alone (an error in the tree); the
    JS/TS path answers "js" """
    monkeypatch.setattr(core_function_shapes, "tree_kinds", lambda _code, _language: frozenset({ts_kinds.UNREAD_TREE}))
    monkeypatch.setattr(core_function_shapes, "js_tree_unread", lambda *_args: "js")
    return core_function_shapes.kinds_unread("x", language)


def _main_kinds_unread(language):
    """main's kinds_unread for _kinds_unread's file (TREE_LANGUAGES: Headrace's name -> the grammar)"""
    if language in ("javascript", "typescript"):
        return "js"
    grammar = {"go": "go", "java": "java", "kotlin": "kotlin", "rust": "rust", "php": "php", "cpp": "cpp",
               "swift": "swift", "csharp": "c_sharp"}.get(language, "")
    return _main_errored_tree_names_no_kind(grammar)


@pytest.mark.parametrize("language", VALUES, ids=repr)
def test_kinds_unread_gives_main_s_answer(monkeypatch, language):
    assert _kinds_unread(monkeypatch, language) == _main_kinds_unread(language)


@pytest.mark.parametrize("language", UNHASHABLE, ids=repr)
def test_kinds_unread_raises_for_a_value_of_no_hash_as_main_did(monkeypatch, language):
    with pytest.raises(TypeError):  # main's UNMEASURED_SHAPES.get(language, {}), before the site
        _kinds_unread(monkeypatch, language)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_kinds_unread_asks_errored_tree_names_no_kind(monkeypatch, grammar):
    # every language by itself: the answer of the languages whose tree is the grammar's (ts_kinds.TREE_LANGUAGES)
    # turns, and no other's
    before = {language: _kinds_unread(monkeypatch, language) for language in NAMES}
    _flip(monkeypatch, grammar, "errored_tree_names_no_kind")
    after = {language: _kinds_unread(monkeypatch, language) for language in NAMES}
    turned = {language for language in NAMES if after[language] != before[language]}
    assert turned == {language for language, (tree, _) in ts_kinds.TREE_LANGUAGES.items() if tree == grammar}


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS if column != "errored_tree_names_no_kind"])
def test_kinds_unread_asks_no_other_column(monkeypatch, grammar, column):
    before = {language: _kinds_unread(monkeypatch, language) for language in NAMES}
    _flip(monkeypatch, grammar, column)
    assert {language: _kinds_unread(monkeypatch, language) for language in NAMES} == before


# ---------- tree_sitter_parser._with_unread (site :494, unread_functions_counted) ----------

@pytest.mark.parametrize("grammar", GRAMMARS)
def test_with_unread_asks_unread_functions_counted(monkeypatch, grammar):
    before = _with_unread(monkeypatch, grammar)[1]
    _flip(monkeypatch, grammar, "unread_functions_counted")
    after = _with_unread(monkeypatch, grammar)[1]
    assert {before[1], after[1]} == {None, tree_sitter_parser.UNREADABLE}


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS if column != "unread_functions_counted"])
def test_with_unread_asks_no_other_column_for_the_count(monkeypatch, grammar, column):
    before = _with_unread(monkeypatch, grammar)[1]
    _flip(monkeypatch, grammar, column)
    assert _with_unread(monkeypatch, grammar)[1] == before


# ---------- ts_languages.counts_unread_functions (site :346, unread_functions_counted) ----------

# Main's answers for names the plan names: "tsx" given as a language counts (it is no Headrace name and a grammar
# whose functions are counted), "c_sharp" given as a language does not, "csharp" does
@pytest.mark.parametrize("language", VALUES + ("tsx", "c_sharp", "csharp"), ids=repr)
def test_counts_unread_functions_gives_main_s_answer(language):
    assert ts_languages.counts_unread_functions(language) is _main_counts_unread_functions(language)
    assert tree_sitter_parser.counts_unread_functions(language) is _main_counts_unread_functions(language)


@pytest.mark.parametrize("language", UNHASHABLE, ids=repr)
def test_counts_unread_functions_raises_for_a_value_of_no_hash_as_main_did(language):
    with pytest.raises(TypeError):  # main's `language not in _HEADRACE_NAMES`, a dict, before the site
        ts_languages.counts_unread_functions(language)


def _counted_name(grammar) -> str:
    """The name counts_unread_functions takes for the grammar's files: Headrace's name (csharp for c_sharp)"""
    return {"c_sharp": "csharp"}.get(grammar, grammar)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_counts_unread_functions_asks_unread_functions_counted(monkeypatch, grammar):
    before = ts_languages.counts_unread_functions(_counted_name(grammar))
    _flip(monkeypatch, grammar, "unread_functions_counted")
    assert ts_languages.counts_unread_functions(_counted_name(grammar)) is not before


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS if column != "unread_functions_counted"])
def test_counts_unread_functions_asks_no_other_column(monkeypatch, grammar, column):
    before = ts_languages.counts_unread_functions(_counted_name(grammar))
    _flip(monkeypatch, grammar, column)
    assert ts_languages.counts_unread_functions(_counted_name(grammar)) is before


# ---------- ts_visit._TreeSitterVisit._visit_declarations (site :266, error_functions_unread) ----------

class _Visitor(ts_visit._TreeSitterVisit):
    """The walk with the helpers the sites call replaced: an error is never local, every function has a body and is
    named f, its record holds its name alone, a node with a name ends on the line after it"""

    _error_is_local = staticmethod(lambda _node, _result, _source: False)
    _has_body = staticmethod(lambda _node, _language: True)
    _function_name = classmethod(lambda cls, _node, _source, _language: "f")
    _name_node = staticmethod(lambda _node, _language: _Node(start=(2, 0)))
    _kotlin_first_line = staticmethod(lambda _node: 1)

    def _visit_call(self, node, result, source):
        return None


def _recorded(monkeypatch, grammar) -> bool:
    """Whether _visit_declarations records a function node of the grammar that holds an error; a value without rules of
    its own is lent Go's (only the grammars of _TS_LANGUAGE_RULES reach the site, the others' cells are read alike)"""
    rules = ts_languages._TS_LANGUAGE_RULES
    if grammar not in rules:
        monkeypatch.setitem(rules, grammar, rules["go"])
    monkeypatch.setattr(_Visitor, "_declared_function_record", classmethod(lambda cls, _n, name, _l: {"name": name}))
    result = _Result(grammar)
    kind = sorted(rules[grammar]["functions"])[0]
    _Visitor()._visit_declarations(_Node(type=kind), result, b"", True)
    return bool(result.functions)


@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_visit_declarations_gives_main_s_answer(monkeypatch, grammar):
    assert _recorded(monkeypatch, grammar) is not _main_error_functions_unread(grammar)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_visit_declarations_asks_error_functions_unread(monkeypatch, grammar):
    before = _recorded(monkeypatch, grammar)
    _flip(monkeypatch, grammar, "error_functions_unread")
    assert _recorded(monkeypatch, grammar) is not before


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS if column != "error_functions_unread"])
def test_visit_declarations_asks_no_other_column(monkeypatch, grammar, column):
    before = _recorded(monkeypatch, grammar)
    _flip(monkeypatch, grammar, column)
    assert _recorded(monkeypatch, grammar) is before


# ---------- ts_visit._declared_function_record (sites :333 record_from_name_line, :351 declared_functions_nest) ----------

def _record(grammar):
    """(the record's first line, whether it keeps a span) for a function node on lines 1 to 6 whose name is on line 3"""
    record = _Visitor._declared_function_record(_Node(type="function", start=(0, 0), end=(5, 0)), "f", grammar)
    return record["line"], ts_languages._SPAN in record


def _main_record(grammar):
    if not _main_record_from_name_line(grammar):
        return 1, False
    return 3, _main_declared_functions_nest(grammar)


@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_declared_function_record_gives_main_s_answer(grammar):
    assert _record(grammar) == _main_record(grammar)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_declared_function_record_asks_record_from_name_line(monkeypatch, grammar):
    before = _record(grammar)[0]
    _flip(monkeypatch, grammar, "record_from_name_line")
    assert {before, _record(grammar)[0]} == {1, 3}


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_declared_function_record_asks_declared_functions_nest(monkeypatch, grammar):
    # the span is kept for a record measured from its name's line (the grammars of the declaration rules)
    _replace_grammar(monkeypatch, grammar, record_from_name_line=True)
    before = _record(grammar)[1]
    _flip(monkeypatch, grammar, "declared_functions_nest")
    assert _record(grammar)[1] is not before


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS
                                    if column not in ("record_from_name_line", "declared_functions_nest")])
def test_declared_function_record_asks_no_other_column(monkeypatch, grammar, column):
    for name_line in (False, True):
        _replace_grammar(monkeypatch, grammar, record_from_name_line=name_line)
        before = _record(grammar)
        _flip(monkeypatch, grammar, column)
        assert _record(grammar) == before, name_line
        _flip(monkeypatch, grammar, column)


# ---------- ts_visit._TreeSitterVisit._walk_tree (sites :153 declared_functions_nest, :154 unread_counted_by_error_lines) ----

def _walked(monkeypatch, grammar):
    """(whether the walk recorded the root's error line, whether the record the root gave got its scope) for a root
    that is an error node and gives one record with a span"""
    seen = []
    monkeypatch.setattr(ts_visit, "_count_nested_functions", lambda functions: seen.extend(dict(f) for f in functions))

    class _Walker(_Visitor):
        def _visit(self, node, result, source, declarative=True):
            result.functions.append({"name": "f", "line": 1, "end_line": 1, "length": 1, ts_languages._SPAN: (0, 1)})
            return False

    result = _Result(grammar)
    _Walker()._walk_tree(_Node(is_error=True), result, b"")
    return bool(result.error_lines), ts_languages._SCOPE in seen[0]


@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_walk_tree_gives_main_s_answer(monkeypatch, grammar):
    assert _walked(monkeypatch, grammar) == (_main_js_ts(grammar), _main_declared_functions_nest(grammar))


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_walk_tree_asks_declared_functions_nest(monkeypatch, grammar):
    before = _walked(monkeypatch, grammar)
    _flip(monkeypatch, grammar, "declared_functions_nest")
    after = _walked(monkeypatch, grammar)
    assert after[1] is not before[1] and after[0] is before[0]


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_walk_tree_asks_unread_counted_by_error_lines(monkeypatch, grammar):
    before = _walked(monkeypatch, grammar)
    _flip(monkeypatch, grammar, "unread_counted_by_error_lines")
    after = _walked(monkeypatch, grammar)
    assert after[0] is not before[0] and after[1] is before[1]


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS
                                    if column not in ("declared_functions_nest", "unread_counted_by_error_lines")])
def test_walk_tree_asks_no_other_column(monkeypatch, grammar, column):
    before = _walked(monkeypatch, grammar)
    _flip(monkeypatch, grammar, column)
    assert _walked(monkeypatch, grammar) == before


# ---------- ts_report._unread_count (site :118, unread_counted_by_error_lines) ----------

def _unread(grammar) -> int:
    """The unread count of one missing declaration on line 1, a line of no error node"""
    return ts_report._unread_count(_Result(grammar), [("f", 1)], (), "function f() {}\n")


@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_unread_count_gives_main_s_answer(grammar):
    assert _unread(grammar) == (0 if _main_js_ts(grammar) else 1)


@pytest.mark.parametrize("grammar", GRAMMARS)
def test_unread_count_asks_unread_counted_by_error_lines(monkeypatch, grammar):
    before = _unread(grammar)
    _flip(monkeypatch, grammar, "unread_counted_by_error_lines")
    assert {before, _unread(grammar)} == {0, 1}


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", [column for column in GRAMMAR_COLUMNS if column != "unread_counted_by_error_lines"])
def test_unread_count_asks_no_other_column(monkeypatch, grammar, column):
    before = _unread(grammar)
    _flip(monkeypatch, grammar, column)
    assert _unread(grammar) == before


# ---------- c_family.walk_c_family (site :250, preprocessor_directive_lines) ----------

_DIRECTIVE_CODE = "#pragma once\n#define TWICE(x) \\\n    ((x) * 2)\nclass A {};\n"


def _directives_blanked(monkeypatch, language) -> bool:
    """Whether walk_c_family hands its walk a text without the directive lines (the masking and the walk replaced: the
    walk records the text it is given)"""
    given = []

    class _Walk:
        def __init__(self, masked, _language, _imports):
            given.append(masked)
            self.types, self.functions, self.fields = [], [], []

        def run(self):
            return None

    monkeypatch.setattr(c_family, "mask_source", lambda code, _language: code)
    monkeypatch.setattr(c_family, "_Walk", _Walk)
    c_family.walk_c_family(_DIRECTIVE_CODE, language)
    blanked = "#" not in given[0]
    assert blanked is ("TWICE" not in given[0] and "((x) * 2)" not in given[0] and "class A" in given[0])
    return blanked


@pytest.mark.parametrize("language", VALUES + UNHASHABLE + ("c_sharp", "tsx"), ids=repr)
def test_walk_c_family_gives_main_s_answer(monkeypatch, language):
    assert _directives_blanked(monkeypatch, language) is _main_branched(language)


@pytest.mark.parametrize("language", NAMES)
def test_walk_c_family_asks_preprocessor_directive_lines(monkeypatch, language):
    before = _directives_blanked(monkeypatch, language)
    _flip_language(monkeypatch, language, "preprocessor_directive_lines")
    assert _directives_blanked(monkeypatch, language) is not before


@pytest.mark.parametrize("language", NAMES)
def test_walk_c_family_does_not_ask_textual_conditional_compilation(monkeypatch, language):
    before = _directives_blanked(monkeypatch, language)
    _flip_language(monkeypatch, language, "textual_conditional_compilation")
    assert _directives_blanked(monkeypatch, language) is before


# ---------- source_closure.unclosed_structure (site :78, textual_conditional_compilation) ----------

def _branched(monkeypatch, language):
    """The branched argument unclosed_structure gives the bracket count (None: the count is not reached, as for
    Python, read by ast, and JS/TS, read by js_closure); the maskings replaced by ones that change nothing"""
    given = []
    # (to_end: the keyword the repair line R-F gave the call, answer 5: the literals that run to the end)
    monkeypatch.setattr(source_closure, "mask_source", lambda code, _language, unclosed=None, to_end=None: code)
    monkeypatch.setattr(source_closure, "mask_r_path", lambda code, _rel, unclosed=None: code)
    monkeypatch.setattr(source_closure, "_unclosed_bracket",
                        lambda _masked, _skipped, branched, _code="": given.append(branched) or (None, False, None))
    monkeypatch.setattr(source_closure, "js_structure", lambda _masked: (None, (None, False, None), False))
    assert source_closure.unclosed_structure("#if A\nclass B {\n#endif\n", language) is None
    return given[0] if given else None


def _main_branched_argument(language):
    if language == "python" or language in ("javascript", "typescript"):
        return None
    return _main_branched(language)


@pytest.mark.parametrize("language", VALUES + ("c_sharp", "tsx"), ids=repr)
def test_unclosed_structure_gives_main_s_answer(monkeypatch, language):
    assert _branched(monkeypatch, language) is _main_branched_argument(language)


@pytest.mark.parametrize("language", UNHASHABLE, ids=repr)
def test_unclosed_structure_raises_for_a_value_of_no_hash_as_main_did(monkeypatch, language):
    with pytest.raises(TypeError):  # main's `language in _OPAQUE`, a dict, before the site
        _branched(monkeypatch, language)


@pytest.mark.parametrize("language", NAMES)
def test_unclosed_structure_asks_textual_conditional_compilation(monkeypatch, language):
    # the column is read for every language the bracket count reads (not Python, not JS/TS: their cells are not read
    # at this site)
    before = _branched(monkeypatch, language)
    _flip_language(monkeypatch, language, "textual_conditional_compilation")
    after = _branched(monkeypatch, language)
    if language in ("python", "javascript", "typescript"):
        assert before is None and after is None
    else:
        assert after is not before


@pytest.mark.parametrize("language", NAMES)
def test_unclosed_structure_does_not_ask_preprocessor_directive_lines(monkeypatch, language):
    before = _branched(monkeypatch, language)
    _flip_language(monkeypatch, language, "preprocessor_directive_lines")
    assert _branched(monkeypatch, language) is before


# ---------- the table ----------

def test_the_grammar_facts_of_these_sites_are_main_s_sets():
    rows = language_table.GRAMMAR_ROWS
    assert {row.name for row in rows if row.bodiless_by_text} == {"javascript", "typescript", "tsx"}
    assert {row.name for row in rows if row.directive_second_parse} == {"c_sharp"}
    # the JS grammars False, as main's literal (ts_kinds._WHOLE_TREE_ONLY) said: the plan's risk 3
    assert {row.name for row in rows if row.errored_tree_names_no_kind} == {"swift", "c_sharp"}
    assert {row.name for row in rows if row.unread_functions_counted} == set(GRAMMARS) - {"python"}
    assert {row.name for row in rows if row.error_functions_unread} == {"go", "java", "kotlin", "rust", "php", "c_sharp",
                                                                        "swift", "cpp"}
    assert {row.name for row in rows if row.record_from_name_line} == {"java", "kotlin", "rust", "php", "c_sharp",
                                                                       "swift", "cpp"}
    assert {row.name for row in rows if row.declared_functions_nest} == {"kotlin"}
    assert {row.name for row in rows if row.unread_counted_by_error_lines} == {"javascript", "typescript", "tsx"}


def test_every_grammar_row_has_every_column_as_a_bool():
    for row in language_table.GRAMMAR_ROWS:
        for column in GRAMMAR_COLUMNS:
            assert isinstance(getattr(row, column), bool), (row.name, column)


def test_the_language_facts_of_these_sites_are_main_s_sets():
    # two facts, equal today (the lead's ruling on S10): Swift False in both, as main's literals said
    assert {row.name for row in ROWS if row.preprocessor_directive_lines} == {"cpp", "csharp"}
    assert {row.name for row in ROWS if row.textual_conditional_compilation} == {"cpp", "csharp"}


def test_every_language_row_has_every_language_column_as_a_bool():
    for row in ROWS:
        for column in LANGUAGE_COLUMNS:
            assert isinstance(getattr(row, column), bool), (row.name, column)


# ---------- real readers ----------
# The C-family walker and the bracket count read real code in every environment; the tree-sitter tests run where it is
# installed (ts3.12) and are skipped elsewhere. Through the worker process (parse_file) the tree walk (ts_visit) runs in
# another process, which a row changed here does not reach; TreeSitterParser(use_worker=False).parse_in_process runs the
# same walk in this process, as the worker itself runs it, so a row changed here moves it (the look's L2): the walk's
# sites are shown to ask the table on real code by it, and through the worker at main's answers.

_CSHARP_REGION = "#region R\nclass A { void F() { } }\n#endregion\n"


def test_real_walker_a_csharp_region_is_no_statement_as_the_table_says(monkeypatch):
    walk = c_family.walk_c_family(_CSHARP_REGION, "csharp")
    assert ([t.name for t in walk.types], [f.name for f in walk.functions]) == (["A"], ["F"])
    _flip_language(monkeypatch, "csharp", "preprocessor_directive_lines")
    walk = c_family.walk_c_family(_CSHARP_REGION, "csharp")
    assert ([t.name for t in walk.types], [f.name for f in walk.functions]) == ([], [])


_CPP_BRANCHES = "#if A\nclass B : I {\n#else\nclass B {\n#endif\n  int x;\n};\n"


def test_real_bracket_count_reads_cpp_branches_by_the_frame_rule_as_the_table_says(monkeypatch):
    assert source_closure.unclosed_structure(_CPP_BRANCHES, "cpp") is None
    _flip_language(monkeypatch, "cpp", "textual_conditional_compilation")
    assert source_closure.unclosed_structure(_CPP_BRANCHES, "cpp").kind == source_closure.BRACKETS


def _real_parser():
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not parser.is_available():
        pytest.skip("tree-sitter is not installed in this environment")
    return parser


_SWIFT_ERROR = "func f() {\n  let x = (\n}\nstruct S { var v: Int { get { 1 } } }\n"


def test_real_parser_a_swift_tree_with_an_error_names_no_kind_as_the_table_says(monkeypatch):
    _real_parser()
    assert core_function_shapes.kinds_unread(_SWIFT_ERROR, "swift") is True
    _flip(monkeypatch, "swift", "errored_tree_names_no_kind")
    # another text, so that the kinds remembered for the first are not asked
    assert core_function_shapes.kinds_unread(_SWIFT_ERROR + "// b\n", "swift") is False


def test_real_parser_a_java_function_is_measured_from_its_name_s_line():
    parser = _real_parser()
    code = "class A {\n  @Override\n  void f() {\n    return;\n  }\n}\n"
    assert [(f["name"], f["line"], f["length"]) for f in parser.parse_file("A.java", code).functions] == [("f", 3, 3)]


def test_real_parser_a_kotlin_object_s_members_are_no_nested_functions():
    parser = _real_parser()
    code = "fun f() {\n  val o = object {\n    fun g() {\n      return\n    }\n  }\n}\n"
    functions = parser.parse_file("A.kt", code).functions
    assert [(f["name"], f["nested_functions"]) for f in functions] == [("f", 0), ("g", 0)]


def _in_process():
    """The parser that walks the tree in this process (the walk the worker runs), where tree-sitter is installed"""
    _real_parser()
    return tree_sitter_parser.TreeSitterParser(use_worker=False)


_JAVA_ANNOTATED = "class A {\n  @Override\n  void f() {\n    return;\n  }\n}\n"


def test_real_walk_a_java_function_is_measured_from_its_name_s_line_as_the_table_says(monkeypatch):
    parser = _in_process()
    result = parser.parse_in_process("A.java", _JAVA_ANNOTATED)
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == [("f", 3, 3)]
    _flip(monkeypatch, "java", "record_from_name_line")
    result = parser.parse_in_process("A.java", _JAVA_ANNOTATED)
    assert [(f["name"], f["line"], f["length"]) for f in result.functions] == [("f", 2, 4)]


_KOTLIN_OBJECT = "fun f() {\n  val o = object {\n    fun g() {\n      return\n    }\n  }\n}\n"


def test_real_walk_kotlin_records_nest_as_the_table_says(monkeypatch):
    parser = _in_process()
    result = parser.parse_in_process("A.kt", _KOTLIN_OBJECT)
    assert [(f["name"], f.get("nested_functions")) for f in result.functions] == [("f", 0), ("g", 0)]
    _flip(monkeypatch, "kotlin", "declared_functions_nest")
    result = parser.parse_in_process("A.kt", _KOTLIN_OBJECT)
    assert [(f["name"], f.get("nested_functions")) for f in result.functions] == [("f", None), ("g", None)]


_JS_ERROR = "function f() {\n  let x = ;\n}\nfunction g() { return 1 }\n"


def test_real_walk_a_js_tree_s_error_lines_are_recorded_as_the_table_says(monkeypatch):
    parser = _in_process()
    assert parser.parse_in_process("a.js", _JS_ERROR).error_lines == [[2, 2, 8, 9]]
    _flip(monkeypatch, "javascript", "unread_counted_by_error_lines")
    assert parser.parse_in_process("a.js", _JS_ERROR).error_lines == []


def test_real_walk_a_swift_tree_with_an_error_names_no_kind_as_the_table_says(monkeypatch):
    # unmeasured_kinds' site, run in this process (the parent-process site, kinds_unread, is held above)
    parser = _in_process()
    assert parser.parse_in_process("a.swift", _SWIFT_ERROR).unmeasured_kinds == [ts_kinds.UNREAD_TREE]
    _flip(monkeypatch, "swift", "errored_tree_names_no_kind")
    assert parser.parse_in_process("a.swift", _SWIFT_ERROR).unmeasured_kinds == []


# ---------- a grammar nobody has read (the look's M1, the lead's ruling) ----------

def test_every_new_column_s_default_is_main_s_answer_for_a_grammar_or_language_outside_its_literal():
    # main's comparisons with literals answered False for a name outside them; a row nobody has decided takes that
    for column in GRAMMAR_COLUMNS:
        assert language_table.GrammarRow._field_defaults[column] is False, column
    for column in LANGUAGE_COLUMNS:
        assert language_table.LanguageRow._field_defaults[column] is False, column


def test_a_new_grammar_row_answers_every_site_as_main_did_for_a_grammar_outside_its_literals(monkeypatch):
    monkeypatch.setitem(language_table.GRAMMAR_ROW, "cobol", language_table.GrammarRow("cobol"))
    assert _with_unread(monkeypatch, "cobol") == ([], ({}, None, 0))
    assert ts_languages.counts_unread_functions("cobol") is False
    assert _unread("cobol") == 1
    assert _walked(monkeypatch, "cobol") == (False, False)
    assert _record("cobol") == (1, False)
    assert _recorded(monkeypatch, "cobol") is True  # (it replaces the stand-in's record maker: asked last)


def test_a_new_grammar_row_s_function_without_a_name_field_is_measured_from_its_first_line(monkeypatch):
    # the look's crash: with the name line as the default, a grammar whose function node has no name field raised in
    # _name_node; with main's answer it gets a record from its first line, as on main
    monkeypatch.setitem(language_table.GRAMMAR_ROW, "cobol", language_table.GrammarRow("cobol"))
    node = _Node(type="function", start=(7, 0), end=(7, 1))
    record = ts_visit._TreeSitterVisit._declared_function_record(node, "f", "cobol")
    assert (record["line"], record["length"]) == (8, 1)


def test_unmeasured_kinds_answers_for_a_grammar_without_a_row_as_main_did(monkeypatch):
    # the look's L7: a grammar with a kinds reader and no grammar row (main's membership test answered False)
    monkeypatch.setitem(ts_kinds._HEADRACE, "cobol", "go")
    monkeypatch.setitem(ts_languages._TS_LANGUAGE_RULES, "cobol", ts_languages._TS_LANGUAGE_RULES["go"])
    assert language_table.grammar_row("cobol") is None
    assert _kinds(monkeypatch, "cobol") == []


# Values of no hash at the three sites that receive a parse result's grammar (the look's L1): main's `in` of a frozenset
# raised TypeError; grammar_row answers None for them, so they answer as a name outside the grammars. No product path
# gives one (a result's language is a grammar name of tree_sitter_parser.LANGUAGE_MAP); the answer is pinned here so
# that it is a stated difference, not a silent one
@pytest.mark.parametrize("value", UNHASHABLE, ids=repr)
def test_values_of_no_hash_answer_as_a_name_outside_the_grammars_where_main_raised(monkeypatch, value):
    assert _with_unread(monkeypatch, value) == _with_unread(monkeypatch, "cobol")
    assert _unread(value) == _unread("cobol")
    assert _record(value) == _record("cobol")
