"""The conformance test that an answer's own statements agree (stage S0 of the structure plan, list 2 in
conformance.results; review finding 9): over every structured verdict entry point and every input of the projects of
conformance.result_projects (the plain, limits, baseline and lenient variants, each checked file), an answer that says
the file passes (`passed` true with `action_taken` "passed", or its message, `post_check` or `pre_check` saying
"passes"/"passed") does not also say it does not pass (`go_ahead` false, a `block_reason`, "does not pass"), and the
reverse. Where an entry point contradicts itself today the case is a named exception, a strict xfail with the fact;
S0 repairs none of them."""
import re
from typing import Dict

import pytest

from conformance.result_projects import run_all
from conformance.results import FILE, VERDICT, entry_points

_TEXTS = ("message", "post_check", "pre_check", "summary")
_PASS_WORDS = re.compile(r"\bpass(?:es|ed)?\b")


def says_it_passes(answer: dict) -> bool:
    texts = [answer[key] for key in _TEXTS if isinstance(answer.get(key), str)]
    return (answer.get("passed") is True and answer.get("action_taken") == "passed") or any(
        _PASS_WORDS.search(text) and "not pass" not in text for text in texts)


def says_it_does_not_pass(answer: dict) -> bool:
    texts = [answer[key] for key in _TEXTS if isinstance(answer.get(key), str)]
    return answer.get("go_ahead") is False or bool(answer.get("block_reason")) or any(
        "not pass" in text for text in texts)


# The five of review finding 9 (the post-write recheck said "passed" for a file that does not pass) were repaired by
# AZL-28; no entry point contradicts itself today
# CONSISTENCY_EXCEPTIONS counts the entry points whose answer contradicts itself, each held as a strict expected
# failure; an entry is added only by the lead, with a reason, seen by an independent look (L2).
CONSISTENCY_EXCEPTIONS: Dict[str, str] = {}


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


def _answers(runs, entry):
    for variant, found in runs.items():
        for (name, rel), output in found["file"].items():
            if name == entry and isinstance(output, dict):
                yield f"{variant} {rel}", output


@pytest.mark.parametrize("entry", [pytest.param(entry, marks=[pytest.mark.xfail(
    strict=True, reason=CONSISTENCY_EXCEPTIONS[entry])] if entry in CONSISTENCY_EXCEPTIONS else [])
    for entry in entry_points(FILE, True, VERDICT)])
def test_an_answer_s_own_statements_agree(entry, runs):
    contradictions = [case for case, answer in _answers(runs, entry)
                      if says_it_passes(answer) and says_it_does_not_pass(answer)]
    assert contradictions == []


def test_the_contradiction_is_seen_where_it_is_made(runs):
    """The lenient variant holds the case of review finding 9: safe_write writes src/case.py, which does not pass"""
    answer = runs["lenient"]["file"][("mcp.safe_write", "src/case.py")]
    assert answer.get("action") == "written" and answer.get("block_reason")
