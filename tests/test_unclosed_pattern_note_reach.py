"""The forbidden-pattern check's note of code that does not close is TRUE (ledger row C09-20, design K3 line R4; the
lead's ruling 1 after the look at k3-r4): the note says that the check reads the code after the line by its structure,
so it may have found less. The built-in dangerous calls read calls by their brackets and their quoting; a custom
pattern reads the masked lines one by one, which the quoting decides and a bracket does not. So:

- brackets that do not close: a note only where the dangerous calls are read for the file's language;
- quoting that does not close: where the dangerous calls are read, or a custom pattern applies to the language;
- a custom pattern of another language only, dangerous calls off: the check looks for nothing in the file, no note.

Decided once, by checkers.patterns.ForbiddenPatternChecker.reads_by_structure, which core_unclosed asks."""
from pathlib import Path

import pytest

from conformance.language_samples import RULES, SAMPLES
from headrace import Headrace
from headrace.checkers.duplication import LANGUAGE_LABELS
from headrace.source_closure import BRACKETS, LINE, OPEN, QUOTING, unclosed_structure

# The languages whose bracket cell of core_unclosed.AFFECTED names the forbidden-pattern check; every language's
# cell of a literal or comment left open names it
BRACKET_LANGUAGES = ["go", "java", "kotlin", "rust", "r", "csharp", "swift", "cpp"]
QUOTING_LANGUAGES = BRACKET_LANGUAGES + ["php", "javascript", "typescript"]
# The forbidden_patterns section of each row of the rules
DANGEROUS_ON = "forbidden_patterns:\n  dangerous_calls: true\n"
CUSTOM_HERE = "forbidden_patterns:\n  custom:\n    - id: marker\n      regex: FORBIDDEN_MARKER\n"
CUSTOM_ELSEWHERE = CUSTOM_HERE + "      languages: [python]\n"
# The line put before the long function: a bracket never closed, a comment (R: a string) left open to the end
LINES = {BRACKETS: "(", QUOTING: "/* abc"}


def _written(root: Path, language: str, forbidden: str, inserted: list):
    """The sample project of language with forbidden as its forbidden_patterns section, and its subject with the lines
    inserted put right before the long function: (guard, subject path, the subject's code, the code with them)"""
    sample = SAMPLES[language]
    rel = sample["subject"]
    rules = RULES.format(language=language, views=sample["views"], repositories=sample["repositories"])
    rules = rules[:rules.index("forbidden_patterns:\n")] + forbidden
    for path, text in {**sample["files"], ".headrace/rules.yaml": rules}.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    code = sample["files"][rel]
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if "unction" in text and ("Bad" in text or "bad_" in text or
                                                                          "BAD" in text))
    return Headrace(str(root)), rel, code, "\n".join(lines[:at] + inserted + lines[at:])


def _left_open(language: str) -> str:
    return '"abc' if language == "r" else LINES[QUOTING]  # R has no block comment


def _broken(root: Path, language: str, forbidden: str, kind: str):
    """The sample project of language with forbidden as its forbidden_patterns section, and its subject with the line
    of kind put right before the long function: (guard, subject path, broken code)"""
    line = _left_open(language) if kind == QUOTING else LINES[kind]
    guard, rel, _, broken = _written(root, language, forbidden, [line])
    found = unclosed_structure(broken, language, rel)
    assert found is not None and found.kind == kind and found.followed  # the shape the row is about
    assert kind == BRACKETS or found.shape == OPEN
    return guard, rel, broken


def _pattern_notes(guard, rel: str, broken: str, language: str) -> list:
    start = f"forbidden patterns for {LANGUAGE_LABELS[language]} ("
    return [str(note) for note in guard.check_new_code(rel, broken).skipped_checks
            if str(note).startswith(start) and "close" in str(note)]


@pytest.mark.parametrize("language", BRACKET_LANGUAGES)
def test_brackets_with_the_dangerous_calls_read_give_the_note(language, tmp_path):
    guard, rel, broken = _broken(tmp_path, language, DANGEROUS_ON, BRACKETS)
    assert len(_pattern_notes(guard, rel, broken, language)) == 1


@pytest.mark.parametrize("language", BRACKET_LANGUAGES)
def test_brackets_with_only_a_custom_pattern_give_no_note(language, tmp_path):
    guard, rel, broken = _broken(tmp_path, language, CUSTOM_HERE, BRACKETS)
    assert _pattern_notes(guard, rel, broken, language) == []


@pytest.mark.parametrize("language", BRACKET_LANGUAGES)
def test_brackets_with_a_custom_pattern_of_another_language_give_no_note(language, tmp_path):
    guard, rel, broken = _broken(tmp_path, language, CUSTOM_ELSEWHERE, BRACKETS)
    assert _pattern_notes(guard, rel, broken, language) == []


@pytest.mark.parametrize("language", QUOTING_LANGUAGES)
def test_quoting_with_the_dangerous_calls_read_gives_the_note(language, tmp_path):
    guard, rel, broken = _broken(tmp_path, language, DANGEROUS_ON, QUOTING)
    assert len(_pattern_notes(guard, rel, broken, language)) == 1


@pytest.mark.parametrize("language", QUOTING_LANGUAGES)
def test_quoting_with_a_custom_pattern_of_the_language_gives_the_note(language, tmp_path):
    guard, rel, broken = _broken(tmp_path, language, CUSTOM_HERE, QUOTING)
    assert len(_pattern_notes(guard, rel, broken, language)) == 1


@pytest.mark.parametrize("language", QUOTING_LANGUAGES)
def test_quoting_with_a_custom_pattern_of_another_language_gives_no_note(language, tmp_path):
    guard, rel, broken = _broken(tmp_path, language, CUSTOM_ELSEWHERE, QUOTING)
    assert _pattern_notes(guard, rel, broken, language) == []


def _marker_found(result) -> bool:
    """Whether the custom pattern marker (the sample rules' one) is found: its message names it"""
    return any(str(v.message).startswith("forbidden pattern 'marker'") for v in result.violations)


@pytest.mark.parametrize("language", BRACKET_LANGUAGES)
def test_quoting_left_open_after_a_stray_bracket_gives_the_note_with_a_custom_pattern(language, tmp_path):
    """The look's k3r4b-1: a closing bracket that closes nothing comes first, so the structure the note names is the
    brackets; but the quoting is left open after it, so the custom pattern loses the code after it (its marker is not
    found) and the check says so: the quoting answers wherever it does not close in the file"""
    guard, rel, code, broken = _written(tmp_path, language, CUSTOM_HERE, [")", _left_open(language)])
    found = unclosed_structure(broken, language, rel)
    assert found is not None and found.kind == BRACKETS and found.followed  # the first structure: the brackets
    assert _marker_found(guard.check_new_code(rel, code))  # the custom pattern's own finding on the subject ...
    assert not _marker_found(guard.check_new_code(rel, broken))  # ... lost after the quoting left open
    assert len(_pattern_notes(guard, rel, broken, language)) == 1


@pytest.mark.parametrize("language", BRACKET_LANGUAGES)
def test_quoting_left_open_after_a_stray_bracket_gives_no_note_for_another_language_s_pattern(language, tmp_path):
    guard, rel, _, broken = _written(tmp_path, language, CUSTOM_ELSEWHERE, [")", _left_open(language)])
    assert _pattern_notes(guard, rel, broken, language) == []


# The languages of BRACKET_LANGUAGES whose one-line literals end at their line break (Rust's and R's span lines)
ONE_LINE_LANGUAGES = ["go", "java", "kotlin", "csharp", "swift", "cpp"]


@pytest.mark.parametrize("language", ONE_LINE_LANGUAGES)
def test_a_one_line_literal_cut_after_a_stray_bracket_gives_the_note_with_a_custom_pattern(language, tmp_path):
    """The look's k3r4d-4: docs/API.md and the CHANGELOG say that the quoting left open after the stray bracket may be
    a one-line literal cut by its line break"""
    guard, rel, _, broken = _written(tmp_path, language, CUSTOM_HERE, [")", '"abc'])
    found = unclosed_structure(broken, language, rel)
    assert found is not None and found.kind == BRACKETS and found.followed
    assert len(_pattern_notes(guard, rel, broken, language)) == 1


@pytest.mark.parametrize("language", ["php", "javascript", "typescript"])
def test_quoting_left_open_after_a_stray_bracket_is_a_known_silence_of_php_and_js_ts(language, tmp_path):
    """The look's k3r4d-1 (README, Known limitations): the first structure, the brackets, decides, and the bracket cell
    of these languages does not name the check: the custom pattern loses its finding and no note says so. The twin,
    the comment alone, is noted (test_quoting_with_a_custom_pattern_of_the_language_gives_the_note)"""
    guard, rel, code, broken = _written(tmp_path, language, CUSTOM_HERE, [")", _left_open(language)])
    found = unclosed_structure(broken, language, rel)
    assert found is not None and found.kind == BRACKETS and found.followed
    assert _marker_found(guard.check_new_code(rel, code))
    assert not _marker_found(guard.check_new_code(rel, broken))
    assert _pattern_notes(guard, rel, broken, language) == []


@pytest.mark.parametrize("forbidden, noted", [(CUSTOM_HERE, 1), (CUSTOM_ELSEWHERE, 0)],
                         ids=["of-kotlin", "of-another-language"])
def test_a_kotlin_one_line_literal_cut_by_its_line_break_is_quoting(forbidden, noted, tmp_path):
    """The look's k3r4b-x2: Kotlin's cell of a one-line literal cut by its line break names the check; that shape is
    quoting, so a custom pattern of Kotlin gives the note and one of another language only does not"""
    guard, rel, _, broken = _written(tmp_path, "kotlin", forbidden, ['    val s = "abc'])
    found = unclosed_structure(broken, "kotlin", rel)
    assert found is not None and found.kind == QUOTING and found.shape == LINE and found.followed
    assert len(_pattern_notes(guard, rel, broken, "kotlin")) == noted
