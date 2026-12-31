"""Source masking for Java and Kotlin (headrace.source_masking).

The masking of comments and literals lives in a module of its own that imports nothing else from the package, so
the JVM symbol recognizer and the checkers can use it without the scanner's private internals; the scanner
re-exports mask_source. For Java and Kotlin, lone-CR line endings are read as line breaks first (as the JS/TS
masking does), Kotlin string templates are followed (a string nested inside ${...} stays masked), Java text blocks
and Kotlin raw strings are masked as strings, and Kotlin block comments nest.
"""
import ast
from pathlib import Path

import pytest

from headrace import scanner, source_masking
from headrace.source_masking import mask_source
from _timing import fastest as _best, in_turn

MODULE = Path(source_masking.__file__)
_R_LEAF = ("masking_r", "languages", ["is_r_document"])  # the one import from outside the family


def test_module_imports_nothing_else_from_the_package():
    """Nothing apart from the masking modules split out of source_masking (masking_*.py), which import only each
    other, except that masking_r reads is_r_document from the leaf languages, its one definition"""
    masking = {MODULE.stem} | {path.stem for path in MODULE.parent.glob("masking_*.py")}
    for module in sorted(masking):
        tree = ast.parse((MODULE.parent / f"{module}.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                leaf = (module, node.module, [alias.name for alias in node.names]) == _R_LEAF
                assert node.level == 1 and (node.module in masking or leaf), (module, ast.dump(node))
            elif isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith("headrace"), (module, ast.dump(node))
            elif isinstance(node, ast.Import):
                assert not any(alias.name.startswith("headrace") for alias in node.names), (module, ast.dump(node))


def test_scanner_reexports_the_masking():
    assert scanner.mask_source is mask_source
    assert scanner._LEXICON_PATTERNS is source_masking._LEXICON_PATTERNS


# ---------- lone CR ----------

@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_lone_cr_ends_a_line_comment(language):
    code = "// comment\rclass Real {}\r"
    masked = mask_source(code, language)
    assert len(masked) == len(code)
    assert masked == "          \nclass Real {}\n"


@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_crlf_and_lf_are_kept(language):
    code = "// a\r\nclass A {}\n// b\nclass B {}\r\n"
    masked = mask_source(code, language)
    # a // comment runs to the \n, so the \r of a CRLF becomes a space inside it
    assert masked == "     \nclass A {}\n    \nclass B {}\r\n"


def test_go_masking_keeps_lone_cr():
    """A Go // comment ends only at \\n, as the Go compiler reads it (CONFIG.md, section 11)"""
    code = "// a\rfunc F() {}\n"
    assert mask_source(code, "go") == " " * 16 + "\n"


def test_lone_cr_kotlin_file_scans_every_declaration(tmp_path):
    (tmp_path / "A.kt").write_text("package a\r// note\rclass Alpha\rfun beta() {}\r", encoding="utf-8", newline="")
    entry = scanner.ProjectScanner(tmp_path, "kotlin", gitignore=None).scan()["files"][0]
    assert entry["classes"] == ["Alpha"] and entry["functions"] == ["beta"]


# ---------- Kotlin string templates ----------

KOTLIN_TEMPLATES = [
    # a string nested inside a template is part of the outer string
    ('val s = "a ${ foo("class Fake") } b"\nclass Real\n', "Fake"),
    ('val s = "${ "${ "class Deeper" }" }"\nclass Real\n', "Deeper"),
    # a closing brace inside a nested string does not close the template
    ('val s = "${ bar("}") } class Fake"\nclass Real\n', "Fake"),
    # character literals inside a template
    ("val s = \"${ '\"' } class Fake\"\nclass Real\n", "Fake"),
    # braces of a lambda inside a template
    ('val s = "${ xs.map { "class Fake" } }"\nclass Real\n', "Fake"),
    # raw strings with templates
    ('val s = """${ "\\"\\"\\"" } class Fake"""\nclass Real\n', "Fake"),
    ('val s = """\n  ${ q("class Fake") }\n"""\nclass Real\n', "Fake"),
    ('val s = """${ """class Fake""" }"""\nclass Real\n', "Fake"),
    # the probe from the wiring map
    ('val s = "${ "class X" }"\nclass Real\n', "class X"),
    # a template in a raw string may span lines, and an unclosed string inside it ends with its line only
    ('val s = """${\n    listOf("class Fake").joinToString()\n}"""\nclass Real\n', "Fake"),
    ('val s = """${ foo("abc\n) } class Fake"""\nclass Real\n', "Fake"),
]


@pytest.mark.parametrize("code, hidden", KOTLIN_TEMPLATES)
def test_kotlin_templates_are_masked_with_their_string(code, hidden):
    masked = mask_source(code, "kotlin")
    assert hidden not in masked
    assert "class Real" in masked
    assert len(masked) == len(code)
    assert [i for i, ch in enumerate(masked) if ch == "\n"] == [i for i, ch in enumerate(code) if ch == "\n"]


def test_kotlin_template_probe_yields_no_class():
    assert scanner.parse_kotlin_source('val s = "${ "class X" }"\n')[1] == []


def test_kotlin_simple_templates_and_dollars_stay_inside_the_string():
    code = 'val a = "$name class Fake"\nval b = "${\'$\'}{ class Fake2"\nclass Real\n'
    masked = mask_source(code, "kotlin")
    assert "Fake" not in masked and "class Real" in masked


def test_kotlin_unclosed_template_runs_to_the_end_of_the_line():
    """A regular string ends at the end of its line, template or not, so one broken string hides no later line"""
    code = 'val s = "${ foo(\nclass Real\n'
    masked = mask_source(code, "kotlin")
    assert "class Real" in masked


MULTILINE_TEMPLATE = '''class DelegateKey {
    fun adapterName(x: Key) {
        val name = "${x.let {
            val inner = it.name
            "class Fake ${inner}" + '}'
        }}Adapter"
        val after = 1
    }
}
class Real
'''


def test_kotlin_template_of_a_regular_string_may_span_lines():
    masked = mask_source(MULTILINE_TEMPLATE, "kotlin")
    # the code of the template stays (answer 5 of 2026-12-12); the strings in it and the text around it do not
    assert "Fake" not in masked and "Adapter" not in masked and "val inner = it.name" in masked
    assert "val after = 1" in masked and "class Real" in masked
    assert masked.count("{") - masked.count("}") == 0


def test_kotlin_multiline_template_keeps_the_nesting_of_the_symbols():
    from headrace.jvm_symbols import jvm_symbols
    found = jvm_symbols("package a\n" + MULTILINE_TEMPLATE, "kotlin")
    # the val in the template's lambda is code (answer 5 of 2026-12-12), a local as the others
    assert [(p.name, p.top_level) for p in found.properties] == [("name", False), ("inner", False), ("after", False)]
    assert [(t.name, t.top_level) for t in found.types] == [("DelegateKey", True), ("Real", True)]


def test_kotlin_unclosed_templates_after_an_unclosed_one_end_with_their_line():
    code = 'val s = "${ foo(\nclass Real\nval t = "${ bar(\nclass Real2\n'
    masked = mask_source(code, "kotlin")
    assert "class Real\n" in masked and "class Real2" in masked


def test_kotlin_unclosed_raw_string_runs_to_the_end_of_the_file():
    code = 'val s = """${ "x" }\nclass Fake\n'
    assert "Fake" not in mask_source(code, "kotlin")


def test_kotlin_raw_string_closing_quotes():
    """Quotes before the closing triple quote belong to the content: four quotes after x are x, one quote and the
    terminator"""
    code = 'val s = """x"""" ; class Real\n'
    masked = mask_source(code, "kotlin")
    assert masked.startswith('val s = """  """ ; class Real')


# ---------- text blocks, raw strings and nested comments ----------

def test_java_text_blocks_are_masked():
    code = 'String t = """\n    class Fake { void block() {} } \\""" still\n    """;\nclass Real {}\n'
    masked = mask_source(code, "java")
    assert "Fake" not in masked and "still" not in masked and "class Real" in masked


def test_kotlin_raw_strings_are_masked():
    code = 'val r = """\nclass Fake\nfun fake()\n"""\nclass Real\n'
    masked = mask_source(code, "kotlin")
    assert "Fake" not in masked and "fake" not in masked and "class Real" in masked


def test_kotlin_block_comments_nest():
    code = "/* a /* b */ class Fake */ class Real\n"
    masked = mask_source(code, "kotlin")
    assert "Fake" not in masked and "class Real" in masked


def test_java_block_comments_do_not_nest():
    code = "/* a /* b */ class Real {}\n"
    assert "class Real" in mask_source(code, "java")


def test_java_text_block_ending_in_an_escaped_backslash_closes():
    # \\""" is an escaped backslash followed by the closing quotes: an even run of backslashes escapes nothing
    code = 'class A {\n  String p = """\n    C:\\\\""";\n  void after() {}\n}\nclass B {}\n'
    masked = mask_source(code, "java")
    assert "void after()" in masked and "class B" in masked


def test_java_text_block_with_an_escaped_quote_run_stays_open():
    # An odd run of backslashes (\\\""") escapes the first quote: the text block goes on
    code = 'String p = """\n    a\\\\\\""" class Fake {}\n    """;\nclass Real {}\n'
    masked = mask_source(code, "java")
    assert "Fake" not in masked and "class Real" in masked


# ---------- Kotlin backticked identifiers ----------

@pytest.mark.parametrize("name", ["doesn't crash", 'returns "ok" for a valid job', "it's {weird} /* not */ // no"])
def test_kotlin_backticked_names_are_kept_and_not_lexed(name):
    code = f"fun `{name}`() {{\n}}\nclass Real\n"
    masked = mask_source(code, "kotlin")
    assert masked == code


def test_kotlin_unclosed_backtick_is_one_character():
    code = "val x = 1 // a ` here\nval `y = 'c'\nclass Real\n"
    masked = mask_source(code, "kotlin")
    assert "class Real" in masked and "'c'" not in masked


def test_go_backtick_strings_are_still_masked():
    assert mask_source("var s = `a\nfunc Fake() {}`\n", "go") == "var s = ` \n              `\n"


# ---------- linear time ----------


TEMPLATE_INPUTS = {
    "open-templates": '"${',
    "open-raw-templates": '"""${',
    "nested-strings": '"${"',
    "closed-templates": '"${x}"',
    "lambdas": '"${ {',
    "dollars": "$",
    "char-literals": "\"${'",
    "backticks": "`'",
    "open-multiline-templates": '"${\n',
    "open-multiline-lambdas": '"${ {\n',
}


@pytest.mark.parametrize("kind", sorted(TEMPLATE_INPUTS))
def test_kotlin_template_masking_is_linear(kind):
    """Four times the input in at most eight times the time (fastest of five, the baseline at least 100 ms): 64K against
    256K, and 128K against 512K taken in turn (AZL-41: in place of an absolute bound, which a matrix lane's load comes within a factor of three of)"""
    unit = TEMPLATE_INPUTS[kind]
    small = unit * ((1 << 16) // len(unit))
    large = unit * ((1 << 18) // len(unit))
    small_time, large_time = _best(lambda c: mask_source(c, "kotlin"), small), _best(lambda c: mask_source(c, "kotlin"), large)
    assert large_time < 8 * max(small_time, 0.1), (kind, small_time, large_time)
    quarter, whole = unit * ((1 << 17) // len(unit)), unit * ((1 << 19) // len(unit))
    took_quarter, took_whole = in_turn(lambda: mask_source(quarter, "kotlin"), lambda: mask_source(whole, "kotlin"))
    assert took_whole < 8 * max(took_quarter, 0.1), (kind, took_quarter, took_whole)


# ---------- repair line R-F (design-repair-rf-20261212.md, ruling 13) ----------

@pytest.mark.parametrize("language", ["java", "kotlin"])
def test_a_line_comment_does_not_end_at_u2028(language):
    """JLS "Line Terminators": Java's line terminators are LF, CR and CR LF only (Kotlin's grammar likewise), so a // comment runs
    past U+2028: the control that the JavaScript and C# line ends are not given to the JVM languages"""
    code = "// a import a.B;\nclass C\n"
    assert "import" not in mask_source(code, language)


# ---------- repair line R-F: Java Unicode escapes (ruling 6, 6 (A) and 13) ----------

def _java_translated(code):
    from headrace.masking_translation import readers_text
    return readers_text(code, "java")


def test_an_escaped_line_feed_ends_a_line_comment_and_is_written_as_a_space():
    code = "// note \\u000a import repositories.Db;\nclass A {}\n"
    masked = mask_source(code, "java")
    assert "import repositories.Db;" in masked
    assert len(masked) == len(code) and masked.index("\n") == code.index("\n")


def test_an_escaped_quote_ends_a_string():
    code = 'class C { String s = "a\\u0022; static { Runtime.getRuntime().exec(c); } String t = \\u0022"; }\n'
    assert "Runtime.getRuntime().exec(" in mask_source(code, "java")


def test_an_escape_inside_a_word_keeps_the_word_whole_and_pads_the_end_of_its_line():
    code = "\\u0069mport a.B;\nclass C {}\n"
    masked = mask_source(code, "java")
    assert masked.startswith("import a.B;") and masked.index("\n") == code.index("\n")
    assert masked[:masked.index("\n")].endswith(" " * 5)


@pytest.mark.parametrize("code", ["// c \\\\u000a import a.B;\nclass C {}\n", "// c \\uZZZZ import a.B;\n"])
def test_what_is_no_escape_is_not_translated(code):
    """JLS "Unicode Escapes": a \\ preceded by an odd number of backslashes begins no escape, and \\u needs four hexadecimal
    digits"""
    assert "import" not in mask_source(code, "java")


def test_several_u_make_one_escape():
    assert "import a.B;" in mask_source("// c \\uuuu000a import a.B;\nclass C {}\n", "java")


@pytest.mark.parametrize("code", ["int a;\r\\u000aint b;\nclass X {}\n", "// c\r\\u000a import a.B;\nclass X {}\n"])
def test_a_lone_cr_before_an_escaped_line_feed_keeps_its_line(code):
    """The look at repair/rf2, LOW-1: a physical lone CR directly followed by \\u000a is a line break of the file (one
    for count_lines), so the masked text keeps it as one and every later line keeps its number; the escape's line
    feed is written as a space, as every escaped line terminator is (README: every finding keeps its line)"""
    masked = mask_source(code, "java")
    assert len(masked) == len(code)
    assert masked.count("\n") == code.count("\n") + code.count("\r")
    assert masked.index("class X") == code.index("class X")
    if code.startswith("int a;"):
        assert masked == "int a;\n int b;     \nclass X {}\n"


def test_the_translation_runs_once():
    """\\u005c gives a backslash, which the language does not read as the start of another escape: the translation
    runs exactly once"""
    translated = _java_translated('String s = "\\u005cu0041";\n')
    assert translated.startswith('String s = "\\u0041";')


@pytest.mark.parametrize("code", ["class C {}\n", "// \\u000a import a.B;\r\nclass C {}\r\n",
                                  'String s = "\\u0041\\u0042"; // x \\u000d y\nint \\u0062 = 1;\n',
                                  "\\u0069mport a.B;", "x \\u000a\\u000a y\n"])
def test_the_text_the_readers_slice_and_the_masked_text_agree_at_every_offset(code):
    """Ruling 6 (A): the readers that slice the source at masked offsets slice readers_text(code, language), which has the
    length and the physical line breaks of the masked text, and agrees with it wherever the masked text is code"""
    translated, masked = _java_translated(code), mask_source(code, "java")
    assert len(translated) == len(masked) == len(code)
    breaks = [i for i, ch in enumerate(code) if ch in "\r\n"]
    assert [i for i, ch in enumerate(masked) if ch in "\r\n"] == breaks
    assert [i for i, ch in enumerate(translated) if ch in "\r\n"] == breaks
    assert all(m == t for m, t in zip(masked, translated) if not m.isspace())


@pytest.mark.parametrize("language", ["kotlin", "csharp", "go", "rust", "swift", "cpp", "php", "javascript", "r"])
def test_a_language_without_a_translation_gives_its_readers_the_source(language):
    """The readers ask masking_translation for the text the language lexes (the lead's answer of 2026-12-12: no
    reader names a language); a language with no rule of translation gets the source itself"""
    from headrace.masking_translation import readers_text
    code = "// c \\u000a x\n"
    assert readers_text(code, language) is code


def test_every_language_with_a_translation_has_a_lexicon():
    from headrace.masking_translation import _BEFORE_LEXING
    from headrace.source_masking import _LEXICONS
    assert set(_BEFORE_LEXING) <= set(_LEXICONS)


def test_kotlin_translates_nothing():
    """Kotlin has no translation before lexing: \\u000a in a comment stays text of the comment"""
    assert "import" not in mask_source("// c \\u000a import a.B\n", "kotlin")
