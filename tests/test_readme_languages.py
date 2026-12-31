"""The checks the GUIDE lists for each language, in its opening paragraph and under "Supported languages",
match what the checkers actually do.

The table lists the languages supported publicly (Python, JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift,
C++, R); the guard against negative statements covers every language name the code knows, which is the same list.
"""
import re
from pathlib import Path

import pytest

from headrace.checkers.base import JS_FAMILY
from headrace.checkers.naming import NamingChecker
from headrace.checkers.coverage import TestCoverageChecker
from headrace.languages import JVM_LANGUAGES

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")

# language name in the GUIDE table -> language value in the code, and a source file name in that language
LANGUAGES = {
    "Python": ("python", "core.py"), "JavaScript": ("javascript", "core.js"), "TypeScript": ("typescript", "core.ts"),
    "Go": ("go", "core.go"), "Java": ("java", "Core.java"), "Kotlin": ("kotlin", "Core.kt"),
    "Rust": ("rust", "core.rs"), "PHP": ("php", "Core.php"), "C#": ("csharp", "Core.cs"),
    "Swift": ("swift", "Core.swift"), "C++": ("cpp", "core.cpp"), "R": ("r", "core.R"),
}
# Code that breaks the class (type) and function naming rules of each language
NAMING_SAMPLES = {"go": "type bad_name struct{}\nfunc Bad_Func() {}\n",
                  "java": "class bad_name {\n    void Bad_Func() {}\n}\n",
                  "kotlin": "class bad_name\n\nfun Bad_Func() {}\n",
                  "rust": "struct bad_name;\n\nfn BadFunc() {}\n",
                  "php": "<?php\nclass bad_name\n{\n    public function Bad_Func() {}\n}\n",
                  "csharp": "class bad_name\n{\n    void bad_func() { }\n}\n",
                  "swift": "class bad_name {\n    func Bad_Func() { }\n}\n",
                  "cpp": "class bad_name {\n    void Bad_Func() { }\n};\n",
                  "r": "Bad_Func <- function() 1\n"}
DEFAULT_NAMING_SAMPLE = "class bad_name:\n    pass\nBadFunc = 1\n"
# The guard against negative statements covers every language name the code knows, not just those in the GUIDE
ALL_LANGUAGE_NAMES = tuple(LANGUAGES)


def _section(title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## )", README, re.S | re.M)
    assert m, f"GUIDE has no \"{title}\" section"
    return m.group(1)


def _table():
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in _section("Supported languages").splitlines() if line.startswith("|")]
    return rows[0], {r[0]: r for r in rows[2:]}


def _naming_active(language, file_name):
    sample = NAMING_SAMPLES.get(language, DEFAULT_NAMING_SAMPLE)
    return bool(NamingChecker({}, language).check(sample, f"src/{file_name}"))


def _test_check_active(language, file_name, tmp_path):
    if language == "r":
        # R pairs the files of a package's R/ with their testthat or tinytest files when the rules file turns the
        # check on (CONFIG section 6)
        from headrace import Headrace
        (tmp_path / "R").mkdir()
        (tmp_path / ".headrace").mkdir()
        (tmp_path / ".headrace" / "rules.yaml").write_text("test_presence:\n  enabled: true\n", encoding="utf-8")
        (tmp_path / "DESCRIPTION").write_text("Package: app\n", encoding="utf-8")
        (tmp_path / "R" / file_name).write_text("clean <- function(x) x\n", encoding="utf-8")
        result = Headrace(str(tmp_path), language="r").check_file(f"R/{file_name}")
        return any(v.type == "test_presence" for v in result.violations)
    return bool(TestCoverageChecker(tmp_path, language, {"enabled": True}, gitignore=None).expected_test_names(file_name))


def test_language_table_has_checks_column():
    header, rows = _table()
    assert header[-1] == "Checks"
    assert set(rows) == set(LANGUAGES)


@pytest.mark.parametrize("name", LANGUAGES)
def test_checks_column_matches_checkers(name, tmp_path):
    language, file_name = LANGUAGES[name]
    cell = _table()[1][name][-1].lower()
    # Naming and the test-file check are judged by actual behavior; layer dependencies and duplicate detection
    # take the same language branch as they do (Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ and R)
    full = language in ("python",) + tuple(JS_FAMILY) + ("go",) + JVM_LANGUAGES + ("rust", "php", "csharp", "swift",
                                                                                   "cpp", "r")
    assert _naming_active(language, file_name) == full
    assert _test_check_active(language, file_name, tmp_path) == full
    for item in ("layer dependencies", "naming", "duplicate detection", "test-file check"):
        assert (item in cell) == full, f"the checks listed for {name} do not match the code: {item}"
    assert "file length (lines)" in cell
    # Function length: Python always, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift and C++ with the tree-sitter extra
    # (measured with tree-sitter), R always (Headrace's own reader)
    assert "function length (lines)" in cell
    assert ("headrace's own reader" in cell) == (language == "r")
    assert ("`tree-sitter` extra" in cell) == (language in JS_FAMILY or language in ("go", "rust", "php", "csharp", "swift", "cpp")
                                               or language in JVM_LANGUAGES)
    assert ("parse errors" in cell) == (language == "python"), f"the checks listed for {name} do not match the code"
    # Methods per class: Python, and the languages of the class walk with the extra (class-methods-check)
    from headrace.language_checks import CLASS_WALK_LANGUAGES
    assert ("methods per class" in cell) == (language == "python" or language in CLASS_WALK_LANGUAGES), \
        f"the checks listed for {name} do not match the code: methods per class"


def _intro():
    """The opening paragraph: the first paragraph after the logo and the title."""
    return next(p for p in README.split("\n\n") if p.startswith("Headrace is "))


def test_intro_states_language_scope():
    intro = _intro()
    assert "Python, JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, and R" in intro
    assert "Supported languages" in intro


# Language support is stated positively, in terms of what the tool does; no "only for ...", "only checks ...",
# "does not support ..." wording. "Unsupported" counts only when it is about languages or source files:
# technical notes such as "unsupported format" are not about language support, so the generic substring
# "unsupported" is not used. Matching ignores case, so a phrase at the start of a sentence is caught too.
NEGATIVE_LANGUAGE_PHRASES = ("only supports Python", "Python only", "only for Python", "only works with Python",
                             "only parses Python", "only handles Python", "only checks file length",
                             "only recognizes", "languages covered by the checks", "Python-only",
                             "does not suggest splitting", "never suggests splitting", 'no "function too long"',
                             "unsupported language", "unsupported file", "unsupported source file",
                             "does not support other languages", "no support for",
                             *(f"does not support {name}" for name in ALL_LANGUAGE_NAMES),
                             *(f"not support {name}" for name in ALL_LANGUAGE_NAMES))


def doc_files():
    return [ROOT / "README.md", ROOT / "CONFIG.md", *sorted((ROOT / "docs").glob("*.md"))]


def negative_language_hits(texts):
    """Negative language statements found in {document name: text}, as [(document name, phrase)]; case is ignored."""
    return [(name, phrase) for name, text in texts.items() for phrase in NEGATIVE_LANGUAGE_PHRASES
            if phrase.lower() in text.lower()]


def test_language_support_stated_positively():
    texts = {doc.relative_to(ROOT).as_posix(): doc.read_text(encoding="utf-8") for doc in doc_files()}
    hits = negative_language_hits(texts)
    assert not hits, "negative language statements in the documents: " + "; ".join(f"{name}: {phrase}" for name, phrase in hits)
    assert "file length" not in _intro(), "the opening paragraph names only the main checks for each language"


@pytest.mark.parametrize("note", [
    "falls back to the default when it meets an unsupported format",
    "an unsupported encoding is read with UTF-8 replacement characters",
    "macOS does not support setting a memory limit on a subprocess, so the parent process polls it",
], ids=["unsupported-format", "unsupported-encoding", "macos-memory-limit"])
def test_technical_unsupported_notes_are_not_flagged(note):
    """Technical notes such as "unsupported format" are not about language support and must not be flagged."""
    assert negative_language_hits({"x.md": note}) == []


@pytest.mark.parametrize("phrase", NEGATIVE_LANGUAGE_PHRASES)
def test_negative_language_statement_in_docs_is_caught(phrase):
    """Mutation check: append a negative statement to each document's text in memory; the guard must catch it."""
    for doc in doc_files():
        text = doc.read_text(encoding="utf-8")
        name = doc.relative_to(ROOT).as_posix()
        assert negative_language_hits({name: text}) == []
        mutated = text + f"\nFiles in other languages are skipped; {phrase}.\n"
        assert negative_language_hits({name: mutated}), f"the guard missed \"{phrase}\" appended to {name}"
        capitalized = text + f"\nFiles in other languages are skipped. {phrase[0].upper()}{phrase[1:]}.\n"
        assert negative_language_hits({name: capitalized}), f"the guard missed \"{phrase}\" at the start of a sentence"


@pytest.mark.parametrize("sentence", [
    "Only recognizes Python files.",
    "Python-Only checks run on these files.",
    "No support for other languages yet.",
], ids=["only-recognizes", "python-only", "no-support"])
def test_negative_statement_at_sentence_start_is_caught(sentence):
    assert negative_language_hits({"x.md": sentence})
