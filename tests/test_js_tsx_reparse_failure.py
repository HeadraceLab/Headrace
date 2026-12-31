"""Rework RJ2 (review finding L4-1): a failure of the second (TSX) parse of a JavaScript file (time limit, memory
limit, worker failure) is treated like a failure of the first parse: the file gets the failure's warning, its
function lengths are 0 for this run, and nothing of it is written to the scan caches, so a later healthy run measures
the file.

The reviewer's reproduction: a stand-in makes the TSX parse time out; the first process recorded "tree-sitter could
not read 1 function" with the length 0 and cached it, and a second, healthy process read the cached entry.

Mutant: the second parse's failure is swallowed (the file keeps what the first parse gave, with the note).
"""
import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.scanner import parse_js_symbols
from headrace.scanning import ProjectScanning

RULES = ("layers:\n  - name: app\n    pattern: \"**\"\n    forbidden_dependencies: []\n"
         "size:\n  max_function_lines: 50\n")
# The reviewer's p_to/flow.js: a Flow function only the TSX grammar reads (6 lines) and a plain one (3 lines)
FLOW = ("// @flow\nexport function pick(a: number): number | string {\n  if (a > 1) {\n    return a;\n  }\n"
        "  return 'x';\n}\n\nexport function plain(b) {\n  return b;\n}\n")
HEALTHY = {"pick": 6, "plain": 3}
FAILURES = [tree_sitter_parser.TIMED_OUT, tree_sitter_parser.OVER_MEMORY, tree_sitter_parser.WORKER_FAILED]


def _real_grammars():
    pytest.importorskip("tree_sitter")
    parser = tree_sitter_parser.get_tree_sitter_parser()
    if not {"javascript", "typescript", "tsx"} <= set(parser.get_supported_languages()):
        pytest.skip("the tree-sitter grammars for JavaScript and TypeScript are not installed")


@pytest.fixture(autouse=True)
def _default_limit(monkeypatch):
    monkeypatch.delenv("HEADRACE_TREE_SITTER_MAX_KB", raising=False)


def _project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "package.json").write_text("{}\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "flow.js").write_text(FLOW, encoding="utf-8")
    return root


def _failing_second_parse(monkeypatch, reason):
    """The TSX parse (the second parse of a .js file) fails with reason; every other parse runs as usual"""
    original = tree_sitter_parser.TreeSitterParser.parse_file

    def parse_file(self, file_path, content):
        if file_path.endswith(".tsx"):
            raise tree_sitter_parser.TreeSitterFailure(reason)
        return original(self, file_path, content)

    monkeypatch.setattr(tree_sitter_parser.TreeSitterParser, "parse_file", parse_file)


def _entry(root, incremental):
    result = ProjectScanning(str(root), languages=["javascript"], gitignore=None).scan(incremental=incremental)
    entry = next(entry for entry in result["files"] if entry["path"] == "flow.js")
    return entry, result["warnings"]


@pytest.mark.parametrize("reason", FAILURES)
def test_a_failed_second_parse_is_reported_like_a_failed_first_parse(monkeypatch, reason):
    _real_grammars()
    _failing_second_parse(monkeypatch, reason)
    details, got, unread = tree_sitter_parser.declared_function_report("flow.js", FLOW, parse_js_symbols(FLOW)[0])
    assert (details, got, unread) == ({}, reason, 0)


@pytest.mark.parametrize("incremental", [True, False], ids=["incremental", "full"])
@pytest.mark.parametrize("reason", FAILURES)
def test_a_healthy_run_after_a_failed_second_parse_measures_the_file(tmp_path, monkeypatch, reason, incremental):
    _real_grammars()
    root = _project(tmp_path)
    with monkeypatch.context() as patch:
        _failing_second_parse(patch, reason)
        entry, warnings = _entry(root, incremental)
    assert entry["function_lines"] == {"pick": 0, "plain": 0}
    assert entry["warning"] == tree_sitter_parser.FAILURE_WARNINGS[reason]
    assert warnings == [f"flow.js: {tree_sitter_parser.FAILURE_WARNINGS[reason]}"]
    # A later run, with the second parse healthy, reads nothing of the failed run from the caches
    entry, warnings = _entry(root, incremental)
    assert entry["function_lines"] == HEALTHY
    assert "warning" not in entry and warnings == []


def test_the_check_names_the_failure_of_the_second_parse(tmp_path, monkeypatch):
    _real_grammars()
    root = _project(tmp_path)
    _failing_second_parse(monkeypatch, tree_sitter_parser.TIMED_OUT)
    result = Headrace(str(root)).check_file("flow.js")
    assert any("timed out" in note for note in result.skipped_checks)
    assert not any("could not read" in note for note in result.skipped_checks)
