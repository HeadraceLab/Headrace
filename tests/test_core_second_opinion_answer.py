"""The answer of a second opinion (design 2.2; 2.4 rows 7, 8 and 11): one JSON object valid against the strict schema
of format 1; anything else is refused whole at the first breach; type, file and source of a finding are Headrace's
whatever is printed; the published copy of the schema is the program's."""
import json
from pathlib import Path

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consenting, digest, without_ran
from headrace.core_second_opinion_answer import (COPY_NAME, MAX_DEPTH, NO_JSON, NOTHING as PRINTED_NOTHING, SCHEMA, read,
                                               request, answer_schema_text)
from headrace.json_schema_subset import errors

ROOT = Path(__file__).resolve().parent.parent
TEXT = "def fine_value():\n    return 1\n"
GOOD = {"severity": "warning", "message": "the refund path skips the audit log", "line": 2,
        "suggestion": "call audit() first"}


def _printed(answer) -> bytes:
    return (answer if isinstance(answer, str) else json.dumps(answer)).encode("utf-8")


# ---------- the schema ----------

def test_the_schema_is_the_one_of_the_design():
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert SCHEMA["$id"] == COPY_NAME == "second_opinion.answer.schema.v1.json"
    assert SCHEMA["required"] == ["format", "findings"] and SCHEMA["additionalProperties"] is False
    assert SCHEMA["properties"]["format"] == {"const": 1}
    findings = SCHEMA["properties"]["findings"]
    assert findings["maxItems"] == 50 and findings["items"]["additionalProperties"] is False
    assert findings["items"]["required"] == ["severity", "message"]
    assert findings["items"]["properties"] == {
        "severity": {"enum": ["error", "warning", "info"]},
        "message": {"type": "string", "minLength": 1, "maxLength": 500},
        "line": {"type": "integer", "minimum": 0}, "suggestion": {"type": "string", "maxLength": 500}}


def test_the_schema_uses_only_the_keywords_the_program_s_validator_checks():
    assert errors({"format": 1, "findings": []}, SCHEMA) == []  # a schema outside the subset raises here


def test_the_published_copy_is_the_program_s_schema():
    copy = ROOT / "schemas" / COPY_NAME
    assert copy.read_text(encoding="utf-8") == answer_schema_text()
    assert json.loads(copy.read_text(encoding="utf-8")) == SCHEMA


# ---------- the request ----------

def test_the_request_is_utf_8_json_with_three_keys():
    body = request("src/pay/charge.py", "NAME = 'Zoë'\n")
    assert json.loads(body.decode("utf-8")) == {"format": 1, "file": "src/pay/charge.py", "content": "NAME = 'Zoë'\n"}
    assert "Zoë".encode("utf-8") in body  # as UTF-8, not as escapes


def test_a_text_utf_8_cannot_carry_is_still_one_request():
    body = request("a.py", "x = '\ud800'\n")
    assert json.loads(body.decode("utf-8"))["file"] == "a.py"


# ---------- row 11: an answer, an empty one included ----------

def test_an_empty_answer_is_nothing_to_report():
    assert read(_printed(NOTHING), TEXT) == ((), None, "")


def test_a_valid_answer_gives_its_findings():
    findings, reason, detail = read(_printed({"format": 1, "findings": [GOOD, {"severity": "info", "message": "m"}]}),
                                    TEXT)
    assert reason is None and detail == ""
    assert findings == (GOOD, {"severity": "info", "message": "m", "line": 0})


@pytest.mark.parametrize("answer", ['  {"format": 1, "findings": []}\n\n', '{"findings": [], "format": 1.0}',
                                    '{"format": 1, "findings": [{"severity": "error", "message": "m", "line": 2.0}]}'])
def test_blanks_around_the_object_and_whole_numbers_with_a_fraction_are_json(answer):
    assert read(_printed(answer), TEXT)[1] is None


def test_a_line_at_the_end_of_the_text_or_none_is_within_it():
    for line in (0, 1, 2):
        assert read(_printed({"format": 1, "findings": [dict(GOOD, line=line)]}), TEXT)[1] is None


# ---------- row 7: no JSON ----------

@pytest.mark.parametrize("output, said", [
    (b"", PRINTED_NOTHING), (b"  \n\t", PRINTED_NOTHING), (b"all good\n", NO_JSON), (b"\xff\xfe{}", NO_JSON),
    (b'{"format": 1, "findings": [', NO_JSON), (b"[]", NO_JSON), (b'"text"', NO_JSON), (b"3", NO_JSON),
    (b"null", NO_JSON), (b'{"format": 1, "findings": []} trailing', NO_JSON),
    (b'{"format": 1, "findings": []}{"format": 1, "findings": []}', NO_JSON),
    (b"\xef\xbb\xbf" + b'{"format": 1, "findings": []}', NO_JSON),
])
def test_output_that_is_no_json_object(output, said):
    assert read(output, TEXT) == (None, "no_json", said)
    assert (PRINTED_NOTHING, NO_JSON) == ("nothing", "no JSON")


def test_a_text_nested_too_deeply_is_no_json_and_never_reaches_the_reader(monkeypatch):
    """Row 7; the depth is counted before json reads the text (well inside what any interpreter reads safely)"""
    import headrace.core_second_opinion_answer as answer_module
    deep = "[" * (MAX_DEPTH + 1) + "]" * (MAX_DEPTH + 1)
    monkeypatch.setattr(answer_module.json, "loads", lambda text: pytest.fail("the reader met the deep text"))
    assert read(_printed('{"format": 1, "findings": ' + deep + "}"), TEXT) == (None, "no_json", NO_JSON)


def test_brackets_inside_a_message_are_no_nesting():
    message = "[" * 200 + '\\"{' * 50
    printed = '{"format": 1, "findings": [{"severity": "info", "message": "' + message + '"}]}'
    assert read(printed.encode("utf-8"), TEXT)[1] is None


# ---------- row 8: JSON that does not match, refused whole at the first breach ----------

@pytest.mark.parametrize("answer, breach", [
    ({"format": 2, "findings": []}, "format is 2"),
    ({"format": "1", "findings": []}, "format is '1'"),
    ({"findings": []}, "the answer: required property format is missing"),
    ({"format": 1}, "the answer: required property findings is missing"),
    ({"format": 1, "findings": [], "summary": "fine"}, "the answer: property summary is not allowed"),
    ({"format": 1, "findings": {}}, "findings: not of type array"),
    ({"format": 1, "findings": [GOOD, GOOD, dict(GOOD, severity="critical")]}, "findings[2].severity is 'critical'"),
    ({"format": 1, "findings": [dict(GOOD, severity="Error")]}, "findings[0].severity is 'Error'"),
    ({"format": 1, "findings": [{"message": "m"}]}, "findings[0]: required property severity is missing"),
    ({"format": 1, "findings": [{"severity": "info"}]}, "findings[0]: required property message is missing"),
    ({"format": 1, "findings": [dict(GOOD, file="other.py")]}, "findings[0]: property file is not allowed"),
    ({"format": 1, "findings": [dict(GOOD, type="naming")]}, "findings[0]: property type is not allowed"),
    ({"format": 1, "findings": [dict(GOOD, source="headrace")]}, "findings[0]: property source is not allowed"),
    ({"format": 1, "findings": [dict(GOOD, message="")]}, "findings[0].message: shorter than 1 characters"),
    ({"format": 1, "findings": [dict(GOOD, message="m" * 501)]}, "findings[0].message: longer than 500 characters"),
    ({"format": 1, "findings": [dict(GOOD, suggestion="s" * 501)]},
     "findings[0].suggestion: longer than 500 characters"),
    ({"format": 1, "findings": [dict(GOOD, message=7)]}, "findings[0].message: not of type string"),
    ({"format": 1, "findings": [dict(GOOD, line=-1)]}, "findings[0].line: less than 0"),
    ({"format": 1, "findings": [dict(GOOD, line="2")]}, "findings[0].line: not of type integer"),
    ({"format": 1, "findings": [dict(GOOD, line=1.5)]}, "findings[0].line: not of type integer"),
    ({"format": 1, "findings": [dict(GOOD, line=True)]}, "findings[0].line: not of type integer"),
    ({"format": 1, "findings": ["words"]}, "findings[0]: not of type object"),
    ({"format": 1, "findings": [GOOD] * 51}, "findings: more than 50 items"),
    ({"format": 1, "findings": [GOOD, dict(GOOD, line=3)]},
     "findings[1].line is 3, beyond the end of the text sent (2 lines)"),
])
def test_json_that_does_not_match_names_its_first_breach(answer, breach):
    assert read(_printed(answer), TEXT) == (None, "no_match", breach)


def test_fifty_findings_and_five_hundred_characters_are_within_the_bounds():
    answer = {"format": 1, "findings": [dict(GOOD, message="m" * 500, suggestion="s" * 500)] * 50}
    assert len(read(_printed(answer), TEXT)[0]) == 50


# ---------- end to end: what a result takes of an answer ----------

@pytest.fixture
def checked(tmp_path):
    provider = Provider(tmp_path / "provider")

    def check(rel="src/fine.py", **opinion):
        root = tmp_path / "p"
        (root / ".headrace").mkdir(parents=True, exist_ok=True)
        rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion}}
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
        for name, text in {"src/fine.py": TEXT, "tests/test_fine.py": "from src.fine import fine_value\n\n\n"
                           "def test_fine_value():\n    assert fine_value() == 1\n"}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        return consenting(root).check_file(rel)
    check.provider = provider
    return check


def test_the_type_the_file_and_the_source_are_headrace_s(checked):
    checked.provider.findings(GOOD)
    result = checked()
    found = [v for v in result.violations if v.type == "second_opinion"]
    assert [(v.type, v.file, v.source, v.severity, v.message, v.line, v.suggestion) for v in found] == [
        ("second_opinion", "src/fine.py", "reviewer", "warning", GOOD["message"], 2, GOOD["suggestion"])]
    assert "rule_id" not in vars(found[0])


def test_the_points_are_any_finding_s(checked):
    checked.provider.findings({"severity": "error", "message": "e"}, {"severity": "warning", "message": "w"},
                              {"severity": "info", "message": "i"})
    result = checked()
    assert result.score_points == {"second_opinion": 45} and result.risk_score == 45 and not result.go_ahead
    assert without_ran(result.second_opinion) == {"source": "reviewer", "state": "answered", "findings": 3, "decides": True}
    assert result.block_reason == ("error-level violations exist; the second opinion of 'reviewer' decides: without "
                                   "its findings this file passes")


def test_findings_that_change_no_verdict_do_not_decide(checked):
    checked.provider.findings({"severity": "warning", "message": "w"}, {"severity": "info", "message": "i"})
    result = checked()
    assert result.go_ahead and result.risk_score == 15
    assert without_ran(result.second_opinion) == {"source": "reviewer", "state": "answered", "findings": 2, "decides": False}


def test_warnings_alone_decide_when_they_reach_the_threshold(checked):
    checked.provider.findings(*[{"severity": "warning", "message": f"w{n}"} for n in range(6)])
    result = checked()
    assert not result.go_ahead and result.second_opinion["decides"]
    assert result.block_reason == ("risk score reached threshold 60: second_opinion 60; the second opinion of "
                                   "'reviewer' decides: without its findings this file passes")


def test_an_empty_answer_leaves_no_note_and_no_finding(checked):
    checked.provider.behave(answer=NOTHING)
    result = checked(required=True)
    assert result.go_ahead and not [v for v in result.violations if v.type == "second_opinion"]
    assert not [note for note in result.skipped_checks if "second opinion" in note]
    assert without_ran(result.second_opinion) == {"source": "reviewer", "state": "answered", "findings": 0, "decides": False}


@pytest.mark.parametrize("behaviour, reason, sentence", [
    ({"answer": ""}, "no_json", "the command printed nothing"),
    ({"answer": "all good"}, "no_json", "the command printed no JSON"),
    ({"raw_hex": "fffe7b7d"}, "no_json", "the command printed no JSON"),
    ({"answer": {"format": 1, "findings": [GOOD, GOOD, dict(GOOD, severity="critical")]}}, "no_match",
     "the answer does not match format 1: findings[2].severity is 'critical'"),
    ({"answer": {"format": 1, "findings": [dict(GOOD, file="other.py")]}}, "no_match",
     "the answer does not match format 1: findings[0]: property file is not allowed"),
    ({"answer": {"format": 1, "findings": [GOOD, dict(GOOD, line=9)]}}, "no_match",
     "the answer does not match format 1: findings[1].line is 9, beyond the end of the text sent (2 lines)"),
])
def test_rows_7_and_8_refuse_the_whole_answer_with_required(behaviour, reason, sentence, checked):
    checked.provider.behave(**behaviour)
    result = checked(required=True)
    assert result.second_opinion["state"] == "not_checked" and result.second_opinion["reason"] == reason
    assert f"second opinion of 'reviewer' ({sentence})" in result.skipped_checks
    found = [v for v in result.violations if v.type == "second_opinion"]
    assert [(v.severity, v.message) for v in found] == [
        ("error", f"the second opinion of 'reviewer' is required and was not given: {sentence}")]  # none is guessed
    assert not result.go_ahead and "format 1" in found[0].suggestion


def test_a_control_character_of_a_provider_is_shown_to_a_person_as_an_escape(checked, tmp_path, capsys):
    from conformance.entry_calls import cli
    checked.provider.findings({"severity": "warning", "message": "bell\x07 and escape\x1b[31m red"})
    checked()
    code, out = cli(tmp_path / "p", "check", "src/fine.py", f"--external-commands={digest(tmp_path / 'p')}")
    assert "\x07" not in out and "\x1b" not in out and "bell\\x07 and escape\\x1b[31m red" in out
