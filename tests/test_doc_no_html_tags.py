"""Outside code, the documents hold no `<word>` that a Markdown renderer reads as an HTML tag.

A placeholder written as <reason> in prose, or in a double-quoted program output, is an HTML tag to a Markdown
renderer (CommonMark's raw HTML: an open tag such as <reason> or <old file>, a closing tag such as </p>, a comment,
a processing instruction, a declaration, or a CDATA section), so the rendered page drops it and the sentence loses
its placeholder. Inside a code span or a fenced code block the same text is shown as written, so placeholders belong
there (program output with placeholders is quoted in a code span, which tests/test_doc_quotes_match_source.py checks
against the source).

Allowed on purpose: a line that holds one HTML tag of ALLOWED_TAGS and nothing else, the logo block at the top of the
README (one <img>). Not tags (and so allowed): a backslash-escaped \\<, an autolink such as
<https://example.com>, and text such as <U+3000> or a <= b, which CommonMark does not read as a tag.
"""
import re
from pathlib import Path

import pytest

from _documents import documents

ROOT = Path(__file__).resolve().parents[1]
# The documents of tests/_documents.documents but those of RECORDS (the reason for each)
RECORDS = {
    "docs/COVERAGE.md": "holds the end marker scripts/coverage_record.py appends before, an HTML comment on purpose",
    "docs/PERFORMANCE.md": "holds the end markers scripts/perf_record.py appends before, HTML comments on purpose",
}


def documents_of(root=None) -> list:
    """The documents this guard reads"""
    return [path for path in documents(root) if path not in RECORDS]


DOCS = documents_of()
# Raw HTML the documents hold on purpose, each alone on its line: the README's logo
ALLOWED_TAGS = {"img"}

# CommonMark 0.31, section 6.6 (raw HTML)
_ATTRIBUTE = r"""\s+[A-Za-z_:][A-Za-z0-9_.:-]*(?:\s*=\s*(?:[^\s"'=<>`]+|'[^']*'|"[^"]*"))?"""
OPEN_TAG = rf"<[A-Za-z][A-Za-z0-9-]*(?:{_ATTRIBUTE})*\s*/?>"
CLOSING_TAG = r"</[A-Za-z][A-Za-z0-9-]*\s*>"
OTHER_HTML = r"<!--.*?-->|<\?.*?\?>|<![A-Za-z][^>]*>|<!\[CDATA\[.*?\]\]>"
TAG = re.compile(rf"(?<!\\)(?:{OPEN_TAG}|{CLOSING_TAG}|{OTHER_HTML})")
TAG_NAME = re.compile(r"</?([A-Za-z][A-Za-z0-9-]*)")
BACKTICKS = re.compile(r"`+")


def _mask_code_spans(line):
    """The line with the contents of every code span replaced by spaces (a run of n backticks closes at the next run
    of exactly n backticks, as in CommonMark; an unclosed run is literal text)"""
    chars, runs, i = list(line), list(BACKTICKS.finditer(line)), 0
    while i < len(runs):
        width = len(runs[i].group())
        closing = next((j for j in range(i + 1, len(runs)) if len(runs[j].group()) == width), None)
        if closing is None:
            i += 1
            continue
        chars[runs[i].end():runs[closing].start()] = " " * (runs[closing].start() - runs[i].end())
        i = closing + 1
    return "".join(chars)


def _allowed_line(line):
    found = TAG.findall(line.strip())
    name = TAG_NAME.match(found[0]) if len(found) == 1 else None  # a comment or declaration has no tag name
    return name is not None and found[0] == line.strip() and name.group(1).lower() in ALLOWED_TAGS


def tags_in(text):
    """(line number, tag) for each text outside code spans and fenced code blocks that reads as an HTML tag"""
    in_block = False
    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            in_block = not in_block
            continue
        if in_block or _allowed_line(line):
            continue
        for m in TAG.finditer(_mask_code_spans(line)):
            yield number, m.group()


@pytest.mark.parametrize("doc", DOCS)
def test_no_word_in_angle_brackets_reads_as_an_html_tag(doc):
    found = [f"{doc}:{number}: {tag}" for number, tag in tags_in((ROOT / doc).read_text(encoding="utf-8"))]
    assert not found, "text that a Markdown renderer reads as an HTML tag (put it in a code span):\n" + "\n".join(found)


@pytest.mark.parametrize("text, tags", [
    ('the check says "not checked, <reason>: <path>" and stops', ["<reason>", "<path>"]),
    ("has the same body as '<name>' in <old file>:<line>", ["<name>", "<old file>", "<line>"]),
    ("a closing </p> tag and a comment <!-- x -->", ["</p>", "<!-- x -->"]),
    ('the check says `not checked, <reason>: <path>` and stops', []),
    ("``class `-JsonUtf8Writer` <x>``", []),
    ("an escaped \\<reason> stays text", []),
    ("a link <https://example.com>, a character <U+3000>, and a <= b", []),
], ids=["quote", "spaced-placeholder", "closing-and-comment", "code-span", "double-backtick-span", "escaped",
        "not-tags"])
def test_what_reads_as_a_tag(text, tags):
    assert [tag for _, tag in tags_in(text)] == tags


def test_code_blocks_and_the_logo_are_allowed():
    text = '<img src="logo.svg" alt="Logo" width="220">\n```bash\nheadrace init --template <name>\n```\n'
    assert list(tags_in(text)) == []
    assert [tag for _, tag in tags_in('<picture>\n')] == ['<picture>']
    assert [tag for _, tag in tags_in('<div class="x">\n')] == ['<div class="x">']


def test_an_html_comment_alone_on_its_line_is_reported_not_a_crash():
    """A comment on a line of its own is raw HTML the guard names, as any other tag (review of engine-matrix, note)"""
    assert list(tags_in("text\n<!-- a marker -->\n")) == [(2, "<!-- a marker -->")]
