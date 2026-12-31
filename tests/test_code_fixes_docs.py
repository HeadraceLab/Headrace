"""After the 14 code fixes, the documents and the CHANGELOG follow the new behavior (2026-10-30).

The code changes are guarded by tests/test_code_fixes_config.py and tests/test_code_fixes_checkers*.py; this file
guards what the documents say:
- when the rules file is loaded for checks, values that look like dates or date-times are read as strings (RuleUI
  reads the rules file with yaml.safe_load and is not covered);
- when a value in the rules file cannot be constructed according to its tag, the whole file falls back to the built-in
  default rules; the enforcement layer configuration warnings tell "cannot be read" apart from "cannot be parsed";
- the "assigned only once" condition of the constant rule counts assignments in the branches of a module-level match;
- the suggestions for the two import name budgets are written separately (a single name: shorten it; the total for the
  whole file: spread the imports over several files), matching the advice in checkers.base;
- a warning is logged when enforcement.rules is not a list;
- the API document gives check_file's incremental and sync_bidirectional's force_export (both kept for compatibility
  with older calls);
- the module docstring of parse_isolation lists every pre-screen;
- the CHANGELOG records these fixes and the change in glob semantics; warning deduplication is scoped to the instance
  (not to "one operation"); the layout does not break lists apart.

Program messages quoted in the documents are quoted verbatim, as the program prints them.
"""
import inspect
import re
from pathlib import Path

import pytest

from headrace import config as config_module
from headrace import parse_isolation
from headrace.checkers import base as base_module
from headrace.guard import Headrace
from headrace.sync import DataSync

ROOT = Path(__file__).resolve().parents[1]

ROWS = [
    # (id, file, wording that must no longer appear or None, wording that must appear)
    ("dates", "CONFIG.md", "Values in the rules file that look like dates or times are always read as strings",
     "When the rules file is loaded for checks, values that look like dates or date-times are always read as strings"),
    ("construct", "CONFIG.md", None,
     "| A value cannot be constructed according to its tag (for example, `!!int abc` or `!!bool maybe`) | "
     "The whole file falls back to the built-in default rules |"),
    ("enf-parse", "CONFIG.md", None,
     "When reading the file itself fails (it cannot be read, is larger than 1 MB, is not a regular file, or is not "
     "UTF-8), the warning reads \"enforcement layer configuration cannot be read\"; when JSON or "
     "YAML parsing fails (a syntax error, a value that cannot be constructed according to its tag, etc.), it reads "
     "\"enforcement layer configuration cannot be parsed\"."),
    ("match", "CONFIG.md", "`try`, and `with` blocks also count", "`try`, `with`, and `match` blocks also count"),
    ("advice", "CONFIG.md", ": the name is abnormally long and does not occur in real code; shorten the name, or exempt",
     "when a single name exceeds the budget, the name is abnormally long and does not occur in real code, so shorten "
     "the name; when the total over the whole file exceeds the budget, spread these imports over several files; in "
     "both cases, you can exempt the file with `enforcement.ignore_patterns`"),
    # a rules list written as a mapping is a refusal now (design K1, line A1; finding k1a1-5)
    ("rules", "CONFIG.md", "mapping), it is treated as omitted",
     "`rules` that is not a list (for example, a single rule written directly as a mapping), a rule that is not a "
     "mapping,"),
    ("sig", "docs/API.md", "- `check_file(file_path) -> CheckResult`:",
     "- `check_file(file_path, incremental=False) -> CheckResult`:"),
    ("sig", "docs/API.md", None, "`incremental` is kept for compatibility with older calls and does not change the result"),
    ("sig", "docs/API.md", "`sync_bidirectional(scan_result=None)` is",
     "`sync_bidirectional(scan_result=None, force_export=False)` is the old name of `auto` (`force_export` is kept for "
     "compatibility with older calls and does not change the result)"),
    ("changelog", "docs/CHANGELOG.md", None, "`enforcement.json` had a UTF-8 BOM, `safe_write.allow_extensions` was dropped"),
    ("changelog", "docs/CHANGELOG.md", None, "Date-like values in the rules file"),
    ("changelog", "docs/CHANGELOG.md", None, "When `enforcement.rules` was not a list, no warning was logged"),
    ("changelog", "docs/CHANGELOG.md", None, "the same warning was printed 2–3 times"),
    ("changelog", "docs/CHANGELOG.md", "only once per operation",
     "it is now printed only once per check instance (one `Headrace`, or one enforcement layer together with the "
     "`Headrace` it creates itself"),
    ("changelog", "docs/CHANGELOG.md", None, "all instances shared the same default rules"),
    ("changelog", "docs/CHANGELOG.md", None, "The negated character sets `[!…]` and `[^…]` in path globs could match `/`"),
    ("changelog", "docs/CHANGELOG.md", None, "On Python 3.9, the layer check did not recognize standard library names"),
    ("changelog", "docs/CHANGELOG.md", None, "assignments in the branches of a module-level `match`"),
    ("changelog", "docs/CHANGELOG.md", None, "spreading these imports over several files"),
    ("changelog", "docs/CHANGELOG.md", None, "`check_bytes` treated paths with a drive letter as project-relative paths"),
    ("changelog", "docs/CHANGELOG.md", None, "was missing 10 names that can be imported directly"),
    ("changelog", "docs/CHANGELOG.md", None, "When the team rules were read-only, `export_rules` still wrote the export file"),
    ("changelog", "docs/CHANGELOG.md", None, "a pattern such as `app[!_]*` used to match `app/models.py`"),
    ("glob", "docs/CHANGELOG.md", "with the same semantics as `fnmatch`.",
     "with the same semantics as `fnmatch` (with `[^…]` also treated as negation)."),
    ("glob", "docs/CHANGELOG.md", None,
     "A `]` immediately following `[`, `[!`, or `[^` is now an ordinary character in the set (it used to be taken as "
     "the closing bracket: some forms raised an internal error, and some, such as `src/[!]*`, matched every file name "
     "under src)"),
    ("glob", "docs/CHANGELOG.md", None,
     "on Python 3.9, a reversed range in `ignore_patterns` (for example `[z-a]`) raised an internal error"),
]


@pytest.mark.parametrize("item, name, stale, fixed", ROWS, ids=[f"{r[0]}-{r[1]}-{i}" for i, r in enumerate(ROWS)])
def test_docs_follow_code_fixes(item, name, stale, fixed):
    text = (ROOT / name).read_text(encoding="utf-8")
    if stale:
        assert stale not in text, f"{name} still contains {stale!r}"
    assert fixed in text, f"{name} is missing {fixed!r}"


def test_changelog_layout():
    """CHANGELOG layout: headings have a blank line before and after; list items have no blank line between them (a
    new item follows the last item of the existing list, so the list does not become a loose list; an item directly
    followed by a heading lacks the blank line)"""
    lines = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    problems = []
    for i, line in enumerate(lines):
        if line.startswith("#") and i > 0 and lines[i - 1].strip():
            problems.append(f"line {i + 1}: no blank line before the heading")
        if line.startswith("#") and i + 1 < len(lines) and lines[i + 1].strip():
            problems.append(f"line {i + 1}: no blank line after the heading")
        if (not line.strip() and 0 < i < len(lines) - 1 and lines[i + 1].startswith("- ")
                and lines[i - 1].startswith(("- ", "  "))):
            problems.append(f"line {i + 1}: blank line between list items")
    assert not problems, problems


def test_warning_dedup_is_described_per_instance():
    """Warning deduplication is scoped to the lifetime of an instance (one ConfigManager; one enforcement layer together
    with the Headrace it creates itself); the comments and docstrings of config.py and of the modules split out of it
    (config_enforcement.py, config_normalize.py, config_infer.py) no longer say "one operation"."""
    package = ROOT / "src" / "headrace"
    paths = [package / "config.py"] + sorted(package.glob("config_*.py"))
    assert {"config_enforcement.py", "config_normalize.py", "config_infer.py"} <= {path.name for path in paths}
    for path in paths:
        assert "one operation" not in path.read_text(encoding="utf-8"), path.name
    assert "lifetime" in config_module._warn_enforcement.__doc__


def test_file_total_advice_in_docs_matches_code():
    """The remedy for the whole-file total in CONFIG.md agrees with the advice that checkers.base gives."""
    advice = base_module._ADVICE["heavy_file"]
    advice = advice[0] if isinstance(advice, tuple) else advice
    assert "spread these imports over several files" in advice
    assert "spread these imports over several files" in (ROOT / "CONFIG.md").read_text(encoding="utf-8")


def test_documented_compat_parameters_exist_and_default_false():
    assert inspect.signature(Headrace.check_file).parameters["incremental"].default is False
    assert inspect.signature(DataSync.sync_bidirectional).parameters["force_export"].default is False


def test_parse_isolation_docstring_lists_every_pre_screen():
    doc = parse_isolation.__doc__
    assert "four things" not in doc
    assert re.search(r"opening braces[^.;]*before 3\.12|before 3\.12[^.;]*opening braces", doc)
