"""Every kind of result for which no check ran (rework RN of the designer's round of 2026-11-12, after review round 1):

- RN5: a file exempted by enforcement.ignore_patterns lists one skipped_checks sentence, as a file outside the scope,
  ignored by .gitignore, exempt, or of a type Headrace has no checks for does, and keeps its own summary; the documents
  say which summary each kind has.
- RN4: safe_write of a file for which no check ran reports its post-write recheck as not checked, not as "passed:
  risk 0/100".
- RN7: in "Headrace has no checks for <.ext> files" and "a <.ext> file is checked as <Language> only in ...", the
  extension is spelled as in the file name, and the documents say so.
"""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.tools.check_tools import CheckFileTool
from headrace.tools.enforcement_tools import EnforcementCheckTool, SafeWriteTool

ROOT = Path(__file__).resolve().parent.parent
LONG = "def BadFunctionName():\n" + "".join(f"    x{i} = {i}\n" for i in range(102)) + "    return 0\n"
IGNORE_PATTERNS_NOTE = "file exempted by ignore_patterns"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    files = {"pyproject.toml": "", "src/app/core.py": "def run():\n    return 1\n", "gen/pat.py": LONG,
             "third_party/v.py": LONG, "native/big.c": LONG,
             ".headrace/enforcement.json": json.dumps({"enforcement": {"ignore_patterns": ["pat.py"]},
                                                     "safe_write": {"allow_extensions": [".c"]}}),
             ".headrace/rules.yaml": "exemptions:\n  - pattern: third_party/**\n    reason: third party\n"}
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


# ---------- RN5: ignore_patterns ----------

def test_an_ignore_patterns_result_lists_one_sentence_and_keeps_its_summary(project):
    result = Headrace(str(project)).check_file("gen/pat.py")
    assert (result.violations, result.risk_score, result.go_ahead) == ([], 0, True)
    assert result.skipped_checks == [IGNORE_PATTERNS_NOTE]
    assert result.summary == "⏭️ exempted from checks by ignore_patterns: gen/pat.py"


def test_new_code_the_mcp_tools_and_the_listing_of_safe_write_say_the_same(project):
    guard = Headrace(str(project))
    assert guard.check_new_code("gen/new/pat.py", LONG).skipped_checks == [IGNORE_PATTERNS_NOTE]
    assert guard.skipped_checks("gen/new/pat.py", LONG) == [IGNORE_PATTERNS_NOTE]
    assert CheckFileTool().execute_tool(guard, {"file_path": "gen/pat.py"})["skipped_checks"] == [IGNORE_PATTERNS_NOTE]
    checked = EnforcementCheckTool().execute_tool(guard, {"file_path": "gen/new/pat.py", "content": LONG})
    assert checked["skipped_checks"] == [IGNORE_PATTERNS_NOTE]
    assert checked["message"] == "⏭️ exempted from checks by ignore_patterns: gen/new/pat.py"
    written = SafeWriteTool().execute_tool(guard, {"file_path": "gen/new/pat.py", "content": LONG})
    assert written["action"] == "written" and written["skipped_checks"] == [IGNORE_PATTERNS_NOTE]


def test_an_exemption_still_comes_first(project):
    """One sentence only: a file both exempt in the rules file and matched by ignore_patterns lists the exemption"""
    (project / "third_party" / "pat.py").write_text(LONG, encoding="utf-8")
    result = Headrace(str(project)).check_file("third_party/pat.py")
    assert result.skipped_checks == ["file exempt: third party"]
    assert result.summary == "⏭️ exempt from checks: third_party/pat.py (third party)"


# ---------- RN5: the documents say which summary each kind has ----------

def _api():
    return (ROOT / "docs" / "API.md").read_text(encoding="utf-8")


def test_the_api_lists_the_ignore_patterns_sentence():
    assert f'- "{IGNORE_PATTERNS_NOTE}":' in _api()
    assert "files exempted by `ignore_patterns` list nothing" not in _api()


@pytest.mark.parametrize("rel", ["third_party/v.py", "gen/pat.py", "native/big.c"])
def test_each_summary_the_documents_quote_is_the_one_the_program_gives(project, rel):
    """docs/API.md and GUIDE quote the summary of each kind in the form the program gives it"""
    summary = Headrace(str(project)).check_file(rel).summary
    shape = {"third_party/v.py": "⏭️ exempt from checks: <path> (<reason>)",
             "gen/pat.py": "⏭️ exempted from checks by ignore_patterns: <path>",
             "native/big.c": "⏭️ not checked, <reason>: <path>"}[rel]
    head = shape.split("<")[0]
    assert summary.startswith(head) and summary.endswith(rel + (" (third party)" if rel == "third_party/v.py" else ""))
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert f'`{shape}`' in _api() and f'`{shape}`' in readme


# ---------- RN4: the post-write recheck of a file no check ran for ----------

@pytest.mark.parametrize("rel,summary", [
    ("native/new.c", "⏭️ not checked, Headrace has no checks for .c files: native/new.c"),
    ("gen/new/pat.py", "⏭️ exempted from checks by ignore_patterns: gen/new/pat.py"),
])
def test_safe_write_reports_the_recheck_of_a_file_no_check_ran_for_as_not_checked(project, rel, summary):
    written = SafeWriteTool().execute_tool(Headrace(str(project)), {"file_path": rel, "content": LONG})
    assert written["action"] == "written" and written["risk_score"] == 0
    assert written["post_check"] == "post-write recheck: " + summary
    assert "passed" not in written["post_check"]


def test_safe_write_of_a_checked_file_keeps_its_recheck_text(project):
    written = SafeWriteTool().execute_tool(Headrace(str(project)), {"file_path": "src/app/extra.py",
                                                                   "content": "def run():\n    return 2\n"})
    assert written["post_check"] == f"post-write recheck passed: risk {written['risk_score']}/100"


# ---------- RN7: the extension as the file name spells it ----------

@pytest.mark.parametrize("rel,note", [
    ("docs/report.Rmd", "all checks (a .Rmd file is checked as R only in an R project)"),
    ("ext/B.Ipp", "all checks (a .Ipp file is checked as C++ only in a C++ project)"),
    ("native/fast.PYX", "all checks (Headrace has no checks for .PYX files)"),
    ("native/fast.pyx", "all checks (Headrace has no checks for .pyx files)"),
])
def test_the_extension_of_the_sentence_is_the_file_names_own(project, rel, note):
    result = Headrace(str(project)).check_new_code(rel, "x\n")
    assert result.skipped_checks == [note]
    assert result.summary == f"⏭️ not checked, {note[len('all checks ('):-1]}: {rel}"


def test_the_documents_say_the_extension_is_spelled_as_in_the_file_name():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert _api().count("with the extension as the file name spells it in place of `<.ext>`") == 3
    assert "extension in lower case" not in _api() and "extension in lower case" not in readme
    assert "with the extension as the file name spells it (the full list" in readme
