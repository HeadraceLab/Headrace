"""With enforcement.enabled false, the MCP instructions say that the gate is off: a line that is sent holds a sentence
that says it, or the deviation enforcement.enabled is named (the lead's work order w81 of 2026-12-19 for line ra2,
ruling 1; the second look's G1). Whether a line says that the gate is off is a fact of the sentence that was sent,
never inferred from a state: one family file that cannot be loaded with the gate off has a sentence that holds no
word of the gate, and main named the setting there.

- The look's state exactly (one layer, the gate off in the rules file, .headrace/rules.python.yaml unparsable), plain
  and roots: the deviation is named, as main names it.
- Derived: every state in which enforcement is off, as the enforcement layer reads it, over every kind of file of the
  rules that can fail to load (each row of the table of the loaded files, config_loaded_files.LOADED_FILES, and the
  family files of a directory that cannot be listed, core_rules_file.FAMILY_FILES), several at once, and none; with
  the rules found at the default place or named at launch; with and without a required second opinion; plain and
  roots: a sent line says the gate is off or the deviation is named. The states are made from those tables, not typed,
  so that a state nobody thought of is held too.
"""
import itertools
import json
import os
import stat
import sys
from typing import Dict, Iterator, NamedTuple, Optional, Tuple

import pytest

from headrace import Headrace, mcp_server
from headrace.config_files import family_path
from headrace.config_loaded_files import LOADED_FILES
from headrace.core_rules_file import FAMILY_FILES

BROKEN = "[\n"  # not valid YAML, not valid JSON: a file of the rules that cannot be loaded, whatever its row
LAUNCHED = "conf"  # the directory of a rules file named at launch
OPINION = {"second_opinion": {"command": ["tools/op"], "required": True, "name": "opn"}}
SOURCES = {"pyproject.toml": "", "src/app.py": "def f():\n    return 1\n"}
LAYERS = {"layers": [{"name": "app", "pattern": "src/**"}]}
# The kinds of file that can fail to load: each row of the table of the loaded files, and the family files of a
# directory that cannot be listed (no row: the directory, not a file, fails)
KINDS = tuple(row.name for row in LOADED_FILES) + (FAMILY_FILES,)
# The places the gate's switch can be written in: the rows of the table that name a fixed path (a family file holds
# no enforcement section)
GATE_PLACES = tuple(dict.fromkeys(row.path for row in LOADED_FILES if row.path))


class State(NamedTuple):
    launched: bool  # the rules file is named at launch (conf/rules.yaml), else found at the default place
    gate_in: str  # the path the switch enforcement.enabled false is written in
    failing: Tuple[str, ...]  # the kinds of file (KINDS) that cannot be loaded
    opinion: bool  # a required second opinion

    @property
    def name(self) -> str:
        return "|".join((("launched" if self.launched else "default"), self.gate_in, "+".join(self.failing) or "none",
                         "opinion" if self.opinion else "no-opinion"))


def states() -> Iterator[State]:
    """Every combination of the places, the failing kinds (none, each, each pair) and the opinion; whether the gate is
    off in it is the program's reading (gate_off), asked when the state is built"""
    failing = [()] + [(kind,) for kind in KINDS] + list(itertools.combinations(KINDS, 2))
    for launched, gate_in, kinds, opinion in itertools.product((False, True), GATE_PLACES, failing, (False, True)):
        yield State(launched, gate_in, kinds, opinion)


def _rules_path(state: State) -> str:
    """The rules file in use"""
    return f"{LAUNCHED}/rules.yaml" if state.launched else next(row.path for row in LOADED_FILES if row.name == "rules")


def _beside(state: State) -> str:
    """The directory the family files are looked for in (beside the rules file in use)"""
    return os.path.dirname(_rules_path(state))


def _failing_path(state: State, kind: str) -> Optional[str]:
    """The file of a row that is made unloadable; None for the listing (a directory) and for a row with no file in this
    state (the enforcement section is read from the project's rules file only when another is named at launch)"""
    row = next((row for row in LOADED_FILES if row.name == kind), None)
    if row is None:
        return None
    if row.path is None:  # a family file, beside the rules file in use
        return family_path("python", _beside(state))
    if kind == "rules":
        return _rules_path(state)
    return row.path


def files_of(state: State) -> Dict[str, str]:
    """path -> text of the state's project"""
    files = dict(SOURCES)
    shared = {**LAYERS, **(OPINION if state.opinion else {})}
    files[_rules_path(state)] = json.dumps(shared)
    if state.gate_in.endswith(".json"):
        files[state.gate_in] = json.dumps({"enforcement": {"enabled": False}})
    else:
        held = json.loads(files.get(state.gate_in, "{}"))
        files[state.gate_in] = json.dumps({**held, "enforcement": {"enabled": False}})
    for kind in state.failing:
        path = _failing_path(state, kind)
        if path is not None:
            files[path] = BROKEN
    return files


def _unlisted(state: State):
    """The directory to make unlistable (the listing kind), None without it"""
    return _beside(state) if FAMILY_FILES in state.failing else None


def write(root, state: State) -> None:
    """The state's project under root"""
    for rel, text in files_of(state).items():
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)


def guard_of(root, state: State):
    config = os.path.join(root, LAUNCHED, "rules.yaml") if state.launched else None
    return Headrace(str(root), config) if config else Headrace(str(root))


def texts(root, state: State) -> Optional[Tuple[bool, str, str]]:
    """(whether the gate is off as the enforcement layer reads it, the plain text, the roots text) of the state, the
    directory of the listing made unlistable while the guard is made and its text is sent; None where that cannot be
    done here (an unlistable directory on Windows or for a root user)"""
    from headrace.config_deviations import _enforcement
    unlisted = _unlisted(state)
    if unlisted is not None and (sys.platform == "win32" or os.geteuid() == 0):
        return None
    write(root, state)
    directory = os.path.join(root, *unlisted.split("/")) if unlisted else None
    if directory:
        os.chmod(directory, 0o111)
    try:
        guard = guard_of(root, state)
        return (_enforcement(guard)["enabled"] is False, mcp_server.server_instructions(guard),
                mcp_server.server_instructions(guard, True))
    finally:
        if directory:
            os.chmod(directory, stat.S_IRWXU)


def said_or_named(text: str) -> Tuple[bool, bool]:
    """(a line says the gate is off, by the words of the sentences that say it, read in the server's own text of the
    line; the deviation enforcement.enabled is named): the test's own reading"""
    from _instructions_values import server_text
    from headrace.mcp_deviations import HEAD
    from _instructions_fitting import GATE_OFF_WORDS
    own = server_text(text).split("\n")
    said = any(words in line for line in own for words in GATE_OFF_WORDS)
    named = any(line.startswith(HEAD) and "enforcement.enabled false" in line for line in own)
    return said, named


# ---------- the look's state, exactly ----------

@pytest.mark.parametrize("roots", (False, True), ids=("plain", "roots"))
def test_one_family_file_that_cannot_be_loaded_with_the_gate_off_names_the_gate(tmp_path, roots):
    """The second look's probe q01: one layer, enforcement.enabled false in the rules file, .headrace/rules.python.yaml
    unparsable. The family file's sentence holds no word of the gate, so the deviation is named, as main names it"""
    from headrace.mcp_deviations import HEAD
    root = tmp_path / "p"
    for rel, text in {**SOURCES, ".headrace/rules.yaml": json.dumps({**LAYERS, "enforcement": {"enabled": False}}),
                      ".headrace/rules.python.yaml": "size: [not, a, mapping\n"}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    text = mcp_server.server_instructions(Headrace(str(root)), roots)
    assert "While .headrace/rules.python.yaml cannot be loaded, no file of the family python" in text, text
    assert f"{HEAD}enforcement.enabled false (safe_write and enforcement_check do not block)." in text.split("\n"), text


# ---------- every state with the gate off ----------

# A state whose directory cannot be listed is made with POSIX modes, so the tests that walk the states are marked
# for Windows as docs/TESTING.md says (the scan of tests/_windows_marks.py reads this mark, not the condition in texts)
POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="a directory is made unlistable with POSIX modes")

GATE_OFF_STATES = list(states())


@POSIX_MODES
def test_the_states_cover_every_kind_with_the_gate_off(tmp_path):
    """The derived states reach the gate off with each kind of file that can fail to load, alone and folded with
    another, with a required opinion, and with none failing: the derivation is not emptied by its filter. The one
    kind never failing with the gate off is the enforcement file itself: while it cannot be loaded the enforcement
    layer reads the switch as on (a wrong value of a blocking switch blocks), so its states say nothing of an off gate"""
    alone, folded, opinion = set(), set(), False
    for index, state in enumerate(GATE_OFF_STATES):
        made = texts(tmp_path / str(index), state)
        if made is None or not made[0]:
            continue
        (alone if len(state.failing) < 2 else folded).update(state.failing or ("none",))
        opinion |= state.opinion
    enforcement = next(row.name for row in LOADED_FILES if row.path and row.path.endswith(".json"))
    unlistable = sys.platform != "win32" and os.geteuid() != 0
    expected = {"none", *(kind for kind in KINDS if kind != enforcement and (kind != FAMILY_FILES or unlistable))}
    assert expected <= alone and expected - {"none"} <= folded and opinion, (sorted(alone), sorted(folded))
    assert enforcement not in alone | folded, (sorted(alone), sorted(folded))


@POSIX_MODES
@pytest.mark.parametrize("state", GATE_OFF_STATES, ids=lambda state: state.name)
def test_a_sent_line_says_the_gate_is_off_or_the_deviation_is_named(tmp_path, state):
    """In every state in which enforcement is off, plain and roots: some sent line says so by a sentence that carries
    the gate's words, or the deviation enforcement.enabled is named, and not both (a setting a sentence states is not
    counted again: the review of mcp-13, M2)"""
    made = texts(tmp_path / "p", state)
    if made is None:
        pytest.skip("a directory that cannot be listed: POSIX modes, not a root user")
    off, plain, roots = made
    if not off:
        return  # the gate is on in this state: nothing to say
    for text in (plain, roots):
        said, named = said_or_named(text)
        assert said != named, text


# ---------- which sentences carry the gate's words: stated once, beside them ----------

def test_each_sentence_of_a_state_is_marked_by_the_words_it_carries():
    """Every sentence of a state the instructions can send (the sentences of the files that cannot be loaded,
    mcp_notes; the forms of a required opinion's clause, core_second_opinion) has its mark beside it (GATE_WORDS),
    and a sentence is marked as saying the gate is off exactly when it holds the words by which this test reads that"""
    from headrace import core_second_opinion, mcp_notes
    from _instructions_fitting import GATE_OFF_WORDS
    states = {value for name, value in vars(mcp_notes).items()
              if name.isupper() and isinstance(value, str) and value.startswith("While ")}
    clauses = {value for value in vars(core_second_opinion).values()
               if isinstance(value, str) and value.startswith(", and it is required")}
    assert states == set(mcp_notes.GATE_WORDS) and clauses == set(core_second_opinion.GATE_WORDS), (states, clauses)
    for table in (mcp_notes.GATE_WORDS, core_second_opinion.GATE_WORDS):
        for sentence, marked in table.items():
            assert any(words in sentence for words in GATE_OFF_WORDS) is marked, sentence


@POSIX_MODES
@pytest.mark.parametrize("roots", (False, True), ids=("plain", "roots"))
def test_the_record_not_the_state_says_the_gate_is_off(tmp_path, monkeypatch, roots):
    """Where a line marked as saying the gate is off is in the state's lines but taken as unmarked, the deviation is
    named: what leaves it out is the mark of a sent line, not the file that cannot be loaded"""
    from headrace import mcp_deviations, mcp_notes
    state = State(False, ".headrace/enforcement.json", ("rules",), False)
    made = texts(tmp_path / "before", state)
    assert made[0] and said_or_named(made[1 + roots]) == (True, False), made
    monkeypatch.setattr(mcp_notes, "GATE_WORDS", dict.fromkeys(mcp_notes.GATE_WORDS, False))
    made = texts(tmp_path / "after", state)
    assert said_or_named(made[1 + roots]) == (True, True), made[1 + roots]
    assert mcp_deviations.HEAD in made[1 + roots]
