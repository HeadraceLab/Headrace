"""What a text of the MCP instructions holds and leaves out, read from the text itself (the tests of the fitting,
headrace.mcp_fitting: tests/test_mcp_fitting.py and the tests of each sentence of the summary). Nothing here asks the
fitting what it did: the summary's lines and pieces are made again without a budget and looked for in the text.

"Left out" is read by the count of the designer's table (left_out): a line of the summary sent in none of its
forms, the weights, the families' sentence (also when its shorter form stands in its place: the lead's ruling B of
2026-12-06), the cycles' sentence in neither form, a switch not stated per family, a deviation only counted. A
shorter form of the cycles' sentence or of the rules sentence, or a list at the length main gave it, is nothing left
out. The size sentence sent without its long form (the range above the limits, and the pointer to each language's
limits) is a piece left out: the designer's answer 2 of 2026-12-17, "The clause stays
'where it fits', and a pointer is due whenever it is not sent". What a switch that is on means for the verdict (design K1,
line C) is a piece left out where a switch is on and the text does not say it."""
import re

from headrace import Headrace, mcp_deviations, mcp_fitting, mcp_sections, mcp_server
from _instructions_budget import budgeted_length

POINTERS = (mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER)
_LAST = re.compile(r"and (\d+) more: ask enforcement_status")
ALONE = re.compile(r"(\d+) settings? changed from the built-in defaults: ask enforcement_status\.")
SWITCHES_HEAD = "Dangerous-call patterns ("


# The words by which the tests read that a line says the gate is off: the sentence of a file of the rules that cannot
# be loaded and that of a required opinion, with enforcement.enabled false (the oracle of
# test_mcp_deviations_one_list._STATED_BY; the product knows it by the marks beside its sentences, GATE_WORDS)
GATE_OFF_WORDS = ("since enforcement.enabled is false", "but enforcement is off")


def sent_in(guard, lines) -> "mcp_deviations.Sent":
    """What lines of a text sent, read from the text itself (the test's own reading; the product asks the fitting's
    record, mcp_deviations.Sent): the pieces each found by its sentence's head in the server's words of a line (its
    values taken out, so that no value can stand for a sentence), the lines, and whether a line says that the gate is
    off, by the words of the sentences that say it (GATE_OFF_WORDS)"""
    from _instructions_values import server_text
    own = [server_text(line) for line in lines]
    pieces = {mcp_sections.WEIGHTS_PIECE} if any(line.startswith("A check passes") and " Risk score: " in line
                                                 for line in own) else set()
    pieces |= {mcp_sections.CYCLES_PIECE} if any("New dependency cycles (dependency_cycles.enabled)" in line
                                                 for line in own) else set()
    pieces |= {mcp_sections.FAMILIES_PIECE} if any(line.startswith(("Rules per language (", "Family rules apply ("))
                                                   for line in own) else set()
    gate_off = any(words in line for line in own for words in GATE_OFF_WORDS)
    return mcp_deviations.Sent(frozenset(pieces), tuple(lines), gate_off)


def instructions(guard, roots: bool = False) -> str:
    return mcp_server.server_instructions(guard, roots)


def pointed(text: str) -> bool:
    return bool(set(POINTERS) & set(text.split("\n")))


# The long form of the size sentence (design A): its range clause and its pointer to each language's limits, the last
# kind of the order (mcp_fitting.ORDER, "size")
_SIZE_LONG = re.compile(r"(; up to \d+ % over a limit is an info finding)?\.( The limits of another language are given "
                        r"by enforcement_status\.)?$")


def bare(line: str) -> str:
    """A line without the pieces it may hold (the weights, the cycles sentence, a switch's value stated per family,
    the size sentence's long form): what names the line whatever pieces it is sent with"""
    if line.startswith("Size limits: ") or line.startswith("Size limits ("):  # named where the families differ
        line = _SIZE_LONG.sub(".", line, count=1)
    line = re.sub(r" Risk score: .*?score_points: points per type\.", "", line)
    line = re.sub(r" New dependency cycles \(dependency_cycles\.enabled\).*$", "", line)
    switches = re.findall(r"(?:^|\. )([A-Z][^.:]*\([a-z_.]+\)): ", line)
    return " ".join(switches) if line.startswith(SWITCHES_HEAD) else line


def said(text: str) -> tuple:
    """(the items the deviations line states, the number it counts as left out) of a text"""
    for line in text.splitlines():
        alone = ALONE.fullmatch(line)
        if alone:
            return [], int(alone.group(1))
        if line.startswith(mcp_deviations.HEAD):
            parts = line[len(mcp_deviations.HEAD):-1].split("; ")
            last = _LAST.fullmatch(parts[-1])
            return (parts[:-1], int(last.group(1))) if last else (parts, 0)
    return [], 0


def summaries(guard, roots: bool) -> dict:
    """(list length, longer rules sentence) -> the summary's lines without a piece, as shown"""
    with mcp_sections.at_fixed_width():
        lead = [mcp_sections.workspace_sentence(guard.project_path)] if roots else []
        return {(limit, long): [mcp_sections.shown_in(line, guard.project_path)
                                for line in lead + mcp_server._instruction_lines(guard, limit, roots, long)]
                for limit in mcp_fitting.LIST_LIMITS for long in (False, True)}


def pieces(guard) -> dict:
    """The pieces of the summary as a text holds them: name -> its forms, the longest first"""
    config, families = guard.config, mcp_sections.checked_families(guard)
    cycled = mcp_sections.cycle_families(guard, families)
    found = {"weights": [f" {mcp_sections.weights_sentence(config)}"],
             "cycles": [f" {mcp_sections.cycle_sentence(config, cycled, short)}" for short in (False, True)]}
    sentence = mcp_sections.languages_sentence(config)
    if sentence:
        found["families"] = [f"\n{sentence}\n", f"\n{mcp_sections.languages_pointer(sentence)}\n"]
    for index, (shared, stated) in enumerate(mcp_sections.switch_forms(config, families)):
        if stated != shared:
            found[f"switch {index}"] = [stated]
    return found


def level_forms(guard) -> list:
    """For each form a switch of the switches line can be sent in (shared, stated per family), (the form, the form
    with what the switch means for the verdict), where the two differ: the switches that are on"""
    families = mcp_sections.checked_families(guard)
    return [(short, long) for plain, meant in zip(mcp_sections.switch_forms(guard.config, families),
                                                  mcp_sections.switch_forms(guard.config, families,
                                                                            guard.go_ahead_threshold))
            for short, long in zip(plain, meant) if short != long]


def _levels_left_out(guard, text: str) -> bool:
    """Whether a switch is on and the text does not say what it means"""
    return any(short in text and long not in text for short, long in level_forms(guard))


def _pass_was_whole(guard, roots: bool, text: str, lines: list, named: list, budget: int) -> bool:
    """Whether the pass of the fitting started from the whole text and the pointer of text was added after it, for what
    a switch that is on means (mcp_fitting._with_meaning): only that meaning, and in the window the range above the size
    limits, are left out, and the text with the range back and without the pointer fits the budget (where the pass
    did not start whole, that text, which holds every line and piece at least at its shortest form, does not)"""
    out = left_out(guard, roots, text)
    if "levels" not in out or not set(out) <= {"levels", "size"}:
        return False
    plain, long_size = mcp_sections.size_sentences(guard)
    back = [long_size if line == plain else line for line in lines]
    return length_with(guard, back, named, []) <= budget


def left_out(guard, roots: bool, text: str) -> list:
    """What a text leaves out, by the count of the designer's table (the module's docstring)"""
    sent, forms, parts = {bare(line) for line in text.split("\n")}, summaries(guard, roots), pieces(guard)
    out = [f"line {index}" for index in range(len(forms[(1, False)]))
           if not any(bare(lines[index]) in sent for lines in forms.values())]
    out += [name for name, (longest, *_) in parts.items() if name != "cycles" and longest not in text]
    out += ["cycles"] if not any(form in text for form in parts["cycles"]) else []
    plain, long_size = mcp_sections.size_sentences(guard)
    out += ["size"] if long_size != plain and plain in text.split("\n") else []
    out += ["levels"] if _levels_left_out(guard, text) else []
    return out + (["counted"] if said(text)[1] else [])


def sent_form(text: str, forms: dict) -> tuple:
    """The list length and the rules form a text was built with: the summary that shares most lines with it, the
    longest list and the shorter rules sentence among equals"""
    sent = {bare(line) for line in text.split("\n")}
    return max(forms, key=lambda key: (sum(bare(line) in sent for line in forms[key]),
                                       -mcp_fitting.LIST_LIMITS.index(key[0]), not key[1]))


def content(text: str) -> list:
    """The lines of a text without the deviations line and the pointer"""
    return [line for line in text.split("\n") if line not in POINTERS and not line.startswith(mcp_deviations.HEAD)
            and not ALONE.fullmatch(line)]


def length_with(guard, lines: list, named: list, pointer: list) -> int:
    """The length of lines with the deviations line made again for what they state (those of named named, the rest
    counted) and the pointer, the path counted at the width"""
    found = mcp_deviations.deviations(guard, sent_in(guard, lines))
    line = mcp_deviations.said(found, [item for item in found if item.words in named])
    return budgeted_length("\n".join(lines[:-1] + line + pointer + lines[-1:]), guard.project_path)


def _piece_trials(guard, lines: list, text: str) -> dict:
    """A text's lines with each piece it lacks added alone, or with the longer form of a piece it holds"""
    def on(head, change):
        return [change(line) if line.startswith(head) else line for line in lines]
    parts, trials = pieces(guard), {}
    if parts["weights"][0] not in text:
        trials["weights"] = on("A check passes", lambda line: line + parts["weights"][0])
    sentence, shorter = (form.strip("\n") for form in parts.get("families", ["", ""]))
    if sentence and sentence not in lines and shorter not in lines:
        trials["families"] = lines[:-1] + [shorter] + lines[-1:]
    elif sentence and sentence not in lines:
        trials["families' sentence"] = [sentence if line == shorter else line for line in lines]
    long, short = parts["cycles"]
    if not any(form in text for form in parts["cycles"]):
        trials["cycles"] = on(SWITCHES_HEAD, lambda line: line + short)
    elif long not in text:
        trials["cycles' long form"] = on(SWITCHES_HEAD, lambda line: line.replace(short, long, 1))
    for name, (stated, *_) in parts.items():
        if name.startswith("switch ") and stated not in text:
            shared = mcp_sections.switch_forms(guard.config, mcp_sections.checked_families(guard))[int(name[7:])][0]
            trials[name] = on(SWITCHES_HEAD, lambda line, a=shared, b=stated: line.replace(a, b, 1))
    plain, long_size = mcp_sections.size_sentences(guard)
    if plain in lines and long_size != plain:
        trials["size's long form"] = [long_size if line == plain else line for line in lines]
    if _levels_left_out(guard, text):
        def meaning(line):
            for short, long in level_forms(guard):
                line = line if long in line else line.replace(short, long, 1)
            return line
        trials["levels"] = on(SWITCHES_HEAD, meaning)
    return {name: trial for name, trial in trials.items() if trial != lines}


def _beside(guard, roots: bool, text: str, forms: dict) -> dict:
    """What a text leaves out, each added alone to all it sends: name -> (the lines, the deviations named, the
    pointer) of the text with it: a line of the summary ("line <index>"), a piece or the longer form of one, a
    deviation named ("deviation <its words>"), the longer rules sentence, a longer list, the long pointer"""
    lines, named, pointer = content(text), said(text)[0], [line for line in text.split("\n") if line in POINTERS]
    limit, long = sent_form(text, forms)
    whole, sent, first = forms[(limit, long)], {bare(line) for line in lines}, 1 if roots else 0
    trials = {f"line {index}": lines[:-1] + [whole[index]] + lines[-1:]
              for index in mcp_fitting._may_be_left_out(whole) if bare(whole[index]) not in sent}
    trials.update(_piece_trials(guard, lines, text))
    if not long and forms[(limit, True)][first] != whole[first] and lines[first] == whole[first]:
        trials["the longer rules sentence"] = [forms[(limit, True)][first] if index == first else line
                                               for index, line in enumerate(lines)]
    for other in mcp_fitting.LIST_LIMITS[:mcp_fitting.LIST_LIMITS.index(limit)]:
        swap = dict(zip(whole, forms[(other, long)]))
        if any(swap.get(line, line) != line for line in lines):
            trials[f"list {other}"] = [swap.get(line, line) for line in lines]
    made = {name: (trial, named, pointer) for name, trial in trials.items()}
    for item in mcp_deviations.deviations(guard, sent_in(guard, lines)):
        if item.words not in named:
            made[f"deviation {item.words}"] = (lines, named + [item.words], pointer)
    if pointer == [mcp_deviations.SHORT_POINTER]:
        made["long pointer"] = (lines, named, [mcp_deviations.POINTER])
    if pointer and _pass_was_whole(guard, roots, text, lines, named, mcp_server.INSTRUCTIONS_MAX_CHARS):
        made.pop("size's long form", None)  # the window: the range gave way after the pass (mcp_fitting._with_meaning)
    return made


# The first word of a name of _beside -> the kind of mcp_fitting.ORDER it is a candidate of
_KINDS = {"line": "lines", "weights": "weights", "families": "families", "families'": "families", "cycles": "cycles",
          "cycles'": "cycles", "switch": "switches", "deviation": "deviations", "the": "rules", "list": "lists",
          "long": "pointer", "size's": "size", "levels": "levels"}


def _place(guard, name: str) -> tuple:
    """Where a candidate of _beside is tried in the one order (mcp_fitting.ORDER): (its kind's row, its place within
    the kind: a line's index, a switch's index, a deviation's place in the order of priority)"""
    keys = [kind.key for kind in mcp_fitting.ORDER]
    head, _, rest = name.partition(" ")
    kind = _KINDS[head]
    if kind in ("lines", "switches"):
        return keys.index(kind), int(rest)
    if kind == "deviations":
        return keys.index(kind), [item.words for item in mcp_deviations.deviations(guard, mcp_deviations.Sent())].index(rest)
    return keys.index(kind), 0


def _undone(guard, roots: bool, text: str, forms: dict, budget: int, place: tuple, kinds: frozenset) -> str:
    """The text as it stood when the candidate at place was tried, as far as kinds goes: what the text holds of the
    kinds in kinds that the one order adds AFTER that place is taken back to the form the pass starts with. Where the
    text carries the pointer the pass starts from no line, no piece, no switch stated per family and no deviation
    named; where it carries none (the whole text fitted), from the whole text with the shortest forms that leave
    nothing out (mcp_fitting.SHORT_FORM_SUFFICES), so only the longer rules sentence and the longer lists are taken
    back (the size sentence's long form is in the whole text: without it the pointer is due). The lists start at the length main gave them (main_list_limit)"""
    keys = [kind.key for kind in mcp_fitting.ORDER]
    row, within = place
    after = {key for index, key in enumerate(keys) if index > row} & kinds
    lines, named, pointer = content(text), said(text)[0], [line for line in text.split("\n") if line in POINTERS]
    limit, long = sent_form(text, forms)
    whole_pass = _pass_was_whole(guard, roots, text, lines, named, budget)
    if not pointer or whole_pass:  # the pass started from the whole text
        after &= {"rules", "lists"}
    if pointer and whole_pass:  # the pointer, and the window's range given way, came after the pass
        pointer = []
        plain, long_size = mcp_sections.size_sentences(guard)
        lines = [long_size if line == plain else line for line in lines]
    parts, families = pieces(guard), mcp_sections.checked_families(guard)
    if "lines" in kinds and keys[row] == "lines":
        whole = forms[(limit, long)]
        later = {bare(whole[index]) for index in mcp_fitting._may_be_left_out(whole) if index > within}
        lines = [line for line in lines if bare(line) not in later]
    if "weights" in after:
        lines = [line.replace(parts["weights"][0], "") for line in lines]
    if "families" in after and "families" in parts:
        lines = [line for line in lines if line not in [form.strip("\n") for form in parts["families"]]]
    if "cycles" in after:
        lines = [line.replace(parts["cycles"][0], "").replace(parts["cycles"][1], "") for line in lines]
    forms_of = mcp_sections.switch_forms(guard.config, families)
    for index, (shared, stated) in enumerate(forms_of):
        if stated != shared and ("switches" in after or ("switches" in kinds and keys[row] == "switches"
                                                         and index > within)):
            lines = [line.replace(stated, shared, 1) if line.startswith(SWITCHES_HEAD) else line for line in lines]
    if "deviations" in after:
        named = []
    elif "deviations" in kinds and keys[row] == "deviations":
        order = [item.words for item in mcp_deviations.deviations(guard, mcp_deviations.Sent())]
        named = [words for words in named if order.index(words) < within]
    back = (main_list_limit(guard, roots, budget) if "lists" in after else limit, long and "rules" not in after)
    swap = dict(zip(forms[(limit, long)], forms[back]))
    lines = [swap.get(line, line) for line in lines]
    if "pointer" in after:
        pointer = [mcp_deviations.SHORT_POINTER]
    if "size" in after:
        plain, long_size = mcp_sections.size_sentences(guard)
        lines = [plain if line == long_size else line for line in lines]
    if "levels" in after:
        for short, long in level_forms(guard):
            lines = [line.replace(long, short, 1) for line in lines]
    found = mcp_deviations.deviations(guard, sent_in(guard, lines))
    line = mcp_deviations.said(found, [item for item in found if item.words in named])
    return "\n".join(lines[:-1] + line + pointer + lines[-1:])


_ALL = frozenset(kind.key for kind in mcp_fitting.ORDER)
# What a candidate tried after another can do to the room of the earlier one, by the two causes: a deviation named
# after it (the line of the deviations is longer by a name, or loses the count's words or a name that the earlier
# candidate would take off it), and a later candidate whose text is shorter than what it replaces (a switch stated
# per family whose value is shorter than the shared one, a piece that takes deviations off the line of the count)
CAUSES = {"a deviation named after it": frozenset(("deviations",)),
          "a later candidate that is shorter": _ALL - {"deviations"}}


def _fits_with(guard, roots: bool, text: str, forms: dict, budget: int, name: str) -> bool:
    found = _beside(guard, roots, text, forms).get(name)
    return found is not None and length_with(guard, *found) <= budget


def _fitting(guard, roots: bool, text: str, budget: int) -> dict:
    """For each candidate a text leaves out (_beside): (whether it fits beside all the text sends, whether it fits
    beside the text as it stood when it was tried: _undone of every kind)"""
    forms, made = summaries(guard, roots), {}
    for name, found in _beside(guard, roots, text, forms).items():
        then = _undone(guard, roots, text, forms, budget, _place(guard, name), _ALL)
        made[name] = (length_with(guard, *found) <= budget, _fits_with(guard, roots, then, forms, budget, name))
    return made


def would_fit(guard, roots: bool, text: str, budget: int) -> list:
    """The candidates a text leaves out that fitted when they were tried: the designer's "each thing once, where it
    fits" says none. A candidate tried once is not tried again, so one that is left out may fit beside the text as
    sent where something tried after it made room (fits_only_since_it_was_tried names those)"""
    return sorted(name for name, (_, then) in _fitting(guard, roots, text, budget).items() if then)


def fits_only_since_it_was_tried(guard, roots: bool, text: str, budget: int) -> dict:
    """The candidates a text leaves out that fit beside all it sends and did not fit when they were tried, each with
    the causes (CAUSES) that alone take its room away again: both causes where each alone does, or where only the two
    together do"""
    forms, made = summaries(guard, roots), {}
    for name, (now, then) in _fitting(guard, roots, text, budget).items():
        if now and not then:
            place = _place(guard, name)
            alone = {cause for cause, kinds in CAUSES.items()
                     if not _fits_with(guard, roots, _undone(guard, roots, text, forms, budget, place, kinds), forms,
                                       budget, name)}
            made[name] = sorted(alone or CAUSES)
    return made


def main_list_limit(guard, roots: bool, budget: int) -> int:
    """The list length main gave (bde211fd): the first at which the summary's lines without a piece fit the budget
    under main's labels, the path counted at 120 characters"""
    from headrace.languages import main_family_labels
    with main_family_labels():
        mains = summaries(guard, roots)
    shown = mcp_sections.at_width(mcp_sections.path_shown(guard.project_path))

    def counted(lines: list) -> int:
        text = "\n".join(lines)
        return len(text) - len(shown) + 120 if shown in text else len(text)
    return next((limit for limit in mcp_fitting.LIST_LIMITS if counted(mains[(limit, False)]) <= budget),
                mcp_fitting.LIST_LIMITS[-1])


def sent(root, roots: bool = False) -> tuple:
    """(the guard of the project at root, its instructions), after holding what every text of the fitting holds
    (assert_fitted)"""
    guard = Headrace(str(root))
    text = instructions(guard, roots)
    assert_fitted(guard, roots, text)
    return guard, text


def first_piece_fits(guard, roots: bool, piece: str) -> bool:
    """Whether piece (a name of pieces: its longest form) fits where it is the first thing added after every line of
    the summary, the lists at the length main gave them, beside the count of the deviations and the short pointer:
    the room a piece finds at its turn when no line is left out and no piece before it is sent"""
    budget = mcp_server.INSTRUCTIONS_MAX_CHARS
    lines = summaries(guard, roots)[(main_list_limit(guard, roots, budget), False)]
    trial = _piece_trials(guard, lines, "\n".join(lines))[piece]
    return length_with(guard, trial, [], [mcp_deviations.SHORT_POINTER]) <= budget


def assert_fitted(guard, roots: bool, text: str, budget: int = 0) -> None:
    """What every text of the fitting holds: within the budget as sent and with the path counted at its width; the
    pointer exactly where something is left out; nothing that is left out would fit; no list shorter than main sent
    it"""
    budget = budget or mcp_server.INSTRUCTIONS_MAX_CHARS
    assert max(len(text), budgeted_length(text, guard.project_path)) <= budget, text
    assert pointed(text) == bool(left_out(guard, roots, text)), (left_out(guard, roots, text), text)
    assert would_fit(guard, roots, text, budget) == [], text
    limits = mcp_fitting.LIST_LIMITS
    assert limits.index(sent_form(text, summaries(guard, roots))[0]) <= limits.index(
        main_list_limit(guard, roots, budget)), text
