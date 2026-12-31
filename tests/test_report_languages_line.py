"""The report's Languages line names every language whose files the report checks, the primary marked (end-to-end
campaign 1, P-016): the project languages first, then the other languages of the scan, such as the JavaScript files
the scan of a Python project always covers. The one-language line stays as it was.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import sys
from pathlib import Path

from headrace import cli

import _changelog

FIXTURE_B = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "src/shop/views.py": "def show():\n    return 1\n",
    "web/app.js": "function renderCatalog(items) {\n  return items;\n}\n",
    "services/inventory/go.mod": "module example.com/inventory\n\ngo 1.21\n",
    "services/inventory/main.go": "package main\n\nfunc main() {\n}\n",
    "crates/pricing/Cargo.toml": "[package]\nname = \"pricing\"\nversion = \"0.1.0\"\n",
    "crates/pricing/src/lib.rs": "pub fn price() -> u32 {\n    1\n}\n",
}


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _report(monkeypatch, capsys, root: Path, fmt: str) -> str:
    monkeypatch.setattr(sys, "argv", ["headrace", "report", str(root), "--format", fmt])
    assert cli.main() == 0
    return capsys.readouterr().out


def test_the_markdown_line_names_javascript(tmp_path, monkeypatch, capsys):
    """Fixture B's shape: the JavaScript files the report checks are named after the project languages. Mutant: the
    line built from project_languages alone"""
    out = _report(monkeypatch, capsys, _write(tmp_path, FIXTURE_B), "markdown")
    assert "- **Languages**: python (primary), go, rust, javascript\n" in out


def test_the_html_paragraph_names_javascript(tmp_path, monkeypatch, capsys):
    """The HTML report names the same languages. Mutant: the paragraph built from project_languages alone"""
    out = _report(monkeypatch, capsys, _write(tmp_path, FIXTURE_B), "html")
    assert "<p><strong>Languages</strong>: python (primary), go, rust, javascript</p>" in out


def test_a_typescript_primary_names_its_javascript_files(tmp_path, monkeypatch, capsys):
    """JavaScript files beside a TypeScript primary are named as well, after the Go sub-project. Mutant: the other
    languages put before the project languages"""
    root = _write(tmp_path, {"package.json": "{}\n", "tsconfig.json": "{}\n", "src/a.ts": "export const a = 1;\n",
                             "src/b.js": "export const b = 2;\n", "pkg/x/go.mod": "module example.com/x\n\ngo 1.21\n",
                             "pkg/x/x.go": "package x\n\nfunc F() int { return 1 }\n"})
    assert "- **Languages**: typescript (primary), go, javascript\n" in _report(monkeypatch, capsys, root, "markdown")


def test_one_project_language_keeps_its_line(tmp_path, monkeypatch, capsys):
    """A Python project with JavaScript files keeps "- **Language**: python" (the regression rule). Mutant: the
    plural line written whenever the scan holds two languages"""
    root = _write(tmp_path, {"pyproject.toml": "", "src/a.py": "A = 1\n", "web/app.js": "var a = 1;\n"})
    out = _report(monkeypatch, capsys, root, "markdown")
    assert "- **Language**: python\n" in out and "Languages" not in out


def test_the_documents_describe_the_line():
    """The GUIDE and the CHANGELOG say what the line names. Mutant: the GUIDE sentence left out"""
    root = Path(__file__).resolve().parents[1]
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "The `Languages` line of `report` names every language whose files it checks, the project languages " \
           "first: `- **Languages**: python (primary), go, rust, javascript` for a Python project with a Go module, " \
           "a Rust crate, and JavaScript files." in readme
    unreleased = _changelog.since("internal 0.1.1")
    assert "- The `Languages` line of `report` (Markdown and HTML) names every language whose files the report checks" \
        in unreleased
