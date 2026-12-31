"""Module-level docstrings of every module under src/headrace: present, in English, and free of version notes.

A bulk replacement during the rename once left mangled words in the docstrings, and version notes such as
"v0.2 Added: ..." or "v0.3: fewer methods" had accumulated. Version history belongs in the CHANGELOG; a docstring says
only what the module does now. The docstrings are in English, so they must not contain CJK text,
and a module that has a docstring must keep it.
"""
import ast
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"

# CJK characters (the same ranges as tests/test_english_only.py)
CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
# Version notes, for example "v0.2 Added:" or "v0.3: fewer methods"
VERSION_NOTE = "v0."
# Modules that have never had a module docstring; every other module must keep one
WITHOUT_DOCSTRING = {
    "checkers/__init__.py", "checkers/base.py", "checkers/dependency.py", "checkers/duplication.py",
    "checkers/naming.py", "checkers/size.py", "checkers/coverage.py",
}


def _module_files():
    return sorted(SRC.rglob("*.py"))


def _rel(path):
    return path.relative_to(SRC).as_posix()


def _docstring(path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return ast.get_docstring(tree, clean=False) or ""


def _with_context(text, match, width=8):
    start, end = max(match.start() - width, 0), min(match.end() + width, len(text))
    return text[start:end].replace("\n", " ")


def test_source_files_are_found():
    names = {_rel(p) for p in _module_files()}
    assert {"checker.py", "tools/base.py", "scanner.py"} <= names
    assert WITHOUT_DOCSTRING <= names


def test_modules_keep_their_docstrings():
    missing = {_rel(path) for path in _module_files() if not _docstring(path).strip()}
    assert missing <= WITHOUT_DOCSTRING, f"module docstrings missing: {sorted(missing - WITHOUT_DOCSTRING)}"


def test_module_docstrings_are_english():
    problems = []
    for path in _module_files():
        doc = _docstring(path)
        match = CJK.search(doc)
        if match:
            problems.append(f"{_rel(path)}: {_with_context(doc, match)!r}")
    assert not problems, f"{len(problems)} module docstrings contain CJK text:\n" + "\n".join(problems)


def test_no_version_notes_in_module_docstrings():
    problems = []
    for path in _module_files():
        doc = _docstring(path)
        for line in doc.splitlines():
            if VERSION_NOTE in line:
                problems.append(f"{_rel(path)}: {line.strip()}")
    assert not problems, (f"{len(problems)} module docstrings still carry version notes (see the CHANGELOG for "
                          "version history):\n" + "\n".join(problems))


def test_team_docstring_describes_only_what_the_code_does():
    """team.py only records the authors of each rule and makes no permission decisions; its docstring must not
    describe permission management."""
    doc = _docstring(SRC / "team.py")
    assert "permission" not in doc.lower()
    assert "author" in doc


def test_detectors_catch_known_bad_text():
    """The detectors themselves: the bad examples are caught, and proper English is not flagged."""
    # a CJK word, and full-width parentheses
    for bad in ("\u6f22\u5b57 scanner", "\uff08see utils.cache_key\uff09"):
        assert CJK.search(bad), bad
    assert VERSION_NOTE in "v0.2 Added: incremental scan"
    for good in ("Incremental scanner", "MCP tool base class", "tree-sitter parser", "HMAC-SHA256 signature",
                 "(see utils.cache_key)", "Headrace 0.1.0"):
        assert not CJK.search(good) and VERSION_NOTE not in good, good
