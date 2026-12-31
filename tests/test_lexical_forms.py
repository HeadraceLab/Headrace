"""The conformance table of the maskers (tests/conformance/lexical_forms.py; ruling 12 of
design-repair-rf-20261212.md): every row's sentinel is read as the language reads it, and every masked language has a
row for every kind of lexical rule, the languages derived from the table of languages and each read through the one
choice of a masker the checks ask (source_decoding.masked_code), so that a new one cannot come without its rows."""
import pytest

from conformance import lexical_forms
from conformance.lexical_forms import KINDS, ROWS, missing_pairs

RUN = [row for row in ROWS if row.source is not None]


@pytest.mark.parametrize("row", RUN, ids=[f"{row.language}-{row.kind}-{row.name}" for row in RUN])
def test_the_sentinel_is_read_as_the_language_reads_it(row):
    masked = lexical_forms.masked(row.language, row.source)
    assert len(masked) == len(row.source) and masked.count("\n") == row.source.count("\n")
    text = lexical_forms.reader_text(row.language, row.source)
    assert len(text) == len(masked)
    assert all(m == t for m, t in zip(masked, text) if not m.isspace()), "the readers' text and the masked text differ"
    seen = "code" if row.sentinel in masked else "hidden"
    assert seen == row.expected, f"{row.language} {row.kind} {row.name!r}: {row.note}"


def test_every_masked_language_has_a_row_for_every_kind():
    assert missing_pairs(lexical_forms.languages(), ROWS) == []


def test_the_languages_are_those_of_the_table_of_languages(monkeypatch):
    """A language added to the table of languages without rows here is found missing (ledger N-195: the languages
    were derived from source_masking's lexicons, so Python and TypeScript had no row)"""
    from headrace import language_table
    assert {"python", "typescript"} <= set(lexical_forms.languages())
    assert lexical_forms.languages() == [row.name for row in language_table.ROWS]
    monkeypatch.setattr(language_table, "ROWS", language_table.ROWS + (language_table.ROWS[-1]._replace(name="newlang"),))
    assert missing_pairs(lexical_forms.languages(), ROWS) == [("newlang", kind) for kind in KINDS]


def test_the_table_asks_the_one_choice_of_a_masker_the_checks_ask(monkeypatch):
    """masked() is source_decoding.masked_code, asked when masked() is called, not a road of the table's own (ledger
    N-195): a masker the checks are given is the masker the rows are read by"""
    from headrace import source_decoding
    asked = []
    monkeypatch.setattr(source_decoding, "masked_code",
                        lambda code, language, path=None: asked.append((code, language)) or "given")
    assert lexical_forms.masked("go", "x") == "given" and asked == [("x", "go")]
    monkeypatch.undo()
    assert lexical_forms.masked("typescript", "a; // c\n") == source_decoding.masked_code("a; // c\n", "typescript")


def test_the_kinds_of_design_k13_are_kinds_and_a_name_row_follows_the_holes():
    """literal_end and name are kinds (design K13, the frame L0): every language has a row of each (the guard above);
    a language whose strings have holes reads a name in one (a name row with a source), and a language without holes
    says that no name is read inside a string (an absent name row)"""
    assert {"literal_end", "name"} <= set(KINDS)
    holes = {row.language for row in ROWS if row.kind == "hole" and row.source is not None}
    named = {row.language for row in ROWS if row.kind == "name" and row.source is not None}
    absent = {row.language for row in ROWS if row.kind == "name" and row.source is None}
    assert named == holes and not named & absent
    # every language hides the text of a literal up to its true end (Python's too since line L1 of design K13)
    assert set(lexical_forms.languages()) \
        <= {row.language for row in ROWS if row.kind == "literal_end" and row.expected == "hidden"}


def test_every_known_exception_names_its_ledger_row():
    """A row that holds today's reading where the language reads otherwise says so ("known exception") and names the
    ledger row that turns it (design K13, the frame L0), so that the line that mends it finds its rows (and leaves
    none: Python's of N-54 and N-194 left with line L1, tests/test_python_holes_read_as_code.py)"""
    import re
    exceptions = [row for row in ROWS if "known exception" in row.note]
    assert exceptions
    assert [row for row in exceptions if not re.search(r"\b(?:N|C\d\d|\d\d)-\d+\b", row.note)] == []


def test_each_family_file_holds_the_rows_of_its_own_languages_and_the_table_gathers_them_all():
    """The rows are kept one file per family of the table of languages (design K13, the frame L0): each family's file
    holds rows of that family's languages only, and ROWS is every family's rows, no row lost or added on the way"""
    from headrace.language_table import FAMILY_ROWS
    gathered = []
    for family in FAMILY_ROWS:
        rows = lexical_forms.family_module(family.name).ROWS
        assert {row.language for row in rows} <= set(family.languages), family.name
        gathered += rows
    assert gathered == ROWS


def test_every_row_is_well_formed():
    for row in ROWS:
        assert row.kind in KINDS and row.note, row
        if row.source is not None:
            assert row.expected in ("code", "hidden") and row.sentinel, row


def test_every_test_a_row_names_exists():
    """A row that names the test holding its reason (tests/<file>.py::<test>, an absent form above all: the designer's
    answer of 2026-12-18 on the Kotlin import pair) leads to that test: the file holds a function of that name"""
    import ast
    import re
    from pathlib import Path
    tests = Path(__file__).parent
    named = [(row, found) for row in ROWS for found in re.findall(r"tests/(test_\w+\.py)::(test_\w+)", row.note)]
    assert any(row.source is None and row.language == "kotlin" and row.kind == "hole" for row, _ in named)
    for row, (file, test) in named:
        tree = ast.parse((tests / file).read_text(encoding="utf-8"))
        assert test in {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}, (row.name, file, test)


def test_the_kotlin_script_remainder_is_stated_beside_the_import_pair_row():
    """The known remainder of ledger N-49 (a ${...} hole spanning lines in a statement before a Kotlin file's first
    declaration gives a false import) is stated where the audit of Kotlin's holes starts: the row right after the row
    of the absent import pair (the designer, 2026-12-19, P4, "the way my 12-18 note asked"), with its ledger row, and
    naming the strict expected-failure test that holds it, so the statement goes stale only by turning a test red"""
    import ast
    import re
    from pathlib import Path
    kotlin_holes = [row for row in ROWS if row.language == "kotlin" and row.kind == "hole"]
    pair = [i for i, row in enumerate(kotlin_holes) if row.source is None and row.name == "an import in a hole"]
    stated = [i for i, row in enumerate(kotlin_holes) if "N-49" in row.note]
    assert len(pair) == 1 and stated == [pair[0] + 1], (pair, stated)
    row = kotlin_holes[stated[0]]
    assert row.name == lexical_forms.KOTLIN_SCRIPT_REMAINDER and row.source is not None and row.expected == "code"
    named = re.findall(r"tests/(test_\w+\.py)::(test_\w+)", row.note)
    assert named == [("test_kotlin_import_header.py", "test_the_script_remainder_gives_no_false_import")], named
    tree = ast.parse((Path(__file__).parent / named[0][0]).read_text(encoding="utf-8"))
    test = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == named[0][1])
    marks = [ast.unparse(decorator) for decorator in test.decorator_list]
    assert any(mark.startswith("pytest.mark.xfail(") and "strict=True" in mark for mark in marks), marks
