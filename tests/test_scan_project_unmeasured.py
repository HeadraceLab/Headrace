"""The MCP tool scan_project gives a function length the scan did not measure as null, never as 0, and without the
tree-sitter extra its warnings say once which languages' function lengths need it (end-to-end campaign 1, P-011). The
scan results themselves keep 0 for an unknown count (docs/API.md), so suggest_refactoring, the reports, the size trend
and graph.json read them as before.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

import pytest

from headrace import Headrace, tree_sitter_parser
from headrace.tools.scan_tools import ScanProjectTool

import _changelog

PYTHON_AND_JS = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "src/shop/views.py": "def show():\n    return 1\n",
    "web/app.js": "function renderCatalog(items) {\n  return items;\n}\n",
    "web/cart.js": "function addItem(cart, item) {\n  cart.push(item);\n  return cart;\n}\n",
}
GO_AND_RUST = {
    "services/inventory/go.mod": "module example.com/inventory\n\ngo 1.21\n",
    "services/inventory/main.go": "package main\n\nfunc main() {\n}\n",
    "crates/pricing/Cargo.toml": "[package]\nname = \"pricing\"\nversion = \"0.1.0\"\n",
    "crates/pricing/src/lib.rs": "pub fn price() -> u32 {\n    1\n}\n",
}
EXTRA = ("install the tree-sitter extra: '/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv "
         "tool install")


class _NoTreeSitter:
    """Stands in for a tree-sitter parser that is not installed"""

    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _scan(root: Path):
    guard = Headrace(str(root))
    return guard, ScanProjectTool().execute_tool(guard, {"detail": "full"})


def _entry(result, path):
    return next(entry for entry in result["files"] if entry["path"] == path)


def test_an_unmeasured_js_function_is_null(tmp_path, no_tree_sitter):
    """Without the extra, the JS entry's function_lines and the functions table give null, while the Python function
    keeps its measured length. Mutant: the tool handing out the scan results' 0"""
    _, result = _scan(_write(tmp_path, PYTHON_AND_JS))
    assert _entry(result, "web/app.js")["function_lines"] == {"renderCatalog": None}
    assert result["functions"]["renderCatalog"] == {"file": "web/app.js", "lines": None, "function_kind": "leaf"}
    assert _entry(result, "src/shop/views.py")["function_lines"] == {"show": 2}
    assert result["functions"]["show"]["lines"] == 2


def test_the_warnings_name_the_extra_once(tmp_path, no_tree_sitter):
    """Two JS files give one warning line, which names the extra the way the skipped-check notes do. Mutant: the line
    left out of warnings"""
    _, result = _scan(_write(tmp_path, PYTHON_AND_JS))
    assert result["warnings"] == [
        f"function lengths for JavaScript/TypeScript are not measured ({EXTRA}); scan_project gives them as null"]


def test_the_warning_names_every_tree_sitter_language_of_the_scan(tmp_path, no_tree_sitter):
    """With Go and Rust sub-projects beside the JS files, the one line names the three languages in the order of the
    skipped-check notes. Mutant: only the first language named"""
    _, result = _scan(_write(tmp_path, {**PYTHON_AND_JS, **GO_AND_RUST}))
    assert result["warnings"] == [
        f"function lengths for JavaScript/TypeScript, Go and Rust are not measured ({EXTRA}); scan_project gives them "
        "as null"]
    assert _entry(result, "services/inventory/main.go")["function_lines"] == {"main": None}


def test_a_python_project_is_unchanged(tmp_path, no_tree_sitter):
    """A project without a file of a tree-sitter language gets no warning, and its lengths stay numbers (the
    regression rule). Mutant: the warning written whatever the scanned languages"""
    _, result = _scan(_write(tmp_path, {"pyproject.toml": "", "src/a.py": "def one():\n    return 1\n"}))
    assert result["warnings"] == [] and result["functions"]["one"]["lines"] == 2


def test_the_scan_results_keep_zero_for_their_consumers(tmp_path, no_tree_sitter):
    """The tool converts a copy: the scan results that suggest_refactoring, the reports, the trend and graph.json
    read still hold 0, and calling the tool twice gives the same answer. Mutant: the entries converted in place"""
    guard, first = _scan(_write(tmp_path, PYTHON_AND_JS))
    entry = next(e for e in guard.scan_project()["files"] if e["path"] == "web/app.js")
    assert entry["function_lines"] == {"renderCatalog": 0}
    assert guard.scan_project()["functions"]["renderCatalog"]["lines"] == 0
    assert ScanProjectTool().execute_tool(guard, {"detail": "full"}) == first
    assert guard.suggest_refactoring() == []


def test_the_installed_parser_decides(tmp_path):
    """With the parser of this installation: where the JavaScript grammar is installed (ts3.12) the lengths are
    numbers and no warning is added, elsewhere they are null with the warning line (no skip, so the documented skip
    counts stay). Mutant (run in ts3.12): every length written as null"""
    measured = tree_sitter_parser.get_tree_sitter_parser().supports_file("x.js")
    _, result = _scan(_write(tmp_path, PYTHON_AND_JS))
    lengths = _entry(result, "web/app.js")["function_lines"]
    if measured:
        assert lengths == {"renderCatalog": 3} and result["warnings"] == []
    else:
        assert lengths == {"renderCatalog": None} and len(result["warnings"]) == 1


def test_the_documents_describe_the_null_lengths():
    """docs/API.md and the CHANGELOG say what scan_project gives. Mutant: the API sentence left out"""
    root = Path(__file__).resolve().parents[1]
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    assert "In `function_lines`, 0 means the line count is unknown (for languages parsed with regex-based rules); " \
           "the MCP tool `scan_project` gives such a count as `null`, in `function_lines` and in the `lines` of the " \
           "functions table," in api
    unreleased = _changelog.since("internal 0.1.1")
    assert "- The MCP tool `scan_project` gives a function length the scan did not measure as `null`" in unreleased
