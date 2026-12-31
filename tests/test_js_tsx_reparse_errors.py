"""Rework RJ1 (review finding L4-3): a length from the second (TSX) parse of a JavaScript file is used only when the
function's node in the TSX tree holds no error or missing node; otherwise the function stays unmeasured and counts in
the "could not read N functions" note.

The reviewer's reproduction: a Flow function with a union return type (the JavaScript grammar cannot read it) holds
an angle-bracket type assertion (`<any>a`, an unclosed JSX element in a .js file); the TSX grammar's error recovery
runs the function's node to the end of the file, which gave the 4-line function a length of 65 lines and a size
warning.

Mutant: the TSX records are used whatever their nodes hold (the error tests fail).
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import ProjectScanner, parse_js_symbols
from headrace.skip_notes import KINDS_NOT_NAMED

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
# a JS/TS tree with an error names no kind of function and says so in the same note (the stream js-kinds)
NOTE_1 = ("function length for JavaScript/TypeScript (tree-sitter could not read 1 function of this file: "
          f"{KINDS_NOT_NAMED})")
FILLER = "".join(f"foo({i});\n" for i in range(60))
# The reviewer's syn4.js: a 4-line Flow function with a syntax error, then 60 plain statements (66 lines)
SYN4 = ("// @flow\nexport function ta(a: number): number | string {\n  const y = <any>a;\n  return y;\n}\n\n"
        + FILLER)
# The same function as an arrow function assigned to a const
SYN4_CONST = ("// @flow\nexport const ta = (a: number): number | string => {\n  const y = <any>a;\n  return y;\n};\n\n"
              + FILLER)
# A Flow function the TSX grammar reads without an error, before the broken one
GOOD_FLOW = "export function pick(a: number): number | string {\n  return a;\n}\n"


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


def _report(rel, code):
    return tree_sitter_parser.declared_function_report(rel, code, parse_js_symbols(code)[0])


@pytest.mark.parametrize("code", [SYN4, SYN4_CONST], ids=["declaration", "const-arrow"])
def test_the_reviewers_reproduction_gives_no_size_warning(tmp_path, code):
    _real_grammars()
    root = _project(tmp_path, {"src/syn4.js": code})
    result = Headrace(str(root)).check_file("src/syn4.js")
    assert _sizes(result) == []
    assert NOTE_1 in result.skipped_checks


@pytest.mark.parametrize("code", [SYN4, SYN4_CONST], ids=["declaration", "const-arrow"])
def test_a_tsx_function_with_an_error_inside_stays_unmeasured_and_is_counted(code):
    _real_grammars()
    details, reason, unread = _report("src/syn4.js", code)
    assert ("ta", 2) not in details
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


def test_a_missing_node_inside_counts_as_an_error():
    """A missing `}` (the body never closes) makes the TSX grammar insert one: the function is not measured by the
    second parse. A missing `)` confined to one line of a body that closes is a local error (rework RJ7) and keeps
    the length"""
    _real_grammars()
    code = "export function ta(a: number): number | string {\n  return a;\n"
    details, reason, unread = _report("a.js", code)
    assert details == {} and reason == tree_sitter_parser.UNREADABLE and unread == 1
    code = "export function ta(a: number): number | string {\n  return (a;\n}\n"
    details, reason, unread = _report("a.js", code)
    assert details == {("ta", 1): (3, 0, 3)} and reason is None and unread == 0


def test_a_clean_tsx_function_beside_a_broken_one_keeps_its_length():
    _real_grammars()
    code = GOOD_FLOW + SYN4
    details, reason, unread = _report("a.js", code)
    assert details[("pick", 1)][0] == 3
    assert ("ta", 5) not in details
    assert reason == tree_sitter_parser.UNREADABLE and unread == 1


def test_the_scan_entry_has_no_length_for_the_broken_function(tmp_path):
    _real_grammars()
    root = _project(tmp_path, {"src/syn4.js": GOOD_FLOW + SYN4})
    entry = ProjectScanner(root, "javascript", gitignore=None).scan()["files"][0]
    assert entry["function_lines"] == {"pick": 3, "ta": 0}
    assert "could not read 1 function" in entry["warning"]


def test_first_parse_lengths_are_unchanged_by_the_rule():
    """The rule is about the second parse: a .tsx or .ts file's own parse and a .js file the JavaScript grammar reads
    keep the lengths they had (a function with an error the grammar recovered from inside is still measured)"""
    _real_grammars()
    tsx = "export function ta(a: number) {\n  return (a;\n}\n"
    details, reason, _ = _report("a.tsx", tsx)
    assert details == {("ta", 1): (3, 0, 3)} and reason is None
    js = "function ta(a) {\n  return (a;\n}\n"
    details, reason, _ = _report("a.js", js)
    assert details == {("ta", 1): (3, 0, 3)} and reason is None
