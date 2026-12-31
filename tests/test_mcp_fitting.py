"""The fitting of the MCP instructions to their budget (headrace.mcp_fitting; the designer's answer 2 of 2026-12-06,
"D": the pointer's room set aside first, then everything that may be left out added in one written order, each thing
once, where it fits). His six criteria, each held over configurations that are derived: the review's 70 projects
(tests/test_mcp_instructions_family_sentence.py: family files of three bodies in 1 to 10 families, with and without
a shared rules file that cannot be read, and the smaller projects), the plain case and the roots case, at the
widths, budgets and paths each test names. Nothing here lists a configuration by hand.

1. Whenever anything is left out, the pointer is present, in every configuration.
2. No more is left out than main left out, on both counts: the pieces of the summary summed, and the deviations that
   are only counted (main bde211fd over the review's 840: MAIN_PIECES, MAIN_COUNTED).
3. One pass over a written list, bounded by construction.
4. The order is written once in the source (mcp_fitting.ORDER) and the documents say it.
5. Never longer than the budget as sent, the path counted at its fixed width.
6. The fixed width stays (the same rules give the same sentences), and it is the smallest of 40, 50, 60, 80 and 120
   at or above the floor (mcp_sections.PATH_WIDTH_FLOOR) at which criterion 2 holds, re-chosen by that rule whenever
   the figures move (his 2b of 2026-12-07 and his 4 of 2026-12-08).

What a text holds and leaves out is read from the text (tests/_instructions_fitting.py)."""
import ast
import inspect
from pathlib import Path
from typing import NamedTuple

import pytest

import _instructions_budget
from _size_limits import size_sentence
from headrace import Headrace, mcp_deviations, mcp_fitting, mcp_sections, mcp_server
from _instructions_budget import budgeted_length
from _instructions_fitting import (CAUSES, fits_only_since_it_was_tried, left_out, main_list_limit, pieces, pointed, said,
                                   sent_form, sent_in, summaries, would_fit)
from test_mcp_instructions_family_sentence import _projects, _write

import _changelog

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = (40, 50, 60, 80, 120)  # the designer's 4 of 2026-12-08: "checking 40, 50, 60, 80 and 120"
# What main bde211fd left out over the review's 840 configurations (70 projects, six paths, two cases), measured on
# 2026-12-06 and told to the designer, whose criterion 2 names them: the pieces of the summary, summed (of the
# weights, the cycles' sentence and the families' sentence), and the deviations that are only counted, summed
MAIN_PIECES, MAIN_COUNTED = 1914, 6306
PATHS_OF_THE_840 = 6  # the path counts at the fixed width, so the six paths of a project and case give one fitting


class Sent(NamedTuple):
    name: str
    guard: Headrace
    roots: bool
    text: str
    width: int
    budget: int


def _texts(tmp_path, monkeypatch, widths=(None,), budgets=(None,), paths=("/p",)):
    """The instructions of each project of the review, at each width, budget and shown path, in both cases"""
    for name, parts in _projects().items():
        guard = Headrace(str(_write(tmp_path / name, *parts)))
        for width in widths:
            if width is not None:
                monkeypatch.setattr(mcp_sections, "PATH_WIDTH", width)
                monkeypatch.setattr(_instructions_budget, "DIRECTORY_CHARS", width)
            for budget in budgets:
                if budget is not None:
                    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
                for path in paths:
                    monkeypatch.setattr(mcp_sections, "path_shown", lambda _, text=path: text)
                    for roots in (False, True):
                        yield Sent(f"{name}|{width}|{budget}|{len(path)}|{'roots' if roots else 'plain'}", guard,
                                   roots, mcp_server.server_instructions(guard, roots), mcp_sections.PATH_WIDTH,
                                   mcp_server.INSTRUCTIONS_MAX_CHARS)


# ---------- criterion 1 ----------

def test_criterion_1_whatever_is_left_out_is_pointed_to_in_every_configuration(tmp_path, monkeypatch):
    """At budgets from where the lines that are always sent, the count and the short pointer fit together (1,050: at
    1,000, width 120, one roots text of a project whose rules cannot be loaded no longer fits them since the line
    that rules files are written by hand is always sent, and mcp_notes.fitted cuts the middle, as below about 900
    before it)"""
    silent, idle, seen = {}, {}, set()
    for sent in _texts(tmp_path, monkeypatch, WIDTHS, (1050, 1500, 2000)):
        left = left_out(sent.guard, sent.roots, sent.text)
        seen.add((bool(left), pointed(sent.text)))
        if left and not pointed(sent.text):
            silent[sent.name] = left
        if pointed(sent.text) and not left:
            idle[sent.name] = sent.text
    assert silent == {}, (len(silent), sorted(silent.items())[:3])
    assert idle == {}, (len(idle), sorted(idle.items())[:1])  # and the pointer only where something is left out
    assert seen == {(True, True), (False, False)}


def test_criterion_1_holds_at_the_budget_the_server_holds(tmp_path, monkeypatch):
    """"The budget of 1,500 stays" (the designer's answer 2 of 2026-12-06): at the budget mcp_server holds, unchanged
    by the test, at the widths 40 to 120 and at paths shorter and far longer than the width, whatever is left out is
    pointed to. (Below a budget of about 900 the lines that are always sent, the count and the short pointer do not
    fit together and mcp_notes.fitted cuts the middle, the pointer with it, as main does: a fact told to the
    designer, not a budget the server holds). Since the range above the size limits counts as left out where it is
    not sent (the designer's answer 2 of 2026-12-17), no text of the review's projects at this budget is whole (8 of
    the 1,400 had left out the range alone, without a pointer: measured on cd105249, ts3.12), so the side with nothing
    left out is held by the project without a rules file, whose text is whole at this budget, plain"""
    paths = ("/p", "/home/" + "/".join(["a-directory"] * 30))
    silent, seen = {}, set()
    for sent in _texts(tmp_path, monkeypatch, WIDTHS, (None,), paths):
        left = left_out(sent.guard, sent.roots, sent.text)
        seen.add(bool(left))
        if left and not pointed(sent.text):
            silent[sent.name] = left
    assert silent == {}, (len(silent), sorted(silent.items())[:3])
    monkeypatch.undo()  # the server's width and budget, the real path
    root = tmp_path / "no-rules-file"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    guard = Headrace(str(root))
    text = mcp_server.server_instructions(guard)
    seen.add(bool(left_out(guard, False, text)))
    assert seen == {True, False} and not pointed(text), text


def _shorter_forms(guard, roots: bool, text: str) -> set:
    """The kinds a text sends in a shorter form than their longest: the families' sentence as its pointer, the
    cycles' short sentence, the shorter rules sentence where family files give a longer one, a list where a longer
    one differs"""
    parts, forms, lines = pieces(guard), summaries(guard, roots), text.split("\n")
    first, limit, limits = (1 if roots else 0), sent_form(text, forms)[0], mcp_fitting.LIST_LIMITS
    shorter = {"families"} if "families" in parts and parts["families"][1] in text else set()
    if parts["cycles"][0] not in text and parts["cycles"][1] in text:
        shorter.add("cycles")
    if forms[(limit, True)][first] != forms[(limit, False)][first] and lines[first] == forms[(limit, False)][first]:
        shorter.add("rules")
    if any(forms[(longer, False)] != forms[(limit, False)] for longer in limits[:limits.index(limit)]):
        shorter.add("lists")
    plain, long_size = mcp_sections.size_sentences(guard)
    if long_size != plain and plain in lines:  # the size sentence without its range and pointer (design A)
        shorter.add("size")
    return shorter


def test_a_shorter_form_alone_makes_the_pointer_due_for_the_families_sentence_only(tmp_path, monkeypatch):
    """The lead's ruling B of 2026-12-06 (mcp_fitting.SHORT_FORM_SUFFICES): a text that gives the families' sentence
    as its shorter form carries the pointer, and so does one that gives the size sentence without its range (the
    designer's answer 2 of 2026-12-17); a text that lacks only the cycles' long sentence, the longer rules
    sentence of family files or a longer list carries none, and each occurs: over the review's projects, and over
    the projects of 9 and 12 layers (tests/test_mcp_instructions_weights.py) with twelve forbidden
    packages of long names, whose lists are long, the budget swept"""
    from test_mcp_instructions_weights import project
    without = set()
    for sent in _texts(tmp_path / "review", monkeypatch, budgets=range(1300, 2001, 100)):
        shorter = _shorter_forms(sent.guard, sent.roots, sent.text)
        assert pointed(sent.text) or not {"families", "size"} & shorter, sent.name
        without |= set() if pointed(sent.text) else shorter
    for layers in (9, 12):
        root = project(tmp_path / f"layers{layers}", layers, True)
        with (root / ".headrace" / "rules.yaml").open("a", encoding="utf-8") as rules:  # and a list of long entries
            rules.write(f"forbidden_packages: [{', '.join(f'package{n:02d}' + 'x' * 30 for n in range(12))}]\n")
        guard = Headrace(str(root))
        for budget in range(1300, 2600, 20):
            monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
            text = mcp_server.server_instructions(guard)
            without |= set() if pointed(text) else _shorter_forms(guard, False, text)
    assert without == set(mcp_fitting.SHORT_FORM_SUFFICES), without


def test_a_text_that_does_not_send_the_range_above_the_size_limits_sends_a_pointer(tmp_path, monkeypatch):
    """The designer's answer 2 of 2026-12-17: "The clause stays 'where it fits', and a
    pointer is due whenever it is not sent." The plain size sentence alone is no longer a form that leaves nothing out
    (mcp_fitting.SHORT_FORM_SUFFICES loses "size"; the other kinds of the tuple are as they were); over the budgets
    around the edge of the range in the text of a Python project without a rules file, plain and roots, both sides
    occur and every text without the range carries the pointer"""
    assert mcp_fitting.SHORT_FORM_SUFFICES == ("cycles", "rules", "lists")
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    guard, sides = Headrace(str(root)), set()
    for budget in range(1300, 1501, 5):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        for roots in (False, True):
            text = mcp_server.server_instructions(guard, roots)
            ranged = size_sentence() in text.split("\n")
            sides.add(ranged)
            assert ranged or pointed(text), (budget, roots, text)
    assert sides == {True, False}, sides


# The lowest budget the figures of the fitting cover: the lead's file to the designer of 2026-12-07
# (point 2e: below 1,000 the lines that are always sent, the count and the short
# pointer do not always fit together, at 400, 800 and 900; none from 1,000), and the budgets this file tries
FIGURES_LOWEST_BUDGET = 1000


def test_the_budget_is_never_lowered_below_the_lowest_budget_the_figures_cover():
    """The designer's 2e of 2026-12-07: "a test fails if the budget constant is ever lowered below the lowest budget
    the figures cover (1,000), so that lowering it forces a new measurement." The figures are those of the lead's
    file of 2026-12-07, point 2e (FIGURES_LOWEST_BUDGET); a lower budget is measured again and this constant moves
    with the new figures"""
    assert mcp_server.INSTRUCTIONS_MAX_CHARS >= FIGURES_LOWEST_BUDGET


# ---------- criteria 2 and 6 ----------

def _two_counts(tmp_path, monkeypatch, widths) -> dict:
    """width -> [the pieces of the summary left out, summed; the deviations only counted, summed] over the 840"""
    counts = {width: [0, 0] for width in widths}
    for sent in _texts(tmp_path, monkeypatch, widths):
        left = left_out(sent.guard, sent.roots, sent.text)
        counts[sent.width][0] += PATHS_OF_THE_840 * len({"weights", "families", "cycles"} & set(left))
        counts[sent.width][1] += PATHS_OF_THE_840 * said(sent.text)[1]
    return counts


def chosen_width(counts: dict, floor: int):
    """The designer's rule (2b of 2026-12-07, 4 of 2026-12-08): of the widths measured, each one measured (the counts
    are not monotonic in the width), the smallest at or above the floor at which criterion 2 holds; None when none does"""
    holding = [width for width in sorted(counts)
               if width >= floor and counts[width][0] <= MAIN_PIECES and counts[width][1] <= MAIN_COUNTED]
    return holding[0] if holding else None


def width_message(counts: dict, floor: int, width: int) -> str:
    """What the test says when the width is not the one the rule chooses: the width chosen, and the figures"""
    chosen = chosen_width(counts, floor)
    figures = "; ".join(f"{each}: {pieces:,} pieces / {counted:,} counted" for each, (pieces, counted) in sorted(counts.items()))
    if chosen is None:
        return (f"no width of {sorted(counts)} at or above the floor {floor} holds criterion 2 (main bde211fd: "
                f"{MAIN_PIECES:,} / {MAIN_COUNTED:,}): the designer's to rule; {figures}")
    return (f"the rule chooses the width {chosen} (the smallest at or above the floor {floor} that holds criterion 2 "
            f"against main bde211fd, {MAIN_PIECES:,} / {MAIN_COUNTED:,}), PATH_WIDTH is {width}: set PATH_WIDTH to "
            f"{chosen} with its sentence, the documents and the harness entry; {figures}")


def test_the_rule_chooses_the_smallest_width_that_holds_at_or_above_the_floor_and_says_which():
    """The chooser on counts of its own: the counts are not monotonic (40 and 80 fail, 50 holds); a width below the
    floor that holds is not taken; with none holding the message says so; the message names the width chosen"""
    over, under = (MAIN_PIECES + 1, 0), (MAIN_PIECES, MAIN_COUNTED)
    measured = {40: over, 50: under, 60: under, 80: over, 120: under}
    assert chosen_width(measured, 40) == 50
    assert chosen_width({30: under, **measured}, 40) == 50
    assert chosen_width({**measured, 50: (0, MAIN_COUNTED + 1)}, 40) == 60
    assert chosen_width({40: over, 80: over}, 40) is None
    assert "the rule chooses the width 50 " in width_message(measured, 40, 60)
    assert "no width of [40, 80]" in width_message({40: over, 80: over}, 40, 50)


def test_criteria_2_and_6_no_more_is_left_out_than_main_left_out_and_the_width_is_the_smallest_where_that_holds(
        tmp_path, monkeypatch):
    """The designer's 4 of 2026-12-08, condition 1: "If the always-sent lines or the sentences change, the figures are
    measured again and the width is re-chosen by the same rule, and the test that holds it (checking 40, 50, 60, 80
    and 120) says which." Every width is measured; a change that moves the figures fails here with the new width named"""
    assert WIDTHS == (40, 50, 60, 80, 120) and min(WIDTHS) == mcp_sections.PATH_WIDTH_FLOOR
    width = mcp_sections.PATH_WIDTH
    counts = _two_counts(tmp_path, monkeypatch, WIDTHS)
    assert width == chosen_width(counts, mcp_sections.PATH_WIDTH_FLOOR), width_message(
        counts, mcp_sections.PATH_WIDTH_FLOOR, width)


def test_criterion_6_the_same_rules_give_the_same_sentences_wherever_the_project_lies(tmp_path, monkeypatch):
    """The path counts at the fixed width whatever its length: the texts of a project and case differ in the path
    shown and in nothing else"""
    paths = ("/zq", "/" + "x" * (mcp_sections.PATH_WIDTH - 1), "/home/" + "/".join(["a-directory"] * 30))
    texts = {}
    for sent in _texts(tmp_path, monkeypatch, paths=paths):
        shown = mcp_sections.at_width(mcp_sections.path_shown(""))
        assert sent.text.count(shown) == 1, sent.name
        texts.setdefault((sent.name.split("|")[0], sent.roots), set()).add(sent.text.replace(shown, "<path>"))
    assert {len(found) for found in texts.values()} == {1} and len(texts) == 2 * len(_projects())


# ---------- criterion 3 ----------

def test_criterion_3_one_pass_bounded_by_construction(tmp_path, monkeypatch):
    """No loop of the fitting ends by its data: the module has no while and no function that reaches itself, and a
    text is made with at most one trial for each change of the candidates, which are listed before the pass starts"""
    tree = ast.parse(inspect.getsource(mcp_fitting))
    assert not [node.lineno for node in ast.walk(tree) if isinstance(node, ast.While)]
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    calls = {name: {call.func.id for call in ast.walk(node) if isinstance(call, ast.Call)
                    and isinstance(call.func, ast.Name)} & set(functions) for name, node in functions.items()}
    for name in functions:
        reached, new = set(), set(calls[name])
        for _ in functions:  # as many steps as there are functions close the reach
            reached |= new
            new = set().union(*(calls[each] for each in reached)) - reached
        assert name not in reached, name
    listed, tried = [], []
    candidates, fits = mcp_fitting._candidates, mcp_fitting._fits
    monkeypatch.setattr(mcp_fitting, "_candidates", lambda *given: listed.append(candidates(*given)) or listed[-1])
    monkeypatch.setattr(mcp_fitting, "_fits", lambda lines, budget: tried.append(len(lines)) or fits(lines, budget))
    for sent in _texts(tmp_path, monkeypatch, WIDTHS, (400, 1000, 1500, 2000)):
        changes = sum(len(changes) for _, changes in listed[-1])
        assert 1 <= len(tried) <= 1 + changes, (sent.name, len(tried), changes)
        del tried[:]


# ---------- criterion 4 ----------

def test_criterion_4_the_pass_takes_its_candidates_in_the_one_written_order(tmp_path, monkeypatch):
    """The candidates of every text are those of ORDER, kind after kind in its order; every kind occurs; and with two
    rows of ORDER exchanged the texts change, so the order is read from that one place"""
    keys, listed, seen = [kind.key for kind in mcp_fitting.ORDER], [], set()
    candidates = mcp_fitting._candidates
    monkeypatch.setattr(mcp_fitting, "_candidates", lambda *given: listed.append(candidates(*given)) or listed[-1])
    texts = {}
    for sent in _texts(tmp_path / "written", monkeypatch):
        kinds = [kind for kind, _ in listed[-1]]
        assert kinds == sorted(kinds, key=keys.index), sent.name
        seen |= set(kinds)
        texts[sent.name] = sent.text
    assert seen == set(keys)
    order = list(mcp_fitting.ORDER)
    weights, cycles = keys.index("weights"), keys.index("cycles")
    order[weights], order[cycles] = order[cycles], order[weights]
    monkeypatch.setattr(mcp_fitting, "ORDER", tuple(order))
    exchanged = {sent.name: sent.text for sent in _texts(tmp_path / "exchanged", monkeypatch)}
    assert any(exchanged[name] != text for name, text in texts.items())


# The designer's answer of 2026-12-07 ("the opening instructions say now that the YAML must be configured by hand"),
# in the lead's words: one short form, true in every state of the rules (his ruling of 2026-12-07; the sentence per
# state is a wish of the next version, with the guided configuration)
BY_HAND = "Rules files are written by hand (headrace rules check validates them)."


def _by_hand_line(guard, roots: bool = False) -> str:
    return mcp_server.server_instructions(guard, roots).split("\n")[2 if roots else 1]


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_the_sentence_that_rules_files_are_written_by_hand_is_true_in_every_state_of_the_rules(tmp_path, roots):
    """Directly after the sentence that names the rules, the same sentence in every state: a rules file in .headrace or
    elsewhere in the project, loaded or not; a rules file outside the project; family files and no shared file; no
    rules file"""
    from headrace import mcp_notes
    from test_mcp_instructions import SAMPLE_RULES, make_project
    assert mcp_notes.RULES_BY_HAND == BY_HAND
    guards = [Headrace(str(make_project(tmp_path / "in", SAMPLE_RULES))),
              Headrace(str(make_project(tmp_path / "broken", "layers: [\n"))),
              Headrace(str(make_project(tmp_path / "none")))]
    other = make_project(tmp_path / "other")
    (other / "config").mkdir()
    (other / "config" / "headrace.yaml").write_text(SAMPLE_RULES, encoding="utf-8")
    guards.append(Headrace(str(other), str(other / "config" / "headrace.yaml")))
    outside = tmp_path / "elsewhere" / "team-rules.yaml"
    outside.parent.mkdir()
    outside.write_text(SAMPLE_RULES, encoding="utf-8")
    guards.append(Headrace(str(make_project(tmp_path / "out")), str(outside)))
    family = make_project(tmp_path / "family")
    (family / ".headrace").mkdir()
    (family / ".headrace" / "rules.python.yaml").write_text("size:\n  max_file_lines: 300\n", encoding="utf-8")
    guards.append(Headrace(str(family)))
    assert [_by_hand_line(guard, roots) for guard in guards] == [BY_HAND] * 6


def test_the_sentence_that_rules_files_are_written_by_hand_never_gives_way(tmp_path, monkeypatch):
    """In every text of the review's projects, at budgets from 1,000 to 2,000 and both cases, the sentence is a line
    of its own, once, directly after the first line and the sentence that names the rules
    (which in the roots case may be left out, as on main). (Below a budget of about 1,000 in the roots case the lines
    that are always sent no longer fit together and mcp_notes.fitted cuts the middle, as for criterion 1)"""
    missing = {}
    for sent in _texts(tmp_path, monkeypatch, (60,), (1000, 1200, 1500, 2000)):
        lines = sent.text.split("\n")
        rules = sent.roots and lines[1].startswith("The rules are")
        line = lines[2 if rules else 1]
        if line != BY_HAND or lines.count(BY_HAND) != 1:
            missing[sent.name] = lines[:3]
    assert missing == {}, (len(missing), sorted(missing.items())[:2])


def test_the_size_sentence_names_no_language_whose_methods_per_class_is_off(tmp_path, monkeypatch):
    """The designer's 11f of 2026-12-07: "Remove it. 'Off by default for the seven' is a default, not a deviation, and
    the rule I set for the instructions is to name the deviations and not the defaults. ... The fact goes to the matrix
    cell, to rules check, and to the note in the result, where it already is." The one order has no kind for it, the
    size sentence is made from the thresholds alone, and no text of the review's projects names the languages whose
    methods per class is off, at 1,500, 2,000 or with room for everything; the result's note still says it"""
    assert "classes" not in [kind.key for kind in mcp_fitting.ORDER]
    assert "classes" not in mcp_fitting.SHORT_FORM_SUFFICES
    # the thresholds, and for the long form (design A) the primary family, whether another family's limits differ
    assert list(inspect.signature(mcp_sections.size_sentence).parameters) == ["thresholds", "primary", "others", "long"]
    from headrace.core_class_methods import off_titles
    from headrace.skip_notes import CLASS_METHODS_OFF_NOTE
    projects_with_one_off = set()
    for sent in _texts(tmp_path, monkeypatch, (60,), (1500, 2000, 10 ** 9)):
        assert "(Python; off for " not in sent.text and "set size.max_class_methods" not in sent.text, sent.name
        if off_titles(sent.guard._checker.config_manager, sent.guard.languages):
            projects_with_one_off.add(sent.name.split("|")[0])
    assert projects_with_one_off
    root = tmp_path / "ts"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text("language: [typescript]\n", encoding="utf-8")
    (root / "a.ts").write_text("export class A {\n  m(): number { return 1; }\n}\n", encoding="utf-8")
    guard = Headrace(str(root))
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 9)
    assert size_sentence("js") in (  # TypeScript's values (design A), with no class clause while the check is off
        mcp_server.server_instructions(guard).split("\n"))
    if off_titles(guard._checker.config_manager, guard.languages):  # with the tree-sitter extra: the note of the result says it
        assert CLASS_METHODS_OFF_NOTE in guard.check_file(str(root / "a.ts")).skipped_checks


def _documents() -> dict:
    return {name: (ROOT / name).read_text(encoding="utf-8") for name in ("docs/GUIDE.md", "CONFIG.md", "docs/API.md")}


def test_criterion_4_the_documents_say_the_order_the_source_writes():
    """GUIDE.md, CONFIG.md and docs/API.md say the order by the one sentence the source makes of ORDER
    (order_sentence), and the fitting's own description names the kinds in that order"""
    sentence = mcp_fitting.order_sentence()
    for kind in mcp_fitting.ORDER:
        assert kind.words in sentence
    for words in mcp_fitting.ALWAYS_SENT:
        assert words in sentence
    for name, text in {**_documents(), "docs/CHANGELOG.md": (ROOT / "docs" / "CHANGELOG.md").read_text(
            encoding="utf-8")}.items():
        assert f"`{BY_HAND}`" in " ".join(text.split()), name
    for name, text in _documents().items():
        flat = " ".join(text.split())
        assert sentence in flat, name
        after = flat[flat.index(sentence) + len(sentence):]  # the documented order ends where the source's ends
        assert after.startswith((".", ")", "; the sentence that rules files are written by hand")), (name, after[:80])
    unreleased = _changelog.since("internal 0.1.3")  # [Unreleased], read by name, and any release cut above 0.1.3
    assert sentence in " ".join(unreleased.split())
    described = " ".join(mcp_fitting.__doc__.split())
    places = [described.index(kind.words) for kind in mcp_fitting.ORDER]
    assert places == sorted(places)


def test_the_documents_no_longer_say_that_anything_gives_way_to_the_pointer():
    """The words of the mechanism D replaces (a piece or a line gives way to the count and the pointer) are in none
    of the three documents"""
    for name, text in _documents().items():
        flat = " ".join(text.split())
        for gone in ("gives way first", "then the lowest line that may give way", "the last ones left out first"):
            assert gone not in flat, (name, gone)


# ---------- criterion 5 ----------

def test_criterion_5_never_longer_than_the_budget_as_sent(tmp_path, monkeypatch):
    """At budgets from 400 to 2,000, widths from 40 to 120 and paths shorter and far longer than the width: the text
    as sent is within the budget, and so is its length with the path counted at the width"""
    paths = ("/p", "/home/" + "/".join(["a-directory"] * 30))
    over = {}
    for sent in _texts(tmp_path, monkeypatch, (40, 60, 80, 120), (400, 900, 1400, 1500, 2000), paths):
        shown = mcp_sections.at_width(mcp_sections.path_shown(""))
        counted = budgeted_length(sent.text, "") if shown in sent.text else len(sent.text)
        if len(sent.text) > sent.budget or counted > sent.budget:
            over[sent.name] = (len(sent.text), counted)
    assert over == {}, (len(over), sorted(over.items())[:3])


# ---------- "each thing once, where it fits" ----------

def test_nothing_that_is_left_out_would_fit_where_it_was_tried(tmp_path, monkeypatch):
    """The designer's "each thing once, where it fits": a candidate that does not fit is left out and the pass goes
    on, so no candidate that a text leaves out would have fitted beside the text as it stood when it was tried (the
    text as sent with what the one order adds after the candidate taken back: _instructions_fitting.would_fit)"""
    fitting = {}
    for sent in _texts(tmp_path, monkeypatch, (60, 120), (1000, 1500, 2000)):
        found = would_fit(sent.guard, sent.roots, sent.text, sent.budget)
        if found:
            fitting[sent.name] = found
    assert fitting == {}, (len(fitting), sorted(fitting.items())[:3])


def test_a_candidate_left_out_fits_as_sent_only_where_something_tried_after_it_made_room(tmp_path, monkeypatch):
    """A candidate is tried once (the designer's "each thing once"; a second trial is his to decide), so one that is
    left out can fit beside the text as sent. That happens only where something tried after it made the room, by
    one of two causes, and both occur: a deviation named after it (two changed settings, one of them the cycles'
    switch, which the cycles' sentence states), and a later candidate that is shorter than what it replaces (the
    review's projects whose switches, stated per family, are shorter than as shared). Each budget swept"""
    from test_mcp_instructions_weights import project
    root = project(tmp_path / "p", 4)
    with (root / ".headrace" / "rules.yaml").open("a", encoding="utf-8") as rules:
        rules.write("dependency_cycles:\n  enabled: false\nduplication:\n  max_score: 15\n")
    guards = [Headrace(str(root))]
    for name, parts in _projects().items():
        guard = Headrace(str(_write(tmp_path / name, *parts)))
        forms = mcp_sections.switch_forms(guard.config, mcp_sections.checked_families(guard))
        if any(stated != shared and len(stated) < len(shared) for shared, stated in forms):
            guards.append(guard)
    assert len(guards) > 1
    causes = set()
    for guard in guards:
        # The first project's window: the union of what each side of the merge of 2026-12-17 swept, to be measured
        # again on the merged head. Main (the size sentence naming the primary family, values bare): the first cause
        # at the width 40 (1040-1160) and at 80 (1212-1238, 2026-12-13). The branch of 2026-12-12 (every value
        # quoted, the path at 80, the texts of before design A): 900, 902 and 1,240 to 1,266 (swept from 900 to 1,598
        # by 2 on b440690d). The test fails if either cause stops occurring
        for budget in range(1040, 1300, 2) if guard is guards[0] else range(1100, 1600, 4):
            monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
            text = mcp_server.server_instructions(guard)
            assert would_fit(guard, False, text, budget) == [], (budget, text)
            for found in fits_only_since_it_was_tried(guard, False, text, budget).values():
                assert set(found) <= set(CAUSES), found
                causes |= set(found)
    assert causes == set(CAUSES), causes


def test_with_room_for_everything_the_text_is_the_whole_text(tmp_path, monkeypatch):
    """Where nothing has to be left out the text is every line with its lists at their longest and the longer rules
    sentence, every piece in its longest form, and every deviation named, and no pointer"""
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 6)
    for sent in _texts(tmp_path, monkeypatch):
        guard, lines = sent.guard, summaries(sent.guard, sent.roots)[(mcp_fitting.LIST_LIMITS[0], True)]
        families = mcp_sections.checked_families(guard)
        switches = (True,) * len(mcp_sections.switch_forms(guard.config, families))
        whole = mcp_sections.with_pieces(lines, guard.config, families, mcp_sections.cycle_families(guard, families),
                                         True, 0, 0, switches, guard.go_ahead_threshold)  # and what each on means
        plain, long_size = mcp_sections.size_sentences(guard)  # the size sentence's long form (design A)
        whole = [long_size if line == plain else line for line in whole]
        found = mcp_deviations.deviations(guard, sent_in(guard, whole))
        assert sent.text.split("\n") == whole[:-1] + mcp_deviations.said(found, found) + whole[-1:], sent.name


def test_no_list_is_shorter_than_main_sent_it(tmp_path, monkeypatch):
    """The lists start at the length main gave them (mcp_fitting.BASE_LIST_PATH_CHARS; the lead's ruling of
    2026-12-06): where main's summary fitted at a list length, its path counted at 120 characters, no text sends the
    lists shorter; and both a list at that length and a longer one occur"""
    limits, seen = mcp_fitting.LIST_LIMITS, set()
    for sent in _texts(tmp_path, monkeypatch, WIDTHS):
        limit = sent_form(sent.text, summaries(sent.guard, sent.roots))[0]
        base = main_list_limit(sent.guard, sent.roots, sent.budget)
        assert limits.index(limit) <= limits.index(base), (sent.name, limit, base)
        seen.add(limit == base)
    assert seen == {True, False}


@pytest.mark.parametrize("failing", ["_instruction_lines", "fitted_lines"])
def test_the_summary_that_cannot_be_made_is_one_line_within_the_budget(tmp_path, monkeypatch, failing):
    """server_instructions never raises: when the lines or their fitting fail, the one line that says so"""
    def fails(*args, **kwargs):
        raise RuntimeError("no summary")
    guard = Headrace(str(_write(tmp_path / "p", *_projects()["none-True"])))
    monkeypatch.setattr(mcp_server, failing, fails)
    for roots in (False, True):
        text = mcp_server.server_instructions(guard, roots)
        assert mcp_server._UNREADABLE_RULES.split("; ")[1] in text and len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS
