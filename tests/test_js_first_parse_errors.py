"""Rework RJ, ruling RJ-2 (review 1 of the follow-up round, lens 2, L2-2; option b of the rework's facts): for a
JavaScript file, when the first (JavaScript grammar) parse's node for a function holds errors that RJ7's rule does not
accept (HAS_ERROR), the second (TSX) parse is asked; a length the second parse gives by its own rule is used;
otherwise the first parse's length stays, as on main.

Before, the first parse's length of such a node was used unchecked, and error recovery can run the node far past the
function's end (on React, updateHostRoot measured at 2,679 lines, 118 in the source). TypeScript files are parsed once
and keep their lengths.

Mutant: the second parse is not asked for these functions (the first parse's length wins again): RUNAWAY fails.

Ruling RJ-6 (review round 2, lens B, B-1): among several first-parse records of one name and declaration line, the
choice is main's (the longest); RJ-2 applies to that chosen record only. Mutant: the record without errors is chosen
first (the nested function of the same name wins): SAME_NAME_NESTED fails.

Ruling RJ-7 (recheck of RJ-6, B-5): the same in the second parse as RJ-2 asks it: the longest TSX record of the name
and line is taken, whether or not it holds errors, and its length is used only when that record passes the second
parse's own rule; otherwise the first parse's length stays. Mutant: the TSX records with errors dropped before the
choice (the nested function wins again): BOTH_ERR_NESTED fails.

Ruling RJ-8: a second-parse record stands for the same function as the first-parse record only when it starts at the
same place, the same line and the same column (START_COLUMN); RJ-2 uses a second-parse length only from such a
record, otherwise the first parse's length stays. Mutant: the column not compared: the stubbed case where the second
parse yields only the nested record fails.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.ts_languages import HAS_ERROR, START_COLUMN, TSFileResult
from headrace.scanner import parse_js_symbols

# Reduced from React's evalInInspectedWindow.js (identifiers renamed); valid for the TSX grammar. The JavaScript
# grammar reads the Flow signature with errors and runs `fallback` to line 35; it ends on line 23
RUNAWAY = """function fallback(
  callback: (value: any, info: ?Info) => void,
) {
  if (!scripts[id]) {
  }
  const code = scripts[id].code.apply(null, args);
  runtime.send({
    payload: {
    },
    if (callback) {
      callback(null, {
      });
    }
  }, TIMEOUT);
  callbacks.set(rid, ({result, error}) => {
    if (callback) {
      if (error) {
        callback(null, {
        });
      }
    }
  });
}
export function evaluate(
  id: Ids,
  args: any[],
  callback: (value: any, info: ?Info) => void,
) {
  if (!scripts[id]) {
  }
  inspected.eval(code, (result, info) => {
    if (!info) {
    }
  });
}
runtime.listen(({payload, source}) => {
  if (source === 'background') {
    switch (payload?.type) {
      case 'response': {
      }
    }
  }
});
"""
# Flow's `::` after a cast on two lines: both grammars' nodes hold errors on two lines (the TSX parse refuses its
# length); the first parse's length stays, as on main
BOTH_REFUSE = ("function f(w) {\n  const a = (w: any)::x;\n  const b = (w: any)::y;\n  return w;\n}\n"
               "function g() {\n  return 1;\n}\n")
# Lens B's s04.js: a function of the same name nested on the outer function's declaration line; the outer node holds
# Flow errors on two lines. Main's choice, the longest record, is the outer f: 5 lines (the nested one has 1)
SAME_NAME_NESTED = ("function f() { function f() { return 1; }\n  const a: number = 1;\n  const b: string = 'x';\n"
                    "  return f() + a;\n}\n")

# Lens B's n05.js: the outer f's node holds errors in both grammars (Flow variance marks on two lines), a same-named
# function is nested on its declaration line: the longest TSX record (the outer f) fails the rule, so the first
# parse's length, 5, stays (main's)
BOTH_ERR_NESTED = ("function f() { function f() { return 1; }\n  const o: {+a: number} = {a: 1};\n"
                   "  const q: {-b: string} = {b: ''};\n  return f() + o.a;\n}\n")
# A neighbour: the JavaScript grammar ends the outer f early with errors (4 lines); the longest TSX record is the outer
# f without errors, 6 lines (right), which passes the rule
TSX_LONGEST_PASSES = ("function f() { function f() { return 1; }\n  const k = ((): ((id: string) => number) => {\n"
                      "    return (id: string): number => 0;\n  })();\n  return f();\n}\n")


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(code, name="a.js"):
    return tree_sitter_parser.declared_function_report(name, code, parse_js_symbols(code)[0])


def test_the_second_parse_replaces_a_runaway_first_parse_length():
    _real_grammars()
    details, reason, unread = _report(RUNAWAY)
    assert details == {("fallback", 1): (23, 0, 23), ("evaluate", 24): (12, 0, 12)}
    assert reason is None and unread == 0


def test_the_first_parse_length_stays_when_the_second_parse_refuses():
    _real_grammars()
    details, reason, unread = _report(BOTH_REFUSE)
    assert details == {("f", 1): (5, 0, 5), ("g", 6): (3, 0, 3)} and reason is None and unread == 0


@pytest.mark.parametrize("name", ["a.ts", "a.tsx"])
def test_a_typescript_file_keeps_its_one_parse(name):
    """TypeScript files are parsed once: a node with errors keeps its length (BOTH_REFUSE), and a .ts file of RUNAWAY
    is read by its own grammar"""
    _real_grammars()
    details, _, _ = _report(BOTH_REFUSE, name)
    assert details[("f", 1)] == (5, 0, 5)
    details, _, _ = _report(RUNAWAY, name)
    assert details[("fallback", 1)] == (23, 0, 23)


@pytest.mark.parametrize("name", ["a.js", "a.jsx", "a.mjs", "a.cjs"])
def test_a_same_named_nested_function_does_not_take_the_outer_length(name):
    _real_grammars()
    details, reason, unread = _report(SAME_NAME_NESTED, name)
    assert details == {("f", 1): (5, 1, 4)} and reason is None and unread == 0


# Review round 2, lens B, B-2: an input that reaches `bodiless |= tsx_bodiless - set(fallback)`. The JavaScript grammar
# reads Flow's `declare function f(): {...};` with errors and runs it on (a HAS_ERROR record); the TSX grammar reads it
# as a declaration without a body. f must not count twice: counted twice, it would hide `ta`, which neither grammar
# reads, from the "could not read" count. Mutant: the TSX bodiless reading taken whole (`bodiless |= tsx_bodiless`): the
# count drops to 0. Since ruling P1b, f, a declare function by its text, has no length either (it ran over g)
DECLARE_RUNS_ON = ("declare function f(): {\n  a: number,\n  b: string,\n};\nfunction g() {\n  return 1;\n}\n"
                   "export function ta(a: number): number | string {\n  const y = <any>a;\n  return y;\n}\n")


def test_a_kept_first_parse_length_is_not_also_bodiless():
    _real_grammars()
    details, reason, unread = _report(DECLARE_RUNS_ON)
    assert details == {("g", 5): (3, 0, 3)}
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


# The same without `declare` (a signature without a body, which the TSX grammar reads as bodiless and no text rule
# names): f keeps the first parse's length, so it must not count as bodiless as well (the B-2 mutant: the count drops to
# 0)
SIGNATURE_RUNS_ON = DECLARE_RUNS_ON.replace("declare function", "function", 1)


def test_a_kept_first_parse_length_of_a_signature_is_not_also_bodiless():
    _real_grammars()
    details, reason, unread = _report(SIGNATURE_RUNS_ON)
    assert details == {("f", 1): (11, 1, 8), ("g", 5): (3, 0, 3)}
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


@pytest.mark.parametrize("name", ["a.js", "a.jsx", "a.mjs", "a.cjs"])
@pytest.mark.parametrize("code, expected", [
    (BOTH_ERR_NESTED, (5, 1, 4)),
    (TSX_LONGEST_PASSES, (6, 1, 5)),
], ids=["longest-tsx-record-refused", "longest-tsx-record-accepted"])
def test_the_second_parse_judges_its_longest_record_of_the_name_and_line(name, code, expected):
    _real_grammars()
    details, reason, unread = _report(code, name)
    assert details == {("f", 1): expected} and reason is None and unread == 0



class _StubParser:
    """Two parses given as records: the JavaScript grammar's and the TSX grammar's"""

    def __init__(self, first, second):
        self.results = {".js": first, ".tsx": second}

    def supports_file(self, file_path):
        return True

    def parse_file(self, file_path, content):
        suffix = "." + file_path.rsplit(".", 1)[-1]
        language = "javascript" if suffix == ".js" else "tsx"
        return TSFileResult(path=file_path, language=language, functions=[dict(r) for r in self.results[suffix]])


def _record(length, column, error=False):
    record = {"name": "f", "type": "function", "line": 1, "end_line": length, "length": length,
              "nested_functions": 0, "own_lines": length, START_COLUMN: column}
    if error:
        record[HAS_ERROR] = True
    return record


@pytest.mark.parametrize("second, expected", [
    ([_record(1, 15)], 5),
    ([_record(1, 15), _record(4, 0)], 4),
    ([_record(1, 15), _record(4, 0, error=True)], 5),
    ([], 5),
], ids=["only-the-nested-record", "the-outer-record-clean", "the-outer-record-refused", "no-record"])
def test_a_second_parse_length_comes_only_from_a_record_that_starts_where_the_first_parse_one_does(second, expected):
    """The path no source of the rework reached (RJ-7's report): the second parse yields no record for the outer f,
    only the nested one, which starts on the same line at another column; the first parse's length stays"""
    code = "function f() { function f() { return 1; }\n  a;\n  b;\n  return f();\n}\n"
    parser = _StubParser([_record(5, 0, error=True), _record(1, 15)], second)
    details, reason, unread = tree_sitter_parser.declared_function_report("a.js", code, [("f", 1)], parser=parser)
    assert details[("f", 1)][0] == expected and reason is None and unread == 0
