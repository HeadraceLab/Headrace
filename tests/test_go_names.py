"""Go names as Go reads them (design K13, line L9; ledger row N-192; the lead's ruling of 2026-12-22, point 10).

The Go Programming Language Specification, Identifiers: identifier = letter { letter | unicode_digit }, a letter being
a Unicode letter (the categories Lu, Ll, Lt, Lm and Lo) or _, and a unicode_digit a decimal digit (Nd) (its section
Characters). The recognizer took a name as [A-Za-z_]\\w*, so a declaration named beyond ASCII (func \\u00c4rende())
was not recorded, while the receiver's type name was already read with Unicode letters: one module read a Go name two
ways. Now what a Go name is stands in one place, masking_lexicon.NAMES["go"], and every Go name site asks it: the
scan's recognizer (scan_entries/go) and the single-file checks' (go_symbols) alike.

Python's \\w takes the other numerals too (No and Nl, such as U+00B2, U+00BD and U+2160), which Go's grammar refuses;
NAMES["go"] reads them out. In Python's terms a Go letter is str.isalpha() or _, and a unicode_digit str.isdecimal().
"""
import pytest

from conformance import lexical_forms, recognized_forms
from headrace import go_symbols
from headrace.go_symbols import go_constants, go_functions, go_types
from headrace.masking_lexicon import NAMES
from headrace.scan_entries import go as scan_entries_go
from headrace.scan_entries.go import parse_go_source

GO_NAME = NAMES["go"].pattern
A_UMLAUT = "\u00c4rende"  # a capital A with diaeresis (Lu), then ASCII letters


def _go_letter(ch: str) -> bool:
    return ch.isalpha() or ch == "_"


def _go_continues(ch: str) -> bool:
    return ch.isalpha() or ch.isdecimal() or ch == "_"


# ---------- what a Go name is (masking_lexicon.NAMES["go"]) ----------

@pytest.mark.parametrize("name", [A_UMLAUT, "\u00e4rende", "_x", "x1", "x\u0660",  # an Arabic-Indic digit (Nd)
                                  "\u01c5x",  # a titlecase letter (Lt)
                                  "\u02b0x",  # a modifier letter (Lm)
                                  "\u4e00x"])  # a CJK ideograph (Lo)
def test_a_name_go_s_grammar_takes_is_a_name(name):
    assert GO_NAME.fullmatch(name)


@pytest.mark.parametrize("text", ["x\u00b2",  # a superscript two (No): no letter and no decimal digit
                                  "\u00b2x", "x\u00bd",  # a vulgar fraction one half (No)
                                  "\u2160x", "x\u2160",  # a Roman numeral one (Nl)
                                  "\u0660x",  # a decimal digit first
                                  "1x", "$x", "x-y", "x\u0301"])  # a combining acute accent (Mn): no letter of Go's
def test_a_text_go_s_grammar_refuses_is_no_name(text):
    assert GO_NAME.fullmatch(text) is None


def test_the_name_is_go_s_grammar_at_every_code_point():
    """Every code point, first and after a letter: taken exactly where Go's grammar takes it (so the reading of the
    numerals is exact on every interpreter, whatever the version of its table of characters, and no plane is left
    out)"""
    wrong_first = [hex(code) for code in range(0x110000)
                   if bool(GO_NAME.fullmatch(chr(code))) != _go_letter(chr(code))]
    wrong_after = [hex(code) for code in range(0x110000)
                   if bool(GO_NAME.fullmatch("a" + chr(code))) != _go_continues(chr(code))]
    assert (wrong_first[:20], wrong_after[:20]) == ([], [])


# ---------- every Go name site asks it ----------

def test_every_go_name_site_asks_the_holder():
    """The scan's patterns and the checks' read a Go name by NAMES["go"], so the two roads give one answer"""
    name = GO_NAME.pattern
    # each pattern -> its name slots: a declared name, a type parameter's name (through _GO_TYPE_PARAMS), each name
    # of a name list (the first and the repeated one); a slot that writes its own letters lowers the count
    sites = {"_GO_FUNC": (scan_entries_go._GO_FUNC.pattern, 1), "_GO_TYPE_PARAMS": (scan_entries_go._GO_TYPE_PARAMS, 1),
             "_GO_TYPE": (scan_entries_go._GO_TYPE.pattern, 2),
             "_GO_GROUP_SPEC": (scan_entries_go._GO_GROUP_SPEC.pattern, 2),
             "_ANY_TYPE": (go_symbols._ANY_TYPE.pattern, 1), "_ANY_GROUP_SPEC": (go_symbols._ANY_GROUP_SPEC.pattern, 1),
             "_CONST": (go_symbols._CONST.pattern, 2), "_CONST_SPEC": (go_symbols._CONST_SPEC.pattern, 2)}
    assert {site: text.count(name) for site, (text, _) in sites.items()} == \
        {site: slots for site, (_, slots) in sites.items()}
    assert go_symbols._NAME is GO_NAME and go_symbols._RECEIVER_IDENT is GO_NAME


# ---------- every form that takes a name, with a head beyond ASCII ----------

def test_a_function_and_a_method_named_beyond_ascii_are_recorded_on_both_roads():
    code = f"package p\n\nfunc {A_UMLAUT}() {{}}\n\nfunc (s *Server) {A_UMLAUT}Run() {{}}\n"
    assert [(f.name, f.line, f.receiver) for f in go_functions(code)] == [
        (A_UMLAUT, 3, None), (A_UMLAUT + "Run", 5, "Server")]
    assert parse_go_source(code)[0] == [A_UMLAUT, A_UMLAUT + "Run"]


def test_a_receiver_type_named_beyond_ascii_is_read_by_the_same_name():
    code = f"package p\n\nfunc (s *{A_UMLAUT}[T]) Run() {{}}\n"
    assert [(f.name, f.receiver) for f in go_functions(code)] == [("Run", A_UMLAUT)]


def test_struct_interface_and_other_types_named_beyond_ascii_are_recorded():
    code = (f"package p\n\ntype {A_UMLAUT} struct{{}}\n\ntype \u00d6ga interface{{}}\n\ntype \u00c5r int\n\n"
            f"type (\n\t\u00c9t struct{{}}\n\t\u00c8u int\n)\n")
    assert [(t.name, t.kind) for t in go_types(code)] == [
        (A_UMLAUT, "struct"), ("\u00d6ga", "interface"), ("\u00c5r", "other"), ("\u00c9t", "struct"),
        ("\u00c8u", "other")]
    assert parse_go_source(code)[1] == [A_UMLAUT, "\u00d6ga", "\u00c9t"]


def test_a_generic_type_whose_type_parameter_is_named_beyond_ascii_is_recorded():
    code = "package p\n\ntype Pair[\u00c4 any, B any] struct{}\n\ntype (\n\tBox[\u00c4 any] interface{}\n)\n"
    assert [(t.name, t.kind) for t in go_types(code)] == [("Pair", "struct"), ("Box", "interface")]
    assert parse_go_source(code)[1] == ["Pair", "Box"]


def test_constants_named_beyond_ascii_are_recorded_single_in_a_list_and_in_a_group():
    code = (f"package p\n\nconst {A_UMLAUT} = 1\n\nconst a, \u00e5r = 1, 2\n\n"
            f"const (\n\t\u00c9t = iota\n\tb, \u00f6ga\n)\n")
    assert go_constants(code) == [(A_UMLAUT, 3), ("a", 5), ("\u00e5r", 5), ("\u00c9t", 8), ("b", 9), ("\u00f6ga", 9)]


def test_a_name_list_with_a_name_beyond_ascii_first_or_in_the_middle_is_read_whole():
    """The ASCII names beside such a name are recorded with it: a list was read up to the first name beyond ASCII"""
    assert go_constants("package p\n\nconst \u00c4, max = 1, 2\n") == [("\u00c4", 3), ("max", 3)]
    assert go_constants("package p\n\nconst a, \u00c4, c = 1, 2, 3\n") == [("a", 3), ("\u00c4", 3), ("c", 3)]


def test_a_group_whose_first_name_is_beyond_ascii_gives_its_names_and_no_continuation_line():
    """The first spec sets the indentation of the group's specs (gofmt layout): while \u00c4 was not read, the
    continuation line of its value set it, so foo was recorded as a constant and B was left out"""
    code = "package p\n\nconst (\n\t\u00c4 = 1 +\n\t\tfoo\n\tB = 2\n)\n"
    assert go_constants(code) == [("\u00c4", 4), ("B", 6)]


def test_a_name_with_a_numeral_go_refuses_is_no_declaration_and_the_ascii_twin_is():
    """The twin of the numeral rows: x\\u00b2 is no Go name (the file does not compile), so no function is read from
    it; x2 is"""
    assert [f.name for f in go_functions("package p\n\nfunc x\u00b2() {}\n\nfunc x2() {}\n")] == ["x2"]


# ---------- the known exception of N-192 has left with the mend ----------
# Go's rows are asked of the frames (conformance.lexical_forms, conformance.recognized_forms), never of a family module
# first: the frames gather their families' rows when they load

def test_no_row_of_n_192_is_left_a_known_exception():
    """Design K13, the designer's answer of 2026-12-22, what it changes 5: in the same change as its mend, the line's
    known-exception rows flip to the language's reading (that test is our means of holding "leave with it")"""
    rows = [row for row in recognized_forms.family_module("go").ROWS + lexical_forms.family_module("go").ROWS
            if "N-192" in row.note]
    assert rows and [row.name for row in rows if "known exception" in row.note] == []
    assert all(row.expected == "recorded" for row in rows)


def test_the_go_name_sites_are_struck_out_of_the_list_that_only_shrinks():
    assert lexical_forms.family_module("go").NAME_SITES == {}


def test_a_type_or_type_parameter_with_a_numeral_go_refuses_is_no_class_and_the_ascii_twin_is():
    """x\\u00b2 is no Go name in a declared type, a grouped type or a type parameter (no class of the scan, and no
    struct kind on the check roads); X2 is"""
    code = ("package p\n\ntype x\u00b2 struct{}\n\ntype (\n\ty\u00b2 interface{}\n)\n\ntype P[z\u00b2 any] struct{}\n\n"
            "type X2 struct{}\n")
    assert parse_go_source(code)[1] == ["X2"]
    assert [t.name for t in go_types(code) if t.kind != "other"] == ["X2"]
