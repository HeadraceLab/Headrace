"""The lexical forms of every masked language (repair line R-F, ruling 12 of design-repair-rf-20261212.md): for each
language the program reads through a masker and each kind of lexical rule, small programs that put a sentinel after
or inside the form, with whether the language reads the sentinel as code ("code") or as part of a comment or literal
("hidden"); or one row saying the kind does not occur in the language, with the specification's section that says so.

The rows are kept one file per family of the table of languages (tests/conformance/lexical_forms_<family>.py, the
family's name as language_table.FAMILY_ROWS writes it; design K13, the frame L0), so that a line that mends one
family's lexer flips rows in its own family's file and adds none elsewhere. This module holds the form of a row, the
kinds and the guard's helpers, and gathers the families' rows into ROWS; the family files are read through it.

The languages are derived, not listed: every language of the table of languages (language_table.ROWS), each read
through the one choice of a masker by language the checks ask, source_decoding.masked_code (ledger N-195: the table
asked the maskers by a road of its own, and Python and TypeScript had no row). A language without a row for a kind
fails (tests/test_lexical_forms.py), so a new language, or a new kind, is a row here and not a new bug. Python is read
as every other language, through masked_code, which asks Python's one lexer (python_syntax) since line L1 of design
K13 turned its known exceptions of ledger rows N-54 and N-194.

Kinds: `line_end` (what ends a line comment), `translation` (what the language translates before it forms tokens),
`hole` (a code region inside a literal), `dead_region` (a region the language skips but still lexes), and
`nested_comment` (whether a block comment nests), and `reader_offsets` (the text a reader slices at the masked
text's offsets agrees with the masked text wherever that text is code: the source itself, or for Java the text
masking_translation.readers_text gives, ruling 6 (A); every row of the table is held to it too); and, from design
K13 (the frame L0), `literal_end` (where a literal, a comment or a text region ends: an escape, a regular expression
told from a division, a raw string's run of quotes, the line ends of a string) and `name` (a name inside a hole is read
as the language reads its names, masking_lexicon.NAMES). The kind `encoding` (how the bytes become text) comes with the
decoding half of the line (branch repair/rf1-20261212).

Known exceptions are rows too, with expected set to what the program reads today and the reason in `note`. The
code of a hole is code in JavaScript and TypeScript, Kotlin, C# and PHP (the designer's answer 5 of 2026-12-12) and in
Swift (docs/GUIDE.md:836); not in every language that has holes: the designer corrected that wider reading of his answer
(the second round, 2026-12-19, question 7); Python's holes, the fields of its f-strings and t-strings, are read as
code since line L1 of design K13, which his answer of that day confirmed (a), the lexer pinned to one grammar."""
import importlib
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

KINDS = ("line_end", "translation", "hole", "dead_region", "nested_comment", "reader_offsets", "literal_end", "name")


class Row(NamedTuple):
    language: str
    kind: str
    name: str
    source: Optional[str]  # None: the kind does not occur in the language
    sentinel: str = ""
    expected: str = ""  # "code" or "hidden"
    note: str = ""  # the specification's section, or the ruling a known exception rests on


# The code of a hole is code in JavaScript and TypeScript, Kotlin, C# and PHP (the designer's answer 5 of 2026-12-12,
# C; his second round's question 7 says that answer did not speak of every language that has holes); the text of a
# string outside its holes, a string nested in a hole and a C# format clause stay masked
_HOLE = "answer 5 of 2026-12-12: the code of a hole is code"
_TEXT = "answer 5 of 2026-12-12: the text of a string outside its holes stays masked"
# The name of the row that states the known remainder of Kotlin's import reader (ledger N-49), beside the row of the
# absent import pair; tests/test_kotlin_import_header.py takes the remainder's input from it
KOTLIN_SCRIPT_REMAINDER = "a hole spanning lines in a statement before the first declaration"


# The places of src/headrace (module -> lines) that decide a name by a literal of their own for every language alike
# (the duplicate-body tokens, the called segment of a custom pattern), no family's: beside each family's NAME_SITES
# (tests/test_names_ask_the_lexicon.py), a list that only shrinks
NAME_SITES: Dict[str, int] = {"content_hash.py": 3, "checkers/patterns.py": 1}


def _absent(language: str, kind: str, why: str, name: str = "not in the language") -> Row:
    """A row of a form that does not occur in the language: the whole kind (the default name), or one form of a kind
    the language has (named), which cannot be written; no source, its reason in note. Where a test holds why, the
    note names it as tests/<file>.py::<test> (tests/test_lexical_forms.py holds that every test so named exists)"""
    return Row(language, kind, name, None, note=why)


def _source_is_the_readers_text(language: str, source: str = "x = 1;\n", sentinel: str = "x") -> Row:
    """The reader_offsets row of a language that translates nothing before it lexes: the readers slice the source"""
    return Row(language, "reader_offsets", "the source is the readers' text", source, sentinel, "code",
               "no translation: the readers slice the source itself")


def families() -> List[str]:
    """The families of the table of languages, each of which has its file of rows"""
    from headrace.language_table import FAMILY_ROWS
    return [row.name for row in FAMILY_ROWS]


def family_module(family: str):
    """The file of rows of a family (tests/conformance/lexical_forms_<family>.py)"""
    return importlib.import_module(f"conformance.lexical_forms_{family}")


ROWS: List[Row] = [row for family in families() for row in family_module(family).ROWS]


def languages() -> List[str]:
    """The languages of the table of languages (language_table.ROWS, read when asked), each of which the checks read
    through source_decoding.masked_code"""
    from headrace import language_table
    return [row.name for row in language_table.ROWS]


def missing_pairs(languages_read: List[str], rows: List[Row]) -> List[Tuple[str, str]]:
    """The (language, kind) pairs that have no row"""
    have: Set[Tuple[str, str]] = {(row.language, row.kind) for row in rows}
    return [(language, kind) for language in languages_read for kind in KINDS if (language, kind) not in have]


def masked(language: str, code: str) -> str:
    """code as the masked-text checks of language read it, never a road of the table's own: the one choice of a
    masker by language the checks ask (source_decoding.masked_code, read when asked), Python's included (its one
    lexer, python_syntax, which the custom patterns and the duplicate-body hash read too: design K13, line L1)"""
    from headrace import source_decoding
    return source_decoding.masked_code(code, language)


def reader_text(language: str, code: str) -> str:
    """The text the readers of language slice at the masked text's offsets"""
    from headrace.masking_translation import readers_text
    return readers_text(code, language)


def by_language() -> Dict[str, List[Row]]:
    found: Dict[str, List[Row]] = {}
    for row in ROWS:
        found.setdefault(row.language, []).append(row)
    return found
