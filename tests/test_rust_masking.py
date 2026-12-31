"""Source masking for Rust (headrace.source_masking).

Line comments, nested block comments and doc comments are blanked; the contents of string, byte-string, raw-string
(r#"..."# with any number of #, also br and cr), C-string and char literals are blanked with the quotes kept;
lifetimes and loop labels ('a, 'static, 'outer) are code; attributes (#[test], #[cfg(test)], #![allow(...)]) are
kept; a lone CR is a line break, as for the JVM family, so masked line numbers agree with count_lines.
"""

import pytest

from headrace.source_masking import mask_source
from _timing import fastest as _best



def test_line_and_doc_comments_are_blanked():
    code = "// fn a() {}\n/// fn b() {}\n//! fn c() {}\nfn real() {}\n"
    masked = mask_source(code, "rust")
    assert len(masked) == len(code)
    assert masked.count("fn ") == 1 and "fn real()" in masked


def test_nested_block_comments_are_blanked_to_the_outer_end():
    code = "/* outer /* inner */ fn hidden() {} */ fn real() {}\n"
    masked = mask_source(code, "rust")
    assert "hidden" not in masked
    assert masked.endswith("fn real() {}\n")


def test_block_doc_comments_are_blanked():
    code = "/** fn a() {} */\n/*! fn b() {} */\nfn real() {}\n"
    masked = mask_source(code, "rust")
    assert masked.count("fn ") == 1


def test_strings_and_byte_strings_are_masked():
    code = 'let a = "fn x() {} // no";\nlet b = b"fn y() {}";\nfn real() {}\n'
    masked = mask_source(code, "rust")
    assert "fn x" not in masked and "fn y" not in masked and "no" not in masked
    assert 'let a = "' in masked and 'let b = b"' in masked
    assert "fn real()" in masked


def test_multiline_strings_keep_their_line_breaks():
    code = 'let a = "line one\nfn fake() {}\n";\nfn real() {}\n'
    masked = mask_source(code, "rust")
    assert "fake" not in masked
    assert masked.count("\n") == code.count("\n")


@pytest.mark.parametrize("code", [
    'let s = r"fn a() {}";\nfn real() {}\n',
    'let s = r#"fn a() { "quoted" }"#;\nfn real() {}\n',
    'let s = r##"fn a() "# still inside"##;\nfn real() {}\n',
    'let s = br#"fn a() "#;\nfn real() {}\n',
    'let s = cr#"fn a() " still"#;\nfn real() {}\n',
    'let s = c"fn a()";\nfn real() {}\n',
])
def test_raw_byte_and_c_strings_are_masked(code):
    masked = mask_source(code, "rust")
    assert "fn a" not in masked and "inside" not in masked and "still" not in masked, masked
    assert masked.endswith("fn real() {}\n")
    assert len(masked) == len(code)


def test_raw_string_with_hashes_keeps_its_delimiters():
    code = 'r##"x"#y"##'
    assert mask_source(code, "rust") == 'r##"' + " " * 4 + '"##'


def test_raw_identifiers_are_not_strings():
    code = 'fn r#type() {}\nlet r#match = "s";\nfn real() {}\n'
    masked = mask_source(code, "rust")
    assert "fn r#type()" in masked and "fn real()" in masked


@pytest.mark.parametrize("literal", ["'x'", "'\\''", "'\\n'", "'\\u{1F600}'", "'\\x7f'", "b'x'", "b'\\''", "'\"'", "'{'"])
def test_char_literals_are_masked(literal):
    code = "let c = " + literal + "; fn real() {}\n"
    masked = mask_source(code, "rust")
    assert masked.endswith("; fn real() {}\n"), masked
    assert len(masked) == len(code)


def test_a_quote_char_does_not_open_a_string():
    code = "let q = '\"'; fn real() {}\nfn other() {}\n"
    masked = mask_source(code, "rust")
    assert "fn real()" in masked and "fn other()" in masked


@pytest.mark.parametrize("code", [
    "fn f<'a>(x: &'a str) -> &'a str { x }\n",
    "struct S<'a, 'b: 'a> { x: &'a str, y: &'b str }\n",
    "static NAME: &'static str = \"n\";\n",
    "fn g() { 'outer: loop { break 'outer; } }\n",
    "impl<'a> Trait<'a> for S<'a> { fn h(&'a self) {} }\n",
])
def test_lifetimes_and_labels_are_code(code):
    masked = mask_source(code, "rust")
    kept = code.replace('"n"', '" "')
    assert masked == kept


def test_lifetime_then_char_literal_on_one_line():
    code = "fn f<'a>(c: char) -> bool { c == '}' } fn real() {}\n"
    masked = mask_source(code, "rust")
    assert "fn f<'a>(c: char)" in masked
    assert masked.endswith("fn real() {}\n")
    assert "'}'" not in masked


def test_attributes_are_kept_and_their_strings_masked():
    code = '#![allow(non_snake_case)]\n#[doc = "http://x // y"]\n#[cfg(test)]\nmod tests {\n    #[test]\n    fn t() {}\n}\n'
    masked = mask_source(code, "rust")
    assert "#![allow(non_snake_case)]" in masked
    assert '#[doc = "' in masked and "http" not in masked
    assert "#[cfg(test)]" in masked and "#[test]" in masked and "fn t()" in masked


def test_lone_cr_is_a_line_break():
    code = "// comment\rfn real() {}\r"
    masked = mask_source(code, "rust")
    assert masked == "          \nfn real() {}\n"


def test_crlf_is_kept():
    code = "// a\r\nfn a() {}\r\n"
    assert mask_source(code, "rust") == "     \nfn a() {}\r\n"


# ---------- linear time ----------


RUST_INPUTS = {
    "open-block-comments": "/*",
    "nested-block-comments": "/* /* */",
    "open-raw-strings": 'r#"',
    "raw-hash-runs": "r" + "#" * 64,
    "raw-strings": 'r##"x"#',
    "lifetimes": "'a ",
    "quotes": "'",
    "escaped-quotes": "'\\",
    "byte-chars": "b'",
    "c-raw": 'cr#"',
    "strings": '"\\',
    "attributes": "#[a]",
}


@pytest.mark.parametrize("kind", sorted(RUST_INPUTS))
def test_rust_masking_is_linear(kind):
    """Four times the input in at most eight times the time (fastest of five, the baseline at least 100 ms), and
    256K under 1 second"""
    unit = RUST_INPUTS[kind]
    small = unit * ((1 << 16) // len(unit))
    large = unit * ((1 << 18) // len(unit))
    small_time = _best(lambda c: mask_source(c, "rust"), small)
    large_time = _best(lambda c: mask_source(c, "rust"), large)
    assert large_time < 8 * max(small_time, 0.1), (kind, small_time, large_time)
    assert large_time < 1.0, (kind, large_time)
