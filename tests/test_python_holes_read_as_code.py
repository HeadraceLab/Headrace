"""Python's f-string and t-string fields are read as code by every reader of its masked text (ledger rows N-54 and
N-194; design K13, line L1; the designer's answer 7 of 2026-12-19, "Confirm (a)", with his condition: "the f-string
lexer should be pinned to one version's grammar for all interpreters, and the two cases of :110 (the same forbidden
import and the same dangerous call on its own line and inside a hole, with identical verdicts) should hold").

- The designer's test: a dangerous call and a custom pattern (`zork\\(`, the case of his :113), on a line of their own
  and inside a field of every form (single, nested, multi-line, `=`, `!r`, a format specification with a field of its
  own, a t-string), give identical verdicts; the body fingerprints of two functions that differ only in a field differ.
- The import half is absent, and a test here holds why (the lead's Addendum of 2026-12-22, Q1 ruled (c); confirmed by
  the designer): no import statement can stand in a field. The row
  "an import in a hole" of tests/conformance/lexical_forms_python.py names that test, so the absence is explained
  where the audit starts.
- N-194: the body hash reads where a string ends as the masker does, a quote of the f-string's own kind in a field
  included (Python 3.12 and later).
- Where a string ends is asked of the one lexer by the body hash too, never of a pattern of its own over the masked
  text (the look at the line, k13l1-2): the string after an f-string's field (Python's implicit concatenation), the
  text of an f-string over several lines, and the braces, the conversion and the colon of a field, which are the
  string's syntax and no dict's.
- A cut names the file it is of (k13l1-6), on the interpreter of the matrix that parses what Python 3.14 refuses too.
- The pre-screen of Python parsing reads the strings as the one lexer does: the import lines of a triple-quoted string
  after an f-string's field are text (ruling 5 (a)), and import lines on their own still count.
- No row of N-54 or N-194 is left a known exception in the Python family's conformance files (his condition of
  2026-12-22: the known-exception frames "leave with" the family's change).
"""
import ast
import re
import sys

import pytest

from conformance import lexical_forms
from headrace import Headrace, prescreen
from headrace.checkers.patterns import ForbiddenPatternChecker
from headrace.content_hash import function_hashes, normalised_tokens
from headrace.result_notes import check_in_hand
from headrace.source_decoding import masked_code

RULES = ("forbidden_patterns:\n  dangerous_calls: true\n  custom:\n    - id: zork\n      regex: 'zork\\('\n"
         "test_presence:\n  enabled: false\n")
NEW_GRAMMAR = sys.version_info >= (3, 12)
T_STRINGS = sys.version_info >= (3, 14)


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = \"p\"\n", encoding="utf-8")
    return Headrace(str(root))


def _verdict(guard, code):
    """What a check says of code, without the line numbers: the findings (kind and message), the score, the go-ahead"""
    result = guard.check_new_code("src/p/m.py", code)
    return sorted((v.type, v.message) for v in result.violations), result.risk_score, result.go_ahead


# Each form of a field around CALL, the code inside it; the forms Python reads on every interpreter of the matrix,
# and those of the newer grammars only where the running interpreter parses them (a file that does not parse is a
# parse_error, whatever its fields hold)
FORMS = {
    "single": 'f"{CALL}"',
    "nested": "f\"{f'{CALL}'}\"",
    "multi-line": 'f"""\n{\n    CALL\n}\n"""',
    "=": 'f"{CALL=}"',
    "!r": 'f"{CALL!r}"',
    "a format specification with a field": 'f"{c:{CALL}}"',
}
if NEW_GRAMMAR:
    FORMS["the f-string's own quote in the field"] = 'f"{CALL + d["k"]}"'
if T_STRINGS:
    FORMS["t-string"] = 't"{CALL}"'


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("call,kind", [("zork(c)", "pattern"), ("eval(c)", "pattern")])
def test_the_same_call_on_its_own_line_and_in_a_field_has_one_verdict(guard, form, call, kind):
    alone = _verdict(guard, f"def g(c, d):\n    return {call}\n")
    inside = _verdict(guard, f"def g(c, d):\n    return {FORMS[form].replace('CALL', call)}\n")
    assert any(found == kind for found, _ in alone[0]), alone
    assert inside == alone


def test_the_custom_pattern_finds_nothing_in_the_text_around_a_field(guard):
    """The twin: the same words in the text of the f-string are text"""
    alone = _verdict(guard, 'def g(c):\n    return f"zork(c) {c}"\n')
    assert not any(found == "pattern" for found, _ in alone[0]), alone


def test_two_bodies_that_differ_only_in_a_field_have_two_fingerprints():
    first, second = ('def g(q):\n    w(f"xx {%s} yy")\n    return q\n' % code for code in ("q.aa(1)", "q.aa(1, 2)"))
    assert normalised_tokens(first, "python", "g") != normalised_tokens(second, "python", "g")


def test_two_bodies_that_differ_only_in_the_text_around_a_field_have_one_fingerprint():
    first, second = ('def g(q):\n    w(f"%s {q.aa(1)} yy")\n    return q\n' % text for text in ("xx", "other words"))
    assert normalised_tokens(first, "python", "g") == normalised_tokens(second, "python", "g")


def test_the_body_hash_ends_a_string_where_the_masker_does():
    """N-194: an f-string holding a quote of its own kind in a field (Python 3.12 and later) is one string to the body
    hash, as to the masker: the inner string is a string of the field, and the text after it is not taken for one"""
    tokens = normalised_tokens('def g(d):\n    x = f"{d["k"]}"\n    return x\n', "python", "g")
    assert 'S"]}"' not in tokens and 'S"k"' in tokens and "]" in tokens, tokens
    masked = masked_code('x = f"{d["k"]} zz"\n', "python")
    assert "d[" in masked and "zz" not in masked and "k" not in masked


# ---------- the body hash asks the one lexer where a string ends (the look, k13l1-2) ----------

def _tokens(body, parameters="a"):
    return normalised_tokens(f"def g({parameters}):\n{body}", "python", "g")


AFTER_A_FIELD = "    msg = (f\"x {a} \"\n%s\"tail\")\n    return msg\n"


def test_the_spacing_between_two_joined_strings_is_no_part_of_the_body():
    """Two bodies alike but for the indentation of the second string of an implicit concatenation after a field: the
    closing quote of the first and the opening quote of the second are not one string, so the blanks between them are
    spacing, which the hash leaves out (content_hash's docstring)"""
    assert _tokens(AFTER_A_FIELD % (" " * 11)) == _tokens(AFTER_A_FIELD % (" " * 8))
    assert _tokens(AFTER_A_FIELD % "") == _tokens('    msg = (f"x {a} " "tail")\n    return msg\n')


def test_a_string_joined_after_a_field_keeps_its_own_text():
    """The twin: a short string after a field stays as written, so two bodies that differ in it differ, and two that
    do not are one"""
    less, more = (_tokens(f'    w(f"{{a}}" "{sign}")\n    return a\n') for sign in ("<=", ">="))
    assert 'S"<="' in less and 'S">="' in more and less != more
    assert less == _tokens('    w(f"{a}" "<=")\n    return a\n')


def test_the_text_of_an_f_string_over_lines_is_compared_by_its_content():
    """CONFIG.md, section 5: "a string that spans lines is compared by its content", the text around the fields of an
    f-string included; the code of its fields is code"""
    query = '    q = f"""\n%s\nWHERE id = {%s} AND ok\n"""\n    return q\n'
    first = _tokens(query % ("SELECT a FROM t", "a"))
    assert first != _tokens(query % ("SELECT b FROM u", "a"))
    assert first != _tokens((query % ("SELECT a FROM t", "a")).replace("AND ok", "AND no"))
    assert first == _tokens(query % ("SELECT a FROM t", "b"), "b")
    assert first != _tokens(query % ("SELECT a FROM t", "a.id"))


def test_the_prefix_of_an_f_string_over_lines_is_part_of_its_content():
    """k13l1b-3: a string that spans lines is compared by its content, its prefix with it, whether it has a field or not:
    in rf a backslash is a backslash, and a t-string is no str. On one line no string's prefix counts"""
    over_lines = '    q = %s"""\\n\n{a}\n"""\n    return q\n'
    found = [_tokens(over_lines % prefix) for prefix in ("f", "rf", "t")]
    assert found[0] != found[1] and found[0] != found[2] and found[1] != found[2]
    assert found[0] == _tokens((over_lines % "f").replace("{a}", "{b}"), "b")
    one_line = '    q = %s"some text {a}"\n    return q\n'
    assert _tokens(one_line % "f") == _tokens(one_line % "rf")


@pytest.mark.parametrize("field", ["{%s:>30}", "{%s!r}", "{%s!r:>{w}}", "{%s}"])
@pytest.mark.parametrize("name", ["count", "f", "r"])
def test_a_field_s_own_syntax_is_no_name_and_no_key_of_the_body(field, name):
    """Two bodies that differ only in the name of a local are one, whatever stands around it in a field: the { of a
    field opens no dict (whose key would stay as written before a colon), and the f of the prefix and the r of a
    conversion are no names (which would shift the numbers of the locals)"""
    body = '    w = 3\n    x = f"total ' + field + '"\n    return x, %s\n'
    assert _tokens(body % ("total", "total"), "total") == _tokens(body % (name, name), name)


def test_a_dict_in_a_field_keeps_its_keys_and_two_conversions_differ():
    """The twins: a dict's key before a colon stays as written inside a field, and !r is not !s"""
    first, second = (_tokens(f'    return f"xx {{ {{{key}: 1}} }}"\n', "aa, bb") for key in ("aa", "bb"))
    assert "aa" in first and "bb" in second and first != second
    assert _tokens('    return f"xx {a!r}"\n') != _tokens('    return f"xx {a!s}"\n')


def test_the_pieces_of_a_string_stand_where_the_lines_do_whatever_ends_them():
    """The records of functions below other lines, one inside the other with a docstring, are the same whether the
    lines end in \\n, \\r\\n or a lone \\r: a string's place is found in the text of its own function"""
    code = ('x = """one\ntwo"""\n\n\ndef outer(a, b):\n    """Say it.\n\n    Twice."""\n    y = f"xx {a:>4} " "id"\n'
            '    def inner(c):\n        """Again."""\n        z = f"""p\n{c!r} q"""\n        w(z, "<=", c + 1)\n'
            '        return z, "ok", [c, c + 1]\n    return inner(b), y, "<="\n')
    ranges = [("outer", 5, 12), ("inner", 10, 6)]
    docstrings = [(6, 4, 8, 13), (11, 8, 11, 20)]
    assert code.split("\n")[4].startswith("def outer") and code.split("\n")[9].strip().startswith("def inner")
    found = [function_hashes(code.replace("\n", end), "python", ranges, docstrings) for end in ("\n", "\r\n", "\r")]
    assert [record[0] for record in found[0].records] == ["outer", "inner"]
    assert found[1].records == found[0].records and found[2].records == found[0].records
    other = function_hashes(code.replace('" "id"', '" "no"'), "python", ranges, docstrings).records
    assert other[0] != found[0].records[0] and other[1] == found[0].records[1]


def test_code_the_lexer_cannot_lex_is_hashed_with_the_text_of_its_strings_as_code():
    """What the cut says (python_syntax.ROADS): no string is read in such code, by the lexer or by the hash"""
    tokens = _tokens('    s = f"{a:{a:{a:{a}}}}"\n    return "run"\n')
    assert "return" in tokens and not any(token.startswith("S") for token in tokens), tokens


# ---------- a cut names its file (the look, k13l1-6 and the check's x2) ----------

def test_the_custom_patterns_name_the_file_whose_code_the_lexer_cannot_lex():
    """Two files that fail alike give two sentences, each naming its file"""
    checker = ForbiddenPatternChecker({"custom": [{"id": "zork", "regex": "zork\\("}]})
    with check_in_hand() as collector:
        for path in ("src/a.py", "src/b.py"):
            checker.check('s = f"{x:{y:{z:{w}}}}"\n', "python", file_path=path, project_map={"files": []})
    assert [cut.file for cut in collector.cuts()] == ["src/a.py", "src/b.py"]
    assert [note.split(":")[0] for note in collector.notes()] == ["src/a.py", "src/b.py"]


@pytest.mark.skipif(sys.version_info[:2] != (3, 12), reason="only Python 3.12 of the matrix parses a line break in "
                                                            "the format specification of a one-line f-string")
def test_code_of_an_older_grammar_than_the_pinned_one_is_read_unmasked_and_named(guard):
    """CONFIG.md, section 11: a form Python 3.14 refuses and the running interpreter accepts"""
    code = 's = f"{x:\n}"\n'
    ast.parse(code)
    result = guard.check_new_code("src/p/m.py", code)
    named = [note for note in result.skipped_checks if "Python 3.14's grammar" in note]
    assert len(named) == 1 and named[0].startswith("src/p/m.py: "), result.skipped_checks


# ---------- the import half: absent, and why ----------

def test_no_import_statement_can_stand_in_a_field():
    """Why the designer's pair of a forbidden import has no Python form (the lead's Addendum of 2026-12-22, Q1 ruled
    (c); confirmed by the designer: "a test that holds why a case is absent is the equivalent of a
    test for the case, and Python's f-string fields cannot hold an import statement", by analogy with
    Kotlin): a field holds an expression, and an import is a statement, so the file does not parse, on its own line
    beside it parsing; while the code of a field is read as code, so an import there would be read if it could stand.
    The row "an import in a hole" of the Python family's conformance file names this test
    ("keep them next to the conformance entry so the absence is explained where the audit starts")"""
    ast.parse("import os\n")
    # Python 3.11 refuses the field over lines too, but its parser fails while it writes the SyntaxError's own message
    # ("SystemError: Negative size passed to PyUnicode_New"): refused there means either
    refused = (SyntaxError, SystemError) if sys.version_info[:2] == (3, 11) else SyntaxError
    for field in ('s = f"{import os}"\n', 's = f"""{\nimport os\n}"""\n'):
        with pytest.raises(refused):
            ast.parse(field)
    assert "import os" in masked_code('s = f"""{\nimport os\n}"""\n', "python")


# ---------- the pre-screen reads the strings as the one lexer does ----------

LONG_IMPORT = "import " + ".".join(["a"] * 300) + "\n"


def test_import_lines_in_a_string_after_a_field_are_text_to_the_pre_screen():
    assert not prescreen._has_long_import('x = f"{y}"\ns = """\n' + LONG_IMPORT + '"""\n')
    assert not prescreen._has_long_import('x = f"""{y}\n' + LONG_IMPORT + '"""\n')


def test_an_import_line_after_a_field_still_counts():
    """The twin: the same import line on its own, after the same field, is an import statement"""
    assert prescreen._has_long_import('x = f"{y}"\ns = """\n"""\n' + LONG_IMPORT)
    assert prescreen._has_long_import('x = f"""{y}"""\n' + LONG_IMPORT)


# Files that parse, each with a finding after a string that holds a long import line as text
FINDING = "\n\ndef go(c):\n    return eval(c)\n"
TOO_COMPLEX = "code too complex"
NO_LONGER_REFUSED = [
    ("a string after an f-string's field", 'y = 1\nx = f"{y}"\ns = """\n' + LONG_IMPORT + '"""\n'),
    ("a string after a keyword that ends in f", 's = 1 if"""\n{\n' + LONG_IMPORT + '}\n"""else 2\n'),
    ("a string after a number and a keyword", 's = 1if"""\n{\n' + LONG_IMPORT + '}\n"""else 2\n'),
    ("a string after a name that ends in t and a sign", 'x = dict(fmt="{a}")\ns = """\n' + LONG_IMPORT + '"""\n'),
    ("an f-string with doubled braces and no field", 's = f"""{{\n' + LONG_IMPORT + '}}"""\n'),
]


def _seen(guard, code):
    """What a person sees of the file's check: its parse errors' messages, and its findings of the call of eval"""
    found = guard.check_new_code("m.py", code).violations
    return ([v.message for v in found if v.type == "parse_error"],
            [v.type for v in found if v.type != "parse_error" and "eval" in v.message])


@pytest.mark.filterwarnings("ignore::SyntaxWarning", "ignore::DeprecationWarning")  # the parser's, on 1if
@pytest.mark.parametrize("what,source", NO_LONGER_REFUSED, ids=[row[0] for row in NO_LONGER_REFUSED])
def test_a_file_whose_long_import_line_is_text_is_checked_and_its_finding_seen(guard, what, source):
    """k13l1g-1 and -x1: the pre-screen's lexer of before stopped at any quote with an f or a t among the two characters
    before it and a { in its text, and the file was refused as code too complex; its findings are seen now"""
    ast.parse(source + FINDING)
    assert _seen(guard, source + FINDING) == ([], ["pattern"])


@pytest.mark.filterwarnings("ignore::SyntaxWarning", "ignore::DeprecationWarning")
@pytest.mark.parametrize("what,source", NO_LONGER_REFUSED, ids=[row[0] for row in NO_LONGER_REFUSED])
def test_the_same_file_with_the_import_line_as_a_statement_is_refused(guard, what, source):
    """The twin"""
    errors, others = _seen(guard, source + LONG_IMPORT + FINDING)
    assert len(errors) == 1 and TOO_COMPLEX in errors[0] and others == [], (errors, others)


@pytest.mark.parametrize("word,too_complex", [("1e+5e5f", False), ("xf", False), ("1f", True)])
def test_the_word_before_a_quote_decides_a_refusal_s_words_in_a_file_that_does_not_parse(guard, word, too_complex):
    """k13l1f-x1, k13l1g-5 and -7: no file that parses holds any of these forms, but the pre-screen reads the strings
    before the parse. After the names e5f (1e+5e5f) and xf the string is plain and its import line text, so the file
    gets its syntax error; after the number 1 (1f) the string is an f-string and the line the code of its field, so the
    file is code too complex. The file passes in neither case"""
    errors, others = _seen(guard, f's = {word}"""\n{{\n{LONG_IMPORT}}}\n"""\n' + FINDING)
    assert len(errors) == 1 and others == [], (errors, others)
    assert (TOO_COMPLEX in errors[0]) is too_complex and ("): invalid " in errors[0]) is not too_complex, errors


def test_after_what_the_lexer_cannot_lex_every_import_line_counts():
    """Ruling 5: a fallback that only reads more (the pre-screen counts the import lines in strings past a string
    left open) says no cut; the verdict is the stricter one"""
    assert prescreen._has_long_import('x = "\ns = """\n' + LONG_IMPORT + '"""\n')


# ---------- the known exceptions of N-54 and N-194 leave with the change ----------

def test_no_row_of_n54_or_n194_is_left_a_known_exception():
    rows = list(lexical_forms.family_module("python").ROWS)
    from conformance import recognized_forms  # noqa: F401  (the frame first: its family files are read through it)
    from conformance import recognized_forms_python
    rows += list(recognized_forms_python.ROWS)
    left = [row.name for row in rows if "known exception" in row.note and re.search(r"\bN-(?:54|194)\b", row.note)]
    assert left == []
