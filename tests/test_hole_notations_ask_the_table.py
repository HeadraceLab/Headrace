"""Which languages read the code of a string's holes as code is a column of the table of languages,
LanguageRow.hole_notations: the notations of the holes whose code the masked source keeps (ledger row N-53; the lead's
ruling of 2026-12-19 on the design draft design-n53-holes-in-the-table-20261219.md, shape A).

The column states what the lexers do: no site of the product branches on it (every reader of masked text reads what the
masker gives), and its readers are the document printer (core_language_matrix: docs/LANGUAGES.md) and the tests. So the
tests here hold the maskers to it, judged where the fact is decided: on the masked source itself
(source_decoding.masked_code, which asks Python's one lexer, python_syntax, as mask_python does for its custom
patterns). A hole is read when its code (a marker, qzq) is in the masked
text; the text of the string around it is blank either way. Every language is probed in every kind of string it has
(one-line, multi-line, raw, verbatim, heredoc, and each count of a prefix), with every notation of every row, written
at the count of the string's prefix and at each lower count: a notation is read exactly when the kind of string reads
it (the cell of the row names it) and it is written at the string's count; a lower count is text (Kotlin's $name and
${...} inside $$"...", C#'s {...} inside $$\"\"\"...\"\"\", Swift's \\(...) inside #"..."#). The union of what a
language's kinds of string read is its cell, so a notation given to a row, or taken from it, fails here.

Also here: Python's f-string and t-string fields are read in the masked source, by every reader of it, as its ast
checks read them (ledger row N-54, line L1 of design K13); every key of source_masking._LEXICONS is read by code (a
.get or a subscript on a lexicon in
the syntax tree of the package, not a word in a comment); GUIDE's paragraph on parsing names each notation of the
column in its language's sentence; docs/LANGUAGES.md prints the column."""
import ast
import re
from pathlib import Path
from typing import NamedTuple, Tuple

import pytest

from headrace.content_hash import normalised_tokens
from headrace.language_table import ROW, ROWS
from headrace.source_decoding import masked_code
from headrace.checkers.patterns import mask_python

ROOT = Path(__file__).resolve().parent.parent

# The cells as they are written (the draft's table, section 1)
CELLS = {
    "python": ("{...}",),
    "javascript": ("${...}",),
    "typescript": ("${...}",),
    "kotlin": ("${...}", "$name"),
    "php": ("{$...}", "${...}", "$name", "$a[0]", "$a->b", "$a?->b"),
    "csharp": ("{...}",),
    "swift": ("\\(...)", "\\#(...)"),
}

# The marker of the code of a hole: in the masked text exactly when the hole's code is kept
MARK = "qzq"


def _swift_hole(count):
    return "\\" + "#" * count + "(qzq.aa(1))"


# Each notation written at a count (the count of $ of a Kotlin prefix, of { of a C# prefix, of # of a Swift raw string;
# notations without a count ignore it), its marker inside the part of the hole that only that notation reads as code:
# a $q before it is read by Kotlin's $name, not the key, the property or the call that follow
WRITTEN = {
    "${...}": lambda count: "$" * max(count, 1) + "{qzq.aa(1)}",
    "$name": lambda count: "$" * max(count, 1) + "qzq",
    "{$...}": lambda count: "{$q->qzq(1)}",
    "$a[0]": lambda count: "$q[qzq]",
    "$a->b": lambda count: "$q->qzq",
    "$a?->b": lambda count: "$q?->qzq",
    "{...}": lambda count: "{" * max(count, 1) + "qzq.Aa(1)" + "}" * max(count, 1),
    "\\(...)": lambda count: _swift_hole(0),
    "\\#(...)": lambda count: _swift_hole(max(count, 1)),
}


class Kind(NamedTuple):
    """A kind of string of a language: how it opens and closes (around the text), the count of its prefix (0 where it
    has none), and the notations whose code it keeps"""
    name: str
    opening: str
    closing: str
    count: int
    reads: Tuple[str, ...] = ()


_KT = ("${...}", "$name")
_PHP = CELLS["php"]
_HEREDOC = Kind("heredoc", "<<<EOT\n", "\nEOT\n", 1, _PHP)
# Every kind of string of every language, with what it reads; a string of a language without holes reads nothing
KINDS = {
    "python": (Kind("string", '"', '"', 0), Kind("raw", '"""\n', '\n"""', 0),
               Kind("f_string", 'f"', '"', 1, ("{...}",)), Kind("f_raw", 'f"""\n', '\n"""', 1, ("{...}",)),
               Kind("raw_f_string", 'rf"', '"', 1, ("{...}",)), Kind("t_string", 't"', '"', 1, ("{...}",)),
               Kind("t_lines", 't"""\n', '\n"""', 1, ("{...}",))),
    "javascript": (Kind("string", '"', '"', 0), Kind("single", "'", "'", 0),
                   Kind("template", "`", "`", 1, ("${...}",)), Kind("template_lines", "`\n", "\n`", 1, ("${...}",))),
    "typescript": (Kind("string", '"', '"', 0), Kind("template", "`", "`", 1, ("${...}",)),
                   Kind("template_lines", "`\n", "\n`", 1, ("${...}",))),
    "go": (Kind("string", '"', '"', 0), Kind("raw", "`", "`", 0), Kind("raw_lines", "`\n", "\n`", 0)),
    "java": (Kind("string", '"', '"', 0), Kind("text_block", '"""\n', '\n"""', 0)),
    "kotlin": (Kind("string", '"', '"', 1, _KT), Kind("raw", '"""\n', '\n"""', 1, _KT),
               Kind("multi_dollar", '$$"', '"', 2, _KT), Kind("multi_dollar_raw", '$$"""\n', '\n"""', 2, _KT),
               Kind("three_dollars", '$$$"', '"', 3, _KT), Kind("three_dollars_raw", '$$$"""\n', '\n"""', 3, _KT)),
    "rust": (Kind("string", '"', '"', 0), Kind("raw", 'r#"', '"#', 0), Kind("raw_lines", 'r#"\n', '\n"#', 0)),
    "php": (Kind("string", '"', '"', 1, _PHP), Kind("string_lines", '"\n', '\n"', 1, _PHP), _HEREDOC,
            Kind("quoted_heredoc", '<<<"EOT"\n', "\nEOT\n", 1, _PHP), Kind("shell", "`", "`", 1, _PHP),
            Kind("single", "'", "'", 0), Kind("nowdoc", "<<<'EOT'\n", "\nEOT\n", 0)),
    "csharp": (Kind("string", '"', '"', 0), Kind("verbatim_plain", '@"', '"', 0), Kind("raw_plain", '"""\n', '\n"""', 0),
               Kind("interpolated", '$"', '"', 1, ("{...}",)), Kind("verbatim", '$@"', '"', 1, ("{...}",)),
               Kind("verbatim_at_first", '@$"', '"', 1, ("{...}",)),
               Kind("verbatim_lines", '$@"\n', '\n"', 1, ("{...}",)),
               Kind("raw", '$"""\n', '\n"""', 1, ("{...}",)), Kind("raw_two", '$$"""\n', '\n"""', 2, ("{...}",)),
               Kind("raw_three", '$$$"""\n', '\n"""', 3, ("{...}",))),
    "swift": (Kind("string", '"', '"', 0, ("\\(...)",)), Kind("multi_line", '"""\n', '\n"""', 0, ("\\(...)",)),
              Kind("hashed", '#"', '"#', 1, ("\\#(...)",)), Kind("hashed_twice", '##"', '"##', 2, ("\\#(...)",)),
              Kind("hashed_lines", '#"""\n', '\n"""#', 1, ("\\#(...)",))),
    "cpp": (Kind("string", '"', '"', 0), Kind("raw", 'R"(', ')"', 0), Kind("raw_lines", 'R"(\n', '\n)"', 0)),
    "r": (Kind("string", '"', '"', 0), Kind("single", "'", "'", 0), Kind("raw", 'r"(', ')"', 0),
          Kind("raw_lines", 'r"(\n', '\n)"', 0)),
}


def _masked(language, literal):
    """The masked source of a function whose body passes the literal on: masked_code's text, for Python the same as
    the lines mask_python gives its custom patterns"""
    head = "<?php\n" if language == "php" else ""
    code = head + "function g() {\n  w(" + literal + ");\n}\n"
    masked = masked_code(code, language)
    assert language != "python" or "".join(mask_python(code)) == masked
    return masked


# A notation whose written form holds another notation's hole around the marker, and the count it holds it at: ${...}
# and {$...} hold C#'s {...} at one brace (in C#'s $"..." the $ before the brace is text and the brace opens a hole)
HOLDS = {"${...}": ("{...}", 1), "{$...}": ("{...}", 1)}
# The notations written with a count: each is also probed at every count from the kind's down to 1
COUNTED = ("${...}", "$name", "{...}", "\\#(...)")


def _probes(language):
    """(kind, notation, the count it is written at, the literal, whether the code of the hole is to be read) of every
    notation of every row, in every kind of string of the language, at the kind's count and, for a notation with a
    count, at each lower count down to 1"""
    notations = tuple(dict.fromkeys(notation for row in ROWS for notation in row.hole_notations))
    for kind in KINDS[language]:
        for notation in notations:
            lower = tuple(range(kind.count - 1, 0, -1)) if notation in COUNTED else ()
            for count in (kind.count,) + lower:
                literal = kind.opening + "xx " + WRITTEN[notation](count) + " yy" + kind.closing
                held, held_count = HOLDS.get(notation, (None, 0))
                read = (notation in kind.reads and count == kind.count) or (
                    held in kind.reads and held_count == kind.count)
                yield kind.name, notation, count, literal, read


def test_the_cells_of_the_column():
    assert {row.name: row.hole_notations for row in ROWS if row.hole_notations} == CELLS


def test_every_language_s_kinds_of_string_read_its_cell():
    """The notations the kinds of string of a language read are its cell: a notation the cell names that no kind
    reads, or one a kind reads that the cell does not name, fails (and so does a language with no kinds here)"""
    for row in ROWS:
        assert row.name in KINDS, f"write the kinds of string of {row.name} in KINDS"
        read = {notation for kind in KINDS[row.name] for notation in kind.reads}
        assert read == set(row.hole_notations), row.name
    assert set(WRITTEN) >= {notation for row in ROWS for notation in row.hole_notations}


@pytest.mark.parametrize("language", [row.name for row in ROWS])
def test_the_masked_source_keeps_exactly_the_code_of_the_holes_the_kind_reads(language):
    wrong = []
    for kind, notation, count, literal, read in _probes(language):
        masked = _masked(language, literal)
        if (MARK in masked) != read or "xx" in masked or "yy" in masked:
            wrong.append((kind, notation, count, "read" if read else "text", masked.splitlines()[1:-1]))
    assert wrong == [], wrong


@pytest.mark.parametrize("prefix", ["$$", "$$$"])
def test_a_kotlin_one_line_multi_dollar_string_reads_only_holes_of_its_count(prefix):
    """Ledger row N-78 (the look at N-53, F1): in a one-line string with a prefix of n dollars, as in its raw form, a
    run of fewer than n dollars is text and n dollars open a hole; the input is the look's"""
    lower = prefix[:-1]
    code = f'fun g() {{ w({prefix}"xx {lower}qq {lower}{{q.aa(1)}} {prefix}rr {prefix}{{s.bb(2)}} yy") }}\n'
    masked = masked_code(code, "kotlin")
    assert "qq" not in masked and "aa" not in masked and "xx" not in masked and "yy" not in masked, masked
    assert "rr" in masked and "s.bb(2)" in masked, masked
    assert masked.startswith(f"fun g() {{ w({prefix}\""), masked


def test_python_s_f_string_holes_are_read_in_the_masked_source():
    """Ledger row N-54 (the designer's answer 7 of 2026-12-19, (a); design K13, line L1): the custom patterns read the
    code of a field in the lines of mask_python, and the body hash reads it in masked_code, as Python's ast checks
    read it; the text around it stays blank. The row's cell names the field"""
    assert ROW["python"].hole_notations == ("{...}",)
    first, second = ('def g(q):\n    w(f"xx {%s} yy")\n    return q\n' % code for code in ("q.aa(1)", "q.aa(1, 2)"))
    assert normalised_tokens(first, "python", "g") != normalised_tokens(second, "python", "g")
    assert "aa" in "".join(mask_python(first)) and "xx" not in "".join(mask_python(first))


def _lexicon_reads(tree):
    """The keys read from a lexicon in code: lexicon.get("key") and lexicon["key"], where the lexicon is a name or an
    attribute called lexicon"""
    def is_lexicon(node):
        return (isinstance(node, ast.Name) and node.id == "lexicon") or (
            isinstance(node, ast.Attribute) and node.attr == "lexicon")

    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
                and is_lexicon(node.func.value) and node.args and isinstance(node.args[0], ast.Constant):
            yield node.args[0].value
        elif isinstance(node, ast.Subscript) and is_lexicon(node.value) and isinstance(node.slice, ast.Constant):
            yield node.slice.value


def test_every_key_of_the_lexicons_is_read():
    """A key of source_masking._LEXICONS that no code of the package reads states a fact nobody asks (the draft's
    finding: templates and interpolation said holes and were read nowhere; comment_continuation the same). The reads
    are counted in the syntax tree, so a comment or a docstring that names a read does not count"""
    from headrace.source_masking import _LEXICONS
    read = {key for path in (ROOT / "src" / "headrace").rglob("*.py")
            for key in _lexicon_reads(ast.parse(path.read_text(encoding="utf-8")))}
    keys = {key for lexicon in _LEXICONS.values() for key in lexicon}
    assert keys - read == set()


def test_a_read_named_only_in_a_comment_or_a_string_is_no_read():
    source = ('# lexicon.get("in_a_comment")\n"""lexicon.get("in_a_docstring")"""\n'
              'x = lexicon.get("in_code")\ny = lexicon["in_a_subscript"]\nz = other.get("not_a_lexicon")\n')
    assert set(_lexicon_reads(ast.parse(source))) == {"in_code", "in_a_subscript"}


# --- GUIDE's paragraph on parsing --------------------------------------------------------------------------------

# Where a language's sentence of the paragraph begins: its title(s) and "is parsed" / "are parsed"
_SENTENCE_HEAD = re.compile(r"(?:^|(?<=\. ))((?:[A-Z][\w#+]*)(?: and [A-Z][\w#+]*)?)(?: \([^)]*\))? (?:is|are) "
                            r"(?:always )?parsed")


def _parsing_sentences():
    """The paragraph of GUIDE.md that says how each language is parsed, cut at each language's sentence: the titles
    that head a sentence -> its text up to the next"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    paragraph = next(line for line in readme.splitlines() if line.startswith("Python is always parsed"))
    heads = list(_SENTENCE_HEAD.finditer(paragraph))
    return {head.group(1): paragraph[head.start():following.start() if following else len(paragraph)]
            for head, following in zip(heads, heads[1:] + [None])}


# The notations a language's sentence does not name because the designer ruled that the sentence stays as it is:
# Swift's ("Keep Swift's sentence as it is; it was right", his answer 5 of 2026-12-12, before the column named the
# raw string's hole \#(...) apart; whether the sentence is to name it is a question for him, through the lead)
KEPT_AS_RULED = {"Swift": ("\\#(...)",)}


def test_readme_names_each_notation_in_its_language_s_sentence():
    sentences = _parsing_sentences()
    for row in ROWS:
        if not row.hole_notations:
            continue
        sentence = next((text for titles, text in sentences.items() if row.title in titles.split(" and ")), "")
        assert sentence, f"GUIDE's paragraph on parsing has no sentence for {row.title}"
        missing = [notation for notation in row.hole_notations
                   if f"`{notation}`" not in sentence and notation not in KEPT_AS_RULED.get(row.title, ())]
        assert missing == [], f"GUIDE's sentence for {row.title} does not name {missing}"


def test_what_the_ruled_sentence_leaves_unnamed_is_a_notation_of_the_column_and_unnamed():
    """KEPT_AS_RULED names only notations of the column that the sentence indeed leaves out: when the sentence or
    the column changes, the exception goes"""
    sentences = _parsing_sentences()
    for title, notations in KEPT_AS_RULED.items():
        row = next(row for row in ROWS if row.title == title)
        sentence = next(text for titles, text in sentences.items() if title in titles.split(" and "))
        for notation in notations:
            assert notation in row.hole_notations and f"`{notation}`" not in sentence, (title, notation)


# --- docs/LANGUAGES.md ---------------------------------------------------------------------------------------------

def test_the_languages_document_prints_the_column():
    """The printer of docs/LANGUAGES.md writes a short section below the matrix and its legend (the legend's readers
    take its "- " lines after "The engines:", and the section has none): one line for each language whose cell names
    notations, written from the cell, and one sentence for the others; nothing written by hand
    (tests/test_write_language_matrix.py holds the committed file to the printer)"""
    from headrace import core_language_matrix
    document = core_language_matrix.document()
    assert core_language_matrix.HOLES_HEADING + "\n" in document
    section = document[document.index(core_language_matrix.HOLES_HEADING):]
    assert document.index("The engines:\n\n") < document.index(core_language_matrix.HOLES_HEADING)
    assert not [line for line in section.splitlines() if line.startswith("- ")]
    rows = [line for line in section.splitlines() if line.startswith("| ") and not line.startswith("| Language")]
    assert rows == [f"| {row.title} | " + ", ".join(f"`{notation}`" for notation in row.hole_notations) + " |"
                    for row in ROWS if row.hole_notations]
    assert core_language_matrix.NO_HOLES in section
