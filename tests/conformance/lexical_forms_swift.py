"""The lexical forms of Swift: the family swift of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("swift", "line_end", "u2028 does not end //", "// c\u2028import A\n", "import", "hidden",
        "Swift reference, Lexical structure: line breaks are U+000A and U+000D"),
    # ---------- translation ----------
    _absent("swift", "translation", "Swift reference: escapes are of string literals only"),
    # ---------- hole ----------
    Row("swift", "hole", "the code of a hole", 'let s = "\\( run(c) )"\n', "run", "code",
        "Swift reference, String interpolation; docs/GUIDE.md:836 (the code of the holes stays)"),
    # ---------- dead_region ----------
    Row("swift", "dead_region", "every branch stays", "#if false\nimport A\n#endif\n", "import A", "code",
        "docs/GUIDE.md:836: the code of every #if, #elseif and #else branch stays"),
    # ---------- nested_comment ----------
    Row("swift", "nested_comment", "nests", "/* a /* b */ c */ func x() {}\n", "func x", "code",
        "Swift reference, Comments: multiline comments nest"),
    Row("swift", "nested_comment", "the inner close ends nothing", "/* a /* b */ func hidden() {} */\n",
        "func hidden", "hidden", "Swift reference, Comments: multiline comments nest"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("swift"),
    # ---------- literal_end ----------
    Row("swift", "literal_end", "the closing quote ends a string", 'let s = "a" + run(c)\n', "run", "code",
        "Swift reference, Lexical Structure, String Literals"),
    Row("swift", "literal_end", "an escaped quote does not end a string", 'let s = "a\\" run(c)"\n', "run", "hidden",
        "Swift reference, Lexical Structure, String Literals: \\\" is an escaped character"),
    # ---------- name ----------
    Row("swift", "name", "a name of letters beyond ASCII in a hole", 'let s = "\\(\u00e4rende(c))"\n', "\u00e4rende",
        "code", "Swift reference, Lexical Structure, Identifiers: identifier-head holds U+00C0 to U+00D6 and U+00D8 to "
        "U+00F6; String interpolation: the code of the hole stays (docs/GUIDE.md:836)"),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {"swift_tokens.py": 3, "swift_references.py": 2, "swift_manifest.py": 1,
                              "checkers/dangerous_calls/swift.py": 4, "checkers/dangerous_calls/swift_values.py": 1}
