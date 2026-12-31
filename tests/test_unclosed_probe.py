"""AZL-31, held on the probe (tests/conformance/unclosed_probe.py: each language's sample, brackets alone and in
combinations, each language's literals and comments, six positions, R with and without the r section; for Go, Java,
Kotlin, Rust and R a file that ends inside a dangerous call, ledger row C09-20):

- complete: every check whose findings shrink is named by a note (its own, such as tree-sitter's, or the note of code
  that does not close), and no variant loses a finding where the program finds the code closing;
- witnessed: every check a cell of core_unclosed.AFFECTED names finds less in some variant of that shape;
- a note names only a check of its cell, and none is given when nothing but comments follows the line (a literal or
  comment left open on the last line of code; a closer too many there puts the doubt at the group it may belong to)."""
import pytest

from conformance.unclosed_probe import LITERAL_LINES, runs
from headrace import tree_sitter_parser
from headrace.core_unclosed import AFFECTED, affected_checks

MEASURED = tree_sitter_parser.get_tree_sitter_parser().is_available()


@pytest.fixture(scope="module")
def probe(tmp_path_factory):
    found = {}
    for run in runs(tmp_path_factory.mktemp):
        found.setdefault(run.language, []).append(run)
    return found


def _named(check, notes) -> bool:
    return any(note.startswith((f"{check} for ", f"{check} (")) for note in notes)


@pytest.mark.parametrize("language", list(LITERAL_LINES))
def test_every_check_that_finds_less_is_named(language, probe):
    silent = [(run.variant, run.line, run.position, check) for run in probe[language] for check in run.lost
              if not _named(check, run.notes)]
    assert silent == []


@pytest.mark.parametrize("language", list(LITERAL_LINES))
def test_a_note_names_only_a_check_of_its_cell_and_needs_code_after_its_line(language, probe):
    for run in probe[language]:
        assert run.noted <= set(affected_checks(language, run.shape)), (run.line, run.position, run.noted)
        if run.position in ("last", "before_padding") and run.shape != "brackets":
            assert run.noted == frozenset(), (run.line, run.position, run.noted)


# The cells of core_unclosed.AFFECTED that the probe can no longer witness, each with its reason and the test that
# holds it instead (the lead's ruling of 2026-12-12 on repair/rf3: the note stays while one case can still lose)
UNWITNESSED = {
    ("kotlin", "line", "forbidden patterns"):
        "the code of a template is code (answer 5 of 2026-12-12): the probe's `\"a ${` no longer hides the call on "
        "the next line; what a LINE shape can still hide is the rest of the line after the } that closes such a "
        "template, which the probe's lines cannot reach; held by tests/test_interpolation_holes.py::"
        "test_kotlin_a_call_after_a_template_closed_on_a_cut_line_is_lost_and_said",
}


@pytest.mark.parametrize("language", list(LITERAL_LINES))
def test_every_check_of_a_cell_is_witnessed(language, probe):
    lost = {}
    for run in probe[language]:
        lost.setdefault(run.shape, set()).update(run.lost)
    for shape in AFFECTED[language]:
        for check in affected_checks(language, shape):
            if not MEASURED and language != "r" and check in ("function length", "duplicate bodies"):
                continue  # without tree-sitter these two carry their own note; ts3.12 witnesses them
            if (language, shape, check) in UNWITNESSED:
                continue  # held by its own test (see UNWITNESSED)
            assert check in lost.get(shape, set()), (shape, check)
