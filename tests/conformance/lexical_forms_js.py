"""The lexical forms of JavaScript and TypeScript: the family js of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import _HOLE, _TEXT, Row, _absent, _source_is_the_readers_text

# JavaScript's rows; TypeScript's are the same forms in TypeScript files (ROWS below), which the one masker of the
# family (js_masking, the row's masker "js") reads alike
_JAVASCRIPT: List[Row] = [
    # ---------- line_end ----------
    Row("javascript", "line_end", "u2028 ends //", "a = 1; // c\u2028import x from 'y';\n", "import x", "code",
        "ECMAScript, Line Terminators: LF, CR, U+2028, U+2029"),
    Row("javascript", "line_end", "u2029 ends //", "a = 1; // c\u2029import x from 'y';\n", "import x", "code",
        "ECMAScript, Line Terminators"),
    # ---------- translation ----------
    _absent("javascript", "translation", "ECMAScript: \\u escapes stand in identifiers and literals, after lexing"),
    # ---------- hole ----------
    Row("javascript", "hole", "a backtick in a hole's comment", "s = `${ /* ` */ 1 }`;\nimport x from 'y';\n",
        "import x", "code", "ECMAScript, Template Literal Lexical Components"),
    Row("javascript", "hole", "u2028 ends a // comment in a hole", "s = `${ 1 // c\u2028+ run(c) }`;\n", "run(c)",
        "code", "ECMAScript, Line Terminators: a // comment in the code of a hole ends at U+2028 too"),
    Row("javascript", "hole", "a nested template", "s = `${ f(`${ '`' }`) }`;\nimport x from 'y';\n", "import x",
        "code", "ECMAScript, Template Literal Lexical Components"),
    Row("javascript", "hole", "the code of a hole", "s = `${ require('y') }`;\n", "require", "code",
        "ECMAScript, TemplateSubstitutionTail; " + _HOLE),
    Row("javascript", "hole", "a nested template's hole", "s = `${ `${ run(c) }` }`;\n", "run", "code",
        "ECMAScript, Template Literal Lexical Components; " + _HOLE),
    Row("javascript", "hole", "the text around a hole", "s = `run( ${ 1 } run(`;\n", "run", "hidden",
        "ECMAScript, TemplateCharacters; " + _TEXT),
    Row("javascript", "hole", "a string nested in a hole", "s = `${ f('run(') }`;\n", "run", "hidden",
        "ECMAScript, a StringLiteral in the hole's Expression; " + _TEXT),
    # ---------- dead_region ----------
    _absent("javascript", "dead_region", "ECMAScript: no conditional compilation"),
    # ---------- nested_comment ----------
    Row("javascript", "nested_comment", "does not nest", "/* a /* b */ let x = 1; */\n", "let x", "code",
        "ECMAScript, Comments: MultiLineComment does not nest"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("javascript"),
    # ---------- literal_end ----------
    Row("javascript", "literal_end", "the closing quote ends a string", 's = "a" + run(c);\n', "run", "code",
        "ECMAScript, String Literals"),
    Row("javascript", "literal_end", "an escaped quote does not end a string", 's = "a\\" run(c)";\n', "run",
        "hidden", "ECMAScript, String Literals: a backslash escapes the quote"),
    Row("javascript", "literal_end", "a regular expression after the ) of if",
        "if (ok) /`/.test(s);\nimport x from 'y';\n", "import x", "hidden",
        "ECMAScript, the goal symbol InputElementRegExp after the ) of an if head: the / opens a regular expression, "
        "so the backtick is in it; known exception, ledger 17-9: the / is read as division and the backtick opens a "
        "template that hides the next lines; line L3 of design K13 turns it"),
    # ---------- name ----------
    Row("javascript", "name", "a name of letters beyond ASCII in a hole", "s = `${ \u00e4rende(c) }`;\n", "\u00e4rende",
        "code", "ECMAScript, Names and Keywords: IdentifierStart is ID_Start, $ or _; " + _HOLE),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("javascript", "literal_end", "the text of a JSX element", "const e = <p>run(c)</p>;\n", "run", "code",
        "JSX specification, JSXText: the text between a tag's > and < is text, not code (a .jsx file, or .tsx for "
        "TypeScript); known exception, ledger C09-18: the masker reads no JSX text; line LJ turns it"),
]

ROWS: List[Row] = _JAVASCRIPT + [row._replace(language="typescript") for row in _JAVASCRIPT]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {}
