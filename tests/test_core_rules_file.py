"""The finding of a rules file that cannot be loaded, unit by unit (headrace.core_rules_file; stream rules-unloadable):
the words, one finding however often a result is rebuilt, the summary of a result no check ran for, and the reason
read from each warning of the rules file's reader."""
from types import SimpleNamespace

from headrace.checkers.base import Violation
from headrace.config import unloaded_reason
from headrace.core_rules_file import SESSION, Unloaded, failing_summary, finding, unloaded_of_guard, with_finding

UNLOADED = Unloaded(".headrace/rules.yaml", "Permission denied")


def test_the_words_name_the_file_the_reason_and_a_person():
    made = finding(UNLOADED)
    assert (made.type, made.severity) == ("rules_file", "error")
    assert made.message == ("the rules file .headrace/rules.yaml cannot be loaded (Permission denied): no file passes "
                            "until a person repairs it (the agent's tools cannot write it); headrace rules check tells "
                            "what is wrong")
    assert made.suggestion == ("repair .headrace/rules.yaml by hand (headrace rules check names the problem), then check "
                               "again")


def test_a_session_adds_the_restart_sentence():
    assert finding(UNLOADED._replace(session=True)).suggestion.endswith(SESSION.format(kind="rules file"))
    assert SESSION.format(kind="rules file") not in finding(UNLOADED).suggestion


def test_one_finding_first_however_often_the_result_is_rebuilt():
    other = Violation(type="naming", severity="warning", message="m")
    once = with_finding([UNLOADED], [other])
    assert [v.type for v in once] == ["rules_file", "naming"]
    assert with_finding([UNLOADED], once) is once
    assert with_finding([], [other]) == [other]


def test_a_not_checked_summary_says_it_does_not_pass_only_with_the_finding():
    result = SimpleNamespace(violations=[finding(UNLOADED)], risk_score=100)
    assert failing_summary(result, "⏭️ not checked") == "❌ high risk (100/100): ⏭️ not checked"
    assert failing_summary(SimpleNamespace(violations=[], risk_score=0), "⏭️ not checked") == "⏭️ not checked"


def test_the_guard_s_rules_file_through_a_headrace_or_a_checker():
    checker = SimpleNamespace(rules_unloadable=UNLOADED)
    assert unloaded_of_guard(checker) is UNLOADED and unloaded_of_guard(SimpleNamespace(_checker=checker)) is UNLOADED
    assert unloaded_of_guard(SimpleNamespace()) is None


def test_the_reason_of_each_warning():
    path = "/p/.headrace/rules.yaml"
    assert unloaded_reason(f"rules file cannot be read, using the default rules: {path} (Permission denied)",
                           path) == "Permission denied"
    assert unloaded_reason(f"rules file cannot be parsed, using the default rules: {path} (x)", path,
                           "while parsing\n  a node") == "while parsing a node"
    assert unloaded_reason(f"rules file top level should be a mapping, using the default rules: {path}",
                           path) == "top level should be a mapping"
