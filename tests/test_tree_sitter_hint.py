"""The skipped-check note for a missing tree-sitter extra does not depend on the current directory (E2E P-013).

The note said `pip install '.[tree-sitter]'`, printed in the user's project, where `.` is the project (which may have
a pyproject.toml of its own), and gave the pip form only. It now names the extra with a placeholder for the Headrace
checkout and the three install forms: pip install, pipx install --force (which replaces an install) and uv tool
install. Every language's function length note and duplicate body note reads the same way. The placeholder is a
path, /path/to/headrace, without angle brackets, which Markdown would read as an HTML tag (`headrace check --format
markdown` prints the note), and the documents quote the hint in code spans (review R13, F22).
"""
from pathlib import Path

import pytest

from headrace import tree_sitter_parser
from headrace.skip_notes import (FUNCTION_LENGTH_SKIPS, UNMEASURED_FUNCTION_LENGTHS, content_tree_sitter_skip,
                               function_length_skip)

HINT = ("install the tree-sitter extra: '/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv "
        "tool install")
LABELS = sorted(FUNCTION_LENGTH_SKIPS)
ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ["README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md", "docs/CHANGELOG.md"]


@pytest.mark.parametrize("label", LABELS)
def test_the_note_names_the_checkout_and_the_three_install_forms(label):
    """Mutant: the note keeps "from the source checkout: pip install '.[tree-sitter]'" (the text at 79fd735a)"""
    assert function_length_skip(label, tree_sitter_parser.NOT_INSTALLED) == f"function length for {label} ({HINT})"
    assert content_tree_sitter_skip(label, tree_sitter_parser.NOT_INSTALLED) == f"duplicate bodies for {label} ({HINT})"


@pytest.mark.parametrize("label", LABELS)
def test_the_note_has_no_path_relative_to_the_working_directory(label):
    note = FUNCTION_LENGTH_SKIPS[label][tree_sitter_parser.NOT_INSTALLED]
    assert "'.[" not in note and '".[' not in note


def test_every_language_label_is_covered():
    assert {"JavaScript/TypeScript", "Go", "Java", "Kotlin", "Rust", "PHP", "C#", "Swift", "C++"} == set(LABELS)


def test_the_hint_has_no_angle_brackets():
    """An angle-bracket placeholder reads as an HTML tag in Markdown and vanishes when rendered. Mutant: the placeholder
    is `<Headrace checkout>` (the text at 992f53e4)"""
    notes = [FUNCTION_LENGTH_SKIPS[label][tree_sitter_parser.NOT_INSTALLED] for label in LABELS]
    for note in notes + [UNMEASURED_FUNCTION_LENGTHS]:
        assert "<" not in note and ">" not in note, note
    assert HINT in UNMEASURED_FUNCTION_LENGTHS


def test_the_documents_quote_the_hint_in_code_spans():
    """Every quote of the hint in README.md, the GUIDE, CONFIG.md, API.md and the CHANGELOG sits inside a code span. Mutant: a
    document quotes a note with the hint in double quotes (the text at 992f53e4)"""
    found = 0
    for name in DOCUMENTS:
        text = (ROOT / name).read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for index, part in enumerate(line.split("`")):
                if HINT in part:
                    found += 1
                    assert index % 2 == 1, f"{name}:{lineno}: the hint outside a code span"
    assert found >= 20, found
