"""The lexical forms of R: the family r of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("r", "line_end", "u2028 does not end #", "# c\u2028library(x)\n", "library", "hidden",
        "R language definition, Comments: to the end of the line"),
    # ---------- translation ----------
    _absent("r", "translation", "R language definition: escapes are of string literals only"),
    # ---------- hole ----------
    _absent("r", "hole", "R language definition: no interpolation (glue is a function)"),
    # ---------- dead_region ----------
    _absent("r", "dead_region", "R: no conditional compilation (R Markdown chunk options are another reader)"),
    # ---------- nested_comment ----------
    _absent("r", "nested_comment", "R language definition: no block comments"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("r"),
    # ---------- literal_end ----------
    Row("r", "literal_end", "the closing quote ends a string", 's <- paste("a", run(c))\n', "run", "code",
        "R language definition, 10.3.1 Constants: string constants"),
    Row("r", "literal_end", "an escaped quote does not end a string", 's <- "a\\" run(c)"\n', "run", "hidden",
        "R language definition, 10.3.1 Constants: \\\" is an escape sequence of a string constant"),
    # ---------- name ----------
    _absent("r", "name", "R language definition: no interpolation (glue is a function), so no name is read inside a "
            "string"),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {"r_records.py": 3}
