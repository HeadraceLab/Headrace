"""The lexical forms of Rust: the family rust of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List, Tuple

from conformance.lexical_forms import Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("rust", "line_end", "u2028 does not end //", "// c\u2028use a::b;\n", "use a", "hidden",
        "Rust reference, Comments: a line comment runs to LF"),
    # ---------- translation ----------
    _absent("rust", "translation", "Rust reference: escapes are of literals only"),
    # ---------- hole ----------
    _absent("rust", "hole", "Rust reference: format strings are plain literals read by a macro"),
    # ---------- dead_region ----------
    _absent("rust", "dead_region", "Rust reference: cfg is an attribute, read after lexing"),
    # ---------- nested_comment ----------
    Row("rust", "nested_comment", "nests", "/* a /* b */ c */ fn x() {}\n", "fn x", "code",
        "Rust reference, Comments: block comments nest"),
    Row("rust", "nested_comment", "the inner close ends nothing", "/* a /* b */ fn hidden() {} */\n", "fn hidden",
        "hidden", "Rust reference, Comments: block comments nest"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("rust"),
    # ---------- literal_end ----------
    Row("rust", "literal_end", "the closing quote ends a string", 'let s = "a".len() + run(c);\n', "run", "code",
        "Rust reference, String literals"),
    Row("rust", "literal_end", "an escaped quote does not end a string", 'let s = "a\\" run(c)";\n', "run", "hidden",
        "Rust reference, String literals: \\\" is a quote escape"),
    # ---------- name ----------
    _absent("rust", "name", "Rust reference: format strings are plain literals read by a macro, so no name is read "
            "inside a string by the lexer"),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {"rust_syntax.py": 1, "rust_cfg.py": 1, "rust_walk.py": 2}

# The places of src/headrace that read the value of a Rust string literal (design K13, Shape 2: one decoder of a
# literal's value for each language with a value row, Rust's in rust_attributes; the lead's ruling of 2026-12-23 on
# line L7, item 10): module -> the functions that ask the one decoder, rust_attributes.rust_string_value
# (tests/test_rust_read_as_rust_reads.py holds that each asks it)
VALUE_SITES: Dict[str, Tuple[str, ...]] = {
    "rust_attributes.py": ("_attribute_info", "_normalized_predicate"),  # the #[path] value; a cfg predicate's strings
}
# The lines of the Rust family's modules that spell the contents of a string literal by a class of their own ([^"),
# module -> how many, none of which reads a value the decoder should give: a list that only shrinks
NOT_VALUES: Dict[str, int] = {
    # _PLATFORM_KEY reads a value as cfg_predicate wrote it (decoded, with \\ and \" escaped), by fullmatch: a value
    # that holds an escaped quote matches no platform key, and one that holds a backslash is read with it escaped, so
    # two such values compare by what they decode to (no platform value holds either; checks k13l7-x2, k13l7b-4);
    # _CFG_STRING an extent
    "rust_cfg.py": 2,
    "rust_walk.py": 2,  # the ABI string of an extern function or block: its extent; no value is recorded
    "checkers/dangerous_calls/rust.py": 1,  # _rust_literal: a refusal, a literal with an escape gives no value
}
