"""The designer's rule for the fitting of the MCP instructions, held over the states the fitting can meet, not over
the branches of its code (the designer's answers of 2026-12-05): "The short pointer takes the place of
the lowest line that may give way, so whatever is left out is always pointed to. The lines that never give way are the
gate's sentence and, where it is required, the sentence of the second opinion, and the pointer never takes those
places."

So in every state of the rules, at every budget at which the lines that never give way fit at all: the text is within
its bound; the gate's sentence and a required second opinion's sentence are there whole; and a pointer is there
whenever anything gave way. What gave way is read from the text itself by the tests' own count
(_instructions_fitting.left_out), and a line cut short by the last net (mcp_notes.fitted, which ends the middle with
"...") is something that gave way as well. The states are the rules below, each at every budget from the least the
lines that never give way need to a little over the whole text: a budget a few characters wider or narrower is the
same as a list entry, a layer name or a path a few characters shorter or longer.

Among them is the state of finding k1c2-2 (no range above the size limits, a switch on, the whole text within 25
characters of the budget), where the text went over the bound and the last net cut the pointer away."""
import pytest

from headrace import Headrace, mcp_deviations, mcp_notes, mcp_sections, mcp_server
from _instructions_budget import budgeted_length
from _instructions_fitting import bare, left_out
from test_k1_sentences import AT_ERROR, ON, UNUSED_ON, _layered

NO_RANGE = "size:\n  range_percent: 0\n"
OPINION = "second_opinion:\n  command: [tools/op]\n  required: true\n  name: opn\n"
PER_FAMILY = ("forbidden_patterns:\n  dangerous_calls: true\n  severity: error\nlanguages:\n  python:\n"
              "    forbidden_patterns:\n      severity: warning\n")
# name -> (rules added to the project, its number of layers, a family file of Go or none)
STATES = {"no range, dangerous calls (the look's k1c2-2)": (ON + NO_RANGE, 4, None),
          "no range, both switches": (ON + UNUSED_ON + NO_RANGE, 4, None),
          "no range, at error, eight layers": (AT_ERROR + NO_RANGE, 8, None),
          "no range, a required opinion": (ON + NO_RANGE + OPINION, 4, None),
          "no range, a level per family": (PER_FAMILY + NO_RANGE, 4, None),
          "the default range, dangerous calls": (ON, 4, None),
          "the default range, a family file": (ON + UNUSED_ON, 0, "size:\n  max_function_lines: 30\n"),
          "the default range, a required opinion": (ON + UNUSED_ON + OPINION, 4, None)}
WIDE = 100_000  # a budget every text of these rules fits in whole


def _never_give_way(whole: str) -> list:
    """The gate's sentence (the pass rule, without the weights that may follow it) and a required second opinion's
    sentence, as the whole text says them"""
    return [bare(line) for line in whole.split("\n") if line.startswith(mcp_notes.NEVER_CUT[1:])]


def _least(guard, whole: str) -> int:
    """The least room a text of these rules can take: the lines that are always sent (the first, the sentence that rules
    files are written by hand, the two above, the workflow), the deviations only counted, and the short pointer"""
    lines = whole.split("\n")
    kept = [lines[0], mcp_notes.RULES_BY_HAND, *_never_give_way(whole)]
    counted = mcp_deviations.said(mcp_deviations.deviations(guard, mcp_deviations.Sent()), [])
    return budgeted_length("\n".join(kept + counted + [mcp_deviations.SHORT_POINTER, lines[-1]]), guard.project_path)


def _held(guard, text: str, budget: int, never: list, out_of: dict) -> list:
    """What of the rule a text breaks at budget (empty: it holds the rule)"""
    broken = []
    if max(len(text), budgeted_length(text, guard.project_path)) > budget:
        broken.append("over the bound")
    lines = text.split("\n")
    for sentence in never:
        if not any(bare(line) == sentence for line in lines):
            broken.append(f"a sentence that never gives way is not whole: {sentence[:40]}")
    if text not in out_of:
        out_of[text] = left_out(guard, False, text)
    cut = any(line.endswith("...") for line in lines[1:-1])
    pointed = bool({mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER} & set(lines))
    if (out_of[text] or cut) and not pointed:
        broken.append(f"something gave way ({out_of[text] or 'a line cut'}) and no pointer says so")
    return broken


@pytest.mark.parametrize("name", list(STATES))
def test_every_state_the_fitting_meets_holds_the_designers_rule(tmp_path, monkeypatch, name):
    rules, layers, family = STATES[name]
    guard = Headrace(str(_layered(tmp_path / "p", rules, layers, family)))
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", WIDE)
    whole = mcp_server.server_instructions(guard)
    never = _never_give_way(whole)
    assert never, whole
    if OPINION in rules:
        assert any(line.startswith("second_opinion ") for line in never), whole
    out_of, broken = {}, {}
    for budget in range(_least(guard, whole), budgeted_length(whole, guard.project_path) + 40):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        found = _held(guard, mcp_server.server_instructions(guard), budget, never, out_of)
        if found:
            broken[budget] = found
    assert not broken, (name, sorted(broken.items())[:5], len(broken))


def test_with_no_range_the_text_near_the_budget_keeps_its_bound_and_its_pointer(tmp_path, monkeypatch):
    """Finding k1c2-2 as the look traced it: size.range_percent 0 (no range in the size sentence, so the window frees
    nothing), dangerous calls on, the text the pass makes within 25 characters of the budget: the text is within the
    bound, holds no line cut with "...", and ends with a pointer and the workflow"""
    guard = Headrace(str(_layered(tmp_path / "p", ON + NO_RANGE, 4)))
    families = mcp_sections.checked_families(guard)
    meant = [long for plain, with_meaning in zip(mcp_sections.switch_forms(guard.config, families),
                                                 mcp_sections.switch_forms(guard.config, families,
                                                                           guard.go_ahead_threshold))
             for short, long in zip(plain, with_meaning) if short != long]
    assert meant
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", WIDE)
    whole = mcp_server.server_instructions(guard)
    assert any(sentence in whole for sentence in meant)
    without = whole
    for plain, with_meaning in zip(mcp_sections.switch_forms(guard.config, families),
                                   mcp_sections.switch_forms(guard.config, families, guard.go_ahead_threshold)):
        for short, long in zip(plain, with_meaning):
            without = without.replace(long, short, 1)
    length = budgeted_length(without, guard.project_path)
    for budget in range(length, length + len(mcp_deviations.SHORT_POINTER) + 1):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        text = mcp_server.server_instructions(guard)
        lines = text.split("\n")
        assert max(len(text), budgeted_length(text, guard.project_path)) <= budget, (budget, text)
        assert not any(line.endswith("...") for line in lines[1:-1]), (budget, text)
        assert lines[-2] in (mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER), (budget, text)
        assert lines[-1] == whole.split("\n")[-1], (budget, text)
