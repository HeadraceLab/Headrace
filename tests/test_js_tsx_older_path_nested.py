"""Ruling P1a (row F2 b): on the older path of the second (TSX) parse of a JavaScript file (a declaration the first
parse left without a record), the longest TSX record of the name and line is chosen whatever its errors, and its
length is used only when that record holds none that RJ7's rule refuses (RJ-7's principle). Before, the records with
errors were dropped before the longest was taken, so a function nested on the declaration line under the same name
gave its own length to the outer one: a 62-line function read 1 line, with no size warning and no note.

Mutant: the records with errors dropped before the choice again (the tests fail: the length is 1).
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import parse_js_symbols
from headrace.skip_notes import KINDS_NOT_NAMED

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
# a JS/TS tree with an error names no kind of function and says so in the same note (the stream js-kinds)
NOTE_1 = ("function length for JavaScript/TypeScript (tree-sitter could not read 1 function of this file: "
          f"{KINDS_NOT_NAMED})")
HEAD = ("function f<T>(x: T): T { function f<U>(y: U): U { return y; }\n"
        "  const o: {+a: number} = {a: 1};\n  const q: {-b: string} = {b: ''};\n")
# The fact-finder's b4: a 5-line function f, a function f nested on its declaration line, Flow variance marks
SHORT = HEAD + "  return f(x);\n}\n"
# b6: the same shape at 62 lines
LONG = HEAD + "".join(f"  const v{i} = {i};\n" for i in range(1, 59)) + "  return f(x);\n}\n"
EXTENSIONS = [".js", ".jsx", ".mjs", ".cjs"]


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


@pytest.mark.parametrize("extension", EXTENSIONS)
@pytest.mark.parametrize("code", [SHORT, LONG], ids=["5-lines", "62-lines"])
def test_the_nested_same_named_function_does_not_give_its_length(code, extension):
    _real_grammars()
    details, reason, unread = _report("src/a" + extension, code)
    assert ("f", 1) not in details
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


@pytest.mark.parametrize("extension", EXTENSIONS)
def test_the_long_function_gets_the_could_not_read_note(tmp_path, extension):
    _real_grammars()
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / ("a" + extension)).write_text(LONG, encoding="utf-8")
    result = Headrace(str(root)).check_file("src/a" + extension)
    assert NOTE_1 in result.skipped_checks
