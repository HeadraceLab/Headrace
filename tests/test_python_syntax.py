"""The one lexer of Python's strings, f-strings, t-strings and their fields (design K13, line L1; ledger rows N-54 and
N-194; the lead's rulings 2, 3 and 5 of 2026-12-22), asked by every reader of Python's masked text.

- The pin (ruling 3): the same table on every interpreter of the matrix (PIN, read through the product's roads,
  source_decoding.masked_code and python_syntax.mask_python), and an oracle against the standard library's
  tokenize that runs only where the interpreter is Python 3.14, the pinned grammar (tokenize ONLY: nothing here
  parses, compiles or executes a nested input).
- Ruling 5's three conditions, each a test: the lexer recurses on nothing the input can deepen (the nesting of
  strings and fields is a stack of its own, its depth the row "python string nesting" of budgets.TABLE, whose cut is
  said); its work is linear in the length of the code (tests/_timing.assert_linear on the count of its steps); and it
  raises on no input: what it cannot lex is the not_as_language cut, named in the result by the road that read it.
"""
import io
import random
import sys
import tokenize
from pathlib import Path

import pytest

from _timing import THIS_PROCESS, assert_linear, work
from headrace import budgets
from headrace.checkers.patterns import mask_python
from headrace.result_notes import check_in_hand
from headrace.source_decoding import masked_code

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
ROW = "python string nesting"
ON_THE_PINNED = sys.version_info[:2] == (3, 14)
needs_the_pinned = pytest.mark.skipif(not ON_THE_PINNED, reason="the oracle runs only where the interpreter is "
                                                                 "Python 3.14, the pinned grammar (ruling 3)")

# (what, source, kept: what the masked text holds as code, hidden: what it blanks), one table for every interpreter;
# each written in both directions where the form has two (the code of a field kept, the text around it blank)
PIN = [
    ("the code of an f-string's field", 's = f"xx {run(c)} yy"\n', ["run(c)", "{", "}"], ["xx", "yy"]),
    ("the code of a t-string's field", 's = t"xx {run(c)} yy"\n', ["run(c)"], ["xx", "yy"]),
    ("a field of an f-string nested in a field", "s = f\"xx {f'aa {run(c)} bb'} yy\"\n", ["run(c)"],
     ["xx", "yy", "aa", "bb"]),
    ("a string of the f-string's own quote in a field (N-194)", 's = f"xx {d["kk"] + run(c)} yy"\n',
     ["d[", "run(c)"], ["kk", "xx", "yy"]),
    ("a field across lines in a one-line f-string", 's = f"xx {run(\n    c)} yy"\n', ["run(", "c)"], ["xx", "yy"]),
    ("a field across lines in a triple-quoted f-string", 's = f"""xx\n{run(c)}\nyy"""\n', ["run(c)"], ["xx", "yy"]),
    ("the = of a field", 's = f"xx {run(c)=} yy"\n', ["run(c)="], ["xx", "yy"]),
    ("a conversion", 's = f"xx {run(c)!r} yy"\n', ["run(c)!r"], ["xx", "yy"]),
    ("a format specification with a field of its own", 's = f"xx {run(c):zz>{width(w)}} yy"\n',
     ["run(c):", "width(w)"], ["zz", "xx", "yy"]),
    ("an fr string", 's = fr"xx\\d {run(c)} yy"\n', ["fr\"", "run(c)"], ["xx", "yy"]),
    ("an rF string", 's = rF"""xx {run(c)} yy"""\n', ["rF\"", "run(c)"], ["xx", "yy"]),
    ("a tr string", 's = tr"xx {run(c)} yy"\n', ["tr\"", "run(c)"], ["xx", "yy"]),
    ("an RT string", "s = RT'xx {run(c)} yy'\n", ["RT'", "run(c)"], ["xx", "yy"]),
    ("an F string", 's = F"xx {run(c)} yy"\n', ["F\"", "run(c)"], ["xx", "yy"]),
    ("a raw f-string", 's = rf"xx\\d {run(c)} yy"\n', ["rf\"", "run(c)"], ["xx", "yy"]),
    ("doubled braces are text", 's = f"xx {{run(c)}} yy"\n', ['f"'], ["run", "xx"]),
    ("a named escape is text", 's = f"xx \\N{BULLET} {run(c)}"\n', ["run(c)"], ["BULLET", "xx"]),
    ("a raw f-string's \\N is text before a field", 's = rf"xx \\N{run(c)}"\n', ["run(c)"], ["xx"]),
    ("a comment in a field", 's = f"""xx {run(c) # zz\n} yy"""\n', ["run(c)"], ["zz", "xx", "yy"]),
    ("a string in a field", 's = f"xx {run("zz")} yy"\n', ["run("], ["zz", "xx"]),
    ("a name beyond ASCII in a field", 's = f"{\u00e4rende(c)}"\n', ["\u00e4rende(c)"], []),
    ("a doubled brace after a field of a format specification is text (k13l1b-x3)",
     's = f"{run(c):{width(w)}{{zz}}}"\n', ["run(c)", "width(w)"], ["zz"]),
    ("so is one further on, after two such fields", 's = f"{run(c):{w}>{v}yy{{zz}}} xx {go(d)}"\n', ["go(d)"],
     ["zz", "yy", "xx"]),
    ("a doubled brace before any field of a format specification opens one", 's = f"{c:yy{{run(d)}}}"\n', ["run(d)"],
     ["yy"]),
    ("a comment", "x = 1  # run(c)\n", ["x = 1"], ["run"]),
    ("a string", 's = "run(c)" + go(d)\n', ["go(d)"], ["run"]),
    ("a byte string keeps its prefix", 's = rb"run(c)"\n', ['rb"'], ["run"]),
    ("an escaped quote does not end a string", 's = "a\\" run(c)" + go(d)\n', ["go(d)"], ["run"]),
    ("a triple-quoted string holding quotes", 's = """a "run(c)" b""" + go(d)\n', ["go(d)"], ["run"]),
    ("a word ending in f before a quote is a name, the string plain", 's = xf"{run(c)}"\n', ["xf"], ["run"]),
    ("a t before a quote after a name is no prefix", 's = at"{run(c)}"\n', ["at"], ["run"]),
]


# What stands directly before a prefix's letters, or a quote (choice D1 of the line: where the word that a prefix is
# ends): (what, source, whether the string is an f-string or a t-string, so that run(c) is code). The oracle below is
# the rule: where it differs, the lexer follows it
BEFORE_A_QUOTE = [
    ("a name ending in f", 's = xf"{run(c)}"\n', False),
    ("a name ending in _f", 's = x_f"{run(c)}"\n', False),
    ("a name ending in 1f", 's = x1f"{run(c)}"\n', False),
    ("a name beyond ASCII ending in rf", 's = \u00e4rf"{run(c)}"\n', False),
    ("a name with a middle dot ending in f", 's = a\u00b7f"{run(c)}"\n', False),
    ("ff is a name", 's = ff"{run(c)}"\n', False),
    ("rbr is a name", 's = rbr"{run(c)}"\n', False),
    ("the f is a digit of a number", 's = 0xf"{run(c)}"\n', False),
    ("a number", 's = 1"{run(c)}"\n', False),
    ("a number with an underscore", 's = 1_0"{run(c)}"\n', False),
    ("a number, then f", 's = 1f"{run(c)}"\n', True),
    ("a number, then rf", 's = 1_0rf"{run(c)}"\n', True),
    ("a number that ends in a dot, then f", 's = 1.f"{run(c)}"\n', True),
    ("a number with an exponent, then f", 's = 1.e5f"{run(c)}"\n', True),
    ("an imaginary number, then f", 's = 1jf"{run(c)}"\n', True),
    ("a hexadecimal number, then rf", 's = 0xabrf"{run(c)}"\n', True),
    ("a number, then a name ending in f", 's = 1if"{run(c)}"else 2\n', False),
    ("a number with a signed exponent, then f", 's = 1e-5f"{run(c)}"\n', True),
    ("a signed exponent, then a name like another number's end", 's = 1e+5e5f"{run(c)}"\n', False),
    ("a signed exponent, then an attribute named like an exponent", 's = 1e+5.e5f"{run(c)}"\n', False),
    ("a signed exponent of 0, then a name like a binary number's end", 's = 1e+0b1f"{run(c)}"\n', False),
    ("an attribute named like an exponent", 's = x1.e5f"{run(c)}"\n', False),
    ("a dot, then f", 's = x.f"{run(c)}"\n', True),
    ("a dot, then rt", 's = x.rt"{run(c)}"\n', True),
    ("three dots, then f", 's = ...f"{run(c)}"\n', True),
    ("a closing round bracket, then f", 's = (x)f"{run(c)}"\n', True),
    ("a closing square bracket, then f", 's = x[0]f"{run(c)}"\n', True),
    ("a closing brace, then f", 's = {}f"{run(c)}"\n', True),
    ("a string, then f", 's = "a"f"{run(c)}"\n', True),
    ("an operator, then f", 's = -f"{run(c)}"\n', True),
    ("an exponent with a minus, then a name", 's = 1e-5e5f"{run(c)}"\n', False),
    ("an exponent with a capital E, then a name", 's = 1E+5e5f"{run(c)}"\n', False),
    ("a plus after a hexadecimal number that ends in e", 's = 0xe+5e5f"{run(c)}"\n', True),
    ("a plus after a name that ends in e", 's = xe+5e5f"{run(c)}"\n', True),
    ("a number with a leading zero, which only the parser refuses", 's = 01f"{run(c)}"\n', True),
]
# The letters of two prefixes that do not go together: Python 3.14's tokenizer refuses the word itself, so no file that
# holds one parses. (A number right before a string, as in the rows above, is read by tokenize, and yet no file that
# holds one parses: the tokenizer as the parser runs it refuses 1f"..." as an invalid decimal literal, and no expression
# of the grammar holds 1"..." either.)
REFUSED_WORDS = ["bf", "fb", "ft", "tf", "uf", "ub", "ur", "tb", "rfb"]
REFUSED_BEFORE_A_QUOTE = [f's = {word}"{{run(c)}}"\n' for word in REFUSED_WORDS]


def _masked_both(source):
    """The masked text of source by the two roads that read Python's masked text: masked_code (the checks that read
    masked code) and mask_python (the custom patterns), which must agree"""
    return masked_code(source, "python"), "".join(mask_python(source))


@pytest.mark.parametrize("what,source,kept,hidden", PIN, ids=[row[0] for row in PIN])
def test_the_pinned_table_reads_the_same_on_every_interpreter(what, source, kept, hidden):
    by_code, by_lines = _masked_both(source)
    assert len(by_code) == len(source) and by_code.count("\n") == source.count("\n")
    assert by_lines == by_code, (by_lines, by_code)
    assert [piece for piece in kept if piece not in by_code] == [], by_code
    assert [piece for piece in hidden if piece in by_code] == [], by_code


@pytest.mark.parametrize("what,source,formatted", BEFORE_A_QUOTE, ids=[row[0] for row in BEFORE_A_QUOTE])
def test_a_prefix_is_a_whole_word_before_its_quote(what, source, formatted):
    assert ("run(c)" in masked_code(source, "python")) is formatted


@pytest.mark.parametrize("word,formatted", [("0b12f", True), ("0or", False), ("bf", False)])
def test_what_the_tokenizer_refuses_before_a_quote_is_read_by_the_same_rule(word, formatted):
    """k13l1g-6: a number ends where its digits do, refused or not; a word that is no prefix leaves the string plain"""
    assert ("run(c)" in masked_code(f's = {word}"{{run(c)}}"\n', "python")) is formatted


def test_the_custom_patterns_reader_stands_beside_the_lexer_and_in_no_masking_module():
    """k13l1-1: mask_python is a view of the lexer's reading, so it lives with it; source_masking, which imports
    nothing of the engine, holds it no more, and checkers.patterns gives it as before"""
    from headrace import python_syntax, source_masking
    from headrace.checkers import patterns
    assert patterns.mask_python is python_syntax.mask_python and mask_python.__module__ == python_syntax.__name__
    assert not hasattr(source_masking, "mask_python")


def test_a_lone_cr_and_a_crlf_stay_where_they_are():
    """Offsets and line breaks are kept: masked_code gives the code's own line breaks (the body hash slices the
    original lines at the masked text's columns), mask_python ends every line in \\n as the interpreter numbers them"""
    source = 'a = "x\\\r\ny"  # c\rb = f"{run(c)} zz"\r\n'
    by_code = masked_code(source, "python")
    assert len(by_code) == len(source)
    assert [i for i, ch in enumerate(source) if ch in "\r\n"] == [i for i, ch in enumerate(by_code) if ch in "\r\n"]
    assert "run(c)" in by_code and "zz" not in by_code and "# c" not in by_code
    assert [line[-1] for line in mask_python(source)] == ["\n", "\n", "\n"]


# ---------- the oracle: only on the pinned interpreter, by tokenize alone ----------

_CODE_TOKENS = {"NAME", "NUMBER", "OP", "FSTRING_START", "FSTRING_END", "TSTRING_START", "TSTRING_END"}


def _tokenize_code(source):
    """The offsets tokenize reads as code: every character of a name, number, operator and the opening and closing of
    an f-string or t-string, and the prefix and quotes of a string (its text is not code)"""
    starts = [0]
    for line in source.split("\n")[:-1]:
        starts.append(starts[-1] + len(line) + 1)

    def offset(row, column):
        return starts[row - 1] + column

    code = set()
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        name = tokenize.tok_name[token.type]
        if name not in _CODE_TOKENS and name != "STRING":
            continue  # a comment, the text of an f-string, a line end, an indent, the end
        begin, end = offset(*token.start), offset(*token.end)
        if name in _CODE_TOKENS:
            code.update(range(begin, end))
        else:
            text = token.string
            prefix = len(text) - len(text.lstrip("rRbBuUfFtT"))
            quote = 3 if text[prefix:prefix + 3] in ('"""', "'''") else 1
            code.update(range(begin, begin + prefix + quote))
            code.update(range(end - quote, end))
    return code


def _lexer_code(source):
    masked = masked_code(source, "python")
    assert len(masked) == len(source)
    return {i for i, ch in enumerate(masked) if not ch.isspace()}


def _agree(source):
    """The masked text holds as code what tokenize reads as code, and nothing more but a backslash that joins lines"""
    expected, found = _tokenize_code(source), _lexer_code(source)
    missing = sorted(expected - found)[:5]
    extra = [i for i in sorted(found - expected) if not (source[i] == "\\" and source[i + 1:i + 2] in ("\n", "\r"))]
    return missing, extra[:5]


@needs_the_pinned
@pytest.mark.parametrize("what,source,kept,hidden", PIN, ids=[row[0] for row in PIN])
def test_the_oracle_agrees_on_the_pinned_table(what, source, kept, hidden):
    assert _agree(source) == ([], [])


@needs_the_pinned
@pytest.mark.parametrize("what,source,formatted", BEFORE_A_QUOTE, ids=[row[0] for row in BEFORE_A_QUOTE])
def test_the_oracle_agrees_on_what_stands_before_a_quote(what, source, formatted):
    assert _agree(source) == ([], [])


@needs_the_pinned
@pytest.mark.parametrize("source", ['s = 0b12f"{run(c)}"\n', 's = 0or"{run(c)}"\n'])
def test_the_oracle_refuses_a_number_that_is_none(source):
    with pytest.raises((tokenize.TokenError, SyntaxError)):
        _tokenize_code(source)


@needs_the_pinned
@pytest.mark.parametrize("source", REFUSED_BEFORE_A_QUOTE)
def test_the_oracle_refuses_two_prefixes_that_do_not_go_together(source):
    with pytest.raises((tokenize.TokenError, SyntaxError)):
        _tokenize_code(source)


@needs_the_pinned
def test_the_oracle_agrees_on_every_source_of_the_package():
    disagree = {}
    for path in sorted(SRC.rglob("*.py")):
        missing, extra = _agree(path.read_text(encoding="utf-8"))
        if missing or extra:
            disagree[path.relative_to(SRC).as_posix()] = (missing, extra)
    assert disagree == {}


@needs_the_pinned
def test_the_row_is_the_nesting_python_s_own_tokenizer_reads():
    """The number of the row "python string nesting" is the limit of Python 3.14's own tokenizer, by tokenize alone:
    the row's count of nested f-strings still tokenizes, one more does not (the lead's ruling on item 5)"""
    def nested(count):
        return 'f"{' * count + "1" + '}"' * count + "\n"

    def tokenizes(source):
        try:
            list(tokenize.generate_tokens(io.StringIO(source).readline))
            return True
        except (tokenize.TokenError, SyntaxError):
            return False

    deepest = budgets.limit(ROW)
    assert tokenizes(nested(deepest)) and not tokenizes(nested(deepest + 1)), deepest


# ---------- ruling 5, condition 1: no recursion on anything the input can deepen ----------

def _nested(count, inner="run(c)"):
    return "s = " + 'f"a{' * count + inner + '}b"' * count + "\n"


def _within_a_low_recursion_limit(function, *args):
    """function(*args) with the interpreter's recursion limit a few dozen frames above where it is called"""
    depth = len([None for _ in _frames()])
    was = sys.getrecursionlimit()
    sys.setrecursionlimit(depth + 60)
    try:
        return function(*args)
    finally:
        sys.setrecursionlimit(was)


def _frames():
    frame = sys._getframe(1)
    while frame is not None:
        yield frame
        frame = frame.f_back


def test_nesting_to_the_row_is_read_with_no_recursion():
    """149 f-strings nested, one in the field of the next, read within sixty frames of the stack: the innermost
    field's code is kept and the text of every string blank"""
    source = _nested(budgets.limit(ROW))
    masked = _within_a_low_recursion_limit(masked_code, source, "python")
    assert "run(c)" in masked and "a" not in masked.replace("s = ", "") and "b" not in masked


def test_deep_brackets_in_a_field_are_read_with_no_recursion():
    source = 's = f"xx {' + "(" * 5000 + "run(c)" + ")" * 5000 + '} yy"\n'
    masked = _within_a_low_recursion_limit(masked_code, source, "python")
    assert "run(c)" in masked and "xx" not in masked and "yy" not in masked


def test_nesting_far_past_the_row_stops_at_the_row_with_no_recursion():
    from headrace.python_syntax import lex
    lexed = _within_a_low_recursion_limit(lex, _nested(20000))
    assert lexed.failure is not None and lexed.failure.kind == "nesting" and lexed.failure.line == 1


def test_the_lexer_calls_itself_nowhere():
    """No function of python_syntax calls itself, directly or through another of its functions: the stack of what
    is open is the lexer's own"""
    import ast
    tree = ast.parse((SRC / "python_syntax.py").read_text(encoding="utf-8"))
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    calls = {name: {call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", None)
                    for call in ast.walk(node) if isinstance(call, ast.Call)} & set(functions)
             for name, node in functions.items()}
    for name in functions:
        reached, todo = set(), [name]
        while todo:
            for called in calls[todo.pop()]:
                if called not in reached:
                    reached.add(called)
                    todo.append(called)
        assert name not in reached, name


# ---------- ruling 5, condition 2: linear work, a count of the lexer's steps ----------

SHAPES = {
    "text over lines": lambda size: 'x = f"""aa\n{b}\ncc"""\n' * size,
    "fields": lambda size: 'x = f"aa {b(c)} cc {d!r:>{w}}"  # e\n' * size,
    "nesting": lambda size: _nested(100) * size,
    "doubled braces": lambda size: 's = f"' + "{{}}" * size + '"\n',
    "backslashes": lambda size: 's = "' + "\\\\" * size + '"\n',
    "comments": lambda size: "# '\"{\n" * size,
    "quotes in a triple": lambda size: 's = """' + '"" ' * size + '"""\n',
    "named escapes": lambda size: 's = f"' + "\\N{DASH}" * size + '"\n',
    "unclosed named escapes": lambda size: 's = f"' + "\\N{DA" * size + '"\n',
    "numbers before prefixes": lambda size: "1.e5f'' 0xabrf'' 1e+5e5f'' " * size + "\n",
    "prefixes": lambda size: "rb'' bR'' f'' Rt''" * size + "\n",
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_the_lexer_s_work_is_linear_in_the_length_of_the_code(shape):
    from headrace.python_syntax import lex
    assert_linear(SHAPES[shape], lambda code: lex(code).steps, [100, 400, 1600], work(), where=THIS_PROCESS)


def test_the_count_tells_a_square_from_a_line():
    """The twin of the test above: the same count of a lexer that went back to the start of the code at each step
    grows as the square of the code and fails"""
    def square(code):
        steps = 0
        for end in range(0, len(code), 10):
            steps += end // 10 + 1
        return steps

    with pytest.raises(AssertionError, match="not linear"):
        assert_linear(SHAPES["fields"], square, [100, 400, 1600], work(), where=THIS_PROCESS)


# ---------- ruling 5, condition 3: it raises on no input; what it cannot lex is the cut ----------

_PIECES = ['f"', "f'", "t'''", '"', "'", '"""', "{", "}", "{{", "\\", "\\N{", "\n", "\r", "#", "x", ":", "!r", "(",
           ")", "rb", "u", " ", "=", "\u00e4", "\x00", "\ud800", "\x0c", "\r\n", 'F"', 'Rb"', "tR'", "\\N"]


def test_no_input_makes_the_lexer_raise():
    from headrace.python_syntax import lex, masked, string_pieces
    shapes = random.Random(20261223)
    for _ in range(3000):
        source = "".join(shapes.choice(_PIECES) for _ in range(shapes.randrange(1, 40)))
        lexed = lex(source)
        text = masked(source).text
        assert len(text) == len(source), source
        assert [i for i, ch in enumerate(source) if ch in "\r\n"] == [i for i, ch in enumerate(text) if ch in "\r\n"]
        assert lexed.failure is None or 0 <= lexed.failure.at <= len(source), source
        assert len("".join(mask_python(source))) <= len(source), source
        pieces = string_pieces(source)
        assert all(0 <= start < end <= len(source) for start, end, _ in pieces), source
        assert all(before[1] <= after[0] for before, after in zip(pieces, pieces[1:])), source


def test_the_pieces_of_the_strings_are_the_lexer_s_own():
    """What the body hash reads of the strings (string_pieces): a string with no field is one piece; one with a field
    gives its quotes, the braces, the conversion and the colon of each field; where it spans lines, its text and its
    opening quotes with their prefix are compared by their content"""
    from headrace.python_syntax import string_pieces

    def pieces(source):
        return [(source[start:end], token) for start, end, token in string_pieces(source)]

    assert pieces("x = rb'a' + \"\"\"b\nc\"\"\"  # 'd'\n") == [("rb'a'", ""), ('"""b\nc"""', "")]
    assert pieces('x = f"a{b!r:>{w}}" "c"\n') == [
        ('f"', 'f"'), ("{", "f{"), ("!r", "f!r"), (":", "f:"), ("{", "f{"), ("}", "f}"), ("}", "f}"), ('"', 'f"'),
        ('"c"', "")]
    assert pieces('x = f"{a != b}{c[1:2]}"\n') == [
        ('f"', 'f"'), ("{", "f{"), ("}", "f}"), ("{", "f{"), ("}", "f}"), ('"', 'f"')]
    assert pieces('x = f"""a\n{b}c"""\n') == [
        ('f"""', "text"), ("a\n", "text"), ("{", "f{"), ("}", "f}"), ("c", "text"), ('"""', 'f"')]
    assert pieces('x = f"{{a}}"\n') == [('f"{{a}}"', "")]
    assert pieces('x = "a"\ny = f"{b"\n') == []


UNLEXABLE = {
    "a string not closed": ('s = f"{x"\n', 1),
    "a field not closed at the end": ('s = 1\nt = f"""{x\n', 2),
    "a format specification crossing a line": ('s = 1\nt = f"{x:\n}"\n', 2),
    "a string ending inside a format specification": ('s = f"{x:"}"\n', 1),
    "fields four deep": ('s = f"{x:{y:{z:{w}}}}"\n', 1),
}


@pytest.mark.parametrize("name", sorted(UNLEXABLE))
def test_what_the_lexer_cannot_lex_is_read_unmasked_and_the_cut_is_named(name):
    source, line = UNLEXABLE[name]
    with check_in_hand() as collector:
        lines = mask_python(source)
    assert "".join(lines) == source.replace("\r\n", "\n")
    assert [(cut.cause, cut.rule, cut.checks, cut.at) for cut in collector.cuts()] == [
        ("not_as_language", "Python 3.14 f-string grammar", ("pattern",), line)]
    assert "Python 3.14" in collector.cuts()[0].note()


def test_code_it_can_lex_is_masked_and_names_no_cut():
    """The twin: the same forms closed are masked, and no cut is named"""
    with check_in_hand() as collector:
        lines = mask_python('s = f"{x}"\nt = f"{x:{y:{z}}}"\n')
    assert collector.cuts() == () and "".join(lines) == 's = f"{x}"\nt = f"{x:{y:{z}}}"\n'
    with check_in_hand() as collector:
        assert "yy" not in "".join(mask_python('s = f"{x} yy"\n'))
    assert collector.cuts() == ()


def test_the_checks_that_read_masked_code_name_their_own_cut_with_the_file():
    with check_in_hand() as collector:
        text = masked_code('s = f"{x"\n', "python", "src/a.py")
    assert text == 's = f"{x"\n'
    assert [(cut.cause, cut.checks, cut.file) for cut in collector.cuts()] == [
        ("not_as_language", ("duplicate_content",), "src/a.py")]


def test_one_cut_is_named_once_however_often_it_is_read():
    with check_in_hand() as collector:
        mask_python('s = f"{x"\n')
        mask_python('s = f"{x"\n')
    assert len(collector.cuts()) == 1 and len(collector.notes()) == 1


# ---------- the row of budgets.TABLE: past it, the file is read unmasked and the row's cut is said ----------

def test_nesting_past_the_row_reads_the_lines_unmasked_and_names_the_row_s_cut():
    deepest = budgets.limit(ROW)
    source = "x = 1\n" + _nested(deepest + 1)
    with check_in_hand() as collector:
        lines = mask_python(source)
    assert "".join(lines) == source
    assert [(cut.cause, cut.rule, cut.checks, cut.at, cut.limit) for cut in collector.cuts()] == [
        ("budget", ROW, ("pattern",), 2, deepest)]
    with check_in_hand() as collector:
        assert masked_code(source, "python", "src/a.py") == source
    assert [(cut.rule, cut.checks, cut.file) for cut in collector.cuts()] == [(ROW, ("duplicate_content",), "src/a.py")]


def test_nesting_to_the_row_is_masked_and_names_no_cut():
    with check_in_hand() as collector:
        masked = "".join(mask_python(_nested(budgets.limit(ROW))))
    assert collector.cuts() == () and "run(c)" in masked and "b" not in masked


def test_the_row_names_the_checks_of_each_road_that_reads_the_masked_text():
    """One site decides what each road reads unmasked (python_syntax.ROADS) and the row names the checks each road's
    answer can change: the custom patterns' (pattern) and the duplicate bodies' (masked code)"""
    from headrace.python_syntax import ROADS
    row = next(row for row in budgets.TABLE if row.name == ROW)
    assert row.checks == {"custom patterns": ("pattern",), "masked code": ("duplicate_content",)}
    assert set(ROADS) == set(row.checks)
