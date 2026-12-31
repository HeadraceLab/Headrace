"""Rework RJ6 (review finding L6-F2): `declare function` is a declaration without a body by its text: the keyword
`declare` before `function` in the same statement (`declare function`, `export declare function`, Flow's `declare
export function`). It is not counted in the "could not read N functions" note and has no length, also inside a
`declare module` block the grammars cannot read (React's flow-typed/environments/node.js: the `declare function`
signatures of `declare module 'readline'`, after a Flow function type with a maybe type `?Error`, a `declare class`
with Flow's `@@asyncIterator()` member and inexact object types, which keep the TSX grammar from reading the module as
an ambient declaration).

Mutant: the text is never read for `declare` (the note tests fail).
"""
import pytest

from headrace import tree_sitter_parser
from headrace.scanner import ProjectScanner, parse_js_symbols
from _timing import fastest as _fastest

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
# Shortened from React's flow-typed/environments/node.js (lines 2445-2515)
READLINE = (
    "type readline$InterfaceCompleter = (\n  line: string\n) =>\n  | [Array<string>, string]\n  | ((\n"
    "      line: string,\n      ((err: ?Error, data: [Array<string>, string]) => void)\n    ) => void);\n\n"
    "declare class readline$Interface extends events$EventEmitter {\n"
    "  close(): void;\n"
    "  write(\n    val: string | void | null,\n    key?: {\n      name: string,\n      ...\n    }\n  ): void;\n"
    "  @@asyncIterator(): AsyncIterator<string>;\n"
    "}\n\n"
    "declare module 'readline' {\n"
    "  declare var Interface: typeof readline$Interface;\n"
    "  declare function clearLine(\n    stream: stream$Stream,\n    dir: -1 | 1 | 0,\n    callback?: () => void\n"
    "  ): void;\n"
    "  declare function createInterface(opts: {\n    input: stream$Readable,\n    terminal?: boolean,\n    ...\n"
    "  }): readline$Interface;\n"
    "  declare export function emitKeypressEvents(\n    stream: stream$Stream,\n  ): void;\n"
    "}\n"
)
NAMES = {"clearLine", "createInterface", "emitKeypressEvents"}
# A real function no grammar reads (a syntax error on its declaration line) beside them is still counted
BROKEN = "const handler = (value, , other) => {\n  return 1;\n};\n"


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(rel, code):
    declared = parse_js_symbols(code)[0]
    return declared, tree_sitter_parser.declared_function_report(rel, code, declared)


@pytest.mark.parametrize("rel", ["flow-typed/environments/node.js", "types/node.ts"])
def test_declare_functions_in_an_unreadable_module_are_not_counted(rel):
    _real_grammars()
    declared, (details, reason, unread) = _report(rel, READLINE)
    assert NAMES <= {name for name, _ in declared}
    assert not NAMES & {name for name, _ in details}
    assert reason is None and unread == 0


def test_a_real_unread_function_beside_them_is_counted():
    _real_grammars()
    _, (details, reason, unread) = _report("a.js", READLINE + BROKEN)
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


# A function with a body that no grammar reads (lens B's b0.js of review round 2: Flow types and a `<any>` cast)
UNREAD_FUNCTION = "export function a(x: number): number | string {\n  const y = <any>x;\n  return y;\n}\nfoo(1);\nfoo(2);\n"


@pytest.mark.parametrize("code", [
    "// @flow\ndeclare;\n" + UNREAD_FUNCTION,
    "// @flow\nconst declare = 1; " + UNREAD_FUNCTION,
    "// @flow\n// declare\n" + UNREAD_FUNCTION,
    "// @flow\nfoo(declare); " + UNREAD_FUNCTION,
], ids=["statement-before", "identifier-before", "comment-before", "call-before"])
def test_declare_outside_the_statement_changes_nothing(code):
    """A `function name` declaration, the shape the text rule reads, after a `declare` of another statement or of a
    comment (rework RF7, review round 2 B-6). Mutant: `declare` anywhere in the 200 characters before the function
    read as the modifier"""
    _real_grammars()
    _, (details, reason, unread) = _report("a.js", code)
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


# Review round 2 B-3 (lens B's b1.js and b2.js)
FLOW_BODY = UNREAD_FUNCTION


@pytest.mark.parametrize("code", [
    "// @flow\nconst declare = 1;\nfoo(declare)\ndeclare\n" + FLOW_BODY,
    "// @flow\nlet x = declare\n" + FLOW_BODY.replace("export function", "async function"),
    "// @flow\nlet x = declare /* a comment\n */ " + FLOW_BODY,
], ids=["declare-ends-the-line-before", "declare-ends-a-statement-before-async", "line-break-in-a-comment"])
def test_declare_with_a_line_break_before_the_function_is_no_modifier(code):
    """Rework RF5: `declare` followed by a line break ends its statement (automatic semicolon insertion), so the
    function after it keeps its body and is counted. Mutant: the line break allowed after declare (e62d1e7a)"""
    _real_grammars()
    declared, (details, reason, unread) = _report("b.js", code)
    assert ("a", code.count("\n", 0, code.index("function a"))) in {(n, line - 1) for n, line in declared}
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


def test_a_line_break_after_export_keeps_the_declaration_without_a_body():
    """`export` may end a line inside the modifier words (Flow's `declare export` with `function` on the next line):
    the declaration stays without a body. Mutant: no line break allowed after export"""
    _real_grammars()
    code = READLINE.replace("  declare export function emitKeypressEvents(",
                            "  declare export\n  function emitKeypressEvents(")
    declared, (details, reason, unread) = _report("flow-typed/environments/node.js", code)
    assert NAMES <= {name for name, _ in declared}
    assert reason is None and unread == 0


def test_the_scan_entry_has_no_warning_and_no_length(tmp_path):
    _real_grammars()
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "node.js").write_text(READLINE, encoding="utf-8")
    entry = ProjectScanner(root, "javascript", gitignore=None).scan()["files"][0]
    assert "warning" not in entry
    assert all(entry["function_lines"][name] == 0 for name in NAMES)


def test_reading_the_text_is_linear_in_the_declarations_of_one_line():
    """Thousands of declarations on one (minified) line: one pass over the line, not one per declaration (the fastest
    of five runs, four times the input in at most 8 times the time, the baseline counted as at least 100 ms)"""
    from headrace.ts_report import _declared_without_body

    def run(count):
        line = "".join(f"declare function f{k}(a: number): void; " for k in range(count))
        missing = {(f"f{k}", 1) for k in range(count)}
        assert len(_declared_without_body(line + "\n", missing)) == count
    small = _fastest(lambda: run(5000))
    large = _fastest(lambda: run(20000))
    assert large <= 8 * max(small, 0.1)
