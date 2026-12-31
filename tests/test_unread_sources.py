"""Directory results name the source files nothing read (follow-up ruling S1, wishlist A5): the scan counts, per
extension, the files under the root it walked past because no language of the project reads them and whose
extension is a source extension (an extension a language of Headrace reads, or one of a fixed list of other well-known
source extensions, source_extensions.py). Files ignored by .gitignore, outside the scope or under a skipped directory
are not counted. scan_project (summary and full), headrace check <directory> and headrace report carry it.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.source_extensions import OTHER_SOURCE_EXTENSIONS, SOURCE_EXTENSIONS, unread_sources
from headrace.tools.scan_tools import ScanProjectTool

FILES = {
    "pyproject.toml": "[project]\nname = 'app'\n",
    ".gitignore": "ignored/\n*_gen.c\n",
    "src/app/__init__.py": "",
    "src/app/a.py": "x = 1\n",
    "csrc/x.c": "int x;\n",
    "csrc/y.c": "int y;\n",
    "csrc/z.h": "int z;\n",
    "csrc/w_gen.c": "int w;\n",
    "ext/m.pyx": "x = 1\n",
    "ext/n.pxd": "x = 1\n",
    "num/f.f90": "end\n",
    "num/g.F": "      end\n",
    "num/run.py": "x = 1\n",
    "docs/readme.md": "# Docs\n",
    "docs/data.json": "{}\n",
    "node_modules/q/q.c": "int q;\n",
    "build/b.c": "int b;\n",
    "ignored/i.c": "int i;\n",
}
# g.F is the only .f file: the extension is spelled as it (ruling RV6)
EXPECTED = {"total": 7, "by_extension": {".c": 2, ".F": 1, ".f90": 1, ".h": 1, ".pxd": 1, ".pyx": 1}}
NONE = {"total": 0, "by_extension": {}}
LINE = "Not checked: 7 source files no language of this project reads (.c 2, .F 1, .f90 1, .h 1, .pxd 1 and 1 more extension)"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


@pytest.fixture
def root(tmp_path):
    return _write(tmp_path / "proj", FILES)


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_scan_counts_the_source_files_no_language_of_the_project_reads(root):
    """The skipped directories (node_modules, the root build), .gitignore and the files of no source extension are
    not counted. Mutant: the .gitignore verdict on files left out of the count (csrc/w_gen.c counted)"""
    guard = Headrace(str(root))
    assert guard.languages == ("python",)
    assert unread_sources(guard.unread_files()) == EXPECTED
    assert list(unread_sources(guard.unread_files())["by_extension"]) == [".c", ".F", ".f90", ".h", ".pxd", ".pyx"]


def test_with_path_the_count_is_that_of_the_files_under_it(root):
    guard = Headrace(str(root))
    assert unread_sources(guard.unread_files("csrc")) == {"total": 3, "by_extension": {".c": 2, ".h": 1}}
    assert unread_sources(guard.unread_files("cs")) == NONE
    assert unread_sources(guard.unread_files("src")) == NONE


def test_the_count_follows_the_tree_without_a_second_scan(root):
    """A file added after the first scan is counted at the next read. Mutant: the count kept from the first walk"""
    guard = Headrace(str(root))
    assert unread_sources(guard.unread_files())["total"] == 7
    (root / "csrc" / "w.c").write_text("int w;\n", encoding="utf-8")
    assert unread_sources(guard.unread_files())["by_extension"][".c"] == 3


def test_a_file_outside_the_scope_is_not_counted(root):
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("scope:\n  - 'src/**'\n  - 'csrc/**'\n", encoding="utf-8")
    assert unread_sources(Headrace(str(root)).unread_files()) == {"total": 3, "by_extension": {".c": 2, ".h": 1}}


def test_a_language_of_the_project_reads_its_files(root):
    """With cpp among the languages, its extensions are read, while .c is none of them; csrc/z.h lies in no C++ root,
    so the .h rule leaves it unread and it is counted (ruling S1c)"""
    guard = Headrace(str(root), language="python,cpp")
    assert unread_sources(guard.unread_files())["by_extension"] == \
        {".c": 2, ".F": 1, ".f90": 1, ".h": 1, ".pxd": 1, ".pyx": 1}


def test_at_most_20_extensions_the_rest_summed_as_other(tmp_path):
    """Mutant: every extension listed"""
    extensions = sorted(OTHER_SOURCE_EXTENSIONS)[:23]
    files = {"pyproject.toml": "", "a.py": "x = 1\n"}
    for number, extension in enumerate(extensions):
        for copy in range(1 if number else 2):
            files[f"other/f{copy}{extension}"] = "x\n"
    result = unread_sources(Headrace(str(_write(tmp_path / "many", files))).unread_files())
    assert result["total"] == 24
    assert len(result["by_extension"]) == 21
    assert list(result["by_extension"])[0] == extensions[0] and result["by_extension"][extensions[0]] == 2
    assert result["by_extension"]["other"] == 3
    assert list(result["by_extension"])[-1] == "other"


def test_scan_project_carries_it_in_the_summary_and_the_full_result(root):
    """Mutant: the key left out of the summary"""
    guard = Headrace(str(root))
    assert ScanProjectTool().execute(guard, {})["unread_sources"] == EXPECTED
    assert ScanProjectTool().execute(guard, {"detail": "full"})["unread_sources"] == EXPECTED
    assert ScanProjectTool().execute(guard, {"path": "num"})["unread_sources"] == \
        {"total": 2, "by_extension": {".F": 1, ".f90": 1}}
    assert ScanProjectTool().execute(guard, {"detail": "full", "path": "src"})["unread_sources"] == NONE
    # A directory of unread files alone is answered with their count (ruling S1a)
    assert ScanProjectTool().execute(guard, {"path": "csrc"})["unread_sources"]["total"] == 3


def test_check_of_a_directory_prints_one_line(root, monkeypatch, capsys):
    """Mutant: the line left out of the text output"""
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert LINE in out.splitlines()
    code, out = _run(monkeypatch, capsys, "check", str(root / "csrc"))
    assert "Not checked: 3 source files no language of this project reads (.c 2, .h 1)" in out.splitlines()


def test_check_json_carries_the_object(root, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert json.loads(out)["unread_sources"] == EXPECTED


def test_nothing_is_printed_when_there_is_none(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "clean", {"pyproject.toml": "", "a.py": "x = 1\n", "notes.txt": "x\n"})
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert "Not checked" not in out
    code, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    assert json.loads(out)["unread_sources"] == NONE
    code, out = _run(monkeypatch, capsys, "report", str(root), "--format", "json")
    assert json.loads(out)["summary"]["unread_sources"] == NONE


def test_one_file_and_one_extension_are_singular(tmp_path, monkeypatch, capsys):
    files = {"pyproject.toml": "", "a.py": "x = 1\n"}
    files.update({f"c/f{number}{extension}": "x\n" for number, extension in
                  enumerate([".c", ".c", ".m", ".m", ".rb", ".rb", ".lua", ".pl", ".zig", ".nim"])})
    root = _write(tmp_path / "six", files)
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert "Not checked: 10 source files no language of this project reads (.c 2, .m 2, .rb 2, .lua 1, .nim 1 and 2 more extensions)" in out.splitlines()
    root = _write(tmp_path / "one", {"pyproject.toml": "", "a.py": "x = 1\n", "c/x.c": "x\n"})
    code, out = _run(monkeypatch, capsys, "check", str(root))
    assert "Not checked: 1 source file no language of this project reads (.c 1)" in out.splitlines()


def test_report_carries_the_line_and_the_object(root, monkeypatch, capsys):
    """Mutant: the line left out of the Markdown report"""
    code, out = _run(monkeypatch, capsys, "report", str(root))
    assert f"- {LINE}" in out.splitlines()
    code, out = _run(monkeypatch, capsys, "report", str(root), "--format", "json")
    assert json.loads(out)["summary"]["unread_sources"] == EXPECTED


def test_a_single_file_check_has_no_such_line(root, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "check", str(root / "src" / "app" / "a.py"))
    assert "Not checked:" not in out


def test_the_list_holds_extensions_only():
    """Every entry is a lower-case extension; the union holds the extensions of every language of Headrace"""
    from headrace.languages import EXTENSION_MAP
    for extension in OTHER_SOURCE_EXTENSIONS | SOURCE_EXTENSIONS:
        assert extension.startswith(".") and extension == extension.lower() and "." not in extension[1:].strip("+")
    assert {suffix.lower() for suffixes in EXTENSION_MAP.values() for suffix in suffixes} <= SOURCE_EXTENSIONS
    assert {".c", ".pyx", ".pxd", ".f", ".f90"} <= SOURCE_EXTENSIONS


def test_the_documents_say_so():
    """Mutant: GUIDE.md and docs/API.md left as before"""
    base = Path(__file__).resolve().parent.parent
    readme = (base / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (base / "docs" / "API.md").read_text(encoding="utf-8")
    sentence = ("`unread_sources` counts the source files under the project root (or under `path`) that no language of "
                "the project reads, per extension: `{\"total\": n, \"by_extension\": {\".c\": 282, ...}}`")
    assert sentence in readme and sentence in api
    # The example is the line Headrace prints for SciPy (ruling RV6)
    assert ("Not checked: 384 source files no language of this project reads (.c 282, .pyx 60, .pxd 29, .pxi 6, "
            ".m 5 and 2 more extensions)") in readme


# ---------- the additions S1a, S1b and S1c ----------

@pytest.mark.parametrize("detail", ["summary", "full"])
def test_scan_project_answers_a_path_of_unread_source_files_alone(root, detail):
    """S1a: a path that holds unread source files and nothing scanned is answered (no files, the unread_sources of
    the path); the other tools keep S4's text. Mutant: the S4 error kept for scan_project"""
    guard = Headrace(str(root))
    result = ScanProjectTool().execute(guard, {"path": "csrc", "detail": detail})
    assert result["unread_sources"] == {"total": 3, "by_extension": {".c": 2, ".h": 1}}
    assert result["files"] == [] if detail == "full" else result["total_files"] == 0
    assert ScanProjectTool().execute(guard, {"path": "csrc/x.c"})["unread_sources"] == \
        {"total": 1, "by_extension": {".c": 1}}
    from headrace.tools.refactor_tools import SuggestRefactoringTool
    from headrace.tools.visualization_tools import DependencyReportTool, DependencyVisualizationTool
    for tool in (SuggestRefactoringTool, DependencyVisualizationTool, DependencyReportTool):
        assert tool().execute(guard, {"path": "csrc"}) == {"error": "path is not covered by the scan: csrc"}


def test_a_path_without_scanned_or_unread_source_files_keeps_the_s4_text(root):
    guard = Headrace(str(root))
    assert ScanProjectTool().execute(guard, {"path": "docs"}) == {"error": "path is not covered by the scan: docs"}
    assert ScanProjectTool().execute(guard, {"path": "docs/readme.md", "detail": "full"}) == \
        {"error": "path is not covered by the scan: docs/readme.md"}


def test_the_markdown_of_check_carries_the_line(root, monkeypatch, capsys):
    """S1b. Mutant: the line left out of the Markdown output of check"""
    code, out = _run(monkeypatch, capsys, "check", str(root), "--format", "markdown")
    assert LINE in out.splitlines()


def test_the_html_report_carries_the_line(root, monkeypatch, capsys):
    """S1b. Mutant: the line left out of the HTML report"""
    code, out = _run(monkeypatch, capsys, "report", str(root), "--format", "html")
    assert f"<p>{LINE}</p>" in out
    clean = _write(root.parent / "clean", {"pyproject.toml": "", "a.py": "x = 1\n"})
    code, out = _run(monkeypatch, capsys, "report", str(clean), "--format", "html")
    assert "Not checked" not in out


def test_a_header_the_scan_leaves_unread_is_counted(tmp_path):
    """S1c: with C++ a secondary language, a .h file outside every C++ root is not read (the .h rule) and is counted
    under .h; a .h inside a C++ root is read. Mutant: the headers the .h rule leaves out not counted"""
    files = {"pyproject.toml": "", "a.py": "x = 1\n", "native/CMakeLists.txt": "project(n)\n",
             "native/n.cpp": "int n() { return 1; }\n", "native/n.h": "int n();\n", "py/ext/e.h": "int e;\n"}
    guard = Headrace(str(_write(tmp_path / "mixed", files)))
    assert guard.languages[0] == "python" and "cpp" in guard.languages
    assert guard.unread_files() == ["py/ext/e.h"]


def test_the_documents_describe_the_additions():
    """S1a-S1c. Mutant: GUIDE.md and docs/API.md left as before"""
    base = Path(__file__).resolve().parent.parent
    readme = (base / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (base / "docs" / "API.md").read_text(encoding="utf-8")
    assert "in the text, Markdown, and HTML output" in readme
    assert "a `.h` file the scan leaves unread counts under `.h`" in readme
    assert ("except that `scan_project` answers a `path` that holds unread source files (`Headrace.unread_files`) and no "
            "scanned file") in api
    assert "or they are `.h` files the scan leaves unread" in api
