"""The stand-in language of the tests that need a language no check covers (D21): since the C++ milestone every one of the eleven
language values is checked, so these tests give .zig files a language of their own. The one place that says how: the
fixture fake_language of conftest.py and the measured inputs of _lines_of_skipped_checks.py both ask it."""
FAKE_LANGUAGE = "zig"


def know_it(monkeypatch) -> None:
    """The program knows the language for .zig files, through its extension tables"""
    from headrace import languages, tree_sitter_parser
    monkeypatch.setitem(languages.EXTENSION_MAP, FAKE_LANGUAGE, {".zig"})
    monkeypatch.setitem(tree_sitter_parser.LANGUAGE_MAP, ".zig", FAKE_LANGUAGE)
