"""What is sent before the deviations are named, and what is never counted (queue MI-2, the review of mcp-13: M1 and
M2; the fitting of the designer's answer 2 of 2026-12-06, headrace.mcp_fitting).

- M2: a deviation a sentence of the summary already states is not counted again, so it costs no line: with
  enforcement.enabled false, the sentence of a rules file that cannot be loaded ("safe_write still writes, with a
  warning, since enforcement.enabled is false") and the sentence of a required opinion with the gate off ("but
  enforcement is off: safe_write warns and writes") state it.
- M1: the lines of the summary come before its pieces in the one order (the designer's invariant of 2026-11-20,
  every line main sent is sent, as far as the budget allows): in the conformance projects with a required opinion,
  main's switches line is sent and the cycles piece is what is left out.
"""
import re
from pathlib import Path

import pytest

from headrace import Headrace, mcp_deviations, mcp_sections, mcp_server
from _instructions_fitting import ALONE, left_out, pointed, said
from test_mcp_deviations import PYTHON, _write

SWITCHES = "Dangerous-call patterns (forbidden_patterns.dangerous_calls): "


@pytest.fixture
def at_120(monkeypatch):
    """The shown path exactly at the fixed width (mcp_sections.PATH_WIDTH; 120 in the review's reproductions)"""
    path = "/" + "p" * (mcp_sections.PATH_WIDTH - 1)
    monkeypatch.setattr(mcp_sections, "path_shown", lambda project_path, text=path: text)


def _conformance(tmp_path, name: str) -> Headrace:
    from conformance.states import build_state
    return Headrace(str(build_state(tmp_path / name, name)))


def _items(text: str) -> list:
    return said(text)[0]


# ---------- M2: a deviation a sentence states is not counted ----------

def test_the_gate_off_is_not_named_beside_the_unloadable_sentence(tmp_path, at_120):
    """Conformance unloadable+enforcement-off (the review's reproduction 1): the pass line says safe_write still
    writes since enforcement.enabled is false; main's switches line is sent and enforcement.enabled is not named"""
    text = mcp_server.server_instructions(_conformance(tmp_path, "unloadable+enforcement-off"))
    assert "since enforcement.enabled is false" in text, text
    assert not [item for item in _items(text) if item.startswith("enforcement.enabled")], text
    assert any(line.startswith(SWITCHES) for line in text.splitlines()), text


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_the_gate_off_is_not_named_beside_the_required_opinion_s_sentence(tmp_path, at_120, roots):
    """A required opinion with the gate off (the review's reproduction 2): its sentence says enforcement is off; the
    switches line is sent and enforcement.enabled is neither named nor counted"""
    rules = {"second_opinion": {"command": ["tools/so"], "required": True}, "enforcement": {"enabled": False}}
    text = mcp_server.server_instructions(Headrace(str(_write(tmp_path / "p", rules, PYTHON))), roots)
    assert "but enforcement is off: safe_write warns and writes" in text, text
    assert not [item for item in _items(text) if item.startswith("enforcement.enabled")] and not said(text)[1], text
    assert any(line.startswith(SWITCHES) for line in text.splitlines()), text


def test_the_gate_off_is_still_named_where_no_sentence_states_it(tmp_path, at_120):
    """The other side: the gate off alone, with no sentence that says so, is named as before"""
    text = mcp_server.server_instructions(Headrace(str(_write(tmp_path / "p", {"enforcement": {"enabled": False}},
                                                           PYTHON))))
    assert f"{mcp_deviations.HEAD}enforcement.enabled false" in text, text


def test_the_words_that_state_the_gate_off_are_the_sentences_own():
    """The words by which the oracle and the code know the gate off is stated are words of the sentences that state it
    (a changed sentence would otherwise leave the key counted twice again)"""
    from headrace.core_second_opinion import GATE_OFF
    from headrace.mcp_notes import FOLDED_UNENFORCED, NOTHING_PASSES_UNENFORCED
    from test_mcp_deviations_one_list import _STATED_BY
    unloadable, opinion = _STATED_BY["enforcement.enabled"]
    assert unloadable in NOTHING_PASSES_UNENFORCED and unloadable in FOLDED_UNENFORCED and opinion in GATE_OFF


# ---------- M1: a whole line is sent before a piece ----------

OPINION_PROJECTS = ("opinion", "exempt+opinion", "enforcement-off+opinion", "threshold-0+opinion",
                    "opinion-other-project")


@pytest.mark.parametrize("name", OPINION_PROJECTS)
def test_main_s_switches_line_is_sent_before_a_piece(tmp_path, at_120, name):
    """The review's M1: in the conformance projects with a required opinion, main's switches line is sent (both
    switches), whatever piece has no room after it; the pointer says what was left out"""
    from conformance.entry_calls import instructions
    from test_mcp_deviations_one_list import _holds
    guard = _conformance(tmp_path, name)
    text = mcp_server.server_instructions(guard)
    switches = [line for line in text.splitlines() if line.startswith(SWITCHES)]
    assert switches and "Unused imports check (unused_imports.enabled): " in switches[0], text
    assert len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS, text
    _holds(guard, text)
    _holds(guard, instructions(Path(guard.project_path)))  # at the project's real path too


def _bare(line: str) -> str:
    """A line without the pieces it may hold (the weights, the cycles sentence), cut to what names it"""
    line = re.sub(r" Risk score: .*?score_points: points per type\.", "", line)
    return re.sub(r" New dependency cycles \(dependency_cycles\.enabled\).*$", "", line)[:40]


def test_no_line_is_left_out_where_the_lines_fit_without_a_piece(tmp_path, monkeypatch, at_120):
    """A budget swept over a project with every piece (the weights, the families' sentence, the cycles sentence, a
    switch stated per family), the path at the width it counts: wherever the lines without any piece fit with the
    count alone and the short pointer, no line is left out (the lines come first in the one order, before every
    piece; the review of mcp-13, M1; the pointer's room before a line, the designer's answer 2 of 2026-12-06)"""
    rules = {"languages": {"python": {"forbidden_patterns": {"dangerous_calls": True}}},
             "duplication": {"enabled": False, "max_score": 30}, "test_presence": {"enabled": False},
             "dependency_cycles": {"layers": True}, "forbidden_patterns": {"severity": "info"},
             "exemptions": [{"pattern": "legacy/**", "reason": "frozen"}], "scope": ["app.py", "b.ts"]}
    guard = Headrace(str(_write(tmp_path / "p", rules, {**PYTHON, "b.ts": "export const x = 1;\n"})))
    whole = [line for line in mcp_server.server_instructions(guard).splitlines()
             if not line.startswith((mcp_deviations.HEAD, "More: ", "For the rest: ", "Rules per language (",
                                     "Family rules apply (")) and not ALONE.fullmatch(line)]
    bare = [_bare(line) for line in whole]
    alone = len(mcp_deviations.alone_words(10)) + 1 + len(mcp_deviations.SHORT_POINTER) + 1  # and the pointer
    held, pieces_seen = 0, set()
    for budget in range(len("\n".join(whole)) + 200, 600, -5):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        text = mcp_server.server_instructions(guard)
        pieces_seen |= {piece for piece, words in (("weights", "Risk score: "), ("cycles", "(dependency_cycles."))
                        if words not in text}
        sent = {_bare(line) for line in text.splitlines()}
        if len("\n".join(re.sub(r" Risk score: .*?type\.| New dependency cycles .*$", "", line) for line in whole)) \
                + alone <= budget:
            held += 1
            assert [line for line in bare if line not in sent] == [], (budget, text)
    assert pieces_seen == {"weights", "cycles"} and held, (pieces_seen, held)


# ---------- the designer's answer 9 of 2026-12-05: whatever is left out is pointed to ----------

NEVER_LEFT_OUT = ("Rules files are written by hand", "A check passes when ", "second_opinion ")  # the line that rules files
# are written by hand (the designer's answer of 2026-12-07); the gate's sentence; a required opinion's sentence


@pytest.mark.parametrize("name", ["every-piece", "opinion"])
def test_whatever_is_left_out_is_pointed_to(tmp_path, monkeypatch, at_120, name):
    """A budget swept down: wherever a line, a piece or a deviation is left out, the pointer says so (its room is set
    aside before anything that may be left out is added); the gate's sentence and a required opinion's sentence are
    always sent, and with nothing left out there is no pointer. Below the budget where even the lines that are always
    sent, the count and the short pointer do not fit, the last resort cuts the middle (mcp_notes.fitted), as before
    answer 9: there it is held that nothing else was sent"""
    if name == "opinion":
        guard = _conformance(tmp_path, "opinion")
    else:
        rules = {"languages": {"python": {"forbidden_patterns": {"dangerous_calls": True}}},
                 "duplication": {"enabled": False, "max_score": 30}, "dependency_cycles": {"layers": True},
                 "exemptions": [{"pattern": "legacy/**", "reason": "frozen"}], "scope": ["app.py", "b.ts"]}
        guard = Headrace(str(_write(tmp_path / "p", rules, {**PYTHON, "b.ts": "export const x = 1;\n"})))
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 5)
    whole = [line for line in mcp_server.server_instructions(guard).splitlines() if not line.startswith(
        (mcp_deviations.HEAD, "More: ", "For the rest: ")) and not ALONE.fullmatch(line)]
    held = [line for line in whole if line.startswith(NEVER_LEFT_OUT)]
    seen, given, real_fitted = set(), [], mcp_server._fitted
    monkeypatch.setattr(mcp_server, "_fitted", lambda lines, limit: given.append(list(lines)) or real_fitted(lines, limit))
    for budget in range(len("\n".join(whole)) + 120, 700, -7):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        given.clear()
        text = mcp_server.server_instructions(guard)
        if len("\n".join(given[0])) > budget:  # the last resort: only what is always sent is left
            middle = given[0][1:-1]
            assert middle[-1] == mcp_deviations.SHORT_POINTER, (budget, given)
            assert all(line.startswith(NEVER_LEFT_OUT) or ALONE.fullmatch(line) or line.startswith(
                mcp_deviations.HEAD) for line in middle[:-1]), (budget, given)
            seen.add("cut")
            continue
        left = bool(left_out(guard, False, text))
        assert pointed(text) == left, (budget, left_out(guard, False, text), text)
        assert all(line.split(". ")[0] in text for line in held), (budget, text)
        seen.add(left)
    assert {False, True} <= seen, seen
