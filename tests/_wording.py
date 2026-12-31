"""Shared check that a program message reads as plain English: no CJK text, no full-width punctuation, and every
ASCII comma, semicolon or colon followed by a space (a colon before a digit, as in file:line, or before a slash
is allowed)."""
import re

CJK = re.compile("[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
FULL_WIDTH = re.compile("[\u3000-\u303f\uff00-\uffef]")
TIGHT = re.compile(r"[,;](?=\S)|:(?=[^\s\d/])")


def assert_fluent(text, where):
    assert not CJK.search(text), f"{where} contains CJK text: {text!r}"
    assert not FULL_WIDTH.search(text), f"{where} contains full-width punctuation: {text!r}"
    assert not TIGHT.search(text), f"{where} has a comma, semicolon or colon without a space: {text!r}"
