"""The words of the test-file finding by the form of test_presence.patterns in effect (the review's reading 3 of the
stream append, class I; the lead's answer of 2026-12-03): one function says what was looked for and what was read.
The default names: "no test file named after this file was found (the check goes by file name[ and reads ...])"; a
plain list: "no test file matching test_presence.patterns was found[ (the check reads ...)]"; the append form: both,
joined. What was read comes from language_checks.TEST_FILE_READS, whose row says what the reading serves: under a plain
list a reading that serves the built-in names alone (Go's //go:build line) is no reading, so Go's finding names none.
The run goes over every language of the language table and the three forms."""
import pytest

from headrace import Headrace
from headrace.language_checks import BUILT_IN_NAMES, TEST_FILE_READS
from headrace.language_table import ROWS
from test_test_file_reads import SAMPLES

FORMS = ("default", "list", "append")


def _value(form: str):
    pattern = "nomatch_{stem}.{ext}"
    return None if form == "default" else [pattern] if form == "list" else {"append": [pattern]}


def expected_words(language: str, form: str) -> str:
    reading = TEST_FILE_READS.get(language)
    if form == "default":
        return ("no test file named after this file was found (the check goes by file name"
                + (f" and reads {reading})" if reading else ")"))
    if form == "list":
        read = reading if reading and reading.serves != BUILT_IN_NAMES else None
        return "no test file matching test_presence.patterns was found" + (f" (the check reads {read})" if read else "")
    return ("no test file named after this file or matching test_presence.patterns was found (the check goes by file "
            "name and by test_presence.patterns" + (f" and reads {reading})" if reading else ")"))


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("language", [row.name for row in ROWS])
def test_the_finding_says_what_was_looked_for_and_what_was_read(tmp_path, language, form):
    markers, rel, needs_a_test, _ = SAMPLES[language]
    value = _value(form)
    rules = "test_presence:\n  enabled: true\n" + ("" if value is None else f"  patterns: {value!r}\n".replace("'", '"'))
    for path, text in {**markers, ".headrace/rules.yaml": rules, rel: needs_a_test}.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")
    found = [v for v in Headrace(str(tmp_path)).check_file(rel).violations if v.type == "test_presence"]
    assert [v.message for v in found] == [expected_words(language, form)]


def test_under_a_list_go_s_finding_names_no_reading():
    assert TEST_FILE_READS["go"].serves == BUILT_IN_NAMES
    assert expected_words("go", "list") == "no test file matching test_presence.patterns was found"
    assert all(reading.serves != BUILT_IN_NAMES for language, reading in TEST_FILE_READS.items() if language != "go")


def test_every_row_keeps_what_it_serves_through_a_copy_and_a_pickle():
    """A row of TEST_FILE_READS is a row of two fields (CodeReading: the words and what they serve), whose str() gives
    the words: a copy, a deep copy and a pickle keep both (the short look at 5e55f5a0, class C)"""
    import copy
    import pickle
    for language, reading in TEST_FILE_READS.items():
        for kept in (copy.copy(reading), copy.deepcopy(reading), pickle.loads(pickle.dumps(reading)),
                     copy.deepcopy({language: reading})[language]):
            assert (str(kept), kept.serves) == (str(reading), reading.serves), language


def test_code_read_says_it_returns_the_row():
    """code_read returns a row of TEST_FILE_READS (CodeReading, the words and what they serve), and its annotation
    says so, not a str (the review of patterns-dispatch, L4)"""
    import typing
    from headrace.checkers.coverage_rules import code_read
    from headrace.language_checks import CodeReading
    assert typing.get_type_hints(code_read)["return"] == typing.Optional[CodeReading]
    assert type(code_read("cmd/main.go")) is CodeReading and code_read("README") is None
