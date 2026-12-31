"""What the GUIDE says about parse isolation, the tree-sitter fallback, tool parameters and the project
layout agrees with the code.

A review on 2026-10-30 found several statements that had fallen behind the code:
- "The estimate is a conservative upper bound" still recommended raising HEADRACE_PARSE_MEMORY_MB, but budget
  rejections depend only on the constant budgets, so raising the memory limit does not help;
- the trial-parse triggers still listed import names whose estimates fall between the budget and the memory
  limit; such names are now rejected outright, without a subprocess;
- it spoke of two direct rejections of the pre-screening; there are now three;
- it said "20,000 braces", but the code counts opening braces only;
- the bound for the whole-file total covered only pure ASCII files, and "about two thousand or more short
  dotted names" did not match the estimate;
- the tree-sitter size-limit note ("except that the JS/TS function length is recorded as 0") read as if the
  results differed from those without tree-sitter;
- `title` is joined into one line rather than reduced to its first line; the project layout missed
  parse_isolation.py.
"""
import re
from pathlib import Path

import pytest

from headrace import parse_isolation
from headrace.graph_json import TITLE_MAX_LENGTH, safe_title

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
PUBLIC_DOCS = [ROOT / "README.md", ROOT / "CONFIG.md", *sorted((ROOT / "docs").glob("*.md"))]


def _bullet(title):
    line = next((text for text in README.splitlines() if re.match(rf"^\s*- \*\*{re.escape(title)}\*\*", text)), None)
    assert line, f"GUIDE has no \"{title}\" item"
    return line


def _dotted_import(dots):
    return "import " + ".".join(["a"] * (dots + 1)) + "\n"


# ---------- Budget rejections do not depend on the memory limit ----------

def test_budget_note_does_not_recommend_raising_memory_limit():
    bullet = _bullet("The estimate is a conservative upper bound")
    assert "Raise `HEADRACE_PARSE_MEMORY_MB` when needed" not in bullet
    assert "the built-in budgets reject some crafted inputs whose actual usage is below the memory limit" in bullet
    assert "raising `HEADRACE_PARSE_MEMORY_MB` does not change these rejections" in bullet


@pytest.mark.parametrize("memory_mb", ["1024", "100000"])
def test_budget_rejection_ignores_memory_limit_and_skips_trial_parse(memory_mb, monkeypatch):
    """A name whose estimate lies between the 1 MB budget and the memory limit is rejected outright (a definitive
    result), however high the limit is set, and no subprocess is started."""
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "suspicious")
    monkeypatch.setenv("HEADRACE_PARSE_MEMORY_MB", memory_mb)
    calls = []
    monkeypatch.setattr(parse_isolation, "trial_parse", lambda *a, **k: calls.append(a))
    source = _dotted_import(200)   # 200 dots × about 400 characters × 16 bytes ≈ 1.2 MB: at least the budget, far below the limit
    with pytest.raises(parse_isolation.TooComplex) as exc:
        parse_isolation.guard(source)
    assert exc.value.transient is False
    assert "not below the built-in budget of 1 MB" in str(exc.value) and "also not below the memory limit" not in str(exc.value)
    assert calls == []


# ---------- Trial-parse triggers and the number of direct rejections ----------

def test_trial_parse_bullet_lists_current_triggers_only():
    bullet = _bullet("Trial parse")
    assert "between the budget and the memory limit" not in bullet
    assert ("source over 1 MB is first trial-parsed in a subprocess with memory (default 1 GB) and time "
            "(default 5 seconds) limits, as is source with too many opening braces on versions before 3.12") in bullet


THRESHOLD_NOTE = "1,048,576 characters (1 MB of ASCII text; the limit counts characters, not bytes)"


def test_trial_parse_threshold_is_characters():
    """The 1 MB trial-parse threshold is a count of characters (len of the source text), and the GUIDE says so where
    it gives the threshold: the "Security and reliability" item, the HEADRACE_PARSE_ISOLATION row (without nested
    parentheses) and the "Trial parse" bullet; CONFIG.md says so where files within 1 MB are parsed directly."""
    assert parse_isolation.ISOLATE_ABOVE_CHARS == 1_048_576
    assert parse_isolation._needs_trial("a" * 1_048_577) and not parse_isolation._needs_trial("a" * 1_048_576)
    # 600,000 two-byte characters are 1.2 MB in UTF-8 but stay below the threshold
    assert not parse_isolation._needs_trial("\u00e9" * 600_000)
    item = next(line for line in README.splitlines() if line.startswith("3. **Isolated trial parsing**"))
    row = next(line for line in README.splitlines() if line.startswith("| `HEADRACE_PARSE_ISOLATION` |"))
    for text in (item, _bullet("Trial parse")):
        assert THRESHOLD_NOTE in text, text[:120]
    # The row gives the same note without nested parentheses
    assert ("source larger than 1 MB (1,048,576 characters, which is 1 MB of ASCII text; the limit counts characters, "
            "not bytes) is first trial-parsed in a resource-limited subprocess") in row
    assert "))" not in row
    config = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert "files within 1 MB (1,048,576 characters)" in config


def test_direct_rejections_are_three():
    assert "both direct rejections" not in README
    assert "all three direct rejections of the pre-screening still apply" in README
    start = README.index("- **Extremely long dotted import names (all versions)**")
    end = README.index("How the pre-screening counts", start)
    assert re.findall(r"^    (\d)\. ", README[start:end], re.M) == ["1", "2", "3"]


# ---------- Only opening braces are counted ----------

@pytest.mark.parametrize("doc", PUBLIC_DOCS, ids=lambda p: p.relative_to(ROOT).as_posix())
def test_brace_rule_names_opening_braces(doc):
    text = doc.read_text(encoding="utf-8")
    for phrase in ("curly braces", "20,000 braces", "too many braces"):
        assert phrase not in text, f"{doc.name} still says \"{phrase}\""


def test_readme_states_opening_brace_rule_twice():
    assert README.count("more than 20,000 opening braces `{`") == 2, \
        "both the environment variable table and \"f-strings before 3.12\" should say opening braces"


def test_brace_rule_counts_only_opening_braces(monkeypatch):
    monkeypatch.setattr(parse_isolation.sys, "version_info", (3, 11, 9, "final", 0))
    n = parse_isolation.MAX_BRACES_BEFORE_312
    assert not parse_isolation._needs_trial("{" * (n // 2 + 1) + "}" * (n // 2 + 1)), \
        "opening plus closing braces above the limit must not trigger"
    assert parse_isolation._needs_trial("{" * (n + 1))


# ---------- Whole-file total: the non-ASCII bound and the stated limitation ----------

def test_file_budget_bound_states_non_ascii_case():
    start = README.index("    3. The per-name budget covers one name at a time")
    rule = README[start:README.index("\n", start)]
    assert "dots × statement length × 64 bytes and 512 × dots × 16 bytes" in rule
    assert "about two thousand or more short dotted names" not in rule
    assert "about four thousand dots in total" in rule
    assert "about two thousand dots when the file contains any non-ASCII character" in rule


def _statement(names, dots, non_ascii):
    body = "import " + ", ".join(f"m{i}" + ".x" * dots for i in range(names)) + "\n"
    return ("# é\n" if non_ascii else "") + body


@pytest.mark.parametrize("names, non_ascii, rejected", [
    (1800, False, False), (2400, False, True),   # two dots per name: a pure ASCII file is rejected at about 4000 dots in total
    (900, True, False), (1300, True, True),      # about 2000 dots when the file contains a non-ASCII character
])
def test_file_budget_threshold_matches_readme(names, non_ascii, rejected, monkeypatch):
    monkeypatch.setenv("HEADRACE_PARSE_ISOLATION", "suspicious")
    monkeypatch.setattr(parse_isolation, "trial_parse", lambda *a, **k: None)
    source = _statement(names, 2, non_ascii)
    if rejected:
        with pytest.raises(parse_isolation.TooComplex, match="of memory in total"):
            parse_isolation.guard(source)
    else:
        parse_isolation.guard(source)


# ---------- tree-sitter size limit: same results as without tree-sitter ----------

def test_tree_sitter_limit_note_says_results_match_without_tree_sitter():
    bullet = _bullet("Regex-based parsing is approximate")
    assert "except that the JS/TS function length" not in bullet
    assert ("The results are the same as when tree-sitter is not installed, and the function length (lines) of "
            "JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ functions is likewise recorded as 0") in bullet


# ---------- title is joined into one line ----------

def test_title_is_joined_into_one_line():
    row = next(text for text in README.splitlines() if text.startswith("| `visualize_dependencies` |"))
    assert "takes a single line" not in row
    assert "joined into a single line (line breaks and control characters are replaced with spaces)" in row
    assert f"of at most {TITLE_MAX_LENGTH} characters" in row
    assert safe_title("first line\nsecond line\r\nthird line") == "first line second line third line"
    assert len(safe_title("x" * 300)) == TITLE_MAX_LENGTH
    assert "takes a single line" not in (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")


# ---------- The project layout lists every module ----------

def test_project_layout_lists_every_module():
    m = re.search(r"^## Project layout\n+```\n(.*?)```", README, re.S | re.M)
    assert m, "GUIDE has no code block under \"Project layout\""
    missing = [p.name for p in sorted((ROOT / "src" / "headrace").glob("*.py")) if p.name not in m.group(1)]
    assert not missing, f"modules missing from the project layout: {missing}"


# ---------- Hook backup scope: only hooks with the same name are backed up ----------

def test_hook_backup_scope_names_same_named_hooks(tmp_path, monkeypatch):
    """install looks only at the pre-commit and post-commit slots: a user hook of the same name is renamed as a
    backup, and other hooks are left alone."""
    import subprocess
    from headrace.hooks import BACKUP_SUFFIX, GitHooks
    monkeypatch.setenv("HOME", str(tmp_path))
    subprocess.run(["git", "-C", str(tmp_path), "init", "-q"], check=True, capture_output=True)
    hooks_dir = tmp_path / ".git" / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)
    for name in ("pre-commit", "commit-msg"):
        (hooks_dir / name).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    assert GitHooks(str(tmp_path)).install()["success"]
    assert (hooks_dir / ("pre-commit" + BACKUP_SUFFIX)).is_file()
    assert (hooks_dir / "commit-msg").read_text(encoding="utf-8") == "#!/bin/sh\nexit 0\n"
    assert not (hooks_dir / ("commit-msg" + BACKUP_SUFFIX)).exists()
    line = next(text for text in README.splitlines() if "headrace-backup" in text and "is first renamed to" in text)
    assert "Any other hook already in the hooks directory" not in line
    assert "An existing `pre-commit` or `post-commit` hook that is not recognized as the tool's hook" in line


# ---------- Benchmark figures: the whole repository at the named commit ----------

def test_benchmark_figures_say_they_count_the_whole_repository():
    """fr-12, co-01, wo-02: three readers took "333 Python files, 75,048 lines" for src/; the figures count every
    Python file of the repository at commit 2f53126, tests and examples included."""
    line = _bullet("Fast enough to sit in the write path")
    assert ("on the whole Headrace repository at commit 2f53126 (333 Python files and 75,048 lines, src/, tests, and "
            "examples together;") in line
    assert "on Headrace's own source (commit 2f53126" not in line


# ---------- The repository's .mcp.json: what HEADRACE_PYTHON must name ----------

def test_repository_mcp_json_paragraph_names_the_interpreter_requirements():
    """op-13, fr-01, fr-03, co-12, wo-13: the paragraph on the repository's .mcp.json did not say that the interpreter
    needs PyYAML or that Windows usually has `python` rather than `python3`."""
    paragraph = next(text for text in README.splitlines() if text.startswith("That file starts the server from `src/`"))
    assert ("`HEADRACE_PYTHON` must name an interpreter that has PyYAML installed (`pyyaml`, Headrace's one dependency), "
            "or the server exits with a `ModuleNotFoundError` whose one line names the interpreter and says what to "
            "do, `Headrace needs PyYAML, which this interpreter (<path>) does not have: install it "
            "with \"pip install pyyaml\" or run Headrace with another interpreter (<reason>)`, where the reason is Python's "
            "own `No module named 'yaml'`; on Windows "
            "the command is "
            "usually `python`, not `python3`, so set `HEADRACE_PYTHON` to `python` or to the interpreter's path "
            "there.") in paragraph
