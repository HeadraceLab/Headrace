"""The dated sections of docs/CHANGELOG.md say what their tags shipped, and stay so: each released section is held to
the SHA-256 digest of its text, with its tag and its date beside it.

A dated section changes only together with its row here, and the row then states the reason. A later release does not
rewrite an older section: a fact that changes is said in the section of the version that changes it, and a test asks it
there, never of an older section. A new release adds its row when its section gets its date.

The text of a section runs from its heading line to the next `## [` heading, or to the end of the file, as it stands in
the file: every character counts, its blank lines included.

The versions tagged before the first public release were never published. Their sections became parts of that release's
section, each under a line "**Internal version <version>, <date>** (not published)" in place of its heading, word for
word: the digest of such a part is that of the section it was, taken with the heading it had."""
import hashlib
import re
from pathlib import Path
from typing import Dict, Optional

import _changelog

# version: (tag, date of the heading, SHA-256 of the section's text, why the text is what it is)
DATED = {
    "0.1.0": ("v0.1.0", "2026-12-31",
              "a300e6b60b179a9b6858a7df7a62d62df338634899a37db36b97d9a77ab2f6d2",
              "the release's own entries, from its heading to the first internal version: what stood under [Unreleased]; "
              "the company's contact address is the one the package goes out with"),
}

# internal version: (tag, date, SHA-256 of the section it was, with its heading, why the text is what it is)
INTERNAL = {
    "0.1.3": ("v0.1.3", "2026-12-08",
              "fd5e7430f1ab7f795355977732e418b047c4a1a27376c320d6963b898ccfca62",
              "as tag v0.1.3 shipped it, under the name Headrace; the sizes of tools/list and the temporary name of a "
              "write follow the name"),
    "0.1.2": ("v0.1.2", "2026-11-17",
              "71a1e4b9c473460bcbb2ff5cef9807044d0ce5c20e18231d42ad14b55cba1f3f",
              "as tag v0.1.2 shipped it, under the name Headrace: the Go scan entries' cache formats (45 and 44) and "
              "the two entries on the language key's message were restored on 2026-12-19, rewritten at later bumps "
              "before; another tool's output directory is described, not named; backticks for quotation marks"),
    "0.1.1": ("v0.1.1", "2026-11-03",
              "69bc3fcbf46a5cc68e76764df0d5f2e54fdd0946e246593e21840c78a0115465",
              "as tag v0.1.1 shipped it, with backticks for its quotation marks"),
    "0.1.0": ("v0.1.0", "2026-10-31",
              "20e7edf0077b76db1e719aff670e8fd0837603c66b47b4e81e9daa3cfd271f51",
              "as tag v0.1.0 shipped it, under the name Headrace; another tool's output directory is described, not "
              "named; backticks for quotation marks"),
}

_HEADING = re.compile(r"(?m)^(?:## \[([^\]]+)\]|(\*\*Internal version ([^,*]+), ([^*\n]+)\*\* \(not published\))$)")


def dated_texts(path: Optional[Path] = None) -> Dict[str, str]:
    """{version: the section's text, character for character} of every released section, in the file's order; of an
    internal version, under "internal <version>", the text of the section it was: its heading in the place of its line"""
    whole = _changelog.text(path)
    heads = list(_HEADING.finditer(whole))
    ends = [head.start() for head in heads[1:]] + [len(whole)]
    texts = {}
    for head, end in zip(heads, ends):
        text = whole[head.start():end]
        if head.group(2):
            line = head.group(2)
            text = f"## [{head.group(3)}] - {head.group(4)}" + text[len(line):]
        texts[head.group(1) or f"internal {head.group(3)}"] = text
    return {name: text for name, text in texts.items() if name != "Unreleased"}


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _rows() -> Dict[str, tuple]:
    return {**DATED, **{f"internal {version}": row for version, row in INTERNAL.items()}}


def test_every_dated_section_has_its_row():
    assert list(dated_texts()) == list(_rows())


def test_every_dated_section_is_the_text_its_row_holds():
    texts = dated_texts()
    for name, (_tag, date, held, reason) in _rows().items():
        assert reason
        assert texts[name].startswith(f"## [{name.split()[-1]}] - {date}\n"), name
        assert digest(texts[name]) == held, (name, digest(texts[name]),
                                             "a dated section changes only with its row and a reason")


def test_the_rows_name_their_tags():
    for rows in (DATED, INTERNAL):
        for version, (tag, _date, _held, _reason) in rows.items():
            assert tag == f"v{version}"
