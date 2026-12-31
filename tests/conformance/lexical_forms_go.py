"""The lexical forms of Go: the family go of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("go", "line_end", "u2028 does not end //", "// c\u2028import \"a\"\n", "import", "hidden",
        "Go specification, Comments: a line comment ends at the end of the line (U+000A)"),
    # ---------- translation ----------
    _absent("go", "translation", "Go specification: escapes are of rune and string literals only"),
    # ---------- hole ----------
    _absent("go", "hole", "Go specification, String literals: no interpolation"),
    # ---------- dead_region ----------
    _absent("go", "dead_region", "Go: build constraints select whole files"),
    # ---------- nested_comment ----------
    Row("go", "nested_comment", "does not nest", "/* a /* b */ var x int */\n", "var x", "code",
        "Go specification, Comments: general comments do not nest"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("go"),
    # ---------- literal_end ----------
    Row("go", "literal_end", "the closing quote ends a string", 's := "a" + run(c)\n', "run", "code",
        "Go specification, String literals"),
    Row("go", "literal_end", "an escaped quote does not end a string", 's := "a\\" run(c)"\n', "run", "hidden",
        "Go specification, String literals: \\\" is an escape in an interpreted string literal"),
    # ---------- name ----------
    _absent("go", "name", "Go specification, String literals: no interpolation, so no name is read inside a string"),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table. Line L9 of design K13 (ledger
# N-192) made every Go name site ask it: go_symbols.py (6) and scan_entries/go.py (4) are struck out
NAME_SITES: Dict[str, int] = {}
