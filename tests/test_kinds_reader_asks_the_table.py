"""Which grammars' kinds of function that function length does not measure are read by the reader of kinds of
JavaScript and TypeScript (ts_kinds_js.js_kinds, with its JS_MISREADINGS) is a column of the grammar rows of the table
of languages, kinds_by_js_reader, which ts_kinds.unmeasured_kinds asks (stream lang-guard-family, its closing branch,
step 1: the fifteenth subset site of the LEXICON stream; the designer's answer of 2026-12-16 on his Q7: it "can take
the same road as the fourteen", a column of the grammar rows holding a value, and ts_kinds._KINDS is not touched).

The column is its own fact, not derived from another set that holds the same three grammars today (bodiless_by_text,
unread_counted_by_error_lines, the masker of ts_languages._brace_pairs): its default is False, the answer main's
literal gave a grammar outside it, and True is written on the javascript, typescript and tsx rows.

Two halves, for every grammar by itself: the answer is the one main's `tree_language in _JS_TS_LANGUAGES`
(ts_languages: javascript, typescript, tsx) gave, for every name of the table (languages, families, grammars, titles)
and values outside it, main's literal written out below; and a row changed at run time changes the answer, while a
change of another column of the row does not. The site is driven through stand-ins (the root node, and the JS/TS
reader replaced by a recorder), so both halves run with tree-sitter installed or not; where it is installed, a real
parse shows the same on real code.
"""
import pytest

from headrace import language_table, ts_kinds, tree_sitter_parser
from headrace.language_table import FAMILY_ROWS, GRAMMARS, ROWS

COLUMN = "kinds_by_js_reader"
NAMES = tuple(row.name for row in ROWS)
FAMILIES = tuple(row.name for row in FAMILY_ROWS)
# Every language, family and grammar name, the titles, and values outside the table
VALUES = tuple(dict.fromkeys(NAMES + FAMILIES + GRAMMARS + tuple(row.title for row in ROWS) + (
    None, "", "cobol", "C_SHARP", "Swift", "TSX", "JavaScript", "js")))
# Values of no hash
UNHASHABLE = ([], {}, ["javascript"], ["tsx"])
# The other columns of the grammar rows: each flipped alone leaves the site's answer as it was
OTHER_COLUMNS = tuple(field for field in language_table.GrammarRow._fields if field not in ("name", COLUMN))
# The answer of the JS/TS reader stand-in, which no other path of unmeasured_kinds can give
READ_BY_THE_JS_READER = ["read by the JS/TS reader"]


def _main_kinds_by_js_reader(grammar) -> bool:
    """main's `tree_language in _JS_TS_LANGUAGES` of ts_kinds.unmeasured_kinds (ts_languages._JS_TS_LANGUAGES)"""
    return grammar in frozenset({"javascript", "typescript", "tsx"})


def _main_answer(grammar, has_error):
    """main's answer of unmeasured_kinds for _kinds' root: the JS/TS reader's for its grammars (UNREAD_TREE where it
    reads none in a tree with an error); for the eight grammars of _KINDS, no kind in a root with no child (and
    UNREAD_TREE for Swift's and C#'s tree with an error); None for every other value"""
    if _main_kinds_by_js_reader(grammar):
        return [ts_kinds.UNREAD_TREE] if has_error else READ_BY_THE_JS_READER
    if grammar not in ("go", "java", "kotlin", "rust", "php", "cpp", "swift", "c_sharp"):
        return None
    return [ts_kinds.UNREAD_TREE] if has_error and grammar in ("swift", "c_sharp") else []


class _Node:
    """A tree-sitter root with the fields unmeasured_kinds reads, and no child"""

    def __init__(self, has_error):
        self.type = "source_file"
        self.has_error = has_error
        self.children = []
        self.parent = None
        self.prev_named_sibling = None
        self.text = b""


def _kinds(monkeypatch, grammar, has_error=False):
    """unmeasured_kinds of a root with no child for the grammar; the JS/TS reader replaced by one that reads no kind
    in a tree with an error (its own rule, None) and READ_BY_THE_JS_READER otherwise"""
    monkeypatch.setattr(ts_kinds, "js_kinds", lambda _root, _misreadings: None if has_error else READ_BY_THE_JS_READER)
    return ts_kinds.unmeasured_kinds(_Node(has_error), grammar)


def _flip(monkeypatch, grammar: str, column: str) -> None:
    """The grammar row of grammar with column the other way, for the test's duration"""
    row = language_table.GRAMMAR_ROW[grammar]
    monkeypatch.setitem(language_table.GRAMMAR_ROW, grammar, row._replace(**{column: not getattr(row, column)}))


# ---------- the answer is main's ----------

@pytest.mark.parametrize("grammar", VALUES, ids=repr)
def test_unmeasured_kinds_gives_main_s_answer(monkeypatch, grammar):
    for has_error in (False, True):
        assert _kinds(monkeypatch, grammar, has_error) == _main_answer(grammar, has_error), has_error


@pytest.mark.parametrize("grammar", UNHASHABLE, ids=repr)
def test_unmeasured_kinds_raises_for_a_value_of_no_hash_as_main_did(monkeypatch, grammar):
    # main's `in` of a frozenset raised; now the grammar row is None for it and _HEADRACE.get raises, before any answer
    with pytest.raises(TypeError):
        _kinds(monkeypatch, grammar)


def test_the_column_s_cells_are_main_s_set():
    assert {row.name for row in language_table.GRAMMAR_ROWS if getattr(row, COLUMN)} == {"javascript", "typescript",
                                                                                         "tsx"}
    for row in language_table.GRAMMAR_ROWS:
        assert getattr(row, COLUMN) is _main_kinds_by_js_reader(row.name), row.name


def test_the_column_s_default_is_main_s_answer_for_a_grammar_outside_its_literal():
    assert language_table.GrammarRow._field_defaults[COLUMN] is False


def test_a_new_grammar_row_is_not_sent_to_the_js_reader_as_main_did_not(monkeypatch):
    # a row nobody has decided (no keyword) takes the default; with a reader of _KINDS lent to it, its kinds are read
    # there, as main's literal sent a grammar outside it there
    monkeypatch.setitem(language_table.GRAMMAR_ROW, "cobol", language_table.GrammarRow("cobol"))
    monkeypatch.setitem(ts_kinds._HEADRACE, "cobol", "go")
    monkeypatch.setitem(ts_kinds._TS_LANGUAGE_RULES, "cobol", ts_kinds._TS_LANGUAGE_RULES["go"])
    assert _kinds(monkeypatch, "cobol") == []


# ---------- the table decides ----------

@pytest.mark.parametrize("grammar", GRAMMARS)
def test_unmeasured_kinds_asks_kinds_by_js_reader(monkeypatch, grammar):
    before = _kinds(monkeypatch, grammar)
    _flip(monkeypatch, grammar, COLUMN)
    after = _kinds(monkeypatch, grammar)
    assert after != before
    # True sends the grammar to the JS/TS reader; False leaves it to _KINDS (None where _KINDS has no predicate)
    assert (after == READ_BY_THE_JS_READER) is getattr(language_table.GRAMMAR_ROW[grammar], COLUMN)


@pytest.mark.parametrize("grammar", GRAMMARS)
@pytest.mark.parametrize("column", OTHER_COLUMNS)
def test_unmeasured_kinds_asks_no_other_column_for_the_reader(monkeypatch, grammar, column):
    before = _kinds(monkeypatch, grammar)
    _flip(monkeypatch, grammar, column)
    assert _kinds(monkeypatch, grammar) == before


# ---------- real code (where tree-sitter is installed) ----------

_JS_OBJECT_METHOD = "const o = { m() { return 1; } };\n"


def _in_process():
    """The parser that walks the tree in this process (the walk the worker runs), where tree-sitter is installed"""
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not parser.is_available():
        pytest.skip("tree-sitter is not installed in this environment")
    return tree_sitter_parser.TreeSitterParser(use_worker=False)


@pytest.mark.parametrize("path", ["a.js", "a.ts", "a.tsx"])
def test_real_parse_a_js_ts_grammar_s_kinds_are_read_as_the_table_says(monkeypatch, path):
    parser = _in_process()
    kinds = parser.parse_in_process(path, _JS_OBJECT_METHOD).unmeasured_kinds
    assert kinds and kinds != [ts_kinds.UNREAD_TREE]
    grammar = tree_sitter_parser.LANGUAGE_MAP[path[path.rindex("."):]]
    _flip(monkeypatch, grammar, COLUMN)
    # another text, so that nothing remembered for the first is asked
    assert parser.parse_in_process(path, _JS_OBJECT_METHOD + "// b\n").unmeasured_kinds is None
