"""AZL-31: the JS/TS scan of quoting and brackets follows the holes of template literals (js_closure.js_structure):
a template nested in a hole, as bundled code writes it, closes; what does not close is found at its place."""
import pytest

from headrace.js_closure import js_structure

CLOSED = [
    "const a = `x ${xs.map(([e]) => `\\`${e}\\``).join(`, `)} y`;\n",  # the shape of a bundle that read as unclosed
    "const b = `a ${ { k: `{` }.k } b`;\n",  # braces of an object inside a hole
    "const c = `\\${not a hole} (`;\n",  # an escaped ${ is text
    "const d = x / (y) / 2;\nconst r = /[(`]/g;\n",  # division and a regex literal holding a backtick
    "/* ( */ const e = '(' + \")\"; // ) [\n",
    "",
]


@pytest.mark.parametrize("code", CLOSED)
def test_code_that_closes(code):
    assert js_structure(code) == (None, (None, False, None), False)


def test_what_does_not_close():
    assert js_structure("const a = `x ${y\n")[0] == 10  # the hole never closes: its template is unclosed
    assert js_structure("const a = 'x\nconst b = 1;\n") == (10, (None, False, None), True)  # cut by its line break
    assert js_structure("f(1));\n") == (None, (4, True, 1), False)  # a closer that closes nothing
    assert js_structure("f(1, [2);\n") == (None, (7, True, 1), False)  # not the innermost opener
    assert js_structure("if (a) {\n  b();\n") == (None, (7, False, 7), False)  # left open
    assert js_structure("x(); /* never\n")[0] == 5


def test_the_two_js_lexers_agree_on_template_ends(monkeypatch):
    """T-M3d of design-repair-rf-20261212.md (the look at repair/rf2, MEDIUM-1): "where does this template end" is one
    question both JS lexers ask, so one function answers it (js_masking._js_template_walk). Over the seeded soups of
    test_js_masking, the scan of quoting and brackets walks its templates with that function, and every template both
    lexers walk ends at the same place for both"""
    import random

    from headrace import js_closure, js_masking
    from headrace.js_masking import _js_literals, normalize_lone_cr
    from test_js_masking import PIECES

    walked = {"masking": {}, "closure": {}}
    real = getattr(js_masking, "_js_template_walk", None)

    def spy(who):
        def walk(code, k, *rest):
            for event in real(code, k, *rest):
                if event[0] == "end":
                    walked[who][(code, k)] = event[1]
                yield event
        return walk

    monkeypatch.setattr(js_masking, "_js_template_walk", spy("masking"), raising=False)
    monkeypatch.setattr(js_closure, "_js_template_walk", spy("closure"), raising=False)
    rng = random.Random(4242)
    for _ in range(3000):
        code = normalize_lone_cr("".join(rng.choice(PIECES) for _ in range(rng.randint(1, 40))))
        _js_literals(code)
        js_closure.js_structure(code)
    closure, masking = walked["closure"], walked["masking"]
    assert closure, "the scan of quoting and brackets walks no template with the shared function"
    assert {key: masking.get(key) for key in closure} == closure


def test_a_hole_that_closes_with_a_bracket_of_its_own_still_open_is_a_closer_that_closes_nothing():
    """The } that closes a hole by the brace count of the shared walk, while a ( opened in the hole is still open,
    closes nothing for the scan of brackets (as before the walk was shared)"""
    assert js_structure("const a = `${ ( }`;\n") == (None, (16, True, 14), False)
    assert js_structure("const a = `${ [ }`;\n") == (None, (16, True, 14), False)
    assert js_structure("const a = `${ ( ) }`;\n") == (None, (None, False, None), False)


# A closer in the hole of a template that closes a bracket opened before the template, and a bracket of the same kind
# opened again in the hole, so that the hole's count of brackets ends where it began (ledger N-60): ECMAScript reads the
# code of a hole as one Expression, so the ) or ] closes nothing there and the file does not parse
CLOSER_OF_AN_OUTER_BRACKET = ["f(`${ ) ( }`);\n", "a[`${ ] [ }`];\n"]


@pytest.mark.parametrize("code", CLOSER_OF_AN_OUTER_BRACKET)
def test_a_closer_in_a_hole_closes_only_a_bracket_that_hole_opened(code):
    """Line LH of design K13, ledger N-60 ("a closer in a hole closes only what the hole opened"): the ) or ] at
    offset 6 is the closer that closes nothing, and the structure is in doubt from the bracket the template stands in
    (offset 1); before the mend it closed that bracket, the ( or [ after it took its place, and everything closed"""
    assert js_structure(code) == (None, (6, True, 1), False)


@pytest.mark.parametrize("code", CLOSER_OF_AN_OUTER_BRACKET)
def test_a_closer_in_a_hole_that_closes_nothing_is_said_as_brackets_that_do_not_close(code):
    """The same file on the road the checks read (source_closure.unclosed_structure, core_unclosed's skipped_checks):
    the brackets do not close, said at line 1"""
    from headrace.source_closure import unclosed_structure
    found = unclosed_structure(code, "javascript", "a.js")
    assert found is not None and (found.kind, found.line) == ("brackets", 1), found


def test_the_note_of_a_closer_in_a_hole_names_the_line_the_brackets_are_in_doubt_from():
    """The line of the note is the line the structure is in doubt from (docs/API.md), the outermost bracket still open
    where the count fails, not the line the template stands on: for a template in a function body the function's {
    (line 1), and for one in a method the class's { (line 1), not the method's (line 2) nor the ( of line 3 (the looks
    k13lh-1 and k13lhb-1)"""
    from headrace.source_closure import unclosed_structure
    for code in ("function g() {\n  f(`${ ) ( }`);\n}\n", "class C {\n  m() {\n    f(`${ ) ( }`);\n  }\n}\n"):
        found = unclosed_structure(code, "javascript", "a.js")
        assert found is not None and (found.kind, found.line) == ("brackets", 1), (code, found)


@pytest.mark.parametrize("code", ["const s = f(`${ ) 'x\n }`);\n", "f(`${ ) ( }`;\nlet s = 'x\n",
                                  "function g() {\n  f(`${ ) 'x\n }`);\n}\n"])
def test_a_closer_in_a_hole_stops_the_scan_before_a_string_cut_by_its_line_break(code):
    """The looks k13lh-2, k13lhb-x1, k13lhc-x1: before the mend the hole's ) closed the outer ( and the scan read on to
    a string cut by its line break, so the closure said quoting; now it says brackets at line 1. What a user saw moves
    by input: in the first a cut string's shape is noted by duplicate bodies alone, and only where the file declares a
    function; the second gave none before (no code follows the cut string) and now gains
    a brackets note; the third (a function declared) turned its note from quoting at line 2 to brackets at line 1"""
    from headrace.source_closure import unclosed_structure
    found = unclosed_structure(code, "javascript", "a.js")
    assert found is not None and (found.kind, found.line) == ("brackets", 1), found


def test_a_check_loses_its_note_when_quoting_left_open_becomes_brackets():
    """The looks k13lhb-2 and k13lhc-2: code after such a template, then a block comment left open with code after it.
    Before the mend the comment was a literal that runs to the end (shape open), which the checks of naming, layer
    dependencies, function length, duplicate names, duplicate bodies and forbidden patterns note; now the brackets do
    not close after line 1, code follows, and only function length and duplicate bodies note them: naming's note is
    gone, the row of the brackets shape naming no naming"""
    from headrace.core_unclosed import _CHECKS, NAMING, affected_checks, unclosed_naming_note
    from headrace.source_closure import unclosed_structure
    code = "f(`${ ) ( }`);\nbar();\n/* x\nfoo();\n"
    found = unclosed_structure(code, "javascript", "a.js")
    assert found is not None and (found.kind, found.line, found.shape, found.followed) == ("brackets", 1, "brackets",
                                                                                            True), found
    assert affected_checks("javascript", "brackets") == [_CHECKS["F"], _CHECKS["DB"]]
    assert NAMING in affected_checks("javascript", "open")
    assert unclosed_naming_note(code, "javascript", "a.js") == []


def test_a_file_whose_comment_left_open_masks_the_rest_loses_every_note():
    """The look k13lhc-1: with nothing but the open comment after the line the brackets are in doubt from, no code
    follows that line, so the file gets no note at all (before the mend, read from the comment's line, the code after
    it gave six notes)"""
    from headrace.core_unclosed import unclosed_naming_note
    from headrace.source_closure import unclosed_structure
    code = "f(`${ ) ( }`);\n/* x\nfoo();\n"
    found = unclosed_structure(code, "javascript", "a.js")
    assert found is not None and (found.kind, found.line, found.followed) == ("brackets", 1, False), found
    assert unclosed_naming_note(code, "javascript", "a.js") == []



@pytest.mark.parametrize("code", ["f(`${ g(1) }`);\n", "a[`${ [b][0] }`];\n", "f(`${ (a) }`, `${ [b] }`);\n",
                                  "f(`${ `${ (x) }` }`);\n"])
def test_a_closer_in_a_hole_that_closes_a_bracket_of_that_hole_closes_it(code):
    """The twin of the two above: the brackets a hole opens, in a template nested in it too, close in it"""
    from headrace.source_closure import unclosed_structure
    assert js_structure(code) == (None, (None, False, None), False)
    assert unclosed_structure(code, "javascript", "a.js") is None


@pytest.mark.parametrize("code", ["const s = `${ a +\n// c", "const s = `${ a +\n\n\n  // c",
                                  "let x = 1;\nconst s = `${\n f(a,\n // c"])
def test_a_hole_left_open_by_a_line_comment_at_the_end_is_said_at_its_template(code):
    """A // comment in a hole that runs to the end of the text needs no closing mark: it is a closed comment, and
    what does not close is the template whose hole it ends, said at the template's backtick (its line), not at the
    comment (the second look at rf3, its mutant m08, which was taken for an equivalent and is not: the line of the
    note "does not close after line N" moved to the comment's line)"""
    from headrace.source_closure import unclosed_structure
    found = unclosed_structure(code, "javascript", "a.js")
    assert (found.kind, found.line) == ("quoting", code[:code.index("`")].count("\n") + 1), found
