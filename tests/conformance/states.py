"""The state table of guard 1 of the systemic guards (out/systemic-guards-plan-20261130.md, section 2): the project
states that change what a check answers, each with how a project gets into it, its word (the program's own constant,
imported by name, never typed again), whether it closes the gate, and the projects of the grid "state x entry point"
(every state alone, and each pair of the gate states).

A project is the `plain` conformance project (conformance.result_projects) with three more files every one-file entry
point is called for (OTHERS: one outside a scope of src/**, one ignored by .gitignore, one exempted by
ignore_patterns where a state names it), the state's rules laid over the plain rules, and its enforcement settings in
.headrace/enforcement.json (so that a rules file that cannot be loaded leaves them in effect)."""
import itertools
import json
from pathlib import Path
from typing import Dict, NamedTuple, Optional, Tuple

import yaml

from conformance import result_projects, state_opinions
from conformance.result_projects import CHECKED, NOT_CHECKED, RULES, build


def said() -> Dict[str, Tuple[Tuple[str, ...], Tuple[str, ...]]]:
    """state -> (its words, the files they are said of): the program's constants, any of which says the state; an
    output about one of the files (and every directory output that names one) carries one of the words"""
    from headrace.core_not_checked import EVERY_FILE_OUTSIDE_SCOPE, NOT_CHECKED_LISTED, NOT_CHECKED_SAID, _kinds
    from headrace.core_rules_file import MESSAGE
    from headrace.core_scope import IGNORE_PATTERNS_NOTE, OUTSIDE_SCOPE_NOTE
    from headrace.core_second_opinion_reasons import ABSENT, REQUIRED
    from headrace.skip_notes import GENERATED_FILE_SKIPS
    label = dict(_kinds())  # the note of a kind -> its label in the counts
    unloadable = MESSAGE.split(" ({reason})")[0].split("{path} ", 1)[1]  # "cannot be loaded" (of every kind of file)
    return {"unloadable": ((unloadable,), CALLED),
            "threshold-0": ((NOT_CHECKED_SAID.lstrip("; "), NOT_CHECKED_LISTED.strip()),
                            NOT_CHECKED),
            "scope-some": ((OUTSIDE_SCOPE_NOTE, label[OUTSIDE_SCOPE_NOTE]), ("tools/build.py",)),
            "scope-none": ((EVERY_FILE_OUTSIDE_SCOPE, OUTSIDE_SCOPE_NOTE, label[OUTSIDE_SCOPE_NOTE]), CALLED),
            "exempt": (("file exempt:", label["file exempt:"]), ("src/case.py", "src/legacy.py", "tools/build.py")),
            "ignore-patterns": ((IGNORE_PATTERNS_NOTE, label[IGNORE_PATTERNS_NOTE]), ("src/ignored.py",)),
            "opinion": ((REQUIRED.split("' ")[1].split(":")[0], ABSENT.split("' ")[1].split(" (")[0]), CHECKED),
            "generated": ((GENERATED_FILE_SKIPS[0].split(" (")[1].rstrip(")"),), ("src/gen.go",)),
            # the program builds this sentence in place (enforcement.EnforcementLayer); no constant names it
            "enforcement-off": (("enforcement layer disabled (enforcement.enabled is false)",), CALLED),
            # the second opinion's outcomes (conformance.state_opinions): said of the checked files it gave no answer
            # for (conformance.state_grid.files_of)
            **{name: (state_opinions.words(name), CHECKED) for name in state_opinions.STATE_NAMES}}


OTHERS = {"tools/build.py": "def build_value():\n    return 2\n", "gen/out.py": "def out_value():\n    return 3\n",
          "src/ignored.py": "def IgnoredName(text):\n    return eval(text)\n"}
CALLED = CHECKED + NOT_CHECKED + tuple(OTHERS)
UNLOADABLE = "layers: [\n  - name: views\n"  # not valid YAML
ZERO_RULE = {"name": "zero", "threshold": 0, "check_type": "pre-write", "blocking": True}


class State(NamedTuple):
    name: str
    rules: object = None  # laid over the plain rules (a dict), the file's text (a str), or no rules file ("none")
    enforcement: object = None  # the settings of .headrace/enforcement.json (a dict), or its text (a str)
    families: Optional[Dict] = None  # family files: name -> rules
    gate: bool = False  # a state of the gate, which meets every other gate state in a pair
    closes: bool = False  # no file passes the gate in it
    files: Optional[Dict] = None  # files of the state's own, called by the one-file entry points too
    baseline: bool = False  # a baseline taken, then src/grow.py grown (its size finding worsened)
    opinion: bool = False  # a second opinion's outcome, with its stand-in and the host's variables (state_opinions)

    @property
    def parts(self) -> Tuple[str, ...]:
        return tuple(self.name.split("+"))


OPINION = result_projects.OPINION_RULES
STATES: Tuple[State, ...] = (
    State("defaults", rules="none"),
    State("rules", rules={}),
    State("unloadable", rules=UNLOADABLE, gate=True, closes=True),
    State("enforcement-off", enforcement={"enabled": False}, gate=True),
    State("threshold-0", enforcement={"rules": [ZERO_RULE]}, gate=True, closes=True),
    State("scope-some", rules={"scope": ["src/**", "tests/**"]}, gate=True),
    State("scope-none", rules={"scope": ["nowhere/**"]}),
    State("exempt", rules={"exemptions": [{"pattern": "src/legacy.py", "reason": "kept as it is"},
                                          {"pattern": "src/case.py", "reason": "the case"},
                                          # outside the scope too where a scope is in effect: the pair meets there
                                          {"pattern": "tools/build.py", "reason": "a tool"}]}, gate=True),
    State("exempt-checks", rules={"exemptions": [{"pattern": "src/case.py", "reason": "names kept",
                                                  "checks": ["naming"]}]}),
    State("ignore-patterns", enforcement={"ignore_patterns": ["src/ignored.py"]}),
    State("family-alone", rules={"size": None}, families={"python": {"size": {"max_file_lines": 60}}}),
    State("family-beside", families={"python": {"size": {"max_file_lines": 60}}}),
    State("opinion", rules=OPINION, gate=True, closes=True),
    State("baseline", baseline=True),
    State("generated", rules={"language": ["python", "go"]}, files={"src/gen.go": result_projects.NESTING_FILES[
        "src/gen.go"]}),
)
GATE = tuple(state for state in STATES if state.gate)


def _pair(one: State, two: State) -> State:
    """Two gate states in one project: the rules of both (a text wins: the file cannot be loaded), the enforcement
    settings of both"""
    rules = one.rules if isinstance(one.rules, str) else two.rules if isinstance(two.rules, str) else \
        {**(one.rules or {}), **(two.rules or {})}
    return State(f"{one.name}+{two.name}", rules, {**(one.enforcement or {}), **(two.enforcement or {})} or None,
                 gate=True, closes=one.closes or two.closes)


# the pairs of the gate states, and the exact shape of SE H1: every file outside the scope under a rule at threshold 0
PAIRS: Tuple[State, ...] = tuple(_pair(one, two) for one, two in itertools.combinations(GATE, 2)) + (
    State("scope-none+threshold-0", {"scope": ["nowhere/**"]}, {"rules": [ZERO_RULE]}, gate=True),
    # the lead's ruling 1 of 2026-12-01 (the second look's L3): an enforcement file that cannot be loaded holds back
    # every file, a file outside the scope included (the gate's own settings; the scope is a check's)
    State("scope-some+enforcement-unloadable", {"scope": ["src/**", "tests/**"]}, "[1]", gate=True, closes=True),)
# The second opinion's outcomes (queue row SO-G): a state of their own each, required (closes the gate) or not; no pair
OPINIONS: Tuple[State, ...] = tuple(State(name, rules={}, closes=state_opinions.outcome_of(name)[1], opinion=True)
                                    for name in state_opinions.STATE_NAMES)
PROJECTS: Dict[str, State] = {state.name: state for state in STATES + PAIRS + OPINIONS}


def _rules_text(state: State) -> Optional[str]:
    if state.rules == "none":
        return None
    if isinstance(state.rules, str):
        return state.rules
    rules = {**RULES, **(state.rules or {})}
    return yaml.safe_dump({key: value for key, value in rules.items() if value is not None}, sort_keys=False)


def build_state(base: Path, name: str, writes: bool = False) -> Path:
    """The project of the state (or pair) name under base"""
    state = PROJECTS[name]
    root = build(base, "plain", writes)
    # pyproject.toml marks the project's root also without a rules file (state "defaults"), so that a temporary
    # directory inside another project (a short --basetemp under a checkout) does not make that project the root
    for rel, text in {**OTHERS, ".gitignore": "gen/\n", "pyproject.toml": ""}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    text = _rules_text(state)
    if state.opinion:
        text = yaml.safe_dump({**yaml.safe_load(text), "second_opinion": state_opinions.opinion_rules(name, root)},
                              sort_keys=False)
    held = root / ".headrace" / "rules.yaml"
    if text is None:
        held.unlink()
    else:
        held.write_text(text, encoding="utf-8")
    if state.enforcement:
        text = state.enforcement if isinstance(state.enforcement, str) else json.dumps({"enforcement": state.enforcement})
        (root / ".headrace" / "enforcement.json").write_text(text, encoding="utf-8")
    for family, rules in (state.families or {}).items():
        (root / ".headrace" / f"rules.{family}.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    for rel, text in (state.files or {}).items():
        (root / rel).write_text(text, encoding="utf-8")
    if state.baseline:
        from conformance.entry_calls import cli
        cli(root, "baseline")
        (root / "src" / "grow.py").write_text(result_projects.GROWN, encoding="utf-8")
    return root


# The files of a second opinion's outcome state: the checked files it is asked about, and one file no check runs for,
# which it is not asked about (every other file answers as in the state "rules": a third of the calls, SO-G's bound)
OPINION_CALLED = CHECKED + NOT_CHECKED[:1]


def called(name: str) -> Tuple[str, ...]:
    """The files the one-file entry points are called for in the project name"""
    return OPINION_CALLED if PROJECTS[name].opinion else CALLED + tuple(PROJECTS[name].files or ())


_RUNS: Dict = {}


def run_states(tmp_path_factory, names=None) -> Dict:
    """name -> run_variant of the state's project (every entry point of the result table), run once in the session"""
    wanted = [name for name in (names or PROJECTS) if name not in _RUNS]
    if wanted:
        base = tmp_path_factory.mktemp("states")
        for name in wanted:
            _RUNS[name] = result_projects.run_variant(base / name.replace("+", "_"), name, build_state, called(name))
    return {name: _RUNS[name] for name in (names or PROJECTS)}
