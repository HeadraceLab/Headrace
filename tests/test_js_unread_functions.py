"""JS/TS functions the rules list but tree-sitter gives no length for are counted and named (ruling D11.2).

With the tree-sitter extra, a JS/TS function gets a length only when the grammar records it on the line the rules
found it on. A Flow signature the JavaScript grammar cannot read (a union return type, `(): number | null`) or a
`let` on a line of its own (read as an identifier) used to leave the function unmeasured with no word about it; the
file's `skipped_checks` now says "function length for JavaScript/TypeScript (tree-sitter could not read N functions
of this file)", the sentence the other languages have, and its scan entry carries the warning of the other
languages. A file whose functions are all measured gets no note. Rework RJ5: only a function whose declaration line
lies in or touches an error or missing node is counted; the `let` on a line of its own leaves a clean tree and is not
counted (tests/test_js_unread_clean_tree.py), so the examples here have a syntax error in the parameter list.

Mutant: JavaScript and TypeScript left out of the languages whose unread functions are counted (the note and the
warning tests fail).
"""
import pytest

from headrace import Headrace, scanning, tree_sitter_parser
from headrace.scanner import ProjectScanner
from headrace.skip_notes import KINDS_NOT_NAMED

MAX_LINES = 50
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         f"size:\n  max_function_lines: {MAX_LINES}\n")
BODY = "  x = x + 1;\n" * 62  # a 64-line function: the declaration line, 62 body lines, and the closing line
SHORT = "  return 1;\n"
FLOW_UNION = "export function longUnion(value: number): number | null {\n" + BODY + "}\n"
# A syntax error in the parameter list on the declaration line: no grammar records the function (rework RJ5: a
# function counts as unread only on a line with an error or missing node; the clean `let` alone is not counted)
BROKEN = "const handler = (value, , other) => {\n" + SHORT + "};\n"
MEASURED = "export function measured(value) {\n" + BODY + "}\n"


def _note(count):
    noun = "function" if count == 1 else "functions"
    # a JS/TS tree with an error names no kind of function and says so in the same note (the stream js-kinds)
    return (f"function length for JavaScript/TypeScript (tree-sitter could not read {count} {noun} of this file: "
            f"{KINDS_NOT_NAMED})")


def _warning(count):
    if count == 1:
        return ("tree-sitter could not read 1 function of this file; it is not measured (a name shared with a "
                "measured function keeps that function's length in function_lines)")
    return (f"tree-sitter could not read {count} functions of this file; they are not measured (a name shared with "
            "a measured function keeps that function's length in function_lines)")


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
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _entry(root, rel, language="javascript"):
    return {entry["path"]: entry for entry in ProjectScanner(root, language, gitignore=None).scan()["files"]}[rel]


CASES = [
    pytest.param("src/broken.js", BROKEN + MEASURED, 1, id="broken-parameters-js"),
    pytest.param("src/broken.ts", BROKEN + BROKEN.replace("handler", "second") + MEASURED, 2,
                 id="two-broken-parameter-lists-ts"),
    pytest.param("src/broken.tsx", BROKEN + MEASURED, 1, id="broken-parameters-tsx"),
]


@pytest.mark.parametrize("rel, code, unread", CASES)
def test_unmeasured_functions_are_named_in_skipped_checks(tmp_path, rel, code, unread):
    _real_grammars()
    root = _project(tmp_path, {rel: code})
    guard = Headrace(str(root))
    result = guard.check_file(rel)
    assert _note(unread) in result.skipped_checks
    assert _note(unread) in guard.skipped_checks(rel, code)
    # the measured function is still measured and checked
    assert [(v.line, v.message) for v in result.violations if v.type == "size" and "measured" in v.message] == [
        (code.count("\n") - BODY.count("\n") - 1, f"function 'measured' exceeds {MAX_LINES} lines (64 lines)")]


@pytest.mark.parametrize("rel, code, unread", CASES)
def test_the_scan_entry_carries_the_warning(tmp_path, rel, code, unread):
    _real_grammars()
    root = _project(tmp_path, {rel: code})
    language = "javascript" if rel.endswith(".js") else "typescript"
    entry = _entry(root, rel, language)
    assert entry.get("warning") == _warning(unread)
    assert entry["function_lines"]["measured"] == 64
    # scan_project's warnings list it as "<path>: <warning>"
    project_map = scanning.ProjectScanning(root, language, gitignore=None).project_map
    assert f"{rel}: {_warning(unread)}" in project_map["warnings"]


def test_the_note_is_counted_for_a_new_file_as_well(tmp_path):
    """check_new_code (pre_flight_check) reads the same note for content at a new path"""
    _real_grammars()
    root = _project(tmp_path, {})
    result = Headrace(str(root)).check_new_code("src/new.js", BROKEN)
    assert _note(1) in result.skipped_checks


@pytest.mark.parametrize("rel, code", [
    pytest.param("src/plain.js", MEASURED + "const arrow = (a) => {\n" + SHORT + "};\n", id="plain-js"),
    pytest.param("src/flow_measured.js",
                 "export function typed(value: number, label: ?string): number {\n" + SHORT + "}\n", id="flow-read"),
    pytest.param("src/typed.ts", "export function wrap<F extends (...args: any[]) => any>(fn: F): F {\n" + SHORT
                 + "}\nlet\n  handler = 1;\n", id="ts-generic-arrow"),
    pytest.param("src/empty.js", "export const value = 1;\n", id="no-function"),
    # experiment D11.3: the TSX grammar measures the Flow signature the JavaScript grammar cannot read
    pytest.param("src/flow_union.js", FLOW_UNION, id="flow-union-read-by-tsx"),
])
def test_a_file_whose_functions_are_all_measured_gets_no_note(tmp_path, rel, code):
    _real_grammars()
    root = _project(tmp_path, {rel: code})
    guard = Headrace(str(root))
    notes = guard.check_file(rel).skipped_checks + guard.skipped_checks(rel, code)
    assert not [note for note in notes if "could not read" in note]
    language = "javascript" if rel.endswith(".js") else "typescript"
    assert "warning" not in _entry(root, rel, language)


def test_javascript_and_typescript_count_unread_functions():
    assert tree_sitter_parser.counts_unread_functions("javascript")
    assert tree_sitter_parser.counts_unread_functions("typescript")
    assert not tree_sitter_parser.counts_unread_functions("python")
    assert tree_sitter_parser.counts_unread_functions("java")  # the designer's rule 3 (stream tail-4)
    assert tree_sitter_parser.counts_unread_functions("go")
