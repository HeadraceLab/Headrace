"""The documents, every Markdown file at the repository's root and under docs/ (a glob, so a new document is held
without a line here), are English documents.

- no CJK text anywhere in them: not in the prose, inline code, double quotes or fenced code blocks (the program
  messages they quote match the source, see test_doc_quotes_match_source);
- docs/API.md names the current version;
- one spelling throughout: "toward", not "towards" (the CHANGELOG included);
- no bidirectional control nor any other invisible format character (Cf), which reverses or hides text wherever the
  document is shown (queue row TX-1, round 2).
"""
import re
from pathlib import Path

import pytest

import headrace
from headrace.visible import BIDI_CLASS, FORMAT_CLASS
from _documents import documents

ROOT = Path(__file__).resolve().parents[1]


def documents_of(root=None) -> list:
    """The documents this guard reads: every one of tests/_documents.documents (no exclusion)"""
    return documents(root)


IDS = documents_of()
EN_DOCS = [ROOT / path for path in IDS]
CJK = re.compile("[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")


def _read(path):
    assert path.is_file(), f"missing {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def _cjk_lines(text):
    """(line number, line) for every line with CJK characters or full-width punctuation."""
    return [(n, line) for n, line in enumerate(text.splitlines(), 1) if CJK.search(line)]


@pytest.mark.parametrize("doc", EN_DOCS, ids=IDS)
def test_no_cjk_in_the_document(doc):
    hits = _cjk_lines(_read(doc))
    assert not hits, f"{doc.relative_to(ROOT)} has CJK text on lines {[n for n, _ in hits][:10]}: {hits[:3]}"


# A bidirectional control or another invisible format character (Unicode category Cf: U+202E, U+200B, U+FEFF, ...),
# which reverses or hides text wherever the document is shown: none in a document; a document names one by its code
# point (queue row TX-1, round 2, the lead's ruling 4)
_INVISIBLE = re.compile("[" + BIDI_CLASS + FORMAT_CLASS + "]")


def _invisible_lines(text):
    """(line number, the code points) of every line that holds an invisible format character"""
    return [(n, [f"U+{ord(c):04X}" for c in _INVISIBLE.findall(line)])
            for n, line in enumerate(text.splitlines(), 1) if _INVISIBLE.search(line)]


@pytest.mark.parametrize("doc", EN_DOCS, ids=IDS)
def test_no_invisible_format_character_in_the_document(doc):
    hits = _invisible_lines(_read(doc))
    assert not hits, f"{doc.relative_to(ROOT)} holds invisible format characters: {hits[:5]}"


def test_an_invisible_format_character_is_caught():
    for char in ("\u202e", "\u200b", "\ufeff", "\u2066", "\u00ad"):
        assert _invisible_lines(f"Intro.\nA line with {char} in it"), hex(ord(char))
    assert not _invisible_lines("U+202E named by its code point, and a \u00a0 no-break space")


@pytest.mark.parametrize("text", [
    'returns "\u6f22\u5b57" (a quoted string)',
    "outputs `error: \u6f22\u5b57` (inline code)",
    "Plain prose with \u6f22\u5b57 in it",
    "A sentence that ends with a full stop\u3002",
    "```\n[naming] (line 1) \u6f22\u5b57\n```",
    "```bash\nheadrace check .  # \u6f22\u5b57\n```",
], ids=["double-quoted", "inline-code", "prose", "full-stop", "code-block-output", "code-block-comment"])
def test_cjk_is_caught_everywhere(text):
    """Mutation check: CJK text in quotes, inline code, prose, punctuation and code blocks is all reported."""
    assert _cjk_lines("Intro line.\n" + text)


def test_the_glob_takes_the_documents():
    assert {"README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/CHANGELOG.md", "docs/LANGUAGES.md"} <= set(IDS)


def test_api_names_current_version():
    first = _read(ROOT / "docs" / "API.md").split("\n\n")
    assert any(f"Headrace {headrace.__version__}" in p for p in first[:4]), "docs/API.md should name the current version near the top"


@pytest.mark.parametrize("doc", EN_DOCS, ids=IDS)
def test_the_documents_spell_toward_without_s(doc):
    hits = [n for n, line in enumerate(_read(doc).splitlines(), 1) if re.search(r"\btowards\b", line, re.I)]
    assert not hits, f"{doc.relative_to(ROOT)} spells \"towards\" on lines {hits[:10]}; the documents use \"toward\""
