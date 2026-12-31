"""Release guard: the published repository is English only.

Every file tracked in git (plus new files that are not ignored) that decodes as UTF-8 must not contain CJK
characters: CJK ideographs, CJK symbols and punctuation, and full-width forms. This covers source, tests, docs,
scripts, examples, packaging metadata and dotfiles such as .mcp.json and .gitignore.

The only exceptions are the test fixture lines listed in ALLOWED below, file by file, each as the exact text of
the line with surrounding whitespace stripped. They are test data that exercises the handling of CJK text itself.
Each one is justified where it lives: the nearest full-line comment above it, at most JUSTIFICATION_REACH lines
up, starts with "# CJK fixture:" and says why the data must be CJK. An entry that no longer matches any line
fails as well, so the list cannot go stale.

The scan runs per file so that a failure names the file and its first offending lines.
"""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
JUSTIFICATION = "# CJK fixture:"
JUSTIFICATION_REACH = 30
# only used by the fallback walk (outside a git checkout): build products at the repository root
FALLBACK_SKIP = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "build", "dist", "htmlcov"}

# file -> exact stripped lines that may contain CJK characters. Non-ASCII characters are written as escapes so
# that this file itself stays free of CJK text; failure messages show the lines as they appear in the file.
ALLOWED = {
    "tests/test_code_fixes_checkers.py": {
        '"[^a]", "[^]a]", "[^-a]", "[a^]", "^", "[^]", "[^!]", "[!^]", "[!^a]", "[\xe9-\u4e2d]", "[\u4e2d-\xe9]", "[!\u4e2d-\xe9]", "*[\U0001f600]?",',
        'FILE_NAME_CHARS = "ab-z!^]\\\\[\xe9\u4e2d\U0001f600"',
        'FILE_NAME_PATTERN_CHARS = "ab-z!^]\\\\[[[*?\xe9\u4e2d\U0001f600"',
    },
    "tests/test_exp_parse_isolation.py": {
        'assert tree.body[0].targets[0].id == "\u540d\u5b57"',
        'tree = utils.parse_python_ast("\u540d\u5b57 = \'\u503c\'  # \u4e2d\u6587\\nx = \'\\\\udcff\'\\n", "m.py")',
    },
    "tests/test_release_hygiene.py": {
        're.compile("\u4fdd\u7559\u6240\u6709" + "\u6743\u5229"),',
    },
    "tests/test_review2_r2_rules_files.py": {
        '(repo / "\u6a21\u5757.py").write_text("def f(:\\n", encoding="utf-8")',
        'assert "\u6a21\u5757.py" in out',
        'for path in bad + ["\u6a21\u5757.py"]:',
    },
    "tests/test_review3_r3_rules_paths.py": {
        'BAD_PATHS = [LONG_NAME, "a" * 300 + "/b.py", "pkg/" + "y" * 300 + ".js", "pkg/" + "\u4e2d" * 256 + ".py"]',
    },
    "tests/test_review4_k1_cli_staged.py": {
        '@pytest.mark.parametrize("name", ["src/\u4e2d\u6587 \u540d.py", "src/0:odd.py", "src/a b/c.py"])',
    },
    "tests/test_review4_k3_rules_newcode.py": {
        '"#!/usr/bin/env python\\n# coding: ascii\\nname = \'\u540d\u5b57\'\\n",',
        "'# \u6ce8\u91ca\\ny = 2\\n',",
        '\'s = "\u65e5\u672c\u8a9e"\\n\',',
        "'\u53d8\u91cf = 1\\n',",
        'code = "# coding: latin-1\\n\u53d8\u91cf = 1\\n"',
    },
    "tests/test_review6_r6_final_scanner.py": {
        'FULL = "\uff34\uff39\uff30\uff25\uff3f\uff23\uff28\uff25\uff23\uff2b\uff29\uff2e\uff27"  # all fullwidth, including the underscore',
        'MIXED = "\uff34\uff39\uff30\uff25_\uff23\uff28\uff25\uff23\uff2b\uff29\uff2e\uff27"  # fullwidth letters, ASCII underscore',
    },
    "tests/test_review9_iso_9c_prescreen.py": {
        '"from \u5305.\u6a21\u5757.\u5b50\u6a21\u5757 import \u540d\u5b57 as \u522b\u540d\\n" * 2000,',
        '"import " + ".".join(["\u540d\u5b57"] * 50) + "\\n",                                                 # estimated at 360 KB',
    },
    "tests/test_review9_misc_unicode_ws.py": {
        '" K", " ", "\\n", "\\t", ".", "$", "_", "a", "x1", "\xe9", "\u4e2d\u6587", "\\u00c0", "\\uffff", "\u2027", "\u2030", "\u3001",',
    },
    "tests/test_review_w2_transport.py": {
        'assert json.loads(responses[0]["result"]["content"][0]["text"])["message"] == "\u4e2d\u6587"',
        'assert payload["message"] == "\u4e2d\u6587\u6d88\u606f"',
        'data = call(1, "explain_violation", {"violation_type": "naming", "message": "\u4e2d\u6587"}) + b"\\n"',
        'responses = run_main(capsys, [call(1, "explain_violation", {"violation_type": "naming", "message": "\u4e2d\u6587\u6d88\u606f"})],',
    },
    "tests/test_review_w4_tree_sitter.py": {
        "JS = ('// \u4e2d\u6587\u6ce8\u91ca\uff1a\u8bf4\u660e\u8fd9\u4e2a\u6a21\u5757\u7684\u7528\u9014\\n'",
    },
}


def _git_files():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, check=True).stdout
    return [name for name in out.decode("utf-8").split("\0") if name]


def _walked_files():
    found = []
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if any(part in FALLBACK_SKIP or part.endswith(".egg-info") for part in rel.parts[:-1]):
            continue
        if path.is_file():
            found.append(rel.as_posix())
    return found


def _read_text(rel):
    """The file's text, or None when it is not UTF-8 text (binary files are out of scope)."""
    try:
        return (ROOT / rel).read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return None


def shipped_text_files():
    try:
        names = _git_files()
    except (OSError, subprocess.CalledProcessError):
        names = _walked_files()
    return sorted(rel for rel in set(names) if (ROOT / rel).is_file() and _read_text(rel) is not None)


def cjk_lines(text):
    """(line number, stripped line) for every line with CJK characters."""
    return [(n, line.strip()) for n, line in enumerate(text.splitlines(), 1) if CJK.search(line)]


def offending_lines(text, allowed=frozenset()):
    return [(n, line) for n, line in cjk_lines(text) if line not in allowed]


def unjustified_lines(text, allowed=frozenset()):
    """Allowed lines whose nearest full-line comment above (within reach) is not a "# CJK fixture:" note."""
    lines = text.splitlines()
    missing = []
    for n, line in cjk_lines(text):
        if line not in allowed:
            continue
        above = [entry.strip() for entry in lines[max(0, n - 1 - JUSTIFICATION_REACH):n - 1]]
        comment = next((earlier for earlier in reversed(above) if earlier.startswith("#")), "")
        if not comment.startswith(JUSTIFICATION):
            missing.append((n, line))
    return missing


FILES = shipped_text_files()


def test_scan_covers_the_tree():
    for expected in ("src/headrace/core.py", "README.md", "docs/GUIDE.md", "pyproject.toml", ".mcp.json", ".gitignore", "LICENSE",
                     "scripts/test-matrix.sh", "examples/.headrace/rules.yaml", "tests/test_english_only.py",
                     ".pre-commit-hooks.yaml"):
        assert expected in FILES, expected


@pytest.mark.parametrize("rel", FILES)
def test_no_cjk_outside_allowed_fixture_lines(rel):
    offenders = offending_lines(_read_text(rel), ALLOWED.get(rel, frozenset()))
    assert not offenders, f"{rel}: {len(offenders)} line(s) with CJK text, first: " + "; ".join(
        f"{n}: {line[:60]}" for n, line in offenders[:3])


@pytest.mark.parametrize("rel", sorted(ALLOWED))
def test_allowed_lines_exist_and_are_justified(rel):
    assert rel.startswith("tests/"), "CJK fixtures belong in tests; shipped source and docs must simply be English"
    text = _read_text(rel)
    assert text is not None, f"{rel} is listed in ALLOWED but is missing or not UTF-8 text"
    present = {line for _, line in cjk_lines(text)}
    stale = sorted(ALLOWED[rel] - present)
    assert not stale, f"{rel}: ALLOWED entries that match no line with CJK text: {stale}"
    missing = unjustified_lines(text, ALLOWED[rel])
    assert not missing, f"{rel}: CJK fixture lines without a '{JUSTIFICATION}' comment above them: " + "; ".join(
        f"{n}: {line[:60]}" for n, line in missing[:3])


@pytest.mark.parametrize("text, caught", [
    ('{"description": "Headrace \u4e2d\u6587"}', True),                     # CJK in data
    ("# \u7b2c\u4e09\u65b9 comment", True),                                 # CJK in a plain comment
    ("x = '\uff08a\uff09'", True),                                         # full-width punctuation
    ("x = '\u3001'", True),                                                # CJK punctuation
    ("plain ASCII line, caf\u00e9, \U0001f600", False),                    # other non-ASCII is fine
], ids=["data", "comment", "fullwidth", "cjk-punctuation", "ascii-and-latin"])
def test_detector(text, caught):
    assert bool(offending_lines(text)) is caught


def test_allowlist_is_exact():
    """Only the exact stripped line is allowed; any other line with the same CJK text is still reported."""
    allowed = {'x = "\u540d\u5b57"'}
    assert offending_lines('    x = "\u540d\u5b57"\n', allowed) == []
    assert offending_lines('x = "\u540d\u5b57" + y\n', allowed) == [(1, 'x = "\u540d\u5b57" + y')]


@pytest.mark.parametrize("text, justified", [
    ('# CJK fixture: why\nx = "\u540d"\n', True),
    ('# CJK fixture: why\n\nfoo()\nx = "\u540d"\n', True),               # code between note and data is fine
    ('# some other comment\nx = "\u540d"\n', False),                       # nearest comment is not the note
    ('# CJK fixture: why\n# another comment\nx = "\u540d"\n', False),      # the note must be the nearest comment
    ('x = "\u540d"  # CJK fixture: trailing\n', False),                    # a trailing comment does not count
    ("# CJK fixture: why\n" + "pass\n" * 30 + 'x = "\u540d"\n', False),    # too far above
], ids=["adjacent", "nearby", "other-comment", "not-nearest", "trailing", "too-far"])
def test_justification_detector(text, justified):
    allowed = {'x = "\u540d"', 'x = "\u540d"  # CJK fixture: trailing'}
    assert (unjustified_lines(text, allowed) == []) is justified
