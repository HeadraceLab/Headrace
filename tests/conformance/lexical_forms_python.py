"""The lexical forms of Python: the family python of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here.

Python's rows are read through masked_code, as every language's (lexical_forms.masked), which asks Python's one lexer
of its strings, f-strings, t-strings and their fields (python_syntax, the grammar of Python 3.14 on every
interpreter), as the custom patterns and the duplicate-body hash do: line L1 of design K13 turned the known exceptions
of ledger rows N-54 and N-194 here (the code of a field was read as text), in the change that mended them."""
from typing import Dict, List

from conformance.lexical_forms import Row, _absent, _source_is_the_readers_text

# Why the code of a field is code to every reader of the masked text (the designer's answer 7 of 2026-12-19, (a))
_FIELD = "the code of a field is code to every reader of Python's masked text (design K13, line L1)"

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("python", "line_end", "a line feed ends #", "# c\nimport os\n", "import os", "code",
        "Python reference 2.1.3, Comments: a comment ends at the end of the physical line"),
    Row("python", "line_end", "u2028 does not end #", "# c\u2028import os\n", "import os", "hidden",
        "Python reference 2.1.2, Physical lines: a line ends at LF, CR LF or CR, and U+2028 is none"),
    # ---------- translation ----------
    _absent("python", "translation", "Python reference 2.4.1: escape sequences are of string and bytes literals "
            "only; 2.1.5: a backslash joins lines outside comments and literals and does not continue a comment"),
    # ---------- hole ----------
    Row("python", "hole", "the code of an f-string's field", 's = f"{run(c)}"\n', "run", "code",
        "Python reference 2.4.3, f-strings: the expression of a replacement field is code; " + _FIELD),
    Row("python", "hole", "the code of a t-string's field", 's = t"{run(c)}"\n', "run", "code",
        "PEP 750, template strings: the interpolations are code, as in f-strings; " + _FIELD),
    Row("python", "hole", "the code of a field of an f-string nested in a field", "s = f\"{f'{run(c)}'}\"\n", "run",
        "code", "PEP 701, nested f-strings: a field may hold an f-string, whose fields are code; " + _FIELD),
    Row("python", "hole", "the code of a field in a format specification", 's = f"{x:>{run(c)}}"\n', "run", "code",
        "Python reference 2.4.3, f-strings: a format specifier may hold replacement fields; " + _FIELD),
    Row("python", "hole", "a format specification is text", 's = f"{x:run(}"\n', "run", "hidden",
        "Python reference 2.4.3, f-strings: the format specifier is literal text, its own fields apart"),
    Row("python", "hole", "doubled braces are text", 's = f"{{run(c)}}"\n', "run", "hidden",
        "Python reference 2.4.3, f-strings: a doubled brace is the brace itself, no field"),
    Row("python", "hole", "the text around a field", 's = f"run( {x} run("\n', "run", "hidden",
        "Python reference 2.4.3, f-strings: the text outside the fields is literal text"),
    Row("python", "hole", "a string nested in a field", "s = f\"{f('run(')}\"\n", "run", "hidden",
        "Python reference 2.4.3, f-strings: a string in a field's expression is a literal"),
    # The designer's pairs of answer 5 (the same import on its own line and in a hole) have no Python import: the form
    # cannot be written (the lead's Addendum of 2026-12-22, Q1 ruled (c); confirmed by the designer);
    # kept next to this entry so the absence is explained where the audit starts
    _absent("python", "hole", "Python reference 7, Simple statements, and 2.4.3, f-strings: a field holds an "
            "expression and an import is a statement, so no field can hold one. Why, by its probes: "
            "tests/test_python_holes_read_as_code.py::test_no_import_statement_can_stand_in_a_field",
            name="an import in a hole"),
    # ---------- dead_region ----------
    _absent("python", "dead_region", "Python: no conditional compilation; a block under `if False:` is code the "
            "compiler parses"),
    # ---------- nested_comment ----------
    _absent("python", "nested_comment", "Python reference 2.1.3: no block comments; a comment runs from # to the end "
            "of the line"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("python", "x = 1\n"),
    # ---------- literal_end ----------
    Row("python", "literal_end", "the closing quote ends a string", 's = "a" + run(c)\n', "run", "code",
        "Python reference 2.4.1, String and bytes literals"),
    Row("python", "literal_end", "an escaped quote does not end a string", 's = "a\\" run(c)"\n', "run", "hidden",
        "Python reference 2.4.1: a backslash escapes the quote"),
    Row("python", "literal_end", "a quote of the f-string's own kind in a field opens a string of the field",
        's = f"{d["k"] + run(c)}"\n', "run", "code",
        "PEP 701: a field may hold a string of the enclosing f-string's own quote (ledger N-194)"),
    Row("python", "literal_end", "the text after a field's string of the same quote stays text",
        's = f"{d["k"]} run(c)"\n', "run", "hidden",
        "PEP 701: the f-string ends at its own closing quote, after its fields (ledger N-194)"),
    # ---------- name ----------
    Row("python", "name", "a name of letters beyond ASCII in a field", 's = f"{\u00e4rende(c)}"\n', "\u00e4rende",
        "code", "Python reference 2.3, Identifiers: xid_start xid_continue*, so the name is code; " + _FIELD),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {}
