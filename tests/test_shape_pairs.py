"""The shape readers of Swift and C# against the grammar over generated member pairs (queue row SR-1, round 2; the
review's section 9): for each of the two families, every pair of tests/conformance/shape_pairs.py is read by the reader and
compared with the grammar's reading recorded in tests/conformance/shape_pairs_known.json (where tree-sitter is
installed, the recording is held to the live reading too). The pairs that still disagree are the file's list, each
with its cause; the list may only shrink: a disagreement the list does
not hold fails (a regression), and a listed pair that now agrees fails until the list is written again, shorter:

    python tests/conformance/shape_pairs.py [--base-src <src of the main the branch started from>]

(the writer refuses a list that gains a pair the base reader agreed on).
A pair is added only by the lead, with a reason, seen by an independent look (L2), by writing it into
shape_pairs_known.json by hand (a pair the reader does read otherwise than the grammar, with a cause that CAUSES
holds and the counts "disagree" and "by cause" moved with it); the writer then keeps it as a listed pair."""
from collections import Counter

import pytest

from conformance import shape_pairs
from headrace import tree_sitter_parser

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
KNOWN = shape_pairs.load()
WRITE_AGAIN = "write the list again: python tests/conformance/shape_pairs.py (in an environment with tree-sitter)"


def _family(family: str) -> dict:
    assert family in KNOWN.get("families", {}), f"{family}: no recorded pairs; {WRITE_AGAIN}"
    return KNOWN["families"][family]


@pytest.mark.parametrize("family", shape_pairs.FAMILIES)
def test_the_recording_belongs_to_the_generated_pairs(family):
    """A form added to or removed from the tables changes the pairs: the recording is made again with them"""
    assert _family(family)["digest"] == shape_pairs.digest(family), WRITE_AGAIN


@pytest.mark.parametrize("family", shape_pairs.FAMILIES)
def test_no_pair_disagrees_with_the_grammar_but_the_listed_ones(family):
    """The reader against the recorded grammar's reading, pair by pair: the disagreements are exactly the list"""
    recorded = _family(family)
    found = {(tuple(key), shape): kind for key, shape, kind in shape_pairs.disagreements(family, recorded["readings"])}
    listed = {(tuple(row[0]), row[1]): row[2] for row in recorded["pairs"]}
    new = sorted((key, shape, kind) for (key, shape), kind in found.items() if listed.get((key, shape)) != kind)
    assert not new, f"{len(new)} pairs disagree with the grammar and are not listed (a regression), the first: {new[:5]}"
    gone = sorted(pair for pair in listed if pair not in found)
    assert not gone, f"{len(gone)} listed pairs now agree: {WRITE_AGAIN}, shorter; the first: {gone[:5]}"


@pytest.mark.parametrize("family", shape_pairs.FAMILIES)
def test_every_listed_pair_has_its_cause_and_the_counts_are_the_list(family):
    recorded = _family(family)
    causes = {words for listed, words, _ in shape_pairs.CAUSES if listed == family}
    assert all(row[3] in causes and shape_pairs.cause_of(family, tuple(row[0]), row[1]) == row[3]
               for row in recorded["pairs"])
    assert recorded["by cause"] == dict(Counter(row[3] for row in recorded["pairs"]))
    assert recorded["disagree"] == len(recorded["pairs"])
    assert all(len(row) == 4 for row in recorded["pairs"])
    assert recorded["compared"] == len(recorded["readings"]) * len(shape_pairs.SHAPES[family])


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
@pytest.mark.parametrize("family", shape_pairs.FAMILIES)
def test_the_recorded_reading_is_the_grammars(family):
    """Where tree-sitter is installed, the recorded reading is what the grammar reads now (a file it reads with an
    error is left out of both)"""
    assert shape_pairs.readings(family) == _family(family)["readings"], WRITE_AGAIN


def test_the_documents_name_every_listed_cause():
    """GUIDE.md and the CHANGELOG say that the readers follow the grammar on the generated forms apart from the listed
    causes, and name each cause the list holds, in a user's words (review L4: no unbounded "as the grammar reads it")"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    texts = {name: (root / name).read_text(encoding="utf-8") for name in ("docs/GUIDE.md", "docs/CHANGELOG.md")}
    listed = {row[3] for data in KNOWN["families"].values() for row in data["pairs"]}
    for cause in listed:
        assert all(shape_pairs.CAUSE_PHRASES[cause] in text for text in texts.values()), cause
    assert not any("as the language's grammar reads it" in text for text in texts.values())


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's token kinds need the tree-sitter extra")
def test_every_token_kind_of_the_swift_grammar_has_its_role_at_a_line_break():
    from conformance import line_tokens
    assert [token for token in line_tokens.swift_grammar_tokens() if not line_tokens.swift_role(token)] == []


def test_every_form_the_reader_reads_rightly_against_the_grammar_has_its_reason():
    """The third kind of entry (shape_pairs.READER_RIGHT): each names its cause and gives its reason, and the reader
    answers its sample as recorded; a second entry without a reason fails here"""
    assert [entry["sample"] for entry in shape_pairs.READER_RIGHT
            if not (entry.get("cause") and entry.get("reason"))] == []
    for entry in shape_pairs.READER_RIGHT:
        assert entry["reader"] != entry["grammar"], entry["cause"]
        assert shape_pairs.reader_reading(entry["family"], entry["sample"]) == entry["reader"], entry["cause"]


@pytest.mark.skipif(not HAS_TREE_SITTER, reason="the grammar's reading needs the tree-sitter extra")
def test_the_grammar_reads_each_reader_right_sample_as_recorded():
    found = shape_pairs.parsers()
    for entry in shape_pairs.READER_RIGHT:
        assert shape_pairs.grammar_reading(entry["family"], entry["sample"], found) == entry["grammar"], entry["cause"]
