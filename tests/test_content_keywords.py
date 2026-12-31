"""content_keywords: the keyword tables of the body normalisation, moved unchanged out of content_hash (self-compliance
design D-lexers, section 4.2), which re-exports them. The digest of the tables was taken from content_hash before the
move; Python's own table is the keyword module's list, whatever the interpreter."""
import keyword

from _split import assert_moved, headrace_imports
from headrace import content_hash, content_keywords
from headrace.content_keywords import _C_LIKE, KEYWORD_NOT_TYPE, KEYWORDS, PRIMITIVE_TYPES
from headrace.r_records import KEYWORDS as R_KEYWORDS
from test_source_masking import _digest

MOVED = ("PRIMITIVE_TYPES", "KEYWORD_NOT_TYPE", "_C_LIKE", "KEYWORDS")


def test_the_tables_moved_unchanged_and_content_hash_offers_them():
    assert_moved(content_hash, content_keywords, MOVED)
    assert content_hash._R_KEYWORDS is KEYWORDS["r"] is R_KEYWORDS


def test_the_tables_are_the_characterized_ones():
    tables = [sorted(PRIMITIVE_TYPES), sorted((family, sorted(words)) for family, words in KEYWORD_NOT_TYPE.items()),
              _C_LIKE, sorted((family, sorted(words)) for family, words in KEYWORDS.items() if family != "python")]
    assert _digest(tables) == "403b36be2f5e852f"
    assert KEYWORDS["python"] == frozenset(keyword.kwlist)


def test_every_table_is_frozen_and_every_family_kept_as_keyword_has_a_table():
    assert isinstance(PRIMITIVE_TYPES, frozenset)
    assert all(isinstance(words, frozenset) for words in [*KEYWORDS.values(), *KEYWORD_NOT_TYPE.values()])
    assert set(KEYWORD_NOT_TYPE) <= set(KEYWORDS)


def test_the_module_is_a_leaf_below_content_hash():
    """It imports only r_records and masking_lexicon (Kotlin's hard keywords, the lead's ruling P3 of 2026-12-18; both
    leaves) from Headrace, and content_hash no longer imports the keyword module (only the tables read it)"""
    assert headrace_imports(content_keywords.__file__) == {"r_records", "masking_lexicon"}
    assert not hasattr(content_hash, "keyword")


def test_the_jvm_family_reads_kotlin_s_hard_keywords_from_the_lexicon():
    """The lead's ruling P3 of 2026-12-18: Kotlin's hard keywords are written once in the product, in the lexicon
    (masking_lexicon.HARD_KEYWORDS); the family's table is Java's keywords, those hard keywords read from the lexicon,
    and Kotlin's soft keywords and modifiers, which hold none of them. Java's keywords stay Java's (class, if and
    while are Java's too); the set is the one it was (the digest of test_the_tables_are_the_characterized_ones)"""
    from headrace.masking_lexicon import HARD_KEYWORDS
    java = getattr(content_keywords, "_JAVA_KEYWORDS", frozenset())
    kotlin_soft = getattr(content_keywords, "_KOTLIN_SOFT_KEYWORDS", frozenset())
    assert java and kotlin_soft and not kotlin_soft & HARD_KEYWORDS["kotlin"]
    assert KEYWORDS["jvm"] == java | HARD_KEYWORDS["kotlin"] | kotlin_soft
