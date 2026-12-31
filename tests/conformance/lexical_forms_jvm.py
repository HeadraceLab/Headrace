"""The lexical forms of Java and Kotlin: the family jvm of the conformance table of the maskers
(tests/conformance/lexical_forms.py holds the kinds, the form of a row and the guard's helpers, and gathers the
rows of every family; this file is read through it). A line that mends this family's lexer flips its rows here."""
from typing import Dict, List

from conformance.lexical_forms import _HOLE, _TEXT, KOTLIN_SCRIPT_REMAINDER, Row, _absent, _source_is_the_readers_text

ROWS: List[Row] = [
    # ---------- line_end ----------
    Row("java", "line_end", "u2028 does not end //", "// c\u2028import a.B;\n", "import", "hidden",
        "JLS 3.4: LF, CR, CR LF only"),
    Row("kotlin", "line_end", "u2028 does not end //", "// c\u2028import a.B\n", "import", "hidden",
        "Kotlin grammar, NL: LF or CR LF"),
    # ---------- translation ----------
    Row("java", "translation", "escaped line feed ends //", "// c \\u000a import a.B;\nclass C {}\n", "import a.B",
        "code", "JLS 3.3: Unicode escapes are translated before line terminators and comments"),
    Row("java", "translation", "escaped quote ends a string",
        'class C { String s = "a\\u0022; static { Runtime.getRuntime().exec(c); } String t = \\u0022"; }\n',
        "Runtime.getRuntime", "code", "JLS 3.3"),
    Row("java", "translation", "several u", "// c \\uuu000a import a.B;\nclass C {}\n", "import a.B", "code",
        "JLS 3.3: one or more u"),
    Row("java", "translation", "upper-case hexadecimal digits", "// c \\u000A import a.B;\nclass C {}\n", "import a.B",
        "code", "JLS 3.3: HexDigit is 0-9, a-f and A-F"),
    Row("java", "translation", "an even run of backslashes is no escape", "// c \\\\u000a import a.B;\nclass C {}\n",
        "import", "hidden", "JLS 3.3: a \\ preceded by an odd number of backslashes begins no escape"),
    _absent("kotlin", "translation", "Kotlin: \\u escapes are escapes of string and character literals"),
    # ---------- hole ----------
    Row("kotlin", "hole", "a quote in a hole's comment", 'val s = "${ /* " */ 1 }"\nimport a.B\n', "import a.B",
        "code", "Kotlin grammar, string templates"),
    Row("kotlin", "hole", "the code of a hole", 'val s = "${ exec(c) }"\n', "exec", "code",
        "Kotlin grammar, lineStrExprStart; " + _HOLE),
    Row("kotlin", "hole", "the code of a raw string's hole", 'val s = """${ exec(c) }"""\n', "exec", "code",
        "Kotlin grammar, multiLineStrExprStart; " + _HOLE),
    Row("kotlin", "hole", "a $name hole", 'val s = "$runner"\n', "runner", "code",
        "Kotlin grammar, lineStrRef; " + _HOLE),
    Row("kotlin", "hole", "a $name that is a hard keyword", 'val s = "$class$foo"\n', "class", "hidden",
        "Kotlin.flex, SHORT_TEMPLATE_ENTRY: the name is an identifier (code writes it `class`), this alone a keyword; "
        "the lead's ruling of 2026-12-17 by the designer's condition of identical verdicts"),
    Row("kotlin", "hole", "$import beside another name", 'val s = """\n$import $foo\n"""\n', "import", "hidden",
        "Kotlin grammar: import is a soft keyword, an identifier here, and two names side by side form no import; "
        "the lead's ruling of 2026-12-17 by the designer's condition of identical verdicts"),
    Row("kotlin", "hole", "$this", 'val s = "$this"\n', "this", "code",
        "Kotlin.flex, SHORT_TEMPLATE_ENTRY: this is read as the keyword; " + _HOLE),
    # The designer's pairs of answer 5 (the same import on its own line and in a hole) have no Kotlin import: the form
    # cannot be written (confirmed by him 2026-12-18: "keep them next to the conformance entry so the absence is
    # explained where the audit starts"); the dangerous-call pair and the use of a wildcard import's name are tested
    _absent("kotlin", "hole", "Kotlin grammar, importHeader: an import is a header directive, which no expression, so "
            "no hole, can hold; a qualified name is no Kotlin dependency on its own line or in a hole. Why, by two "
            "probes: tests/test_interpolation_holes.py::test_kotlin_no_import_pair_can_be_written",
            name="an import in a hole"),
    # A known remainder of the import reader, stated beside the row above (the designer, 2026-12-19, P4: "so an audit
    # finds the known gap where it starts"); the masker reads the hole as code, as it must; the gap is the header's
    Row("kotlin", "hole", KOTLIN_SCRIPT_REMAINDER,
        'import a.B\n\nprintln("""${\nimport `Runtime` 2}""")\n', "import `Runtime`", "code",
        "A known remainder, ledger N-49 (the lead's ruling of 2026-12-19, confirmed by the designer the same day). "
        "The form: in a top-level statement before a file's first declaration (a Kotlin script's form; Headrace has no "
        "checks for .kts files, so a verdict meets it in a .kt file of that form), a ${...} hole that spans lines and "
        "starts a line with import gives a false import, which hides the real meaning of that name in the file. Why "
        "accepted: the masked text cannot tell such a statement from a broken line, so the header is read on; ending "
        "it there would lose the real imports after a broken line, the worse fault. Held by a strict expected "
        "failure: tests/test_kotlin_import_header.py::test_the_script_remainder_gives_no_false_import"),
    Row("kotlin", "hole", "the text around a hole", 'val s = "exec( ${ 1 } exec("\n', "exec", "hidden",
        "Kotlin grammar, lineStrText; " + _TEXT),
    Row("kotlin", "hole", "a string nested in a hole", 'val s = "${ f("exec(") }"\n', "exec", "hidden",
        "Kotlin grammar, string templates; " + _TEXT),
    Row("kotlin", "hole", "a comment in a hole", 'val s = "${ f(1 /* exec(c) */) }"\n', "exec", "hidden",
        "Kotlin grammar, DelimitedComment in the expression of a template"),
    _absent("java", "hole", "JLS 3.10.5: a string literal has no interpolation"),
    # ---------- dead_region ----------
    _absent("java", "dead_region", "JLS: no conditional compilation"),
    _absent("kotlin", "dead_region", "Kotlin: no conditional compilation"),
    # ---------- nested_comment ----------
    Row("kotlin", "nested_comment", "nests", "/* a /* b */ c */ fun x() {}\n", "fun x", "code",
        "Kotlin grammar, DelimitedComment nests"),
    Row("kotlin", "nested_comment", "the inner close ends nothing", "/* a /* b */ fun hidden() {} */\n",
        "fun hidden", "hidden", "Kotlin grammar, DelimitedComment nests"),
    Row("java", "nested_comment", "does not nest", "/* a /* b */ class X {} */\n", "class X", "code",
        "JLS 3.7: comments do not nest"),
    # ---------- reader_offsets ----------
    Row("java", "reader_offsets", "an escape before code on its line",
        'class C { String a = "\\u0041"; Object p = new ProcessBuilder("sh", "-c", c); }\n', "ProcessBuilder",
        "code", "ruling 6 (A): the readers slice masking_translation.readers_text(code, language)"),
    _source_is_the_readers_text("kotlin"),
    # ---------- literal_end ----------
    Row("java", "literal_end", "the closing quote ends a string", 'class C { String s = "a" + run(c); }\n', "run",
        "code", "JLS 3.10.5, String Literals"),
    Row("java", "literal_end", "an escaped quote does not end a string",
        'class C { String s = "a\\" run(c)"; }\n', "run", "hidden", "JLS 3.10.7, Escape Sequences"),
    Row("kotlin", "literal_end", "the closing quote ends a string", 'val s = "a" + run(c)\n', "run", "code",
        "Kotlin grammar, lineStringLiteral"),
    Row("kotlin", "literal_end", "an escaped quote does not end a string", 'val s = "a\\" run(c)"\n', "run",
        "hidden", "Kotlin grammar, lineStrEscapedChar: \\\" is an escaped character"),
    # A string nested in a template opens with the run of $ before its quotes, as one in code does (ledger N-81, line LH
    # of design K13: the nested string opened with a prefix of one whatever its run)
    Row("kotlin", "literal_end", "a string nested in a template, without a prefix", 'val s = "${ f("x $run") }"\n',
        "run", "code", "Kotlin grammar, lineStringLiteral and lineStrRef: a string with no prefix reads $name; "
        + _HOLE),
    Row("kotlin", "literal_end", "a string nested in a template, with a prefix of two",
        'val s = "${ f($$"x $run") }"\n', "run", "hidden",
        "Kotlin, multi-dollar interpolation: in a string opened by $$, a $name of one $ is text; ledger N-81; "
        + _TEXT),
    Row("kotlin", "literal_end", "a $$name in a string nested in a template, with a prefix of two",
        'val s = "${ f($$"x $$run") }"\n', "run", "code",
        "Kotlin, multi-dollar interpolation: as many $ as the prefix open a template; ledger N-81; " + _HOLE),
    Row("kotlin", "literal_end", "a raw string nested in a template, with a prefix of two",
        'val s = "${ f($$"""x $run""") }"\n', "run", "hidden",
        "Kotlin, multi-dollar interpolation, for multi-line strings too; ledger N-81; " + _TEXT),
    Row("kotlin", "literal_end", "a string nested in a template, with a prefix of three",
        'val s = "${ f($$$"x $$run") }"\n', "run", "hidden",
        "Kotlin, multi-dollar interpolation: fewer $ than the prefix are text; ledger N-81; " + _TEXT),
    Row("kotlin", "literal_end", "a $$$name in a string nested in a template, with a prefix of three",
        'val s = "${ f($$$"x $$$run") }"\n', "run", "code",
        "Kotlin, multi-dollar interpolation: as many $ as the prefix open a template; ledger N-81; " + _HOLE),
    # ---------- name ----------
    _absent("java", "name", "JLS 3.10.5: a string literal has no interpolation, so no name is read inside one"),
    Row("kotlin", "name", "a $name of letters beyond ASCII", 'val s = "$\u00e4rende"\n', "\u00e4rende", "code",
        "Kotlin grammar, lineStrRef: $ and an Identifier, whose Letter is any Unicode letter; " + _HOLE),
    # The name after a $ is a Kotlin Identifier as masking_lexicon.NAMES reads it (ledger N-56, line LH of design K13:
    # the masker took no backticked name, and took a numeral that is no letter)
    Row("kotlin", "name", "a backticked $name", 'val s = "$`run`"\n', "run", "code",
        "Kotlin grammar, lineStrRef: the Identifier after $ may be written in backticks, so the name is code; "
        "ledger N-56; " + _HOLE),
    Row("kotlin", "name", "a backticked $name that spells a hard keyword", 'val s = "$`class`"\n', "class", "code",
        "Kotlin grammar, lineStrRef: a backticked Identifier carries its backticks, which the masked text keeps, so "
        "it is code as ${`class`} is (the designer, 2026-12-18: the blanking is only where the hole cannot carry the "
        "backticks); ledger N-56; " + _HOLE),
    Row("kotlin", "name", "the text after a backticked $name", 'val s = "$`a` run("\n', "run(", "hidden",
        "Kotlin grammar, lineStrRef: the backticked Identifier ends at its closing backtick; ledger N-56; " + _TEXT),
    Row("kotlin", "name", "a $ before a numeral that is no letter", 'val s = "$\u00bdrun"\n', "run", "hidden",
        "Kotlin grammar, Identifier: Letter is Lu, Ll, Lt, Lm, Lo or Nl, and U+00BD is No, so the $ opens no "
        "template; ledger N-56; " + _TEXT),
    Row("kotlin", "name", "a $name that ends at a numeral that is no digit", 'val s = "$x\u00b2run"\n', "run",
        "hidden", "Kotlin grammar, Identifier: UnicodeDigit is Nd, and U+00B2 is No, so the name is x; ledger N-56; "
        + _TEXT),
]

# The places of src/headrace (module -> lines) that decide a name of this family's languages by a literal of their own
# instead of asking masking_lexicon.NAMES (design K13, the frame L0; tests/test_names_ask_the_lexicon.py reads it):
# a list that only shrinks, a place struck out by the line that makes it ask the table. c_family and
# c_family_syntax read Java, C# and C++ alike; their sites stand here because line L4 holds c_family.py (ledger N-193).
# masking_jvm_php's Kotlin template name asks the table since line LH of design K13
NAME_SITES: Dict[str, int] = {"kotlin_symbols.py": 6, "jvm_symbols.py": 3, "c_family_syntax.py": 3, "c_family.py": 5,
                              "checkers/dangerous_calls/go_jvm.py": 1}
