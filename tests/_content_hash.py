"""Helpers shared by tests/test_content_hash.py and tests/test_content_hash_normalise.py: the tokens and the
whole hash of a body, and the hashes of the Python functions of a source."""
import ast

from headrace.content_hash import function_hashes, normalised_tokens, python_ranges


def toks(code, language, name="f"):
    if language == "php":
        # PHP code starts after its open tag (the masking blanks the text before it)
        tokens = normalised_tokens("<?php " + code, "php", name)
        return tokens[3:] if tokens[:3] == ["<", "?", "php"] else tokens
    return normalised_tokens(code, language, name)


def whole(code, language, name="f", **kwargs):
    """function_hashes over one range that covers the whole code"""
    lines = len(code.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n").split("\n"))
    return function_hashes(code, language, [(name, 1, lines)], **kwargs)


def py_hashes(code):
    ranges, docstrings = python_ranges(ast.parse(code))
    return function_hashes(code, "python", ranges, docstrings)
