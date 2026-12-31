"""docs/AGENTS.md tells agents that during a move the info line "function X has the same body as X in <file>" on the
new file confirms that the function arrived unchanged (wishlist U4, ruling R3), with the line quoted as the source
prints it: the quote's pieces occur in the source, and a real move prints a line the quote describes.

Mutant: the paragraph left out of docs/AGENTS.md (killed); the quote's "has the same body as" written "is the same
as" (killed by the source and the move tests).
"""
import re
import sys
from pathlib import Path

from headrace import cli
from test_doc_quotes_match_source import CODE_SPAN, PLACEHOLDER, QUOTE, _corpus, _found, _pieces

AGENTS = Path(__file__).resolve().parents[1] / "docs" / "AGENTS.md"
BODY = ("def finish(values, scale, offset):\n    total = 0\n    count = 0\n    for value in values:\n"
        "        if value > offset:\n            total += value * scale + offset\n            count += 1\n"
        "        else:\n            total -= value - offset\n    if count == 0:\n        return offset\n"
        "    return total / count + scale * offset\n")


def _paragraph():
    """The paragraph of docs/AGENTS.md that quotes the same-body line (in a code span, or in double quotes), and the
    quote"""
    for paragraph in AGENTS.read_text(encoding="utf-8").split("\n\n"):
        for quote in CODE_SPAN.findall(paragraph) + QUOTE.findall(paragraph):
            if "has the same body as" in quote:
                return paragraph, quote
    raise AssertionError("docs/AGENTS.md quotes no same-body line")


def test_agents_md_says_the_line_confirms_an_unchanged_move():
    paragraph, _ = _paragraph()
    assert "move" in paragraph and "arrived unchanged" in paragraph and "`duplicate_content`" in paragraph


def test_the_quoted_line_occurs_in_the_source():
    """As the guard of tests/test_doc_quotes_match_source.py reads a quote, with one difference: the source builds the
    line from two literals that meet at the quote mark before the old name, so a piece is also stripped of quote
    marks at its ends"""
    _, quote = _paragraph()
    corpus = _corpus()
    pieces = [piece.strip("'") for piece in _pieces(quote)]
    assert pieces and all(_found(piece, corpus) for piece in pieces), pieces


def test_a_move_prints_the_quoted_line(tmp_path, monkeypatch, capsys):
    """The old file still holds the function while the new one is checked: the line the quote describes"""
    _, quote = _paragraph()
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'm'\n", encoding="utf-8")
    (root / "src" / "old.py").write_text(BODY, encoding="utf-8")
    (root / "src" / "new.py").write_text(BODY, encoding="utf-8")
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/new.py"])
    cli.main()
    out = capsys.readouterr().out
    pattern = "".join(".+?" if PLACEHOLDER.fullmatch(part) else re.escape(part)
                      for part in re.split(f"({PLACEHOLDER.pattern})", quote) if part)
    assert re.search(r"\[duplicate_content\] \(line 1\) " + pattern, out), out
