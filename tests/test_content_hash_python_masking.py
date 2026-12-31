"""The duplicate body check reads Python without the tokenize module (decisions, Addendum 5: the performance fix of
design section 8), and through its masked copy like every other language (design K13, line L1, the lead's ruling 2
(a), which turned Addendum 6's "no masked copy" over: Python's own token pattern was a second lexer of where its
strings end, ledger row N-194)

content_hash reads a Python function from source_decoding.masked_code, which asks Python's one lexer (python_syntax):
comments and the text of strings blank, the code of the fields of f-strings and t-strings kept, the same text as the
lines mask_python gives the custom patterns, for the scan and the check alike.
"""
import ast
import tokenize
from pathlib import Path

import pytest

from headrace import content_hash
from headrace.content_hash import function_hashes, python_ranges
from headrace.checkers.patterns import mask_python

SRC = Path(content_hash.__file__).resolve().parent


def test_the_hashes_need_no_tokenize(monkeypatch):
    code = ('def load(path, retries=3):\n    """Load it."""\n    # a comment\n    text = """first\nsecond"""\n'
            '    data = reader.open(path, timeout=5).read()\n    return parse_list[int](data, "x") + 1\n')
    ranges, docstrings = python_ranges(ast.parse(code))
    expected = function_hashes(code, "python", ranges, docstrings).records

    def refuse(*args, **kwargs):
        raise AssertionError("tokenize was called")

    monkeypatch.setattr(tokenize, "generate_tokens", refuse)
    monkeypatch.setattr(tokenize, "tokenize", refuse)
    assert function_hashes(code, "python", ranges, docstrings).records == expected


# ---------- line L1 of design K13: Python is read through its masked copy, as every language ----------

def _ranges(code):
    return python_ranges(ast.parse(code))


def test_python_hashes_read_the_masked_copy(monkeypatch):
    """The hash reads what masked_code gives Python, and nothing of its own: a masker that gives other text gives
    other records"""
    from headrace import source_decoding
    code = SAMPLE_FUNCTION
    ranges, docstrings = _ranges(code)
    expected = function_hashes(code, "python", ranges, docstrings).records
    assert content_hash._masked_lines(code, "python") == source_decoding.masked_code(code, "python").split("\n")
    assert content_hash._masked_lines(code, "python") != code.split("\n")
    monkeypatch.setattr(source_decoding, "masked_code", lambda text, language, path=None: text)
    assert function_hashes(code, "python", ranges, docstrings).records != expected


def test_the_masked_copy_handed_over_gives_the_records_of_the_copy_read_here_over_the_headrace_sources():
    """The scan hands the masked text over (function_hashes(masked=)), the check reads it here: two roads, one
    answer, over every source of the package"""
    from headrace.source_decoding import masked_code
    for path in sorted(SRC.rglob("*.py")):
        code = path.read_text(encoding="utf-8")
        ranges, docstrings = _ranges(code)
        assert "".join(mask_python(code)) == masked_code(code, "python").replace("\r\n", "\n").replace("\r", "\n")
        assert function_hashes(code, "python", ranges, docstrings, min_lines=4).records == function_hashes(
            code, "python", ranges, docstrings, masked=masked_code(code, "python"), min_lines=4).records, path


@pytest.mark.parametrize("tail", ["", "  # done", "  # done 'quoted' \"x\" # again", "\n    # a last comment line"])
def test_comments_never_become_tokens(tail):
    plain = "def f(a, b):\n    c = a + b  # sum\n    # note: d = 'x'\n    return [a, b, c]\n"
    assert content_hash.normalised_tokens(plain.rstrip("\n") + tail + "\n", "python", "f") == \
        content_hash.normalised_tokens(plain, "python", "f")
    assert "#" not in " ".join(content_hash.normalised_tokens(plain + tail, "python", "f"))


SAMPLE_FUNCTION = ('def load(path, retries=3):\n    """Load it."""\n    # a comment with \'quotes\'\n'
                   '    text = """first\n# not a comment\nsecond"""\n    op = \'<=\'  # short\n'
                   '    data = reader.open(path, timeout=5).read()  # trailing\n'
                   '    return parse_list[int](data, f"x{op}", b\'\\x00\') + 1  # end\n')
