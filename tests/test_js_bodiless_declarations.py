"""A JS/TS declaration without a body has no length to measure (ruling D11.4).

A TypeScript overload signature (`export function f(a: string): void;`), `declare function`, the declarations of a
`.d.ts` file and Flow's `declare function` in a `.js` file are read by the grammar as signatures. They are not
counted in the "could not read N functions" note, and keep the unknown length (0 in the scan entry, `null` in
`scan_project`), never a made-up one: the TSX parse of experiment D11.3 used to give a Flow `declare function` the
2 lines of its error recovery.

Mutant: no declaration taken as bodiless (_bodiless returns an empty set): every test fails.
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import ProjectScanner, parse_js_symbols
from headrace.skip_notes import KINDS_NOT_NAMED

MAX_LINES = 50
RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         f"size:\n  max_function_lines: {MAX_LINES}\n")
BODY = "  x = x + 1;\n" * 62  # a 64-line implementation
OVERLOADS = ("export function f(a: string): string;\nexport function f(a: number): number;\n"
             "export function f(a: any): any {\n" + BODY + "}\n")
DTS = ("export function k(x: number): string;\nfunction m(\n  x: number,\n): void;\n"
       "declare function g(): void;\nexport declare function h(\n  y: string,\n): number;\n")
FLOW_DECLARE = ("declare function createContext(\n  sandbox?: interface {[key: string]: any},\n  options?: X\n): Y;\n"
                "export declare function now(): number;\n"
                "function ok() {\n  return 1;\n}\n")
TS_DECLARE = "declare function g(x: number): string;\nexport function real(a: number) {\n  return a;\n}\n"
# A syntax error on the declaration line: no grammar records the function, which counts as unread (rework RJ5)
BROKEN = "const handler = (value, , other) => {\n  return 1;\n};\n"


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


def _entry(root, rel):
    language = "javascript" if rel.endswith(".js") else "typescript"
    return {e["path"]: e for e in ProjectScanner(root, language, gitignore=None).scan()["files"]}[rel]


def _unread_notes(guard, rel, code):
    notes = guard.check_file(rel).skipped_checks + guard.skipped_checks(rel, code)
    return [note for note in notes if "could not read" in note and note.startswith("function length for ")]


def test_an_overload_set_gets_no_note_and_its_implementation_is_measured(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"src/f.ts": OVERLOADS})
    guard = Headrace(str(root))
    assert _unread_notes(guard, "src/f.ts", OVERLOADS) == []
    sizes = [(v.line, v.message) for v in guard.check_file("src/f.ts").violations if v.type == "size"]
    assert sizes == [(3, f"function 'f' exceeds {MAX_LINES} lines (64 lines)")]
    entry = _entry(root, "src/f.ts")
    assert entry["function_lines"] == {"f": 64} and "warning" not in entry


def test_a_declaration_file_gets_no_note_and_no_length(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"src/types.d.ts": DTS})
    guard = Headrace(str(root))
    assert _unread_notes(guard, "src/types.d.ts", DTS) == []
    entry = _entry(root, "src/types.d.ts")
    assert entry["function_lines"] == {"k": 0, "m": 0, "g": 0, "h": 0} and "warning" not in entry


@pytest.mark.parametrize("rel, code, measured", [
    pytest.param("src/context.js", FLOW_DECLARE, {"ok": 3}, id="flow-declare-js"),
    pytest.param("src/decl.ts", TS_DECLARE, {"real": 3}, id="ts-declare"),
])
def test_a_declare_function_gets_no_made_up_length_and_a_flow_file_names_no_kind(tmp_path, rel, code, measured):
    _real_grammars()
    root = _project(tmp_path, {rel: code})
    guard = Headrace(str(root))
    # the Flow-only declare is an error to both grammars: its tree names no kind and says so (the stream js-kinds),
    # and the note gives no made-up count of functions
    assert _unread_notes(guard, rel, code) == ([] if rel.endswith(".ts") else [
        f"function length for JavaScript/TypeScript (tree-sitter could not read all of this file: {KINDS_NOT_NAMED})"]
        * 2)
    entry = _entry(root, rel)
    lengths = entry["function_lines"]
    assert {name: lines for name, lines in lengths.items() if name in measured} == measured
    assert all(lines == 0 for name, lines in lengths.items() if name not in measured)
    assert "warning" not in entry


def test_only_functions_with_a_body_are_counted_beside_signatures(tmp_path):
    _real_grammars()
    code = OVERLOADS + BROKEN
    root = _project(tmp_path, {"src/both.ts": code})
    assert _unread_notes(Headrace(str(root)), "src/both.ts", code) == [
        "function length for JavaScript/TypeScript (tree-sitter could not read 1 function of this file: "
        f"{KINDS_NOT_NAMED})"] * 2


def test_the_report_leaves_bodiless_declarations_out_of_details_and_count():
    _real_grammars()
    for rel, code in (("a.ts", OVERLOADS), ("a.d.ts", DTS), ("a.js", FLOW_DECLARE)):
        declared = parse_js_symbols(code)[0]
        details, reason, unread = tree_sitter_parser.declared_function_report(rel, code, declared)
        assert reason is None and unread == 0, rel
        assert all(length > 2 or name != "createContext" for (name, _), (length, *_) in details.items())
    details, _, _ = tree_sitter_parser.declared_function_report("a.js", FLOW_DECLARE,
                                                                parse_js_symbols(FLOW_DECLARE)[0])
    assert set(details) == {("ok", 6)}
