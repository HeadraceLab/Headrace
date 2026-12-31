"""The GUIDE overview follows the product narrative of 2026-11-03: it opens with the cost structure of AI-assisted
coding, shows how an architecture drifts, states four core values, lists the checks, gives a rollout path and a
with-and-without comparison, and then the quick start; the technical reference stays under "Reference".

- "How architecture drifts" is a table with one row per drift pattern;
- "Four core values" has exactly four numbered subsections, in order: the pre-write firewall, deterministic
  verdicts, architecture as code, and lightweight and built for untrusted code;
- "What Headrace checks" names every check of the "Features" reference table, and the overview names the
  configuration added in 0.1.1 (skipped checks, thresholds, scope and exemptions, forbidden packages and patterns,
  unused imports, init, rules check, trend);
- "Rolling out Headrace" describes the three gates in order: the rules file, the pre-write check, and the write and
  commit gate, and says, as "Git hooks" does, that `git commit --no-verify` and HEADRACE_HOOK_LENIENT=1 let a commit
  past the hook, so `headrace check` in CI is the last gate;
- "With and without Headrace" compares scenarios in a table;
- the quick start also installs with pipx and uv, from the source checkout, never by package name;
- every timing figure in the overview names `headrace benchmark` as its measurement command and states the file
  count and the commit it was measured on, or points at the core value that does, so a figure cannot be quoted
  without its basis;
- the overview ends with the closing line before "Reference".
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
FIRST_PAGE = (ROOT / "README.md").read_text(encoding="utf-8")
TOP = README.partition("\n# Reference\n")[0]
# An install of the package by name through pipx or uv ("pipx install headrace", "uv tool install 'headrace[tree-sitter]'")
# options may carry a value, as in "uv tool install --python 3.12 headrace"
TOOL_INSTALL_BY_NAME = re.compile(r"(?:pipx|uv tool) install (?:-\S+(?:\s+[^-\s]\S*)?\s+)*(?:\"|')?headrace\b")
# a measured timing: a millisecond figure, or seconds with a decimal (a setting such as "default 300 seconds" is not one)
TIMING = re.compile(r"\b\d[\d,.]* (?:ms|milliseconds)\b|\b\d+\.\d+ seconds\b")

CORE_VALUES = ["safe_write", "deterministic", "rules.yaml", "untrusted"]
CHECKS = ["layer dependencies", "naming", "duplicate", "size", "test file", "forbidden", "unused imports",
          "circular dependencies"]
ROLLOUT_ORDER = ["`headrace init`", "`headrace rules check`", "`pre_flight_check`", "`safe_write`", "`headrace hooks install`"]
FEATURES_0_1_1 = ["`skipped_checks`", "`thresholds`", "`scope`", "`exemptions`", "`forbidden_packages`",
                  "`forbidden_patterns`", "`unused_imports`", "`headrace init`", "`headrace rules check`", "`headrace trend`"]


def _section(title, text=README):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^#{{1,2}} |\Z)", text, re.S | re.M)
    assert m, f"GUIDE has no \"{title}\" section"
    return m.group(1)


def _table_rows(section):
    """The body rows of the first Markdown table in the section, each as a list of cells."""
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in section.splitlines() if line.startswith("|")]
    assert len(rows) >= 3, "no table with body rows"
    return rows[0], rows[2:]


def test_drift_section_is_a_table_of_drift_patterns():
    header, rows = _table_rows(_section("How architecture drifts"))
    assert len(rows) >= 5, rows
    text = "\n".join(" ".join(r) for r in rows).lower()
    for word in ("import", "same name", "lines", "test file", "circular"):
        assert word in text, f"the drift table does not mention: {word}"


def test_four_core_values_in_order():
    section = _section("Four core values")
    headings = re.findall(r"^### (\d)\. (.+)$", section, re.M)
    assert [n for n, _ in headings] == ["1", "2", "3", "4"], headings
    parts = re.split(r"^### \d\. .+$", section, flags=re.M)[1:]
    for part, keyword in zip(parts, CORE_VALUES):
        assert keyword.lower() in part.lower(), f"core value does not mention {keyword!r}"


def test_checks_section_names_every_check():
    section = _section("What Headrace checks")
    header, rows = _table_rows(section)
    first_cells = " | ".join(r[0] for r in rows).lower()
    for check in CHECKS:
        assert check in first_cells, f"the checks table has no row for: {check}"
    assert "Features" in section, "the checks section points to the Features reference table"


def test_overview_names_the_configuration_added_in_0_1_1():
    missing = [item for item in FEATURES_0_1_1 if item not in TOP]
    assert not missing, missing


def test_rollout_describes_three_gates_in_order():
    section = _section("Rolling out Headrace")
    positions = [section.find(item) for item in ROLLOUT_ORDER]
    assert all(p >= 0 for p in positions), dict(zip(ROLLOUT_ORDER, positions))
    assert positions == sorted(positions), "the gates are described out of order"
    assert "pre-commit hook" in section, "the rollout says what catches files written with the agent's own tools"
    assert "enforcement.json" in section


# The sentence starts with "A commit"; the check starts after the capital
HOOK_BYPASS = (" commit made with `git commit --no-verify` skips the pre-commit hook, and `HEADRACE_HOOK_LENIENT=1` "
               "lets a hook that cannot import the tool pass the commit, so `headrace check` in CI remains the last gate")


@pytest.mark.parametrize("section", ["Rolling out Headrace", "Git hooks"])
def test_the_hook_bypasses_are_stated_where_the_hooks_are(section):
    assert HOOK_BYPASS in _section(section)


def test_with_and_without_is_a_scenario_table():
    header, rows = _table_rows(_section("With and without Headrace"))
    assert [h.lower() for h in header[1:]] == ["without headrace", "with headrace"], header
    assert len(rows) >= 3, rows


def test_quick_start_installs_with_pipx_and_uv_from_the_checkout():
    quick = _section("Quick start")
    for command in ("pipx install .", "uv tool install .", "uvx --from"):
        assert command in quick, f"quick start lacks: {command}"
    assert not TOOL_INSTALL_BY_NAME.search(README + "\n" + FIRST_PAGE), "the package is installed from the source checkout, not by name"


@pytest.mark.parametrize("text, hit", [
    ("pipx install headrace", True), ("uv tool install 'headrace[tree-sitter]'", True), ("uv tool install --python 3.12 headrace", True),
    ("pipx install .", False), ("uv tool install '.[tree-sitter]'", False), ("uvx --from . headrace-mcp", False),
], ids=["pipx-name", "uv-extra", "uv-option", "pipx-dot", "uv-dot-extra", "uvx-from-dot"])
def test_tool_install_by_name_pattern(text, hit):
    assert bool(TOOL_INSTALL_BY_NAME.search(text)) == hit


def test_timing_figures_state_their_basis():
    paragraphs = [p for p in TOP.split("\n\n") if TIMING.search(p)]
    assert paragraphs, "the overview quotes at least one measured timing"
    for p in paragraphs:
        if "core value 4" in p:
            continue   # a figure quoted elsewhere points at the paragraph that states its basis
        assert re.search(r"`headrace benchmark[^`]*`", p), f"a timing without its measurement command: {p[:120]!r}"
        assert re.search(r"\b\d{2,} (?:Python )?files\b", p), f"a timing without the file count it was measured on: {p[:120]!r}"
        assert re.search(r"\bcommit [0-9a-f]{7}\b", p), f"a timing without the commit it was measured on: {p[:120]!r}"


def test_overview_ends_with_the_closing_line():
    last = [line for line in TOP.rstrip().splitlines() if line.strip() and line.strip() != "---"][-1]
    assert last.startswith("> **Headrace**"), last
