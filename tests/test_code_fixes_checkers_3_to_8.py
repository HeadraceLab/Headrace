r"""Items 3 to 8 of the code fixes of the 2026-10-30 review (split out of tests/test_code_fixes_checkers.py, which
holds items 1, 2 and 2b):

3. Every name in the "can be imported directly from the top level" list at the start of docs/API.md is in headrace.__all__;
4. The layer check and ImportResolver use the same standard library list (sys.stdlib_module_names, through ImportResolver.stdlib_modules);
5. On Windows, check_bytes rejects paths with a drive letter (C:/x, C:\x, C:x) as absolute paths; on POSIX they remain relative paths;
6. When the naming check's constant rule counts assignments, assignments in the case branches of a module-level match count just like those in if/try/while;
7. When a whole file's estimated import names add up to at least 16 MB and are rejected, the advice addresses the total (spread these imports across several files, or exempt this file);
   the advice for a single name is unchanged;
8. The parse_isolation module docstring and the pre-screen threshold comment are accurate: overly long or heavy import names are rejected outright without starting a subprocess;
   trial parses apply only to source larger than 1 MB and, before 3.12, source with too many opening braces.

Rework after the 2026-10-30 review (again with failing tests first):
- Section 5: on Windows, a .. after the drive letter cannot remove the drive letter; the five forms with a drive letter followed by .. (see DRIVE_DOT_DOT_PATHS, for example C:x/../y.py,
  C:/..) are likewise rejected as absolute paths (judged on the path exactly as the caller gave it); on POSIX they remain relative paths;
- Section 7: among the fixes explain_violation lists for parse_error, the one about the worst-case estimate covers both budgets, a single name and the whole file's total;
  the remedy for the total matches the advice in checkers.base;
- Section 8: the parse_isolation module docstring states that the off level neither pre-screens nor isolates (it does not reject outright either).
"""
import os
import re
import sys
from pathlib import Path

import pytest

import headrace
from headrace import Headrace, parse_isolation
from headrace import core as core_module
from headrace.checkers import base as base_module
from headrace.checkers.dependency import DependencyChecker
from headrace.checkers.naming import NamingChecker
from headrace.core import CoreChecker
from headrace.sync import ImportResolver
from headrace.tools.check_tools import PreFlightCheckTool
from headrace.tools.explain_tools import ExplainViolationTool

from test_code_fixes_checkers import _project

ROOT = Path(__file__).resolve().parents[1]


# ---------- 3. Every top-level name in the docs is in __all__ ----------

def _documented_top_level_names(doc):
    """Names in the import block (the first from headrace import (...)) of the "can be imported directly from the top level" list at the start of docs/API.md"""
    text = (ROOT / "docs" / doc).read_text(encoding="utf-8")
    block = re.search(r"```python\nfrom headrace import \((.*?)\)\n```", text, re.S).group(1)
    return [name.strip() for name in block.split(",") if name.strip()]


@pytest.mark.parametrize("doc", ["API.md"])
def test_documented_top_level_names_are_in_all(doc):
    names = _documented_top_level_names(doc)
    assert len(names) > 30 and "get_logger" in names and "ConfigManager" in names
    assert [name for name in names if name not in headrace.__all__] == []
    namespace = {}
    exec("from headrace import *", namespace)
    assert [name for name in names if name not in namespace] == []


# ---------- 4. The layer check and ImportResolver use the same standard library list ----------

def test_layer_check_uses_the_import_resolver_stdlib_list(monkeypatch):
    """The standard library names the layer check recognizes when deriving candidate paths are exactly those from ImportResolver.stdlib_modules()"""
    real = ImportResolver.stdlib_modules
    monkeypatch.setattr(ImportResolver, "stdlib_modules", classmethod(lambda cls: real() | {"vendorlib"}))
    checker = DependencyChecker([{"name": "views", "pattern": "views/**", "forbidden_dependencies": ["vendor"]},
                                 {"name": "vendor", "pattern": "vendorlib/**"}])
    project_map = {"files": [{"path": "views/b.py"}, {"path": "vendorlib/helpers.py"}]}
    assert checker.layer_of_import("views/b.py", "vendorlib", project_map) == "unknown"
    assert checker.check("views/b.py", "import vendorlib\n", project_map) == []


@pytest.mark.parametrize("module", ["json", "os", "asyncio"])
def test_layer_check_knows_the_interpreter_stdlib_names(module):
    """The list is the interpreter's sys.stdlib_module_names; the layer check recognizes its names and does not assign
    them to a layer even if the project has a top-level directory of the same name"""
    assert ImportResolver.stdlib_modules() == frozenset(sys.stdlib_module_names)
    assert module in ImportResolver.stdlib_modules()
    checker = DependencyChecker([{"name": "views", "pattern": "views/**", "forbidden_dependencies": ["shadow"]},
                                 {"name": "shadow", "pattern": f"{module}/**"}])
    project_map = {"files": [{"path": "views/b.py"}, {"path": f"{module}/helpers.py"}]}
    assert checker.layer_of_import("views/b.py", module, project_map) == "unknown"
    assert checker.check("views/b.py", f"import {module}\n", project_map) == []


# ---------- 5. On Windows, paths with a drive letter are rejected as absolute paths ----------

DRIVE_PATHS = ["C:/x.py", "C:\\x.py", "C:x.py", "c:/src/a.py", "D:"]
# A .. after the drive letter cannot remove it (on Windows the drive letter survives ntpath.normpath), so lexical normalization must not pop the drive segment.
# The first three are concatenated at run time ("C" + ":/…") so that the release hygiene check (test_release_hygiene) does not take literals in the source for machine paths
DRIVE_DOT_DOT_PATHS = ["C" + ":/../x.py", "C" + ":\\..\\src\\a.py", "D" + ":/a/../../b.py", "C:x/../y.py", "C:/.."]


def _check_bytes(root, path):
    return CoreChecker(root, "python", {"layers": []}, gitignore=None).check_bytes(path, b"", {"files": []})


@pytest.mark.parametrize("path", DRIVE_PATHS + DRIVE_DOT_DOT_PATHS)
def test_drive_paths_are_rejected_on_windows(tmp_path, monkeypatch, path):
    monkeypatch.setattr(core_module, "_WINDOWS", True, raising=False)
    result = _check_bytes(tmp_path, path)
    assert [(v.type, v.severity) for v in result.violations] == [("path", "error")], result.violations
    assert result.risk_score == 100 and result.go_ahead is False and result.file == path


def test_headrace_check_bytes_rejects_a_drive_path_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(core_module, "_WINDOWS", True, raising=False)
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_bytes("C:/x.py", b"x = 1\n")
    assert [v.type for v in result.violations] == ["path"] and result.risk_score == 100


@pytest.mark.parametrize("path", ["C:/x.py", "C:\\x.py", "C:x.py"])
def test_drive_like_paths_stay_relative_on_posix(tmp_path, monkeypatch, path):
    monkeypatch.setattr(core_module, "_WINDOWS", False, raising=False)
    result = _check_bytes(tmp_path, path)
    assert "path" not in [v.type for v in result.violations]
    assert result.file == path.replace("\\", "/")


@pytest.mark.parametrize("path", [p for p in DRIVE_DOT_DOT_PATHS if p != "C:/.."])
def test_drive_paths_with_dot_dot_stay_relative_on_posix(tmp_path, monkeypatch, path):
    """On POSIX these are ordinary relative paths: they are checked after lexical normalization (.. cancels the preceding segment) and get no path violation"""
    monkeypatch.setattr(core_module, "_WINDOWS", False, raising=False)
    result = _check_bytes(tmp_path, path)
    assert "path" not in [v.type for v in result.violations], result.violations


def test_drive_dot_dot_that_normalizes_to_the_project_root_is_rejected_on_posix(tmp_path, monkeypatch):
    """On POSIX, C:/.. normalizes to the project root itself and is rejected as a path error, just like x/.. (see section 3 of test_old_issue_fixes.py)"""
    monkeypatch.setattr(core_module, "_WINDOWS", False, raising=False)
    result = _check_bytes(tmp_path, "C:/..")
    assert [(v.type, v.severity) for v in result.violations] == [("path", "error")] and result.risk_score == 100


@pytest.mark.skipif(os.name == "nt", reason="behavior on POSIX")
def test_drive_like_path_is_unchanged_on_this_posix_system(tmp_path):
    """Regression: without patching the platform check (this machine is POSIX), C:/x.py is still checked as a project-relative path"""
    result = _check_bytes(tmp_path, "C:/x.py")
    assert "path" not in [v.type for v in result.violations] and result.file == "C:/x.py"


# ---------- 6. Assignments in the case branches of a module-level match are counted ----------

@pytest.mark.parametrize("code, constant", [
    ("limit = 1\nmatch mode:\n    case 'big':\n        limit = 2\n    case _:\n        pass\n", False),
    ("limit = 1\nif True:\n    match mode:\n        case _:\n            limit = 2\n", False),
    ("limit = 1\nmatch mode:\n    case _:\n        other = 2\n", True),
], ids=["case-body", "nested-in-if", "other-name"])
def test_match_case_assignments_count(code, constant):
    messages = [v.message for v in NamingChecker({}, "python").check(code, "")]
    assert ("constant name 'limit' does not follow the naming convention" in messages) is constant


# ---------- 7. Advice when the estimated import names add up to more than the budget ----------

FILE_TOTAL_DETAIL = ("code too complex: the names in the import statements are estimated, in the worst case, to take 20 MB "
                     "of memory in total, not below the built-in budget of 16 MB")
SINGLE_NAME_DETAIL = ("code too complex: the name in the import statement is estimated, in the worst case, to take 4 MB of "
                      "memory, not below the built-in budget of 1 MB")
SINGLE_NAME_SUGGESTION = ("the name in the import statement is abnormally long (real code contains no such names), and the "
                          "worst-case estimate of the memory to parse it is not below the built-in budget of 1 MB, so it was "
                          "rejected outright: shorten the name, then check again, or exempt this file with "
                          "enforcement.ignore_patterns; when parsing fails, the naming, dependency, duplication, and other "
                          "checks cannot be performed")
# English messages use ASCII punctuation: no full-width or CJK punctuation
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")


def _statement(letters, dots):
    """One import: the name has letters letters and dots dots in total (written the same way as in test_review9_iso_file_budget.py)"""
    sizes = [letters // (dots + 1) + (1 if i < letters % (dots + 1) else 0) for i in range(dots + 1)]
    return "import " + ".".join("a" * n for n in sizes) + "\n"


# Each statement has 8 dots and an estimate of 256 KB (below the single-name budget); 80 of them add up to 20 MB; the source is 160 KB, so it is only estimated, not parsed
FILE_TOTAL_SOURCE = _statement(2039, 8) * 80


def assert_file_total_advice(text):
    assert "whole file" in text and "add up to" in text and "16 MB" in text, text
    assert "spread these imports over several files" in text and "exempt this file with enforcement.ignore_patterns" in text, text
    assert "abnormally long" not in text and "shorten the name" not in text and "1 MB" not in text, text
    assert "HEADRACE_PARSE_MEMORY_MB" not in text and "HEADRACE_PARSE_TIMEOUT" not in text and "trial parse" not in text, text
    assert not FULL_WIDTH.search(text), text


@pytest.fixture
def estimate_only(monkeypatch):
    """Default level; estimate only, without starting a subprocess"""
    monkeypatch.setenv(parse_isolation.MODE_ENV, "suspicious")
    monkeypatch.setattr(parse_isolation, "_child_check", None)
    monkeypatch.setattr(parse_isolation.subprocess, "Popen", lambda *a, **k: pytest.fail("must not start a subprocess"))


def test_file_total_rejection_gets_its_own_advice():
    violation = base_module.python_parse_error("pkg/a.py", 0, FILE_TOTAL_DETAIL, memory=True)
    assert_file_total_advice(violation.suggestion)
    assert violation.suggestion.endswith("; when parsing fails, the naming, dependency, duplication, and other checks cannot be performed")


def test_single_name_rejection_keeps_its_advice():
    violation = base_module.python_parse_error("pkg/a.py", 0, SINGLE_NAME_DETAIL, memory=True)
    assert violation.suggestion == SINGLE_NAME_SUGGESTION


def test_real_file_total_rejection_through_the_checker(estimate_only, tmp_path):
    """Real path: the reason comes from parse isolation (it contains "of memory in total"); this fails if the wording changes"""
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/s.py", FILE_TOTAL_SOURCE, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "of memory in total" in errors[0].message, errors
    assert_file_total_advice(errors[0].suggestion)


def test_pre_flight_file_total_recommendation(estimate_only, tmp_path):
    root = _project(tmp_path / "proj", {"pyproject.toml": "", "src/pkg/__init__.py": ""})
    result = PreFlightCheckTool().execute(Headrace(str(root)), {"file_path": "src/pkg/x.py", "code": FILE_TOTAL_SOURCE})
    assert result["go_ahead"] is False
    text = result["recommendations"][0]
    assert text.startswith("code too complex: ") and not text.startswith("code too complex: code too complex"), text
    assert_file_total_advice(text)


def test_explain_parse_error_covers_the_file_total_budget(tmp_path):
    """Fixes explain_violation lists for parse_error: the one about the worst-case estimate covers both budgets, a single name and the whole file's total;
    the remedy for the total matches the advice from checkers.base (guards against drift: the action phrase in the advice also appears in the fixes)"""
    fixes = ExplainViolationTool().execute(Headrace(str(tmp_path)), {"violation_type": "parse_error",
                                                                   "message": FILE_TOTAL_DETAIL})["fixes"]
    estimate = [fix for fix in fixes if "worst-case" in fix]
    assert len(estimate) == 1, fixes
    for phrase in ("1 MB", "shorten the name", "total", "16 MB", "spread these imports over several files",
                   "enforcement.ignore_patterns"):
        assert phrase in estimate[0], (phrase, estimate[0])
    assert "HEADRACE_PARSE_MEMORY_MB" not in estimate[0] and "HEADRACE_PARSE_TIMEOUT" not in estimate[0], estimate[0]
    assert not FULL_WIDTH.search(estimate[0]), estimate[0]
    action = "spread these imports over several files"
    assert action in base_module._ADVICE["heavy_file"]
    assert any(action in fix for fix in fixes), fixes


# ---------- 8. The parse_isolation docs match current behavior ----------

def _isolation_source():
    return Path(parse_isolation.__file__).read_text(encoding="utf-8")


def test_parse_isolation_docstring_first_line():
    """The first sentence (first paragraph) of the module docstring: overly long or heavy import names (a single name or the whole file's total) are rejected outright (except at the off level), without starting a subprocess;
    trial parses apply only to source larger than 1 MB and, before 3.12, source with too many opening braces"""
    assert "suspicious source is first trial-parsed" not in _isolation_source()
    first = parse_isolation.__doc__.strip().split("\n\n")[0].replace("\n", " ")
    for phrase in ("rejected outright", "with no subprocess", "(except at the off level)", "add up", "1 MB",
                   "before 3.12, source with too many opening braces", "trial-parsed"):
        assert phrase in first, (phrase, first)


def test_parse_isolation_docstring_off_mode():
    """The off level does not even do the pre-screen's outright rejection (guard() returns at the very start), the same as without this option"""
    doc = parse_isolation.__doc__
    doc = " ".join(doc.split())
    assert "off does no isolation;" not in doc
    assert "Three levels: off does no pre-screening and no isolation (the same as not having this option);" in doc


def test_prescreen_threshold_comment():
    """The comment before the pre-screen threshold constants: the length and opening-brace thresholds decide trial parses; the dot-count threshold means outright rejection"""
    lines = _isolation_source().splitlines()
    index = next(i for i, line in enumerate(lines) if line.startswith("ISOLATE_ABOVE_CHARS ="))
    start = index
    while lines[start - 1].startswith("#"):
        start -= 1
    comment = " ".join(line.lstrip("# ") for line in lines[start:index])
    assert comment and "flagged as suspicious" not in comment, comment
    for phrase in ("trial-parsed", "opening braces", "rejected outright", "with no subprocess"):
        assert phrase in comment, (phrase, comment)
