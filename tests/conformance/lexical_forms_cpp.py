"""The lexical forms of C++: the family cpp of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("cpp", "line_end", "u2028 does not end //", "// c\u2028#include <a>\n", "include", "hidden",
        "C++ [lex.phases]: lines are the physical source lines"),
    # ---------- translation ----------
    Row("cpp", "translation", "a spliced // comment", "// c \\\n#include <a>\nint b;\n", "include", "hidden",
        "C++ [lex.phases] phase 2: a backslash before a new-line splices the lines"),
    Row("cpp", "translation", "a comment between # and include", '#/**/include "a.h"\nint b;\n', 'include "',
        "code", "C++ [lex.phases] phase 3 before phase 4: a comment is one space, so #/**/include is #include"),
    Row("cpp", "translation", "a comment between include and its operand", '#include /* c */ "a.h"\nint b;\n',
        '"', "code", "C++ [lex.phases] phase 3 before phase 4: the operand of #include follows the comment"),
    # ---------- hole ----------
    _absent("cpp", "hole", "C++ [lex.string]: no interpolation"),
    # ---------- dead_region ----------
    Row("cpp", "dead_region", "a /* in a string of #if 0",
        '#if 0\n  glob("src/*.cpp");\n#endif\n#include <a>\n', "include", "code",
        "C++ [lex.phases] phase 3 before phase 4; [cpp.cond] skipped groups"),
    Row("cpp", "dead_region", "a /* in a // comment of #if 0", "#if 0\n// src/*.cpp\n#endif\n#include <a>\n",
        "include", "code", "C++ [lex.phases]"),
    Row("cpp", "dead_region", "a closed comment before #endif", "#if 0\n/* c */ #endif\n#include <a>\n", "include",
        "code", "C++ [lex.phases] phase 3: a comment is one space"),
    Row("cpp", "dead_region", "a comment between # and endif", "#if 0\nint dead;\n# /* c */ endif\n#include <a>\n",
        "include", "code", "C++ [lex.phases] phase 3: a comment is one space, so # /* c */ endif is #endif"),
    Row("cpp", "dead_region", "a comment right after #", "#if 0\nint dead;\n#/**/endif\n#include <a>\n", "include",
        "code", "C++ [lex.phases] phase 3: a comment is one space"),
    Row("cpp", "dead_region", "a comment between # and else",
        "#if 0\nint dead;\n#/**/else\n#include <a>\n#endif\n", "include", "code",
        "C++ [lex.phases] phase 3; [cpp.cond]: the #else of the group ends it"),
    # A comment inside a LIVE directive is one space too (ledger N-21, the live twin of the three rows above)
    Row("cpp", "dead_region", "a comment between # and if 0", "# /* c */ if 0\nint dead_name;\n#endif\n",
        "dead_name", "hidden", "C++ [lex.phases] phase 3: a comment is one space, so # /* c */ if 0 is #if 0"),
    Row("cpp", "dead_region", "a comment between if and 0", "#if /* c */ 0\nint dead_name;\n#endif\n",
        "dead_name", "hidden", "C++ [lex.phases] phase 3: a comment is one space, so #if /* c */ 0 is #if 0"),
    Row("cpp", "dead_region", "the group itself", "#if 0\nint dead_name;\n#endif\n", "dead_name", "hidden",
        "docs/GUIDE.md:837: #if 0 groups are masked"),
    # ---------- nested_comment ----------
    Row("cpp", "nested_comment", "does not nest", "/* a /* b */ int x; */\n", "int x", "code",
        "C++ [lex.comment]: /* comments do not nest"),
    # ---------- reader_offsets ----------
    _source_is_the_readers_text("cpp"),
    # ---------- literal_end ----------
    Row("cpp", "literal_end", "the closing quote ends a string", 'auto s = std::string("a") + run(c);\n', "run",
        "code", "C++ [lex.string]"),
    Row("cpp", "literal_end", "an escaped quote does not end a string", 'auto s = "a\\" run(c)";\n', "run", "hidden",
        "C++ [lex.ccon], simple-escape-sequence: \\\" is an escape"),
    # ---------- name ----------
    _absent("cpp", "name", "C++ [lex.string]: no interpolation, so no name is read inside a string"),
    # ---------- known exceptions of design K13 (each names its ledger row; its family's line turns it) ----------
    Row("cpp", "translation", "a // spliced across a line", "int a; /\\\n/ run(c);\nint b;\n", "run", "code",
        "C++ [lex.phases] phase 2: the backslash and new-line are deleted, so / and / form a // comment; known "
        "exception, ledger 17-19: a comment opens only at a literal //; line L5 turns it"),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table
NAME_SITES: Dict[str, int] = {"cpp_gates.py": 1, "cpp_walk_functions.py": 1, "cpp_walk_directives.py": 1, "cpp_walk_state.py": 1,
                              "checkers/dangerous_calls/cpp_values.py": 4}
