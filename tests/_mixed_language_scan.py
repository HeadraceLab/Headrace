"""Helpers shared by tests/test_mixed_language_scan.py and tests/test_mixed_language_cache.py: the path of the
package, writing the files of a project, and the warning line scan_project adds without a
JavaScript grammar."""
from pathlib import Path

SRC_PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _js_extra_line() -> list:
    """The warning line scan_project adds when this environment has no tree-sitter grammar for JavaScript (end-to-end
    campaign 1, P-011); none with the extra"""
    from headrace import tree_sitter_parser
    from headrace.skip_notes import UNMEASURED_FUNCTION_LENGTHS
    if tree_sitter_parser.get_tree_sitter_parser().supports_file("x.js"):
        return []
    return [UNMEASURED_FUNCTION_LENGTHS.format(labels="JavaScript/TypeScript")]
