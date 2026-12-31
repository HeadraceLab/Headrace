"""Wherever a user or a program reads the outcome of a check, a file or a directory that nothing checked reads as
"not checked", never as "pass" or "low risk", while nothing blocks (rework RV of the follow-up round of 2026-11-13,
after lens 3 of the review of batch 1).

- RV1: V4's not-checked verdict covers a file under a directory the scan's skip list names (dependency, cache and
  build-output directories); a directory the scan passes over only because its name begins with a dot is no such
  entry, so a single file under it is checked as on main; directory mode on a named skipped directory answers RV2's
  not-checked result with its reason and exit code 0, on a hidden directory it checks the files as on main.
- RV2: check <directory> counts only what was checked: the files no check ran for are counted apart with their
  kinds, and when no file under the path was checked the verdict is "⏭️ not checked: no file under <path> was
  checked" (with the reason when there is one), with no score and no pass line; the exit code stays 0.
- RV3: report likewise in every format (Markdown, HTML, JSON): the same counts, and the same verdict when nothing
  was checked, in place of "✅ all files pass".
- RV4: when every staged file was left unchecked, the pre-commit closing line says that no staged file was checked
  (with the count), not "✅ check passed"; when some were checked and pass, it counts both. Exit codes unchanged.
- RV6: S1's line speaks of files no language of this project reads, and an extension is shown in the spelling most
  of its files have.
- RV7: the documents say that such a file is not checked, never that it passes.
- RV8: the findings of a file whose name holds a backslash name the file as it is called.
- RV9: the directory check does not run the skipped-directory test on the files the scan listed (a listed file is
  never under a skipped directory).
- RV10: the MCP scan_project walks the tree once: the unread counts come out of the same read of the scan results.
- RV5: risk_level is "not_checked" in every result for which no check ran, at every entry point that returns the
  field; risk_score stays 0 and go_ahead stays true.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.cli import main
from headrace.tools.check_tools import CheckFileTool, CheckNewCodeTool, PreFlightCheckTool
from headrace.tools.enforcement_tools import EnforcementCheckTool

from _size_limits import CLASS, FUNCTION, limit, over

ROOT = Path(__file__).resolve().parent.parent
# functions past the range above Python's function limit (design A: asked of the product), each a warning
LONG = "".join(f"def big{n}():\n" + "".join(f"    x{i} = {i}\n" for i in range(over("python", FUNCTION))) + "    return 0\n\n\n"
               for n in range(7))
OK = "def ok():\n    return 1\n"
SCOPE = ["src/**", "native/**", "gen/**", "legacy/**", "node_modules/**", ".github/**", "inc/**", "doc/**",
         "gosrc/**", "lib/**", "Package.swift"]
RULES = ("scope:\n" + "".join(f"  - \"{pattern}\"\n" for pattern in SCOPE)
         + "exemptions:\n  - pattern: \"legacy/**\"\n    reason: kept as is\n")
# One file of each kind of result for which no check ran (the lens's fixture p, with a minified file)
NOT_CHECKED = {
    "native/x.c": "int main(void) { return 0; }\n",           # no language of Headrace reads it
    "gen/g.py": LONG,                                          # ignored by .gitignore
    "other/o.py": LONG,                                        # outside the scope
    "legacy/old.py": LONG,                                     # exempt
    "src/app/keep_out.py": LONG,                               # ignore_patterns
    "node_modules/q/q.py": LONG,                               # under a directory the scan skips
    "inc/x.h": "int f(void);\n",                               # .h without C++
    "inc/x.ipp": "int g() { return 1; }\n",                    # a C++ part outside C++
    "doc/a.Rmd": "# R\n",                                      # an R document outside R
    "gosrc/m.go": "package m\n",                               # another family's file
    "Package.swift": "// swift-tools-version:5.9\n",           # a Swift package manifest
    "lib/x.min.js": "var a=1;\n",                              # minified JavaScript
}


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    files = {"pyproject.toml": "[project]\nname = \"q\"\n", "src/app/main.py": OK, ".gitignore": "gen/\n",
             ".headrace/rules.yaml": RULES,
             ".headrace/enforcement.json": json.dumps({"enforcement": {"enabled": True,
                                                                     "ignore_patterns": ["src/app/keep_out.py"]}}),
             **NOT_CHECKED}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _cli(project, monkeypatch, capsys, *args):
    monkeypatch.chdir(project)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


# ---------- RV5: risk_level "not_checked" ----------

@pytest.mark.parametrize("rel", sorted(NOT_CHECKED))
def test_the_api_gives_not_checked_as_the_risk_level(project, rel):
    guard = Headrace(str(project))
    for result in (guard.check_file(rel), guard.check_new_code(rel, NOT_CHECKED[rel])):
        assert result.summary.startswith("⏭️"), result.summary
        assert (result.risk_level, result.risk_score, result.go_ahead) == ("not_checked", 0, True)


@pytest.mark.parametrize("rel", sorted(NOT_CHECKED))
def test_every_mcp_tool_gives_not_checked_as_the_risk_level(project, rel):
    guard = Headrace(str(project))
    answers = [CheckFileTool().execute_tool(guard, {"file_path": rel})]
    answers += [tool.execute_tool(guard, {"file_path": rel, "code": NOT_CHECKED[rel]})
                for tool in (CheckNewCodeTool(), PreFlightCheckTool())]
    answers.append(EnforcementCheckTool().execute_tool(guard, {"file_path": rel, "content": NOT_CHECKED[rel]}))
    for answer in answers:
        assert (answer["risk_level"], answer["risk_score"], answer["go_ahead"]) == ("not_checked", 0, True), answer


@pytest.mark.parametrize("rel", sorted(NOT_CHECKED))
def test_the_cli_json_of_a_single_file_gives_not_checked(project, monkeypatch, capsys, rel):
    code, out = _cli(project, monkeypatch, capsys, "check", rel, "--format", "json")
    data = json.loads(out)
    assert code == 0 and (data["risk_level"], data["risk_score"], data["go_ahead"]) == ("not_checked", 0, True)


def test_a_checked_file_keeps_its_risk_level(project, monkeypatch, capsys):
    guard = Headrace(str(project))
    assert guard.check_file("src/app/main.py").risk_level == "low"
    code, out = _cli(project, monkeypatch, capsys, "check", "src/app/main.py", "--format", "json")
    assert json.loads(out)["risk_level"] == "low"


def test_the_api_documents_the_value():
    text = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    assert '# "low" | "medium" | "high" | "not_checked"' in text
    assert "or `not_checked` when no check ran for the file" in (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")


# ---------- RV1: hidden directories are checked again ----------

HIDDEN = [".github/scripts/release.py", "lib/app/.agents/tool.py", "docs/.vitepress/search.py", ".claude/hook.py"]


def _hidden_project(tmp_path):
    root = tmp_path / "hidden"
    files = {"pyproject.toml": "[project]\nname = \"q\"\n", "src/ok.py": OK,
             ".venv/pyvenv.cfg": "home = /usr/bin\n", ".venv/lib/mod.py": LONG,
             "pkg/.tox/py312/lib/site-packages/dep.py": LONG, "node_modules/q/q.py": LONG}
    files.update({rel: LONG for rel in HIDDEN})
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("rel", HIDDEN)
def test_a_file_under_a_hidden_directory_is_checked_as_on_main(tmp_path, rel):
    guard = Headrace(str(_hidden_project(tmp_path)))
    for result in (guard.check_file(rel), guard.check_new_code(rel, LONG)):
        assert result.go_ahead is False and result.risk_level == "high", result.summary
        assert not any("scan skips" in note for note in result.skipped_checks)


# The file that switched a directory off is named beside the note (design K5, line L1): .venv by its pyvenv.cfg
VENV_NAMED = (".venv/pyvenv.cfg: marks .venv as a virtual environment, a directory the scan does not enter; no file "
              "under it is checked")


@pytest.mark.parametrize("rel,name,named", [(".venv/lib/mod.py", ".venv", [VENV_NAMED]),
                                            ("pkg/.tox/py312/lib/site-packages/dep.py", "site-packages", [])])
def test_a_hidden_directory_the_list_names_otherwise_stays_skipped(tmp_path, rel, name, named):
    """A virtual environment is skipped by its pyvenv.cfg and site-packages by its name, whatever the dots"""
    result = Headrace(str(_hidden_project(tmp_path))).check_file(rel)
    assert result.skipped_checks == [f"file under a directory the scan skips ({name})", *named]
    assert result.risk_level == "not_checked"


def test_the_directory_mode_checks_a_hidden_directory_as_on_main(tmp_path, monkeypatch, capsys):
    code, out = _cli(_hidden_project(tmp_path), monkeypatch, capsys, "check", ".github")
    assert code == 1 and "Verdict: ❌ does not pass" in out.splitlines()
    assert "Files that do not pass (1): .github/scripts/release.py" in out.splitlines()


def test_the_hook_blocks_a_failing_file_under_a_hidden_directory(tmp_path, monkeypatch, capsys):
    import subprocess
    from headrace.cli_commands import run_pre_commit
    root = _hidden_project(tmp_path)
    for args in (["init", "-q"], ["add", "-f", ".github/scripts/release.py", "src/ok.py", "pyproject.toml"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    monkeypatch.chdir(root)
    assert run_pre_commit(staged=True) == 1
    assert "check did not pass: 1 file does not pass (.github/scripts/release.py)" in capsys.readouterr().out


# ---------- RV2 (and RV1's directory mode): check <directory> ----------

def _lines(out):
    return [line.strip() for line in out.splitlines()]


def _no_pass_words(out):
    assert "✅" not in out and "Risk score" not in out and "passes" not in out and "files pass" not in out, out


@pytest.mark.parametrize("path,verdict,count", [
    ("legacy", "⏭️ not checked: no file under legacy was checked, exempt from checks (kept as is)",
     "1 file not checked (exempt 1)"),
    ("gen", "⏭️ not checked: no file under gen was checked, ignored by .gitignore",
     "1 file not checked (ignored by .gitignore 1)"),
    ("node_modules", "⏭️ not checked: no file under node_modules was checked, under a directory the scan skips "
                     "(node_modules)", "1 file not checked (under a skipped directory 1)"),
    ("node_modules/q", "⏭️ not checked: no file under node_modules/q was checked, under a directory the scan skips "
                       "(node_modules)", "1 file not checked (under a skipped directory 1)"),
    ("node_modules/r", "⏭️ not checked: no file under node_modules/r was checked, under a directory the scan skips "
                       "(node_modules)", None),
    ("native", "⏭️ not checked: no file under native was checked", None),
    ("other", "⏭️ not checked: no file under other was checked, every file is outside the scope of the rules file",
     "1 file not checked (outside the scope 1)"),  # listed and counted since scope-empty
])
def test_a_directory_nothing_was_checked_in_says_so(project, monkeypatch, capsys, path, verdict, count):
    (project / "node_modules" / "r").mkdir()
    (project / "node_modules" / "r" / "notes.txt").write_text("text\n", encoding="utf-8")
    code, out = _cli(project, monkeypatch, capsys, "check", path)
    assert code == 0
    assert f"Verdict: {verdict}" in _lines(out)
    assert (count in _lines(out)) if count else not any(line.endswith(" not checked (") for line in _lines(out))
    _no_pass_words(out)
    code, out = _cli(project, monkeypatch, capsys, "check", path, "--format", "markdown")
    assert code == 0 and f"**Verdict**: {verdict}" in _lines(out) and "**Risk score**" not in out
    _no_pass_words(out)
    code, out = _cli(project, monkeypatch, capsys, "check", path, "--format", "json")
    data = json.loads(out)
    assert code == 0 and data["summary"] == verdict
    assert (data["risk_level"], data["risk_score"], data["go_ahead"]) == ("not_checked", 0, True)
    assert data["files_checked"] == 0
    assert data["files_not_checked"]["total"] == (1 if count else 0)


def test_the_unread_line_stands_beside_the_verdict(project, monkeypatch, capsys):
    code, out = _cli(project, monkeypatch, capsys, "check", "native")
    assert any(line.startswith("Not checked: 1 source file") for line in _lines(out)), out


def test_the_directory_counts_the_checked_files_and_the_others_apart(project, monkeypatch, capsys):
    code, out = _cli(project, monkeypatch, capsys, "check", ".")
    assert code == 0 and "Verdict: ✅ pass" in _lines(out)
    assert "1 checked file passes" in _lines(out)
    assert "3 files not checked (exempt 1, ignore_patterns 1, outside the scope 1)" in _lines(out)
    code, out = _cli(project, monkeypatch, capsys, "check", ".", "--format", "markdown")
    assert "1 checked file passes" in _lines(out) and "3 files not checked (exempt 1, ignore_patterns 1, outside the scope 1)" in _lines(out)
    code, out = _cli(project, monkeypatch, capsys, "check", ".", "--format", "json")
    data = json.loads(out)
    assert data["summary"].startswith("✅ low risk (max 5/100): 1 checked file passes; 3 files not checked "
                                      "(exempt 1, ignore_patterns 1, outside the scope 1); "), data["summary"]
    assert data["files_checked"] == 1
    assert data["files_not_checked"] == {"total": 3, "by_kind": {"exempt": 1, "ignore_patterns": 1, "outside the scope": 1}}
    levels = {entry["file"]: entry["risk_level"] for entry in data["files"]}
    assert levels == {"legacy/old.py": "not_checked", "src/app/keep_out.py": "not_checked", "src/app/main.py": "low",
                      "other/o.py": "not_checked"}  # outside the scope: listed since scope-empty


def test_a_failing_directory_counts_the_checked_files(project, monkeypatch, capsys):
    (project / "src" / "app" / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    code, out = _cli(project, monkeypatch, capsys, "check", "src", "--format", "json")
    data = json.loads(out)
    assert code == 1
    assert "1 of 2 checked files does not pass; 1 file not checked (ignore_patterns 1); " in data["summary"]
    code, out = _cli(project, monkeypatch, capsys, "check", "src")
    assert "1 file not checked (ignore_patterns 1)" in _lines(out) and "checked file passes" not in out


def test_a_directory_where_everything_was_checked_reads_as_before(project, monkeypatch, capsys):
    (project / "src" / "lib").mkdir()
    (project / "src" / "lib" / "fine.py").write_text("def fine():\n    return 2\n", encoding="utf-8")
    code, out = _cli(project, monkeypatch, capsys, "check", "src/lib", "--format", "json")
    data = json.loads(out)
    assert data["summary"].startswith("✅ low risk (max 5/100): 1 file passes; "), data["summary"]
    assert data["files_checked"] == 1 and data["files_not_checked"] == {"total": 0, "by_kind": {}}
    code, out = _cli(project, monkeypatch, capsys, "check", "src/lib")
    assert "not checked" not in out


# ---------- RV9: no skipped-directory test for the files the scan listed ----------

def test_the_directory_check_asks_nothing_of_the_files_the_scan_listed(project, monkeypatch, capsys):
    import headrace.core_scope as core_scope
    asked = []
    real = core_scope.skipped_directory_reason
    monkeypatch.setattr(core_scope, "skipped_directory_reason", lambda root, rel: asked.append(rel) or real(root, rel))
    code, out = _cli(project, monkeypatch, capsys, "check", ".")
    assert code == 0 and "src/app/main.py" not in asked and "legacy/old.py" not in asked, asked
    # A single file the scan did not list is still asked about
    assert Headrace(str(project)).check_file("node_modules/q/q.py").risk_level == "not_checked"
    assert "node_modules/q/q.py" in asked


# ---------- RV10: scan_project walks the tree once ----------

@pytest.mark.parametrize("args", [{}, {"detail": "full"}, {"path": "src"}, {"path": "native"}])
def test_scan_project_looks_for_changes_once(project, monkeypatch, args):
    from headrace.scanning import ProjectScanning
    from headrace.tools.scan_tools import ScanProjectTool
    guard = Headrace(str(project))
    guard.project_map  # noqa: B018  (the first read: the warm start)
    walks = []
    real = ProjectScanning._detect_changes
    monkeypatch.setattr(ProjectScanning, "_detect_changes", lambda self: walks.append(1) or real(self))
    answer = ScanProjectTool().execute_tool(guard, args)
    assert "error" not in answer and "unread_sources" in answer, answer
    assert len(walks) == 1, args


# ---------- RV3: report ----------

def _report(project, monkeypatch, capsys, path, fmt):
    code, out = _cli(project, monkeypatch, capsys, "report", path, "--format", fmt)
    assert code == 0
    return out


def _verdicts(project, monkeypatch, capsys, path):
    """The verdict of report in Markdown, HTML and JSON, and the JSON summary"""
    md = [line for line in _lines(_report(project, monkeypatch, capsys, path, "markdown"))
          if line.startswith("- **Verdict**: ")]
    page = _report(project, monkeypatch, capsys, path, "html")
    import html as html_module
    shown = [html_module.unescape(line.split("</strong>: ", 1)[1].rsplit("</p>", 1)[0])
             for line in _lines(page) if line.startswith("<p><strong>Verdict</strong>: ")]
    data = json.loads(_report(project, monkeypatch, capsys, path, "json"))
    return md[0][len("- **Verdict**: "):], shown[0], data


@pytest.mark.parametrize("path,verdict,total", [
    ("legacy", "⏭️ not checked: no file under legacy was checked, exempt from checks (kept as is)", 1),
    ("node_modules", "⏭️ not checked: no file under node_modules was checked, under a directory the scan skips "
                     "(node_modules)", 1),
    ("native", "⏭️ not checked: no file under native was checked", 0),
    ("native/x.c", "⏭️ not checked, Headrace has no checks for .c files: native/x.c", 1),
    ("src/app/keep_out.py", "⏭️ exempted from checks by ignore_patterns: src/app/keep_out.py", 1),
])
def test_a_report_of_nothing_checked_says_so(project, monkeypatch, capsys, path, verdict, total):
    md, page, data = _verdicts(project, monkeypatch, capsys, path)
    assert md == verdict and page == verdict and data["summary"]["verdict"] == verdict
    assert data["summary"]["files_checked"] == 0 and data["summary"]["files_not_checked"]["total"] == total
    assert all(entry["risk_level"] == "not_checked" for entry in data["files"])


def test_a_report_counts_the_checked_files_and_the_others_apart(project, monkeypatch, capsys):
    verdict = "✅ 1 checked file passes; 3 files not checked (exempt 1, ignore_patterns 1, outside the scope 1)"
    md, page, data = _verdicts(project, monkeypatch, capsys, ".")
    assert md == verdict and page == verdict and data["summary"]["verdict"] == verdict
    assert data["summary"]["files_checked"] == 1
    assert data["summary"]["files_not_checked"] == {"total": 3, "by_kind": {"exempt": 1, "ignore_patterns": 1, "outside the scope": 1}}


def test_a_report_where_everything_was_checked_reads_as_before(project, monkeypatch, capsys):
    md, page, data = _verdicts(project, monkeypatch, capsys, "src/app/main.py")
    assert md == page == data["summary"]["verdict"] == "✅ all files pass"


# ---------- RV4: the pre-commit closing line ----------

def _committed(project):
    import subprocess
    def git(*args):
        subprocess.run(["git", "-C", str(project), *args], check=True, capture_output=True)
    git("init", "-q")
    git("add", "pyproject.toml", ".gitignore", ".headrace")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "base")
    return git


@pytest.mark.parametrize("staged", [True, False])
def test_a_commit_nothing_was_checked_in_says_so(project, monkeypatch, capsys, staged):
    from headrace.cli_commands import run_pre_commit
    git = _committed(project)
    files = ["node_modules/q/q.py", "legacy/old.py", "native/x.c"]
    git("add", "-f", *files)
    if not staged:
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "more")
        for rel in files:
            (project / rel).write_text(NOT_CHECKED[rel] + "\n", encoding="utf-8")
    monkeypatch.chdir(project)
    assert run_pre_commit(staged=staged) == 0
    out = capsys.readouterr().out
    word = "staged" if staged else "changed"
    assert out.rstrip().splitlines()[-1] == f"⏭️ no {word} file was checked (3 {word} files)", out
    assert "check passed" not in out


def test_a_commit_counts_the_checked_files_and_the_others(project, monkeypatch, capsys):
    from headrace.cli_commands import run_pre_commit
    git = _committed(project)
    git("add", "-f", "src/app/main.py", "legacy/old.py")
    monkeypatch.chdir(project)
    assert run_pre_commit(staged=True) == 0
    assert capsys.readouterr().out.rstrip().splitlines()[-1] == "✅ check passed: 1 file checked, 1 file not checked"


def test_a_commit_where_every_file_was_checked_reads_as_before(project, monkeypatch, capsys):
    from headrace.cli_commands import run_pre_commit
    git = _committed(project)
    git("add", "src/app/main.py")
    monkeypatch.chdir(project)
    assert run_pre_commit(staged=True) == 0
    # with every note of the file and the Thresholds line (step 5 of the result design, the answer 10 A)
    assert capsys.readouterr().out == ("\nSkipped: layer dependencies (no layers configured)\nThresholds: file "
                                       f"{limit('python')} lines, function {limit('python', FUNCTION)} lines, class "
                                       f"{limit('python', CLASS)} methods, range 10 % (.headrace/rules.yaml)\n\n"
                                       "✅ check passed\n")


# ---------- RV8: the findings of a backslash-named file name it as it is called ----------

@pytest.mark.skipif(sys.platform == "win32", reason="a backslash is a separator on Windows")
def test_every_finding_of_a_backslash_named_file_names_it(tmp_path):
    root = tmp_path / "bs"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = \"q\"\n", encoding="utf-8")
    body = "def badName():\n" + "".join(f"    x{i} = {i}\n" for i in range(70)) + "    return 0\n"
    (root / "src" / "we\\ird.py").write_text(body, encoding="utf-8")
    result = Headrace(str(root)).check_file("src/we\\ird.py")
    kinds = {v.type for v in result.violations}
    assert {"naming", "test_presence", "size"} <= kinds, kinds
    assert result.file == "src/we\\ird.py"
    assert {v.file for v in result.violations} == {"src/we\\ird.py"}, [(v.type, v.file) for v in result.violations]


# ---------- RV6: the line of the unread source files ----------

def test_the_line_says_no_language_of_this_project_reads_them(project, monkeypatch, capsys):
    code, out = _cli(project, monkeypatch, capsys, "check", ".")
    line = "Not checked: 5 source files no language of this project reads (.c 1, .go 1, .h 1, .ipp 1, .Rmd 1)"
    assert line in _lines(out), out
    assert "Headrace has no checks for (" not in out


def test_an_extension_is_spelled_as_most_of_its_files_spell_it(tmp_path):
    from headrace.source_extensions import unread_line, unread_sources
    paths = ["doc/a.Rmd", "doc/b.Rmd", "doc/c.rmd", "x/one.C", "x/two.c", "x/three.c", "q/A.QMD", "q/b.qmd"]
    assert unread_line(paths) == ("Not checked: 8 source files no language of this project reads "
                                  "(.c 3, .Rmd 3, .qmd 2)")
    assert unread_sources(paths) == {"total": 8, "by_extension": {".c": 3, ".Rmd": 3, ".qmd": 2}}


# ---------- RV7: the documents never call a not-checked file one that passes ----------

def test_the_documents_never_say_a_not_checked_file_passes():
    for name in ("README.md", "docs/GUIDE.md", "CONFIG.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "passes with no violations" not in text, name
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("is not checked: `skipped_checks` holds `file under a directory the scan skips (<directory name>)`"
            in readme)
