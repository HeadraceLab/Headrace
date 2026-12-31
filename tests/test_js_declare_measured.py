"""Ruling P1b (row F2 c): main's own rule that `declare function` is a declaration without a body by its text
(`_declared_without_body`, rework RJ6) applies to the declarations a grammar measured as well. A Flow `declare
function` whose return type is an object type over several lines was read as a function whose node ran over the next
function: it got a length, swallowed that function as a nested one, and gave a false "container function" note
(React's flow-typed/environments/node.js: `transcode` inside `declare module 'buffer'`, 32 lines).

Mutant: the rule asked of the unmeasured declarations only again (the tests fail: `f` keeps a length).
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import parse_js_symbols

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
DECLARE = "// @flow\ndeclare function f(): {\n  a: number,\n  b: string,\n};\n\n"
# The fact-finder's c1: a 4-line declare function, then a 3-line function
SHORT = DECLARE + "export function g(x: number): number {\n  return x + 1;\n}\n"
# c3: the same with a 58-line function after it
LONG = (DECLARE + "export function g(x: number): number {\n" + "  x = x + 1;\n" * 56 + "  return x;\n}\n")
# React's flow-typed/environments/node.js, lines 187-212: a declare function over several lines inside declare
# module, then an inexact object type; the grammar measured transcode as a 32-line function
MODULE = ("declare type Node$Buffer = typeof Buffer;\n\ndeclare module 'buffer' {\n  declare var kMaxLength: number;\n"
          "  declare var INSPECT_MAX_BYTES: number;\n  declare function transcode(\n    source: Node$Buffer,\n"
          "    fromEnc: buffer$Encoding,\n    toEnc: buffer$Encoding\n  ): Node$Buffer;\n"
          "  declare var Buffer: Node$Buffer;\n}\n\ntype child_process$execOpts = {\n  cwd?: string,\n  env?: Object,\n"
          "  encoding?: string,\n  shell?: string,\n  timeout?: number,\n  maxBuffer?: number,\n"
          "  killSignal?: string | number,\n  uid?: number,\n  gid?: number,\n  windowsHide?: boolean,\n  ...\n};")


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(rel, code):
    return tree_sitter_parser.declared_function_report(rel, code, parse_js_symbols(code)[0])


@pytest.mark.parametrize("code, length", [(SHORT, 3), (LONG, 59)], ids=["short", "long"])
def test_a_measured_declare_function_gets_no_length(code, length):
    _real_grammars()
    details, reason, unread = _report("src/a.js", code)
    assert ("f", 2) not in details
    assert details[("g", 7)][0] == length
    assert (reason, unread) == (None, 0)


def test_a_declare_function_in_a_declare_module_gets_no_length():
    _real_grammars()
    details, reason, unread = _report("flow-typed/environments/node.js", MODULE)
    assert ("transcode", 6) not in details
    assert (reason, unread) == (None, 0)


def test_no_container_note_on_the_declaration(tmp_path):
    _real_grammars()
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "a.js").write_text(LONG, encoding="utf-8")
    messages = [v.message for v in Headrace(str(root)).check_file("src/a.js").violations if v.type == "size"]
    assert not any("'f'" in message for message in messages)
    assert any(message.startswith("function 'g' exceeds") for message in messages)


# Review case rv1-lens2 r2d: a declare function and the function itself on one line; the measured record is the
# function's, which keeps its length (mutant: any declare occurrence of the name on the line drops it)
SAME_LINE = ("// EXPECT f=5\ndeclare function f(): void; function f() {\n  const c = (x: any);\n"
             "  let d: ?Array<string> = (y: any);\n  return c;\n}\n")


def test_a_function_beside_its_declare_on_one_line_keeps_its_length():
    _real_grammars()
    details, reason, unread = _report("src/a.js", SAME_LINE)
    assert details == {("f", 2): (5, 0, 5)} and (reason, unread) == (None, 0)


# The reviewer's two shapes (rework, lead's ruling 4): the name's other recognized declaration on the line is a real
# function, so the measured record keeps its length (mutant: only `function <name>` occurrences count as real ones)
FILL = "".join(f"  const y{i} = {i};\n" for i in range(1, 61))
DECLARE_AND_ARROW = "declare function f(): void; const f = () => {\n" + FILL + "  return 1;\n};\n"
JSX_TEXT = "export const Foo = () => <p>declare function Foo\n" + "  text\n" * 60 + "</p>;\n"


@pytest.mark.parametrize("rel, code, key, length", [
    ("src/a.js", DECLARE_AND_ARROW, ("f", 1), 63),
    ("src/a.jsx", JSX_TEXT, ("Foo", 1), 62),
], ids=["declare-and-arrow", "jsx-text"])
def test_a_real_function_of_the_name_on_the_line_keeps_its_length(rel, code, key, length):
    _real_grammars()
    details, reason, unread = _report(rel, code)
    assert details[key][0] == length and (reason, unread) == (None, 0)


def test_an_exported_function_beside_its_declare_keeps_its_length():
    """The review's surviving mutant P1b-m1: a function with export (or async) on the declare's line is a real one"""
    _real_grammars()
    code = "declare function f(): void; export function f() {\n" + FILL + "  return 1;\n}\n"
    details, reason, unread = _report("src/a.js", code)
    assert details[("f", 1)][0] == 63 and (reason, unread) == (None, 0)
