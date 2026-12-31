"""The texts of the tree-sitter records, added first (design K8, line L3; rows C11-2, source side, and N-69; the
designer's letter 1 (b) of 2026-12-23, "add first"; the lead's part-and-mark rule, brief w122).

On main each record copies the whole text of a node: the callee of a call (calls[].function) is its whole
member_expression, so in a.b(1).c(2) the record of c keeps the chain before it, and the statement of a Go import
(imports[].statement) is the whole declaration, so each spec of a block keeps the block. The answer grew with the
square of the chain or of the block.

After, added first:
- a record whose value grows with the chain or the block GAINS a key with its own text: `callee` (a callee read from
  what a call returned: its text after that call, with `chained: true`) and `spec` (a spec of a Go block of several
  specs: the spec's text); the own text over the row "tree-sitter record text" (K = 4,096 characters) is its first K
  characters, with `cut: true`;
- the old key (`function`, `statement`) keeps main's value: a Go block's text is ONE string in every spec's record,
  carried once in the worker's answer; a chain's old texts are carried as offsets and rebuilt in this process from
  the source, within two bounds: K characters for a record, and the answer limit of the worker (8 bytes per byte of
  the source plus 16,384, ts_worker_io.answer_limit_bytes) for the old texts of the file, counted in the order of the
  answer. Past either bound the old key holds exactly the own text, and the record carries `old_part: true`;
- every other record is main's, byte for byte.
The answer and the memory are linear in the source, counted here (no clock) at n and 2n.
"""
import json
import os

import pytest

from headrace import budgets
from headrace.tree_sitter_parser import TreeSitterParser

ROW = "tree-sitter record text"
SMALL = 64  # K made small for the bounds
OLD_MARK = "old_part"


def parser_in_process():
    pytest.importorskip("tree_sitter")
    made = TreeSitterParser(use_worker=False)
    if "javascript" not in made.get_supported_languages():
        pytest.skip("the tree-sitter grammar for JavaScript cannot be loaded")
    return made


@pytest.fixture
def parser():
    return parser_in_process()


@pytest.fixture
def small_row(monkeypatch):
    """The row's limit made SMALL for this test (every reader asks budgets.limit)"""
    asked = budgets.limit

    def limit(name, kind="", held=None):
        return SMALL if name == ROW else asked(name, kind, held)
    monkeypatch.setattr(budgets, "limit", limit)


def _go(parser):
    if "go" not in parser.get_supported_languages():
        pytest.skip("the tree-sitter grammar for Go cannot be loaded")
    return parser


def _chain(n):
    return "a" + "".join(f".m{i}(x{i})" for i in range(n)) + ";\n"


def _go_block(n):
    return "package p\n\nimport (\n" + "".join(f'\t"example.com/p{i:03d}"\n' for i in range(n)) + ")\n"


def _registration_file():
    """The look's scenario, word for word: a Go file that registers every plugin by a blank import, as generated
    plugin lists commonly do: package p, import ( + 60 lines of a blank import of
    github.com/example/project/plugin/nameNN + )"""
    return ("package p\n\nimport (\n"
            + "".join(f'\t_ "github.com/example/project/plugin/name{i:02d}"\n' for i in range(60)) + ")\n")


def _answer_bytes(result):
    """The bytes the worker sends for a result (ts_worker._answer: the JSON of TSFileResult.answer)"""
    return len(json.dumps(result.answer()).encode("utf-8"))


# ---------- main's values, read independently of the product's walk ----------

def _main_calls(made, code, language):
    """(callee text, line) of every call, as main records it: the whole text of the call's callee node"""
    tree = made._parsers[language].parse(code.encode("utf-8"))
    found, stack = [], [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in ("call", "call_expression"):
            callee = next((child for child in node.children
                           if child.type in ("identifier", "attribute", "member_expression")), None)
            if callee is not None:
                found.append((callee.text.decode("utf-8"), node.start_point[0] + 1))
        stack.extend(node.children)
    return sorted(found)


SAMPLES_JS = [
    "a.b(1).c(2);\nx.y.z(3);\n",
    "const v = fetch(url).then(r => r.json()).then(d => use(d)).catch(e => log(e));\n",
    "$('#a').addClass('b').show();\nrequire('x');\nf(g(h()));\n",
    _chain(30),
]


@pytest.mark.parametrize("code", SAMPLES_JS)
def test_inside_the_bounds_every_old_value_is_main_s(parser, code):
    """Inside both bounds the old key holds main's value, byte for byte (the callee's whole text)"""
    calls = parser.parse_in_process("a.js", code).calls
    assert sorted((record["function"], record["line"]) for record in calls) == _main_calls(parser, code, "javascript")
    assert not any(record.get(OLD_MARK) for record in calls)


def test_a_chained_callee_gains_its_own_text(parser):
    """A callee read from what a call returned keeps main's value and gains callee (its own text after that call) and
    chained; every other call record is main's alone, with no key added"""
    calls = sorted(parser.parse_in_process("a.js", "a.b(1).c(2);\nx.y.z(3);\n").calls, key=lambda r: r["function"])
    assert calls == [{"function": "a.b", "line": 1},
                     {"function": "a.b(1).c", "line": 1, "callee": ".c", "chained": True},
                     {"function": "x.y.z", "line": 2}]


def test_a_python_chained_callee_gains_its_own_text():
    made = parser_in_process()
    if "python" not in made.get_supported_languages():
        pytest.skip("the tree-sitter grammar for Python cannot be loaded")
    calls = sorted(made.parse_in_process("a.py", "a.b(1).c(2)\n").calls, key=lambda r: r["function"])
    assert calls == [{"function": "a.b", "line": 1},
                     {"function": "a.b(1).c", "line": 1, "callee": ".c", "chained": True}]


def test_a_go_spec_of_a_block_gains_its_own_text_and_the_block_is_one_string(parser):
    """Each spec of a block keeps main's statement (the whole declaration) and gains spec; the statement is ONE string
    in every spec's record; an import of one spec is main's alone"""
    code = 'package p\n\nimport "fmt"\nimport (\n\t_ "a/b"\n\tx "c/d"\n)\n'
    imports = _go(parser).parse_in_process("a.go", code).imports
    block = 'import (\n\t_ "a/b"\n\tx "c/d"\n)'
    assert imports == [{"module": "fmt", "statement": 'import "fmt"', "line": 3},
                       {"module": "a/b", "statement": block, "line": 4, "spec": '_ "a/b"'},
                       {"module": "c/d", "statement": block, "line": 4, "spec": 'x "c/d"'}]
    assert imports[1]["statement"] is imports[2]["statement"]


# ---------- the bound of a record (K characters of the old text) ----------

def _at_the_row(extra):
    """A chain whose last callee's old text is SMALL + extra characters: a.b(xxx...).z()"""
    head = "a.b(" + "x" * (SMALL - 7 + extra) + ")"
    return head + ".z();\n", head + ".z"


def test_an_old_text_at_the_record_s_bound_is_whole_and_unmarked(parser, small_row):
    code, old = _at_the_row(0)
    record = next(r for r in parser.parse_in_process("a.js", code).calls if r.get("chained"))
    assert len(old) == SMALL and record["function"] == old and OLD_MARK not in record


def test_one_character_more_gives_the_part_and_the_mark(parser, small_row):
    """Past the record's bound the old key holds exactly the own text (the callee's), and the record carries the mark
    of the old key; the own text is within K, so no cut"""
    code, _ = _at_the_row(1)
    record = next(r for r in parser.parse_in_process("a.js", code).calls if r.get("chained"))
    assert record["function"] == record["callee"] == ".z" and record[OLD_MARK] is True and "cut" not in record


def test_an_own_text_over_the_row_is_cut_and_marked(parser, small_row):
    """The own text over K: its first K characters and cut: true; the old key then holds that part, marked"""
    long = "f().a" + ".b" * 100
    record = next(r for r in parser.parse_in_process("a.js", long + "();\n").calls if r.get("chained"))
    own = long[len("f()"):][:SMALL]
    assert record["callee"] == own and record["cut"] is True and record["function"] == own and record[OLD_MARK]


# ---------- the bound of a file (the worker's answer limit, over the old texts in the order of the answer) ----------

def test_a_file_that_passes_its_bound_at_its_kth_record_keeps_k_minus_1_whole(parser, monkeypatch):
    """The old texts of the chained records, in the order of the answer: the bound passed at the third, the first
    two are whole and the third and every later one hold the part and the mark"""
    from headrace import ts_worker_io
    code = _chain(6)
    first = [r for r in parser.parse_in_process("a.js", code).calls if r.get("chained")]
    sizes = [len(r["function"].encode("utf-8")) for r in first]
    # room for the first two and for the last, the smallest: a greedy fit would keep the last whole; the rule is by
    # order, so the third passes the bound and every later one is marked (kills: the bound tested record by record,
    # "passed = used + size > budget", in place of a bound that stays passed)
    monkeypatch.setattr(ts_worker_io, "answer_limit_bytes", lambda source_bytes: sizes[0] + sizes[1] + sizes[-1])
    chained = [r for r in parser.parse_in_process("a.js", code).calls if r.get("chained")]
    assert sizes[2] > sizes[-1] and len(chained) == 5
    assert [r["function"] for r in chained[:2]] == [r["function"] for r in first[:2]]
    assert not any(OLD_MARK in r for r in chained[:2])
    assert all(r["function"] == r["callee"] and r[OLD_MARK] is True for r in chained[2:])


def test_a_record_past_its_own_bound_does_not_pass_the_file_s(parser, small_row, monkeypatch):
    """The file's sum counts only the old texts kept whole: a record past its own bound holds the part and the mark,
    adds nothing to the sum, and does not by itself make the file pass its bound (the next, short record is whole)"""
    from headrace import ts_worker_io
    long_head = "a.b(" + "x" * SMALL + ")"
    code = long_head + ".c();\nd.e(1).f();\n"
    monkeypatch.setattr(ts_worker_io, "answer_limit_bytes", lambda source_bytes: 20)
    chained = {r["callee"]: r for r in parser.parse_in_process("a.js", code).calls if r.get("chained")}
    assert chained[".c"][OLD_MARK] is True and chained[".c"]["function"] == ".c"
    assert chained[".f"]["function"] == "d.e(1).f" and OLD_MARK not in chained[".f"]


# ---------- the answer and the memory are linear ----------

def test_the_answer_of_a_go_block_grows_linearly(parser):
    """C11-2: a Go block of n and 2n specs: the answer grows two times, not four (the block's text carried once)"""
    sizes = [_answer_bytes(_go(parser).parse_in_process("a.go", _go_block(n))) for n in (40, 80)]
    assert sizes[1] <= 3 * sizes[0], sizes


def test_the_answer_of_a_chain_grows_linearly(parser):
    """N-69: a chain of n and 2n calls: the answer grows two times, not four (the old texts carried as offsets)"""
    sizes = [_answer_bytes(parser.parse_in_process("a.js", _chain(n))) for n in (60, 120)]
    assert sizes[1] <= 3 * sizes[0], sizes


def test_the_old_texts_of_a_chain_in_memory_stay_within_the_file_s_bound(parser):
    """The old texts rebuilt in this process are at most the file's bound in all (a chain of 600 calls, whose old
    texts on main would take about 1.9 MB)"""
    from headrace.ts_worker_io import answer_limit_bytes
    code = _chain(600)
    old = sum(len(r["function"].encode("utf-8")) for r in parser.parse_in_process("a.js", code).calls
              if r.get("chained") and not r.get(OLD_MARK))
    assert old <= answer_limit_bytes(len(code.encode("utf-8")))


def test_the_answer_carries_main_s_values_back(parser):
    """What the worker sends, read back in this process from the same source, gives the records the in-process
    parse gives (the road of parse_file)"""
    from headrace.ts_extract import fill_old_texts
    from headrace.ts_languages import TSFileResult
    code = "a.b(1).c(2).d(3);\n"
    direct = parser.parse_in_process("a.js", code)
    back = TSFileResult.from_answer("a.js", json.loads(json.dumps(direct.answer())))
    fill_old_texts(back, code.encode("utf-8"))
    assert back.calls == direct.calls


def _answer_limit(source_bytes):
    """The limit of the worker's answer for a file of source_bytes (line K8 L1: ts_worker_io.answer_limit_bytes)"""
    from headrace.ts_worker_io import answer_limit_bytes
    return answer_limit_bytes(source_bytes)


def test_an_ordinary_go_registration_file_answers_within_the_answer_limit(parser):
    """The look's scenario: its answer stays within the worker's answer limit (on main's values, each record whole,
    about 186,000 bytes against 38,640)"""
    code = _registration_file()
    size = _answer_bytes(_go(parser).parse_in_process("plugins.go", code))
    assert size <= _answer_limit(len(code.encode("utf-8"))), size


def test_the_go_registration_file_parses_through_the_worker_with_both_limits(monkeypatch):
    """The look's scenario through the real worker, with L1's limit of the answer and this line's row in force: the
    file parses, every import keeps main's statement (the block, one string) and gains its spec, and no
    answer_too_large is met"""
    pytest.importorskip("tree_sitter")
    from headrace.tree_sitter_parser import get_tree_sitter_parser
    from headrace.ts_worker import TreeSitterFailure
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    parser = get_tree_sitter_parser()
    if "go" not in parser.get_supported_languages():
        pytest.skip("the tree-sitter grammar for Go cannot be loaded")
    code = _registration_file()
    try:
        result = parser.parse_file("plugins.go", code)
    except TreeSitterFailure as failure:  # the reason is the assertion's words
        pytest.fail(f"the worker refused the file: {failure.reason}")
    assert result is not None and len(result.imports) == 60
    block = code[code.index("import ("):code.rindex(")") + 1]
    assert all(record["statement"] == block for record in result.imports)
    assert all(record["statement"] is result.imports[0]["statement"] for record in result.imports)
    assert all(record["spec"].startswith('_ "github.com/example/project/plugin/name') for record in result.imports)


def test_the_row_is_in_the_table_at_its_measured_limit():
    """The lead's row: 4096 characters, about twice the longest record text of the files measured, which hold no
    Python file (1,920)"""
    assert budgets.limit(ROW) == 4096


# ---------- the shape of the worker's answer (the look's k8l3b-1: no larger than main's but by a stated amount) ----

# What the answer of a file may cost beyond main's answer of the same records (the second reader's k8l3c-1, worked
# out from TSFileResult.answer under json.dumps' separators): a file with no record added first carries no old_spans
# and is main's, byte for byte; a file with some pays PER_FILE bytes for its key, `, "old_spans": [` and `]`, less the
# separator its first number does not take; each chained record pays its pair of offsets, two numbers of at most d
# digits with their separators (2d + 4), and saves what main held before its own text, the receiver's text R of at
# least 3 characters (`a()`), and 2 bytes of its key (`"callee"` for `"function"`): at most 2d - 1, where d is the
# number of digits of the file's size in bytes (6 under the worker's size gate of 256 KB: 11 bytes); a spec of a Go
# block saves the block's other text and costs less than nothing
PER_FILE = 15


def _per_record(code):
    return 2 * len(str(len(code.encode("utf-8")))) - 1


def _main_answer_bytes(result):
    """The bytes of the answer main wrote for the same records: each old key with its whole text, no added key, no
    old_spans"""
    calls = [{"function": r["function"], "line": r["line"]} for r in result.calls]
    imports = [{"module": r["module"], "statement": r["statement"], "line": r["line"]} for r in result.imports]
    answer = dict(result.answer(), calls=calls, imports=imports)
    answer.pop("old_spans", None)
    return len(json.dumps(answer).encode("utf-8"))


def test_the_answer_carries_nothing_a_reader_can_work_out(parser):
    """A chained record travels as its line and its own text alone: no old key, no chained, no old_part; the places
    of the old texts are one list of numbers for the file, in the order of the records. Kills: chained or function
    put back on the wire"""
    answer = parser.parse_in_process("a.js", "a.b(1).c(2);\n").answer()
    chained = [r for r in answer["calls"] if "callee" in r]
    assert chained == [{"line": 1, "callee": ".c"}]
    assert all(isinstance(n, int) for n in answer["old_spans"]) and len(answer["old_spans"]) == 2


def test_a_go_spec_travels_as_its_module_line_and_own_text(parser):
    """Kills: the statement put back on the wire for a spec of a block"""
    answer = _go(parser).parse_in_process("a.go", _go_block(2)).answer()
    assert [sorted(r) for r in answer["imports"]] == [["line", "module", "spec"]] * 2


def test_a_file_with_no_record_added_first_answers_as_main(parser):
    """No old_spans on the wire where it would be empty: the answer is main's, byte for byte"""
    result = parser.parse_in_process("a.js", "f(1);\na.b.c(2);\nrequire('x');\n")
    assert "old_spans" not in result.answer()
    assert _answer_bytes(result) == _main_answer_bytes(result)


SHORT_AND_LONG = ["a().b();\n", "x = foo().bar();\n", _chain(600), "x" + ".abcdef()" * 2000 + ";\n",
                  _chain(30) * 50]


@pytest.mark.parametrize("code", SHORT_AND_LONG, ids=["one", "short", "chain-600", "look-2000", "fifty-chains"])
def test_the_answer_is_main_s_or_larger_by_the_stated_amounts(parser, code):
    """For each file, the answer of (b) is at most main's answer of the same records plus PER_FILE and, for each
    chained record, 2d - 1 bytes (d: the digits of the file's size); and it is within the worker's answer limit"""
    from headrace.ts_worker_io import answer_limit_bytes
    result = parser.parse_in_process("a.js", code)
    chained = sum(1 for r in result.calls if r.get("chained"))
    size = _answer_bytes(result)
    assert size <= _main_answer_bytes(result) + PER_FILE + _per_record(code) * chained, size
    assert size <= answer_limit_bytes(len(code.encode("utf-8"))), size


def test_the_stated_amounts_are_reached(parser):
    """The amounts are not loose: a.b() after a 3-character receiver, at a file size of one digit, costs exactly
    PER_FILE + 2 x 1 - 1 over main"""
    code = "a().b()"
    result = parser.parse_in_process("a.js", code)
    assert _answer_bytes(result) - _main_answer_bytes(result) == PER_FILE + _per_record(code)


# ---------- a callee read from what a call returned, through every wrapper of the grammars (k8l3b-2) ----------

WRAPPED_JS = [
    ("a()[0].b();\n", "a()[0].b", "[0].b"),  # a subscript
    ("(a()).b();\n", "(a()).b", ").b"),  # parentheses
    ("async function f() { (await a()).b(); }\n", "(await a()).b", ").b"),  # an await, in parentheses
    ("a()?.b();\n", "a()?.b", "?.b"),  # an optional chain
    ("(/* c */ a()).b();\n", "(/* c */ a()).b", ").b"),  # a comment first inside the parentheses
]


@pytest.mark.parametrize("code, old, own", WRAPPED_JS,
                         ids=["subscript", "parentheses", "await", "optional", "comment-first"])
def test_a_callee_through_a_wrapper_is_chained(parser, code, old, own):
    record = next(r for r in parser.parse_in_process("a.js", code).calls if r["function"] == old)
    assert record["callee"] == own and record["chained"] is True


WRAPPED_TS = [
    ("a()!.b();\n", "a()!.b", "!.b"),  # a non-null assertion
    ("(a() as T).b();\n", "(a() as T).b", " as T).b"),  # as
    ("(a() satisfies T).b();\n", "(a() satisfies T).b", " satisfies T).b"),  # satisfies
    ("(<T>a()).b();\n", "(<T>a()).b", ").b"),  # a type assertion (TypeScript, not TSX)
    ("(/* c */ a() as T).b();\n", "(/* c */ a() as T).b", " as T).b"),  # a comment first
]


@pytest.mark.parametrize("code, old, own", WRAPPED_TS, ids=["non-null", "as", "satisfies", "type-assertion",
                                                             "comment-first"])
def test_a_typescript_callee_through_a_wrapper_is_chained(parser, code, old, own):
    if "typescript" not in parser.get_supported_languages():
        pytest.skip("the tree-sitter grammar for TypeScript cannot be loaded")
    record = next(r for r in parser.parse_in_process("a.ts", code).calls if r["function"] == old)
    assert record["callee"] == own and record["chained"] is True


def test_the_wrappers_are_named_per_language():
    """The node kinds that only wrap their operand, per grammar (docs/API.md names them). Kills: a kind dropped (such as
    Python's await, whose grammar is in none of our environments)"""
    from headrace.ts_extract import RECEIVER_WRAPPERS
    assert RECEIVER_WRAPPERS == {
        "python": ("parenthesized_expression", "await"),
        "javascript": ("parenthesized_expression", "await_expression"),
        "typescript": ("parenthesized_expression", "await_expression", "non_null_expression", "as_expression",
                       "satisfies_expression", "type_assertion", "instantiation_expression"),
        "tsx": ("parenthesized_expression", "await_expression", "non_null_expression", "as_expression",
                "satisfies_expression", "instantiation_expression"),
    }


def test_a_python_callee_through_a_subscript_or_parentheses_is_chained():
    made = parser_in_process()
    if "python" not in made.get_supported_languages():
        pytest.skip("the tree-sitter grammar for Python cannot be loaded")
    code = "async def f():\n    a()[0].b()\n    (c()).d()\n    (await e()).f()\n    (  # c\n        g()).h()\n"
    calls = {r["function"]: r for r in made.parse_in_process("a.py", code).calls}
    assert calls["a()[0].b"]["callee"] == "[0].b" and calls["(c()).d"]["callee"] == ").d"
    assert calls["(await e()).f"]["callee"] == ").f" and calls["(  # c\n        g()).h"]["callee"] == ").h"


@pytest.mark.parametrize("make", [lambda n: "a()" + "[0].b()" * n + ";\n", lambda n: "(" * n + "a()" + ").b()" * n
                                  + ";\n"], ids=["subscripts", "parentheses"])
def test_the_answer_of_a_wrapped_chain_grows_linearly(parser, make):
    sizes = [_answer_bytes(parser.parse_in_process("a.js", make(n))) for n in (60, 120)]
    assert sizes[1] <= 3 * sizes[0], sizes


# ---------- main's values on the conformance projects and on hard samples (k8l3b-4) ----------

# main's extraction (653fe82e: ts_extract._extract_call and _go_import with ts_visit._visit_declarations), read from
# the same nodes of the same source bytes
_MAIN_CALLEE = {"call": ("identifier", "attribute"), "call_expression": ("identifier", "member_expression")}


def _main_records(made, path, code):
    """(calls, Go imports) as main records them: [(function, line)], [(module, statement, line)]"""
    from headrace.tree_sitter_parser import LANGUAGE_MAP
    language = LANGUAGE_MAP[os.path.splitext(path)[1]]
    source = TreeSitterParser._source_bytes(language, code)
    tree = made._parsers[language].parse(source)
    text = lambda node: source[node.start_byte:node.end_byte].decode("utf-8", "replace")  # noqa: E731
    calls, imports, stack = [], [], [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in _MAIN_CALLEE:
            callee = next((child for child in node.children if child.type in _MAIN_CALLEE[node.type]), None)
            if callee is not None:
                calls.append((text(callee), node.start_point[0] + 1))
        if language == "go" and node.type == "import_declaration":
            specs = [spec for spec in _descendants(node) if spec.type == "import_spec"]
            for spec in specs:
                path_node = spec.child_by_field_name("path")
                if path_node is not None:
                    imports.append((text(path_node).strip().strip('"`'), text(node).strip(), node.start_point[0] + 1))
        stack.extend(node.children)
    return sorted(calls), sorted(imports)


def _descendants(node):
    stack, found = [node], []
    while stack:
        current = stack.pop()
        found.append(current)
        stack.extend(current.named_children)
    return found


def _product_records(made, path, code):
    result = made.parse_in_process(path, code)
    calls = sorted((r["function"], r["line"]) for r in result.calls)
    imports = sorted((r["module"], r["statement"], r["line"]) for r in result.imports) if path.endswith(".go") else []
    return calls, imports, [r for r in result.calls if r.get(OLD_MARK)]


def _conformance_sources():
    """(path, content) of every file of a tree-sitter language the conformance projects write (the str values under
    a str key ending in such an extension, anywhere in the module-level values of tests/conformance)"""
    import importlib
    import pkgutil

    import conformance
    from headrace.tree_sitter_parser import LANGUAGE_MAP
    found, seen = {}, set()

    def walk(value, depth):
        if depth > 6 or id(value) in seen:
            return
        seen.add(id(value))
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(key, str) and isinstance(item, str) and os.path.splitext(key)[1] in LANGUAGE_MAP:
                    found.setdefault((key, item), None)
                walk(item, depth + 1)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item, depth + 1)
    for info in pkgutil.iter_modules(conformance.__path__):
        module = importlib.import_module(f"conformance.{info.name}")
        for value in list(vars(module).values()):
            walk(value, 0)
    return sorted(found)


def test_inside_the_bounds_every_old_value_on_the_conformance_projects_is_main_s(parser):
    """Every call and Go import of every file of the conformance projects: the old keys are main's, no record past a
    bound"""
    languages = set(parser.get_supported_languages())
    from headrace.tree_sitter_parser import LANGUAGE_MAP
    checked = 0
    for path, code in _conformance_sources():
        # the languages whose calls and imports the two extractions read alike (Python, JS/TS, Go)
        language = LANGUAGE_MAP[os.path.splitext(path)[1]]
        if language not in languages or language not in ("python", "javascript", "typescript", "tsx", "go"):
            continue
        calls, imports, marked = _product_records(parser, path, code)
        assert (calls, imports) == _main_records(parser, path, code), path
        assert marked == [], path
        checked += 1
    assert checked > 10, checked


HARD_SAMPLES = [
    ("a.js", "const s = '\u00e4\u20ac';\na.b('\u00fc').c('\u6f22').d();\n"),  # characters of two, three bytes before and inside a chain
    ("a.js", "a.b(1)\r\n  .c(2)\r\n  .d(3);\r\n"),  # CRLF inside a chain
    ("a.js", "a.b(1)\r.c(2);\r"),  # a lone CR inside a chain (handed to the grammar as LF)
    ("a.js", "a.b('\udcff').c();\n"),  # a character that is no valid UTF-8 (a surrogate, encoded as replaced)
    ("a.go", 'package p\n\nimport (\n\t// the first\n\t"a/b" // trailing\n\n\t/* between */ x "c/d"\n)\n'),
]


@pytest.mark.parametrize("path, code", HARD_SAMPLES, ids=["multibyte", "crlf", "lone-cr", "invalid", "go-comments"])
def test_inside_the_bounds_every_old_value_on_hard_samples_is_main_s(parser, path, code):
    if path.endswith(".go"):
        _go(parser)
    calls, imports, marked = _product_records(parser, path, code)
    assert (calls, imports) == _main_records(parser, path, code)
    assert marked == []


def test_the_worker_road_rebuilds_from_the_bytes_the_worker_read(monkeypatch):
    """Through the worker (parse_file), a chain with a lone CR inside: the old text is the one main gives from the
    bytes the grammar read (the lone CR handed over as LF). Kills: the parent rebuilding from content.encode(...)"""
    pytest.importorskip("tree_sitter")
    from headrace.tree_sitter_parser import get_tree_sitter_parser
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)
    parser = get_tree_sitter_parser()
    if "javascript" not in parser.get_supported_languages():
        pytest.skip("the tree-sitter grammar for JavaScript cannot be loaded")
    code = "a.b(1)\r.c(2);\n"
    result = parser.parse_file("a.js", code)
    assert sorted((r["function"], r["line"]) for r in result.calls) == _main_records(parser_in_process(), "a.js",
                                                                                     code)[0]



# ---------- the pairing of old_spans with the records (k8l3c-4) and the worker's road (k8l3c-5, k8l3c-6) ----------

def test_an_answer_whose_places_do_not_pair_with_its_records_is_refused(parser):
    """Fewer or more numbers than the records added first take: the answer is refused on the worker's failure road
    (the regex path), never records without their old key"""
    from headrace.ts_extract import fill_old_texts
    from headrace.ts_languages import TSFileResult
    from headrace.ts_worker import TreeSitterFailure
    code = "a.b(1).c(2).d(3);\n"
    answer = json.loads(json.dumps(parser.parse_in_process("a.js", code).answer()))
    for spans in (answer["old_spans"][:-2], answer["old_spans"] + [0, 1], answer["old_spans"][:-1]):
        back = TSFileResult.from_answer("a.js", dict(answer, old_spans=spans))
        with pytest.raises(TreeSitterFailure) as info:
            fill_old_texts(back, code.encode("utf-8"))
        assert "do not pair" in str(info.value)


def test_a_refused_answer_reaches_parse_file_as_a_failure(parser):
    """Through parse_file, a worker whose answer does not pair: TreeSitterFailure, as for every refusal of the worker"""
    from headrace.ts_worker import TreeSitterFailure
    code = "a.b(1).c(2);\n"
    answer = json.loads(json.dumps(parser.parse_in_process("a.js", code).answer()))

    class Worker:
        def languages(self):  # what parse_file asks of a worker before it sends a file
            return None

        def parse(self, path, content, **_):
            return dict(answer, old_spans=[])
    made = TreeSitterParser()
    made._worker = Worker()
    with pytest.raises(TreeSitterFailure):
        made.parse_file("a.js", code)


def test_two_go_blocks_travel_and_come_back_in_their_order(parser):
    """Two blocks of different texts: each spec gets its own block back (kills: the pairs of the imports read in
    another order)"""
    from headrace.ts_extract import fill_old_texts
    from headrace.ts_languages import TSFileResult
    code = 'package p\n\nimport (\n\t"a"\n\t"b"\n)\n\nimport (\n\t"c"\n\t"d"\n\t"e"\n)\n'
    direct = _go(parser).parse_in_process("a.go", code)
    back = TSFileResult.from_answer("a.go", json.loads(json.dumps(direct.answer())))
    fill_old_texts(back, code.encode("utf-8"))
    assert back.imports == direct.imports and back.imports[0]["statement"] != back.imports[2]["statement"]


def test_the_worker_runs_the_parse_that_gives_no_old_text_back():
    """The worker's script parses with the walk that leaves the old texts' places alone (kills: the worker giving the
    old texts back again, which the answer would hide)"""
    from headrace import ts_worker
    assert "parser._parse_for_answer" in ts_worker.WORKER_SCRIPT
    assert "parser.parse_in_process" not in ts_worker.WORKER_SCRIPT


def test_a_text_the_length_settles_is_not_decoded(parser, small_row, monkeypatch):
    """A chained old text of more than 4K + 4 bytes, and every record after the file's bound is passed, are marked
    without decoding their old text (kills: the shortcut by length removed, or a decode before the bound)"""
    from headrace import ts_extract, ts_worker_io
    decoded = []
    real = ts_extract.source_text
    monkeypatch.setattr(ts_extract, "source_text", lambda source, start, end: decoded.append(end - start)
                        or real(source, start, end))
    code = "f(" + "x" * (5 * SMALL) + ").g();\na.b(1).c();\nd.e(1).h();\n"
    monkeypatch.setattr(ts_worker_io, "answer_limit_bytes", lambda source_bytes: 1)
    parser.parse_in_process("a.js", code)
    long_old = len("f(" + "x" * (5 * SMALL) + ").g")
    assert long_old not in decoded and len("a.b(1).c") not in decoded and len("d.e(1).h") not in decoded
