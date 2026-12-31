"""Rework RJ, ruling RJ-1 (review 1 of the follow-up round, lens 2): ruling J1 is withdrawn. A length from the second
(TSX) parse of a JavaScript file whose function node holds errors on more than one line is refused again, as on main
(RJ1, RJ7): the function is counted in the "could not read" note instead.

J1 accepted such a length when the node ended on the line of the } that pairs with its body's {, the pair counted on
the masked source. The lens showed that the premise does not hold: where mask_js meets JSX text (an apostrophe,
`http://`, `/*`) or `{} / f(...)` it pairs the braces otherwise than JavaScript does, and together with a TSX misparse
(Flow's `match` statement) J1 accepted wrong lengths for valid code (12 for a 15-line function, 12 for a 69-line one)
and, on code broken inside the function, a length past JavaScript's own pairing (12 where it gives 8). A wrong number
is worse than no number. The cases below are the lens's (cases/m03, m05, m07, m08, m09, m11, b03, b04).

Mutant: J1's rule again (errors on any lines when the node ends on the paired brace): every case gets a length.
"""
import pytest

from headrace import tree_sitter_parser
from headrace.scanner import parse_js_symbols

# React's getDispatcherRef signature (a variance mark and `...` on two lines), then Flow's `match` statement
SIGNATURE = "// @flow\nexport function f(renderer: {\n  +current?: X | Y,\n  ...\n}): void | Z {\n  match (renderer) {\n"
TAIL = "  return null;\n}\nfunction g() {\n  return 1;\n}\n"
# Valid Flow+JSX: each arm hides one { from mask_js; the TSX parse ends f at the match's }. True length of f: 15
APOSTROPHE = SIGNATURE + ("    1 => {\n      return <p>Don't {x && (\n        <b>{x}</b>\n      )}</p>;\n    }\n"
                          "    _ => {}\n  }\n") + TAIL
URL_IN_TEXT = SIGNATURE + ("    1 => {\n      const el = <a href=\"x\">see http://x.org {cond && (\n        <b>{x}</b>\n"
                           "      )}</a>;\n    }\n    _ => {}\n  }\n") + TAIL
COMMENT_IN_TEXT = SIGNATURE + ("    1 => {\n      const el = <p>a /* b</p>; if (x) {\n        y(); /* c */\n      }\n"
                               "    }\n    _ => {}\n  }\n") + TAIL
DIVIDED_OBJECT = SIGNATURE + ("    1 => {\n      const s = {} / f(() => { return 1 / 2;\n        b();\n      });\n"
                              "    }\n    _ => {}\n  }\n") + TAIL
IT_IS = SIGNATURE + ("    1 => {\n      const el = <p>It's {a}</p>; if (x) {\n        b();\n      }\n    }\n"
                     "    _ => {}\n  }\n") + TAIL
# m11: APOSTROPHE's f with 55 more statements, true length 69 (J1 gave 12: no size finding, no note)
LONG = (SIGNATURE + "    1 => {\n      return <p>Don't {x && (\n        <b>{x}</b>\n      )}</p>;\n    }\n"
        "    _ => {}\n  }\n" + "".join(f"  step{i}(renderer);\n" for i in range(55)) + TAIL)
# Broken inside the function (the TS cast `<any>o`): JavaScript's own pairing gives r 8 lines, J1 gave 12
BROKEN = ("// @flow\nexport function r(o: {\n  +a: number,\n  ...\n}): number | string {\n  const y = <any>o;\n"
          "  return <div>{x && <p>It's</p>}</div>;\n}\nfunction g() {\n  return <p>Don't {x && (\n    <b />\n"
          "  )}</p>;\n}\n")
BROKEN_SAME_LINE = BROKEN[:-3] + " }\n"


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _report(code):
    return tree_sitter_parser.declared_function_report("a.js", code, parse_js_symbols(code)[0])


@pytest.mark.parametrize("code, key", [
    (APOSTROPHE, ("f", 2)),
    (URL_IN_TEXT, ("f", 2)),
    (COMMENT_IN_TEXT, ("f", 2)),
    (DIVIDED_OBJECT, ("f", 2)),
    (IT_IS, ("f", 2)),
    (LONG, ("f", 2)),
    (BROKEN, ("r", 2)),
    (BROKEN_SAME_LINE, ("r", 2)),
], ids=["m03-apostrophe-in-jsx-text", "m05-url-in-jsx-text", "m07-comment-opener-in-jsx-text",
        "m08-object-divided", "m09-it-is", "m11-69-lines", "b04-broken-inside", "b03-broken-closing-on-one-line"])
def test_errors_on_several_lines_refuse_the_second_parse_length(code, key):
    _real_grammars()
    details, reason, unread = _report(code)
    assert key not in details
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1
    # the clean function after it keeps its length
    assert [name for name, _ in details] == ["g"]
