"""The words Headrace writes when a second opinion gives no answer (headrace.core_second_opinion_reasons, moved out of
core_second_opinion by stream size-headroom with no change of behaviour): a sentence for every reason, what a person
does about it, the notes and the finding of a required opinion."""
from headrace import core_second_opinion_reasons as reasons


def test_every_reason_has_a_sentence_and_the_advice_names_only_reasons():
    words = (reasons.NOT_ENABLED, reasons.BAD_SETTING, reasons.NOT_FOUND, reasons.NOT_EXECUTABLE, reasons.FAILED,
             reasons.TIMED_OUT, reasons.OVER_MEMORY, reasons.TOO_MUCH_OUTPUT, reasons.NO_JSON, reasons.NO_MATCH,
             reasons.TOO_LARGE, reasons.DISABLED, reasons.OVER_BUDGET, reasons.CANNOT_TELL)
    assert set(reasons.REASONS) == set(words) and set(reasons.ADVICE) < set(words)
    assert reasons.LIMIT_FAILURES == (reasons.TIMED_OUT, reasons.OVER_MEMORY, reasons.TOO_MUCH_OUTPUT)
    assert all(advice.endswith("or set second_opinion.required: false in the rules file")
               for advice in (*reasons.ADVICE.values(), reasons.ENABLE_ADVICE, reasons.SETTING_ADVICE))


def test_the_notes_and_the_finding():
    assert reasons.NOTE.format(name="r", reason="x") == "second opinion of 'r' (x)"
    assert reasons.REQUIRED.format(name="r", reason="x") == "the second opinion of 'r' is required and was not given: x"
    assert reasons.OUTSIDE_FILES_NOTE == "second opinion (the file is outside second_opinion.files)"
