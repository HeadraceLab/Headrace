"""Experiment D11.3: a JavaScript file whose functions the JavaScript grammar leaves unmeasured is parsed once more
with the TSX grammar, and the lengths it gives for those (name, line) pairs are used.

Flow signatures the JavaScript grammar cannot read (a union or generic return type, an optional parameter, a
function-typed parameter, a generic function) are read by the TSX grammar, so a `.js`, `.jsx`, `.mjs` or `.cjs` file
with such functions gets their lengths; the "could not read N functions" note of D11.2 counts only what both
grammars left (a syntax error on the declaration line). A file whose functions the JavaScript grammar measures is parsed once,
lengths the JavaScript grammar gives are kept, and TypeScript files are not parsed again.

Mutant: no second parse (the recovery tests fail).
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import ProjectScanner, parse_js_symbols
from headrace.skip_notes import KINDS_NOT_NAMED

MAX_LINES = 50
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         f"size:\n  max_function_lines: {MAX_LINES}\n")
BODY = "  x = x + 1;\n" * 62  # 64-line functions
SHORT = "  return 1;\n"
# A syntax error on the declaration line: neither grammar records the function (rework RJ5: a clean `let` on a line
# of its own is not counted)
BROKEN = "const handler = (value, , other) => {\n" + SHORT + "};\n"
# a JS/TS tree with an error names no kind of function and says so in the same note (the stream js-kinds)
NOTE_1 = ("function length for JavaScript/TypeScript (tree-sitter could not read 1 function of this file: "
          f"{KINDS_NOT_NAMED})")

# Flow signatures the JavaScript grammar leaves unmeasured (verify-B V15), each a 64-line function named long
FLOW_SIGNATURES = {
    "union-return": "export function long(value: number): number | null {\n",
    "generic-return": "export function long(root: FiberRoot): Array<Fiber> {\n",
    "optional-parameter": "function long(value: number, label?: string) {\n",
    "function-typed-parameter": "function long(cb: (x: number) => void) {\n",
    "generic-function": "function long<T>(value: T): T {\n",
}


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _project(tmp_path, files):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _sizes(result):
    return [(v.line, v.message) for v in result.violations if v.type == "size" and v.message.startswith("function ")]


@pytest.mark.parametrize("shape", sorted(FLOW_SIGNATURES))
@pytest.mark.parametrize("suffix", [".js", ".jsx", ".mjs", ".cjs"])
def test_a_flow_signature_is_measured_with_the_tsx_grammar(tmp_path, shape, suffix):
    _real_grammars()
    rel = f"src/flow{suffix}"
    code = FLOW_SIGNATURES[shape] + BODY + "}\n"
    root = _project(tmp_path, {rel: code})
    guard = Headrace(str(root))
    result = guard.check_file(rel)
    assert _sizes(result) == [(1, f"function 'long' exceeds {MAX_LINES} lines (64 lines)")]
    assert not [note for note in result.skipped_checks if "could not read" in note]
    entry = ProjectScanner(root, "javascript", gitignore=None).scan()["files"][0]
    assert entry["function_lines"] == {"long": 64}
    assert "warning" not in entry


def test_the_note_counts_only_what_both_grammars_left(tmp_path):
    _real_grammars()
    code = FLOW_SIGNATURES["union-return"] + BODY + "}\n" + BROKEN
    root = _project(tmp_path, {"src/a.js": code})
    result = Headrace(str(root)).check_file("src/a.js")
    assert NOTE_1 in result.skipped_checks
    assert _sizes(result) == [(1, f"function 'long' exceeds {MAX_LINES} lines (64 lines)")]


class _Counting:
    """Wraps the real parser and records the paths it parses"""

    def __init__(self, parser):
        self.parser, self.parsed = parser, []

    def __getattr__(self, name):
        return getattr(self.parser, name)

    def parse_file(self, file_path, content):
        self.parsed.append(file_path)
        return self.parser.parse_file(file_path, content)


def _report(rel, code):
    counting = _Counting(tree_sitter_parser.get_tree_sitter_parser())
    report = tree_sitter_parser.declared_function_report(rel, code, parse_js_symbols(code)[0], parser=counting)
    return report, counting.parsed


def test_a_file_the_javascript_grammar_measures_is_parsed_once():
    _real_grammars()
    (details, reason, unread), parsed = _report("a.js", "function plain(a) {\n" + SHORT + "}\n")
    assert details == {("plain", 1): (3, 0, 3)} and reason is None and unread == 0
    assert parsed == ["a.js"]


def test_the_second_parse_uses_the_tsx_grammar_and_fills_only_the_missing_functions():
    _real_grammars()
    code = "function plain(a) {\n" + SHORT + "}\n" + FLOW_SIGNATURES["union-return"] + SHORT + "}\n"
    (details, reason, unread), parsed = _report("src/a.js", code)
    assert parsed == ["src/a.js", "src/a.tsx"]
    assert details == {("plain", 1): (3, 0, 3), ("long", 4): (3, 0, 3)} and reason is None and unread == 0


def test_typescript_files_are_not_parsed_again():
    _real_grammars()
    (details, reason, unread), parsed = _report("a.ts", BROKEN)
    assert parsed == ["a.ts"] and reason == tree_sitter_parser.UNREADABLE and unread == 1


def test_a_failed_second_parse_is_a_failure_of_the_file(monkeypatch):
    """When the TSX parse fails in the worker, the file is treated as when its first parse fails (rework RJ2: no
    lengths, the failure's reason, nothing counted; see tests/test_js_tsx_reparse_failure.py)"""
    _real_grammars()
    parser = _Counting(tree_sitter_parser.get_tree_sitter_parser())

    def failing(file_path, content):
        if file_path.endswith(".tsx"):
            raise tree_sitter_parser.TreeSitterFailure(tree_sitter_parser.TIMED_OUT)
        return parser.parser.parse_file(file_path, content)

    monkeypatch.setattr(parser, "parse_file", failing)
    code = "function plain(a) {\n" + SHORT + "}\n" + FLOW_SIGNATURES["union-return"] + SHORT + "}\n"
    details, reason, unread = tree_sitter_parser.declared_function_report("a.js", code, parse_js_symbols(code)[0],
                                                                         parser=parser)
    assert details == {} and reason == tree_sitter_parser.TIMED_OUT and unread == 0
