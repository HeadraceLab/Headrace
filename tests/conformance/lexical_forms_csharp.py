"""The lexical forms of C#: the family csharp of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import _HOLE, _TEXT, Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("csharp", "line_end", "u2028 ends //", "// c\u2028using A.B;\n", "using A.B", "code",
        "C# specification, Line terminators: CR, LF, CR LF, U+0085, U+2028, U+2029"),
    Row("csharp", "line_end", "u0085 ends //", "// c\u0085using A.B;\n", "using A.B", "code",
        "C# specification, Line terminators"),
    Row("csharp", "line_end", "u2029 ends a directive", "#region r\u2029using A.B;\n", "using A.B", "code",
        "C# specification, Pre-processing directives end at a new-line"),
    # ---------- translation ----------
    _absent("csharp", "translation", "C# specification, Unicode character escape sequences: identifiers and literals"),
    # ---------- hole ----------
    Row("csharp", "hole", "a quote in a hole's comment", 'var s = $"{ /* " */ 1 }";\nusing A.B;\n', "using A.B",
        "code", "C# specification, Interpolated string expressions"),
    Row("csharp", "hole", "the code of a hole", 'var s = $"{ Run(c) }";\n', "Run", "code",
        "C# specification, Interpolated string expressions; " + _HOLE),
    Row("csharp", "hole", "the code of a verbatim string's hole", 'var s = $@"{ Run(c) }";\n', "Run", "code",
        "C# specification, Interpolated string expressions; " + _HOLE),
    Row("csharp", "hole", "the code of a raw string's hole", 'var s = $$"""{{ Run(c) }}""";\n', "Run", "code",
        "C# specification, raw interpolated string literals; " + _HOLE),
    Row("csharp", "hole", "the alignment stays code", 'var s = $"{x,Width}";\n', "Width", "code",
        "C# specification, interpolation alignment is a constant expression; the lead's ruling Q5"),
    Row("csharp", "hole", "a format clause is text", 'var s = $"{x:Run(}";\n', "Run", "hidden",
        "C# specification, interpolation format; " + _TEXT),
    Row("csharp", "hole", "the text around a hole", 'var s = $"Run( {x} Run(";\n', "Run", "hidden",
        "C# specification, interpolated string text; " + _TEXT),
    Row("csharp", "hole", "braces below a raw string's count are text", 'var s = $$"""{Run(c)}""";\n', "Run",
        "hidden", "C# specification, raw interpolated string literals; " + _TEXT),
    Row("csharp", "hole", "a comment in a hole", 'var s = $"{ F(1 /* Run(c) */) }";\n', "Run", "hidden",
        "C# specification, Comments in an interpolation's expression"),
    Row("csharp", "hole", "u2028 ends a // comment in a hole", 'var s = $@"{ 1 // c\u2028+ Run(c) }";\n', "Run(c)",
        "code", "C# specification, Line terminators: a // comment in the code of a hole ends at U+2028 too"),
    Row("csharp", "hole", "a format clause cut by its line", 'var s = $"{x:Run(\nGo()}";\n', "Run", "hidden",
        "C# specification, interpolation format: text; the look at repair/rf3, M1"),
    # ---------- dead_region ----------
    Row("csharp", "dead_region", "every branch stays", "#if false\nusing A.B;\n#endif\n", "using A.B", "code",
        "docs/GUIDE.md:835: the code of every #if and #else branch stays"),
    # ---------- nested_comment ----------
    Row("csharp", "nested_comment", "does not nest", "/* a /* b */ class X {} */\n", "class X", "code",
        "C# specification, Comments: delimited comments do not nest"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("csharp"),
    # ---------- literal_end ----------
    Row("csharp", "literal_end", "the closing quote ends a string", 'var s = "a" + Run(c);\n', "Run", "code",
        "C# specification, Regular string literals"),
    Row("csharp", "literal_end", "an escaped quote does not end a string", 'var s = "a\\" Run(c)";\n', "Run",
        "hidden", "C# specification, Simple escape sequences"),
    # ---------- name ----------
    Row("csharp", "name", "a name of letters beyond ASCII in a hole", 'var s = $"{ \u00c4rende(c) }";\n', "\u00c4rende",
        "code", "C# specification, Identifiers: a letter_character is any Unicode letter; " + _HOLE),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("csharp", "literal_end", "a raw string of more than 64 quotes",
        'var s = ' + '"' * 70 + ' Run( ' + '"' * 70 + ';\nusing A.B;\n', "using A.B", "hidden",
        "C# specification, Raw string literals: the literal closes at a run of as many quotes as opened it, so the "
        "using after it is code; known exception, ledger 17-20: the opening run is read in a window of 64 characters; "
        "line L5 turns it"),
    Row("csharp", "literal_end", "u2028 ends a regular string", 'var s = "a\u2028Run(c)";\n', "Run", "hidden",
        "C# specification, Regular string literals: a new-line character (U+2028 among them) cannot stand in one, so "
        "the string ends there and what follows is code (a file that does not compile); known exception, ledger N-57: "
        "strings end at LF only; line L5 turns it"),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {"csharp_syntax.py": 1, "checkers/dangerous_calls/csharp.py": 4,
                              "checkers/dangerous_calls/csharp_values.py": 1}
