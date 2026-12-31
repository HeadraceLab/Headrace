"""D8.6 (decisions of 2026-11-12, Addendum 6): an extension a language of Headrace reads only inside a project of its
own family says so. A C++ part (.ipp, .inl, .tpp, .tcc) outside a C++ project lists "all checks (a <.ext> file is
checked as C++ only in a C++ project)", as a .h file already does, and an R Markdown or Quarto document (.Rmd, .rmd,
.qmd) outside an R project "all checks (a <.ext> file is checked as R only in an R project)", the extension spelled
as in the file name (rework RN7); both carry the not-checked summary, go_ahead true and risk 0. Inside a project of their family they are
source files, as before."""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli import main
from headrace.tools.check_tools import CheckFileTool, PreFlightCheckTool

ROOT = Path(__file__).resolve().parent.parent
CPP_NOTE = "all checks (a {extension} file is checked as C++ only in a C++ project)"
R_NOTE = "all checks (a {extension} file is checked as R only in an R project)"
PART = "template <typename T> T twice(T x) { return x + x; }\n"
DOCUMENT = "# Notes\n\n```{r}\nx <- 1\n```\n"

# (path, the note) in a project of neither family
NOTED = [
    ("ext/a.ipp", CPP_NOTE.format(extension=".ipp")),
    ("ext/a.inl", CPP_NOTE.format(extension=".inl")),
    ("ext/a.tpp", CPP_NOTE.format(extension=".tpp")),
    ("ext/a.tcc", CPP_NOTE.format(extension=".tcc")),
    ("ext/B.IPP", CPP_NOTE.format(extension=".IPP")),
    ("docs/report.Rmd", R_NOTE.format(extension=".Rmd")),
    ("docs/other.rmd", R_NOTE.format(extension=".rmd")),
    ("docs/notes.qmd", R_NOTE.format(extension=".qmd")),
]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _summary(note: str, rel: str) -> str:
    return f"⏭️ not checked, {note[len('all checks ('):-1]}: {rel}"


def _content(rel: str) -> str:
    return DOCUMENT if rel.lower().endswith(("md", ".qmd")) else PART


@pytest.fixture(params=[("pyproject.toml", "python"), ("go.mod", "go"), ("package.json", "javascript")])
def other_project(tmp_path, request):
    marker, language = request.param
    files = {marker: "module x\n" if marker == "go.mod" else ("{}" if marker.endswith(".json") else ""),
             "src/main.py": "x = 1\n", "x.go": "package x\n"}
    files.update({rel: _content(rel) for rel, _ in NOTED})
    return _write(tmp_path / "proj", files)


@pytest.mark.parametrize("rel,note", NOTED)
def test_outside_its_family_the_file_says_where_it_is_checked(other_project, rel, note):
    guard = Headrace(str(other_project))
    assert "cpp" not in guard.languages and "r" not in guard.languages
    result = guard.check_file(rel)
    assert (result.violations, result.risk_score, result.go_ahead, result.risk_level) == ([], 0, True, "not_checked")
    assert result.skipped_checks == [note]
    assert result.summary == _summary(note, rel)


@pytest.mark.parametrize("rel,note", NOTED)
def test_new_code_and_the_listing_of_safe_write_say_the_same(other_project, rel, note):
    guard = Headrace(str(other_project))
    new = "new/" + rel
    result = guard.check_new_code(new, _content(rel))
    assert (result.skipped_checks, result.summary) == ([note], _summary(note, new))
    assert guard.skipped_checks(new, _content(rel)) == [note]
    for tool in (CheckFileTool(), PreFlightCheckTool()):
        args = {"file_path": rel} if isinstance(tool, CheckFileTool) else {"file_path": new, "code": _content(rel)}
        payload = tool.execute_tool(guard, args)
        assert payload["skipped_checks"] == [note] and payload["go_ahead"] is True


def test_a_part_in_an_r_project_and_a_document_in_a_cpp_project(tmp_path):
    r_project = _write(tmp_path / "r", {"DESCRIPTION": "Package: x\n", "R/a.R": "f <- function() 1\n",
                                        "src/a.ipp": PART, "vignettes/intro.Rmd": DOCUMENT})
    guard = Headrace(str(r_project))
    assert "r" in guard.languages and "cpp" not in guard.languages
    assert guard.check_file("src/a.ipp").skipped_checks == [CPP_NOTE.format(extension=".ipp")]
    assert not guard.check_file("vignettes/intro.Rmd").summary.startswith("⏭️")
    cpp_project = _write(tmp_path / "cpp", {"CMakeLists.txt": "", "src/a.cpp": "int f() { return 1; }\n",
                                            "src/a.ipp": PART, "docs/notes.qmd": DOCUMENT})
    guard = Headrace(str(cpp_project))
    assert "cpp" in guard.languages and "r" not in guard.languages
    assert guard.check_file("docs/notes.qmd").skipped_checks == [R_NOTE.format(extension=".qmd")]
    part = guard.check_file("src/a.ipp")
    assert not part.summary.startswith("⏭️")
    assert not any(note.startswith("all checks") for note in part.skipped_checks)


def test_the_h_sentence_is_unchanged(other_project):
    result = Headrace(str(other_project)).check_new_code("ext/a.h", "int f();\n")
    assert result.skipped_checks == ["all checks (a .h file is checked as C++ only in a C++ project)"]


def test_the_cli_says_so_in_text_and_json(other_project, monkeypatch, capsys):
    monkeypatch.chdir(other_project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "ext/a.ipp"])
    assert main() == 0
    assert f"Skipped: {CPP_NOTE.format(extension='.ipp')}" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "docs/notes.qmd", "--format", "json"])
    assert main() == 0
    data = json.loads(capsys.readouterr().out)
    assert data["summary"] == _summary(R_NOTE.format(extension=".qmd"), "docs/notes.qmd")


def test_directory_mode_leaves_them_out_as_before(other_project, monkeypatch, capsys):
    monkeypatch.chdir(other_project)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    main()
    files = [entry["file"] for entry in json.loads(capsys.readouterr().out)["files"]]
    assert not [rel for rel in files if rel.startswith(("ext/", "docs/"))]


# -- the documents ---------------------------------------------------------------------------------------------------

def _read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_api_lists_the_two_sentences():
    api = _read("docs/API.md")
    assert ("- `all checks (a <.ext> file is checked as C++ only in a C++ project)`: the file is a C++ part (a "
            "`.ipp`, `.inl`, `.tpp`, or `.tcc` file) of a project whose languages do not include `cpp`, with the "
            "extension as the file name spells it in place of `<.ext>`, so no check ran;") in api
    assert ("- `all checks (a <.ext> file is checked as R only in an R project)`: the file is an R Markdown or "
            "Quarto document (a `.Rmd`, `.rmd`, or `.qmd` file) of a project whose languages do not include `r`, with "
            "the extension as the file name spells it in place of `<.ext>`, so no check ran;") in api
    assert "a C++ part and an R document of a project outside their family list nothing" not in api
    assert ("a C++ part of a project without C++ and an R document of a project without R list the two sentences "
            "after the `.h` sentence") in api


def test_readme_says_it_where_parts_and_documents_are_described():
    readme = _read("docs/GUIDE.md")
    assert "passes without a note" not in readme
    assert ("a part lists `all checks (a <.ext> file is checked as C++ only in a C++ project)`, with its extension "
            "in place of `<.ext>`") in readme
    assert ("an R Markdown or Quarto document, which a project of another language may hold as its documentation, "
            "lists `all checks (a <.ext> file is checked as R only in an R project)`") in readme


def test_config_section_11_says_it():
    config = _read("CONFIG.md")
    assert "which list nothing." not in config
    assert ("except a `.h` file and a part (`.ipp`, `.inl`, `.tpp`, `.tcc`), whose extensions other languages share, "
            "which list that they are checked as C++ only in a C++ project.") in config
