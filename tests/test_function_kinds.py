"""Every kind of function a family's reader records is measured by the function length check or named by its note
(queue row SR-1, the guard over the kinds; tests/conformance/function_kinds.py holds the kinds).

A run per kind, with a function of the kind longer than the limit: MEASURED gives a size finding that names it,
NOT_MEASURED gives the note whose row of language_checks.UNMEASURED_SHAPES names it. Where the extra is missing and the
language's function length is tree-sitter's, the extra's note speaks for a measured kind instead. A kind that is neither
(UNSAID) is a finding reported to the lead, held as a strict expected failure until it is repaired; it fails at the
assertion that the kind is measured or named, and is skipped where whether it is measured needs the extra."""
from pathlib import Path

import pytest

from conformance.function_kinds import KINDS, NO_NOTE_WITHOUT_THE_EXTRA, UNSAID, UNSAID_BECAUSE, row
from conformance.kind_samples import TREE_READ
from conformance.function_shapes import MEASURED, NOT_MEASURED, SHAPE_LIMIT
from conformance.languages import MARKERS
from headrace import Headrace
from headrace.core_analysis_mode import function_length_unmeasured_here
from headrace.core_language_notes import ShapesNote
from headrace.language_checks import UNMEASURED_SHAPES
from headrace.languages import LANGUAGE_NAMES


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def kind_results(tmp_path_factory):
    """(language, kind) -> the check result of the kind's file, one project per language"""
    results = {}
    for language, kinds in KINDS.items():
        files = dict(next(iter(MARKERS[language].values())))
        files.update({kind.path: kind.text for kind in kinds.values()})
        files[".headrace/rules.yaml"] = (f"language: {language}\nsize:\n  max_function_lines: {SHAPE_LIMIT}\n"
                                       "test_presence:\n  enabled: false\n")
        guard = Headrace(str(_write(tmp_path_factory.mktemp(f"kinds_{language}"), files)))
        results.update({(language, name): guard.check_file(kind.path) for name, kind in kinds.items()})
    return results


def _case(language: str, kind: str):
    item = KINDS[language][kind]
    if item.documents == UNSAID:
        return pytest.param(language, kind, marks=pytest.mark.xfail(
            strict=True, reason=f"{UNSAID}: {UNSAID_BECAUSE[language]}"))
    if _no_note_here(language, kind):
        return pytest.param(language, kind, marks=pytest.mark.xfail(strict=True, reason=NO_NOTE_WITHOUT_THE_EXTRA))
    return pytest.param(language, kind)


def _no_note_here(language: str, kind: str) -> bool:
    """TREE_RULE without the extra: a kind read from the tree in a file in which the rules recognize no function"""
    from headrace.checkers.duplication_content import declared_functions
    item = KINDS[language][kind]
    return ((language, row(language, kind)) in TREE_READ and item.documents == NOT_MEASURED
            and function_length_unmeasured_here(language, item.path) is not None
            and not declared_functions(item.text, language))


def test_every_kind_left_unsaid_has_its_reason():
    """A kind neither measured nor named is so for a stated reason of its language (queue row KN-1)"""
    assert {language for language, kinds in KINDS.items() for kind in kinds.values() if kind.documents == UNSAID} \
        <= set(UNSAID_BECAUSE)


def test_every_language_has_its_kinds():
    assert set(KINDS) == set(LANGUAGE_NAMES)
    assert all(kind.documents in (MEASURED, NOT_MEASURED, UNSAID) for kinds in KINDS.values() for kind in kinds.values())


def test_every_kind_the_csharp_reader_records_has_a_sample():
    """The kinds of the C# recognizer's function records (csharp_records.CsharpFunction.kind) are all reached by
    the samples: a kind the reader adds without a sample fails here"""
    from headrace.csharp_symbols import csharp_symbols
    recorded = {function.kind for kind in KINDS["csharp"].values() for function in csharp_symbols(kind.text).functions}
    assert recorded == {"method", "constructor", "destructor", "operator", "local"}


def test_every_unmeasured_shape_is_a_kind():
    """Every row of UNMEASURED_SHAPES names at least one kind of the table"""
    for language, shapes in UNMEASURED_SHAPES.items():
        named = {row(language, kind) for kind, item in KINDS[language].items() if item.documents == NOT_MEASURED}
        assert named == set(shapes), language


@pytest.mark.parametrize("language,kind", [_case(language, kind) for language in sorted(KINDS)
                                           for kind in KINDS[language]])
def test_every_kind_of_function_is_measured_or_named(language, kind, kind_results):
    item = KINDS[language][kind]
    result = kind_results[(language, kind)]
    found = any(v.type == "size" and f"'{item.name}'" in v.message and "exceeds" in v.message
                for v in result.violations)
    named = any(isinstance(note, ShapesNote) and note.check == "function length" and row(language, kind) in note.shapes
                for note in result.skipped_checks)
    tree = (language, row(language, kind)) in TREE_READ  # named where the tree is read (KN-1)
    unmeasured_here = function_length_unmeasured_here(language, item.path) is not None
    if item.documents == NOT_MEASURED and not (tree and unmeasured_here):  # the shape's note (a tree row's: with the extra)
        assert named and not found and row(language, kind) in UNMEASURED_SHAPES[language], result.skipped_checks
    elif unmeasured_here:  # the extra's note speaks for the kind
        if item.documents == UNSAID:
            pytest.skip(f"{UNSAID}: whether the kind is measured needs the tree-sitter extra")
        extra = any(str(note).startswith("function length for ") and "tree-sitter" in str(note)
                    for note in result.skipped_checks)
        assert extra, result.skipped_checks  # _no_note_here: none where no function is recognized (TREE_RULE)
    else:
        assert found or named, f"{UNSAID}: {[v.message for v in result.violations]} {result.skipped_checks}"
        assert found, [v.message for v in result.violations]
