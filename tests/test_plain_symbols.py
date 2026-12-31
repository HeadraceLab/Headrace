"""The one table of symbols and their plain forms (headrace.plain_symbols, G-27): each symbol once, an ASCII form for
each, the longest symbol replaced first, and the forms the hooks carry are the table's."""
from headrace.plain_symbols import SYMBOLS, plain_table, plain_text, sh_mark


def test_the_table_maps_each_symbol_to_ascii_once():
    symbols = [symbol for symbol, _ in SYMBOLS]
    assert len(symbols) == len(set(symbols))
    for symbol, plain in SYMBOLS:
        assert not symbol.isascii() and plain.isascii() and plain.strip() == plain and plain


def test_plain_text_replaces_each_symbol_with_its_selector():
    """A symbol with its variation selector (U+26A0 U+FE0F) becomes one word, not a word and a stray selector"""
    assert plain_text("⚠️ medium risk") == "[WARN] medium risk"
    assert plain_text("✅ ok, ❌ no, café") == "[OK] ok, [FAIL] no, café"


def test_the_hook_forms_are_the_table_s():
    """The post-commit script's table and its wrapper's lines come from SYMBOLS"""
    assert dict(eval(plain_table())) == dict(SYMBOLS)  # noqa: S307  (the repr of a tuple of str pairs)
    assert "headrace_mark='[WARN]'" in sh_mark("\u26a0\ufe0f") and '"$HEADRACE_PLAIN" = "1"' in sh_mark("\u26a0\ufe0f")
