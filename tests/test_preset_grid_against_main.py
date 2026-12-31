"""The presets and the writers of a rules file against main, cell by cell (stream class-methods-rules; round 3: the
lead withdrew his ruling L2 on 2026-12-05, so a preset does to the rules files exactly what it does on main):
tests/conformance/preset_grid.py runs every writer alone and every ordered pair of writers (the second in what the
first left) over every project state the briefs and the second review enumerate; main's answers are recorded in
tests/conformance/preset_grid_main.json.gz (on 0dac9fca, compact; every answer as on 465ac826). A cell of the tree must answer as main does, except
where a row of EXCEPTIONS (ONE table, each row naming its rule) says how it differs; a cell that differs from main under
no row fails, and a row that no cell needs fails too.

The table has three kinds of row and no other: S2 (headrace init and generate_rules without a template write no
size.max_class_methods the rules in effect do not write) and the lead's ruling 4 of round 2 (RuleUI's writers write no
size.max_class_methods equal to the 20 load_config's fallback answers where the rules file does not hold the key) each
leave out of the shared rules file a max_class_methods: 20 that main writes, and nothing else; each of the seven, asked
of config_class_methods.class_methods_limit over the rules files as each side wrote them (main has no such function),
has no limit where main's files would give 20. The third kind exists since design A (size limits by language family,
the designer's intent of 2026-12-12: the limits "wider" by language), whose rulings change three things against main
and nothing else: the preset relaxed writes max_file_lines 1500 in place of 1000; a writer leaves out a built-in size
limit main wrote (500, 50, 20) that the state did not write, by the same state / --force rule as the S2 rows; and
Python's built-in limit of methods per class is 30 where no rule writes the key, so the grid's class of 25 methods has
no finding there. A fourth kind exists since design D (the size defaults written at init, 2026-12-14): init and
generate_rules write each family's size limits under languages and range_percent: 10 in the shared size, generate_rules
returns a family's size the rules in effect write, the rule UI keeps what is written, and a preset takes its keys out of
every family's size; its rows take design D's writes out of both sides and ask the other rows, and hold what design D
writes by itself (each value a family's built-in one or the state's own; no family value of a key the preset that
wrote the file states).

What is compared: each writer's own answer; headrace rules check (exit, errors and warnings); Python's limit of methods per
class for pkg/a.py and the finding of its class of 25 methods; the rules files as written; the limit of each of the
seven families. Beside the table, the absolute assertion: no cell is looser for Python than design A's built-in where no
rule writes the key, and no cell is looser than main's recorded answer where a rule writes it. The states whose shared file is read-only are left out where the modes do not hold (root, Windows).
Run time: about five minutes with two workers (HEADRACE_GRID_WORKERS, default 2)."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from headrace.config import ConfigManager
from headrace.config_keys import DEFAULT_RANGE_PERCENT, range_end, size_default
from headrace.config_size_block import family_sizes
from headrace.config_keys import BUILT_IN_RULES as BUILT_IN
from headrace.rule_ui import RuleUI
from headrace.config_class_methods import class_methods_limit

# the grid makes a shared rules file read-only by its mode, and the record holds the answers of a POSIX system
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

HERE = Path(__file__).resolve().parent
RECORD = HERE / "conformance" / "preset_grid_main.json.gz"
TOOL = HERE / "conformance" / "preset_grid.py"
SEVEN = ("js", "jvm", "csharp", "swift", "php", "cpp")
SEVEN_FILES = {"js": "pkg/a.ts", "jvm": "pkg/A.java", "csharp": "pkg/A.cs", "swift": "pkg/A.swift",
               "php": "pkg/A.php", "cpp": "pkg/a.cpp"}
SHARED_FILES = ("rules.yaml", "conf/rules.yaml")  # the shared rules file, in .headrace or named by config_path
S2_WRITERS = ("init", "init force", "generate")  # the writers S2 changes: init and generate_rules without a template
RULING_4_WRITERS = ("ui save load", "ui update", "ui update classes")  # RuleUI's writers that start from load_config


def _tool():
    if str(TOOL.parent) not in sys.path:  # once: the suite's later tests pass sys.path on as PYTHONPATH
        sys.path.insert(0, str(TOOL.parent))
    import preset_grid
    return preset_grid


def test_the_tool_is_put_on_the_import_path_once():
    """Each case asks for the tool; a path entry added each time made sys.path too long to pass on as PYTHONPATH"""
    _tool()
    before = list(sys.path)
    _tool()
    assert sys.path == before and sys.path.count(str(TOOL.parent)) == 1


def _modes_hold() -> bool:
    """Whether a file of mode 444 refuses its owner's write here (not for root, not on Windows)"""
    return sys.platform != "win32" and not (hasattr(os, "geteuid") and os.geteuid() == 0)


def _limit(answer):
    limit = answer["python"]["limit"]
    return float("inf") if limit is None else limit


def _writers(key):
    sequence = key.split(" | ", 1)[1]
    return [] if sequence == "nothing" else sequence.split(" then ")


def _without_the_unchosen_20(files: dict) -> dict:
    """The rules files without a size.max_class_methods: 20 of the shared file: what main writes and S2 and ruling 4
    leave out"""
    files = copy.deepcopy(files)
    for name in SHARED_FILES:
        size = (files.get(name) or {}).get("size") if isinstance(files.get(name), dict) else None
        if isinstance(size, dict) and size.get("max_class_methods") == 20 and type(size["max_class_methods"]) is int:
            del size["max_class_methods"]
    return files


def _state_writes_20(state: str) -> bool:
    """Whether the state's shared file, as made, writes size.max_class_methods: 20 (a value S2 and ruling 4 keep)"""
    shared = _tool().STATES[state][0]
    size = (yaml.safe_load(shared) or {}).get("size") if shared else None
    return isinstance(size, dict) and size.get("max_class_methods") == 20


def _unchosen_20_left_out(state, writers, main, tree, kinds) -> bool:
    """The difference is that a writer of kinds left out a max_class_methods: 20 nobody chose, and nothing else: one
    the state wrote stays, unless init --force wrote the file anew (from the project, as main does, which wrote 20)"""
    return any(name in kinds for name in writers) and (
        not _state_writes_20(state) or any(name.startswith("init force") for name in writers)) and \
        _empty_size_left_out(_without_the_unchosen_20(_design_a_base(main["files"], state, writers))) == \
        tree["files"] != main["files"]


# Design A: main's built-in size limits, which main's writers wrote into the shared file, and the relaxed preset's file
# limit on main and today (the design's rulings; asked of the product where the product holds them)
MAIN_BUILT_INS = (("max_file_lines", 500), ("max_function_lines", 50), ("max_class_methods", 20))
MAIN_RELAXED_FILE = 1000
RELAXED_FILE = next(item for item in RuleUI.TEMPLATES if item.name == "relaxed").config["size"]["max_file_lines"]
PY_CLASS = size_default("max_class_methods", "python")
RELAXED_WRITERS = tuple(name for name in _tool().WRITERS if "relaxed" in name)


def _state_writes(state: str, key: str, value) -> bool:
    """Whether the state's shared file, as made, writes size.<key>: value (a value the writers keep, S2's rule)"""
    shared = _tool().STATES[state][0]
    size = (yaml.safe_load(shared) or {}).get("size") if shared else None
    return isinstance(size, dict) and size.get(key) == value


def _design_a_size(size, state, writers, built_ins=MAIN_BUILT_INS):
    """main's size section as design A writes it: relaxed's file limit 1500 where a relaxed writer wrote 1000, and the
    built-in limits main wrote (of built_ins) left out where the state did not write them (or init --force wrote the
    file anew)"""
    if not isinstance(size, dict):
        return size
    size, force = copy.deepcopy(size), any(name.startswith("init force") for name in writers)
    if any(name in RELAXED_WRITERS for name in writers) and size.get("max_file_lines") == MAIN_RELAXED_FILE and (
            force or not _state_writes(state, "max_file_lines", MAIN_RELAXED_FILE)):
        size["max_file_lines"] = RELAXED_FILE
    for key, value in built_ins:
        if size.get(key) == value and type(size[key]) is int and (force or not _state_writes(state, key, value)):
            del size[key]
    return size


def _design_a_rules(rules, state, writers, built_ins=MAIN_BUILT_INS):
    """A rules mapping (a shared file, generate_rules' answer) with its size section as design A writes it, an empty
    size section left out"""
    if not isinstance(rules, dict) or "size" not in rules:
        return rules
    rules = copy.deepcopy(rules)
    rules["size"] = _design_a_size(rules["size"], state, writers, built_ins)
    if rules["size"] == {}:
        del rules["size"]
    return rules


# The baseline the S2 and ruling 4 rows compare with since design A: main's answer with design A's changes but the
# max_class_methods: 20, which is theirs to leave out; a cell is under one row, theirs where one of their writers left
# the 20 out, design A's otherwise
DESIGN_A_BASE = MAIN_BUILT_INS[:2]


def _built_ins_of(writers):
    """The built-in limits design A's rows leave out: the 20 too, but where a writer of S2 or ruling 4 ran (its rows)"""
    return DESIGN_A_BASE if set(writers) & set(S2_WRITERS + RULING_4_WRITERS) else MAIN_BUILT_INS


def _design_a_base(files, state, writers, built_ins=DESIGN_A_BASE):
    files = copy.deepcopy(files)
    for name in SHARED_FILES:
        if name in files:
            files[name] = _design_a_rules(files[name], state, writers, built_ins)
    return files


def _empty_size_left_out(files):
    for name in SHARED_FILES:
        if isinstance(files.get(name), dict) and files[name].get("size") == {}:
            del files[name]["size"]
    return files


def _design_a_files(state, writers, main, tree) -> bool:
    """The rules files are main's with design A's size sections in the shared file, and differ from them"""
    return _design_a_base(main["files"], state, writers, _built_ins_of(writers)) == tree["files"] != main["files"]


_WRITTEN = {}
_WRITTEN_BASE = []  # the directory the projects of _writes_python_class_limit are made in (the fixture below)


def _writes_python_class_limit(files) -> bool:
    """Whether a rule in effect for Python's file pkg/a.py writes max_class_methods, as the product reads the rules
    files as written (memoized): its source is no built-in default (a languages.python section beside Python's family
    file is not read, so a key there writes nothing)"""
    import tempfile
    from headrace import Headrace
    key = json.dumps(files, sort_keys=True)
    if key not in _WRITTEN:
        with tempfile.TemporaryDirectory(dir=_WRITTEN_BASE[0] if _WRITTEN_BASE else None) as base:
            project = Path(base) / "p"
            (project / ".headrace").mkdir(parents=True)
            (project / "pkg").mkdir()
            (project / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
            elsewhere = any(name.startswith("conf/") for name in files)
            for name, rules in files.items():
                if name.startswith("conf/") != elsewhere:
                    continue
                text = rules["unreadable"] if isinstance(rules, dict) and set(rules) == {"unreadable"} else (
                    "" if rules is None else yaml.safe_dump(rules))
                (project / ".headrace" / name.split("/")[-1]).write_text(text, encoding="utf-8")
            source = Headrace(str(project)).rules_for("pkg/a.py").sources.get("size.max_class_methods")
            _WRITTEN[key] = source not in (None, BUILT_IN)
    return _WRITTEN[key]


def _design_a_python(state, writers, main, tree) -> bool:
    """Python's limit is design A's built-in where no rule writes the key: main's 20 became 30, and the class of 25
    methods has no finding"""
    return (main["python"]["limit"], tree["python"]["limit"]) == (20, PY_CLASS) and tree["python"]["findings"] == [] \
        and not _writes_python_class_limit(tree["files"])


# Design D (the size defaults written at init, 2026-12-14, with the designer's rulings of that day): init and
# generate_rules write each family's size limits (the family that is the shared file's under languages.<family>, the
# others in their family files) and range_percent: 10 in the shared size; generate_rules returns a family's size the
# rules in effect write (main dropped it); the writers of the rule UI keep what is written; a preset writes its three
# limits into each family block in place (ruling 6 (a)), and into the shared size only on rules without a block. So
# the size sections of a cell are design D's to write: its rows compare everything else with main (_without_sizes),
# and hold the size values by themselves (_sizes_hold: each value one that a level of the cell can have written)
D_BUILT_INS = {family: family_sizes(family) for family in ("python", "js")}  # the families of the grid's projects
PRESET_WRITERS = ("init strict", "init relaxed", "init relaxed single-file", "init force strict", "init force relaxed",
                  "ui strict", "ui relaxed", "ui reset", "generate relaxed", "generate strict")
_PRESET_OF = {name: ("relaxed" if "relaxed" in name else "strict") for name in PRESET_WRITERS}
# the values the rule UI's writers of the grid write into the shared size (preset_grid.write: ui update, ui update
# classes, ui import)
UI_VALUES = {"max_function_lines": {70}, "max_class_methods": {25}, "max_file_lines": {400}}


def _state_values(state: str) -> dict:
    """{key: {values}} of every size limit the state's files write, at any level (shared, languages, family file)"""
    shared, family, _ = _tool().STATES[state]
    found: dict = {}
    for text in (shared, family):
        try:
            data = yaml.safe_load(text) if text else None
        except yaml.YAMLError:  # a family file that cannot be read writes nothing
            data = None
        if not isinstance(data, dict):
            continue
        sizes = [data.get("size")] + [entry.get("size") for entry in (data.get("languages") or {}).values()
                                      if isinstance(entry, dict)] if isinstance(data.get("languages") or {}, dict) else [
            data.get("size")]
        for size in sizes:
            for key, value in (size or {}).items() if isinstance(size, dict) else ():
                found.setdefault(key, set()).add(json.dumps(value))
    return found


def _allowed(state, writers, key) -> set:
    """The values a size limit key can hold in a cell of state after writers: the families' built-in values (init),
    the state's own, the presets' that ran, and the rule UI writers' of the grid"""
    values = {json.dumps(sizes[key]) for sizes in D_BUILT_INS.values() if key in sizes}
    values |= _state_values(state).get(key, set())
    for name in writers:
        if name in _PRESET_OF:
            values.add(json.dumps(next(item for item in RuleUI.TEMPLATES if item.name == _PRESET_OF[name]).config[
                "size"][key]))
    if any(name.startswith("ui ") for name in writers):
        values |= {json.dumps(value) for value in UI_VALUES.get(key, ())}
    return values


def _limits_of(rules):
    """Every (key, value) of a size limit in rules (a shared file's or family file's mapping, or generate_rules' answer)"""
    found = []
    if not isinstance(rules, dict):
        return found
    sizes = [rules.get("size")] + [entry.get("size") for entry in (rules.get("languages") or {}).values()
                                   if isinstance(entry, dict)] if isinstance(rules.get("languages") or {}, dict) else [
        rules.get("size")]
    for size in sizes:
        for key in ("max_file_lines", "max_function_lines", "max_class_methods"):
            if isinstance(size, dict) and key in size:
                found.append((key, size[key]))
    return found


def _sizes_hold(rules_list, state, writers) -> bool:
    """Every size limit the cell's rules write is a value one of its levels can have written (_allowed)"""
    return all(json.dumps(value) in _allowed(state, writers, key)
               for rules in rules_list for key, value in _limits_of(rules))


def _without_sizes(rules):
    """rules (a mapping as written, or generate_rules' answer) without its size sections: the shared size, each
    family's under languages (an entry or languages left empty dropped; None in an answer)"""
    if not isinstance(rules, dict):
        return rules
    answer = "notes" in rules
    rules = {key: value for key, value in copy.deepcopy(rules).items() if key != "size"}
    if isinstance(rules.get("languages"), dict):
        kept = {family: ({k: v for k, v in entry.items() if k != "size"} if isinstance(entry, dict) else entry)
                for family, entry in rules["languages"].items()}
        rules["languages"] = {family: entry for family, entry in kept.items() if entry != {}} or None
        if rules["languages"] is None and not answer:
            del rules["languages"]
    if answer:
        rules["size"] = None
    return rules


def _files_without_sizes(files):
    return {name: _without_sizes(rules) for name, rules in files.items()}


_PRESET_VALUES = {key: {item.config["size"][key] for item in RuleUI.TEMPLATES if item.name in ("strict", "relaxed")}
                  for key in ("max_file_lines", "max_function_lines", "max_class_methods")}


def _shared_preset_as_main(main_rules, tree_rules, state, writers) -> bool:
    """Where a preset ran and main's shared size holds a preset's value for a limit, the tree's shared size holds the
    same value (design A's relaxed file limit applied): the preset stays in the shared size as main writes it, so a
    family without a block gets it as on main (the lead's ruling 1 after the independent look; the reviewer's M2: the
    value this level should have, not any allowed one)"""
    if not any(name in _PRESET_OF for name in writers) or not isinstance(main_rules, dict):
        return True
    main_size = _design_a_size(main_rules.get("size"), state, writers, ())
    tree_size = (tree_rules or {}).get("size") if isinstance(tree_rules, dict) else None
    if not isinstance(main_size, dict):
        return True
    return all(isinstance(tree_size, dict) and tree_size.get(key) == value
               for key, value in main_size.items() if key in _PRESET_VALUES and value in _PRESET_VALUES[key]
               | ({RELAXED_FILE} if key == "max_file_lines" else set()))


def _design_d_cell(state, writers, main, tree) -> bool:
    """The rules files are main's but for their size sections, every size limit they write is one a level of the
    cell can have written, and a preset's values stay in the shared size as main writes them"""
    return _files_without_sizes(tree["files"]) == _files_without_sizes(main["files"]) and _sizes_hold(
        tree["files"].values(), state, writers) and all(
        _shared_preset_as_main(main["files"].get(name), tree["files"].get(name), state, writers)
        for name in SHARED_FILES if name in main["files"])


def _design_d_answer(column):
    def holds(state, writers, main, tree):
        if not isinstance(tree, dict) or "raised" in tree or not isinstance(main, dict):
            return False
        from headrace.config_size_block import NO_LANGUAGE_NOTE  # where no family is found (the later third version, section 3, part 4)
        tree = {**tree, "notes": [note for note in tree.get("notes") or [] if note != NO_LANGUAGE_NOTE]} if (
            "notes" in tree) else tree
        return _without_sizes(tree) == _without_sizes(main) and _sizes_hold([tree], state, writers) and (
            _shared_preset_as_main(main, tree, state, writers))
    return holds


def _effective_python_size(files) -> dict:
    """The size of Python's own rules in use: the family file where it is a source, else languages.python of the
    shared file"""
    own = next((files[name] for name in ("rules.python.yaml", "conf/rules.python.yaml") if name in files), None)
    if isinstance(own, dict) and (isinstance(own.get("size"), dict) and own["size"] or own.get("naming")):
        return dict(own.get("size") or {})
    shared = next((files[name] for name in SHARED_FILES if isinstance(files.get(name), dict)), {})
    entry = (shared.get("languages") or {}).get("python") if isinstance(shared.get("languages"), dict) else None
    return dict(entry["size"]) if isinstance(entry, dict) and isinstance(entry.get("size"), dict) else {}


def _design_d_python(state, writers, main, tree) -> bool:
    """Python's limit of methods per class is a value a level of the cell can have written (or design A's built-in),
    with the finding of the class of 25 methods exactly where 25 lies above its range"""
    limit = tree["python"]["limit"]
    if limit is None or json.dumps(limit) not in _allowed(state, writers, "max_class_methods") | {json.dumps(PY_CLASS)}:
        return False
    return bool(tree["python"]["findings"]) == (25 > range_end(limit, DEFAULT_RANGE_PERCENT))


def _design_d_init(state, writers, main, tree) -> bool:
    """init's own answer: main's, and the notes design D adds: the fallback after writing a rules file (ruling 1), or
    where init found no family the words of the empty repository (version 2.0), and before replacing a file that
    holds comments that its comments are not kept (ruling 12)"""
    from headrace.cli_init import INIT_REPLACES
    from headrace.config_size_block import FALLBACK_NOTE, NO_LANGUAGE_NOTE
    head, tail = INIT_REPLACES.split("{file}")
    added = (f"note: {FALLBACK_NOTE}", f"note: {NO_LANGUAGE_NOTE}")
    return isinstance(tree, dict) and {**tree, "lines": [
        line for line in tree.get("lines", []) if line not in added and not (
            line.startswith("note: " + head) and line.endswith(tail))]} == main


UI_PRESETS = ("ui strict", "ui relaxed", "ui reset")
INIT_COLUMNS = ("init", "init strict", "init relaxed", "init relaxed single-file", "init force", "init force strict",
                "init force relaxed")


_UNREAD_SECTION = "error: rules file .headrace/rules.yaml: languages.{} is not read: rules.{}.yaml is used"
_LEVEL_D, _LEVEL_MAIN = ("using languages.python of the shared rules", "using the shared rules and the built-in "
                         "defaults (key by key: headrace rules check --families)")


def _design_d_rules_check(state, writers, main, tree) -> bool:
    """rules check: no error main does not give, but a family file that cannot be read naming languages.python of the
    shared rules as the level that applies where design D wrote that section; an unread languages.python main
    reports may be gone where the cell's writers left no such section"""
    lines = [line.replace(_LEVEL_D, _LEVEL_MAIN) for line in tree["lines"]]
    gone = [line for line in main["lines"] if line not in lines]
    return all(line == _UNREAD_SECTION.format("python", "python") for line in gone) and all(
        line in main["lines"] for line in lines) and tree["exit"] == (
        1 if any(line.startswith("error") for line in tree["lines"]) else 0)


# The one state of the grid whose shared rules file holds a mistake that loosens (design K1, line A1)
K1_REFUSED = "languages.python a list"
# (the rule, the column it changes, the cells: a predicate of (state, writers, main's answer, the tree's)) - ONE
# table of every way the tree may differ from main; four kinds of row: S2, ruling 4, design A and design D
EXCEPTIONS = [
    ("S2: init and generate_rules without a template leave out of the rules file a max_class_methods: 20 nobody chose",
     "cell", lambda state, w, main, tree: _unchosen_20_left_out(state, w, main, tree, S2_WRITERS)),
    ("ruling 4 of round 2: RuleUI's writers write no max_class_methods equal to load_config's fallback 20 that the "
     "rules file does not hold", "cell",
     lambda state, w, main, tree: _unchosen_20_left_out(state, w, main, tree, RULING_4_WRITERS)),
    ("design A: relaxed writes its larger file limit and the writers leave out the built-in size limits the state did "
     "not write", "cell", _design_a_files),
    # (S2's and design A's rows of generate_rules' answer gave way to design D's: every answer holds the families'
    # size limits, so the size of an answer is design D's to write, and _sizes_hold holds its values)
    ("design A: Python's built-in limit of methods per class where no rule writes the key", "python",
     _design_a_python),
    ("design D: the size sections are design D's to write (each family's limits where init writes its rules, "
     "range_percent in the shared size, a preset in place per family); everything else is main's", "cell",
     _design_d_cell),
    ("design D: generate_rules' answer holds each family's size limits and range_percent", "generate",
     _design_d_answer("generate")),
    ("design D: generate_rules' answer with relaxed holds its limits in each family's size", "generate relaxed",
     _design_d_answer("generate relaxed")),
    ("design D: generate_rules' answer with strict holds its limits in each family's size", "generate strict",
     _design_d_answer("generate strict")),
    ("design D: Python's limit of methods per class is the value its own rules, a preset or a writer of the cell "
     "gives", "python", _design_d_python),
    ("design D: init prints the note of the fallback after writing a rules file", INIT_COLUMNS, _design_d_init),
    # (the two rows of a rule UI preset that wrote no shared file gave way: a preset writes the shared size as main
    # does, the lead's ruling 1 after the independent look)
    ("design D: rules check reports no unread languages.python where no such section is left, and names "
     "languages.python as the level beside a family file that cannot be read", "rules check", _design_d_rules_check),
    # the fifth kind: design K1, line A1 (a mistake in a gate setting never loosens the gate)
    ("design K1, line A1: a languages entry that is no mapping holds keys that loosen, so the state's shared rules "
     "file is refused, a file that cannot be loaded; every answer of its cells is that of such a file, not main's",
     ("cell", "python", "rules check", *_tool().WRITERS), lambda state, w, main, tree: state == K1_REFUSED),
]


@pytest.fixture(scope="module", autouse=True)
def _written_base(tmp_path_factory):
    _WRITTEN_BASE[:] = [str(tmp_path_factory.mktemp("written"))]


@pytest.fixture(scope="module")
def grids(tmp_path_factory):
    out = tmp_path_factory.mktemp("preset-grid") / "tree.json.gz"
    subprocess.run([sys.executable, "-I", str(TOOL), "--src", str(HERE.parent / "src"), "--scratch",
                    str(out.parent / "s"), "--out", str(out), "--commit", "tree", "--workers",
                    os.environ.get("HEADRACE_GRID_WORKERS", "2")], check=True, capture_output=True)
    main, tree = _tool().read_record(str(RECORD))[1], _tool().read_record(str(out))[1]
    if not _modes_hold():
        main = {key: answer for key, answer in main.items() if key.split(" | ")[0] not in _tool().READ_ONLY}
        tree = {key: answer for key, answer in tree.items() if key.split(" | ")[0] not in _tool().READ_ONLY}
    return main, tree


@pytest.fixture(scope="module")
def seven(tmp_path_factory):
    """The limit of each of the seven for a file of theirs under the rules files as written (memoized): the files of
    the directory in use (conf/ where the state names its rules there)"""
    root, asked = tmp_path_factory.mktemp("seven"), {}

    def limits(files):
        key = json.dumps(files, sort_keys=True)
        if key not in asked:
            project = root / str(len(asked))
            (project / ".headrace").mkdir(parents=True)
            elsewhere = any(name.startswith("conf/") for name in files)
            for name, rules in files.items():
                if name.startswith("conf/") != elsewhere:
                    continue
                text = rules["unreadable"] if isinstance(rules, dict) and set(rules) == {"unreadable"} else (
                    "" if rules is None else yaml.safe_dump(rules))
                (project / ".headrace" / name.split("/")[-1]).write_text(text, encoding="utf-8")
            manager = ConfigManager(str(project))
            asked[key] = {family: class_methods_limit(manager, SEVEN_FILES[family], family, SEVEN)
                          for family in SEVEN}
        return asked[key]
    return limits


def _differences(key, main, tree, seven):
    """[(column, main's, the tree's)] of a cell; the rules files and the seven are one column, "cell", whose answers
    are the whole cells"""
    found = [(writer, one, other) for writer, one, other in zip(_writers(key), main["writers"], tree["writers"])
             if one != other]
    if main["rules check"] != tree["rules check"]:
        found.append(("rules check", main["rules check"], tree["rules check"]))
    if main["python"] != tree["python"]:
        found.append(("python", main, tree))
    if main["files"] != tree["files"] or seven(main["files"]) != seven(tree["files"]):
        found.append(("cell", main, tree))
    return found


def _row(key, column, main, tree):
    """The index of the first row of EXCEPTIONS that holds a difference, None for none"""
    state, writers = key.split(" | ", 1)[0], _writers(key)
    for index, (_, kind, holds) in enumerate(EXCEPTIONS):
        if (column == kind or isinstance(kind, tuple) and column in kind) and holds(state, writers, main, tree):
            return index
    return None


def test_the_record_is_mains():
    assert _tool().read_record(str(RECORD))[0] == "0dac9fca"


def test_the_grid_holds_the_states_the_second_review_found_outside_it():
    """H1 (a shared file that cannot be written), H2 (the pair already there), H3 (rules named by config_path), M2 (a
    Python-level limit by hand below 15, at 30 and above 50), M3 (a family file that cannot be read, languages.python
    that is no mapping), and the writers of M1 (plain init --force, import_config, an update of the limit)"""
    grid = _tool()
    assert {"shared read-only", "shared read-only, python's file 10 by hand", "pair there: section 40 and file 30",
            "pair there: section 40 and file naming", "rules elsewhere, python's file without the key",
            "rules elsewhere, python's file with the key", "python's file cannot be read", "python's file a list",
            "languages.python a list", "python's file 10 by hand", "python's file 60 by hand",
            "languages.python 10 by hand", "languages.python 30 by hand",
            "languages.python 60 by hand"} <= set(grid.STATES)
    assert {"init force", "ui import", "ui update classes"} <= set(grid.WRITERS)
    assert len(grid.STATES) * len(grid.sequences()) == len(grid.read_record(str(RECORD))[1])


def test_every_cell_answers_as_main_but_where_a_row_of_the_table_says_how(grids, seven):
    main, tree = grids
    assert sorted(main) == sorted(tree), "the grid's cells are not the record's: record it again"
    unruled, used = [], set()
    for key in sorted(main):
        for column, one, other in _differences(key, main[key], tree[key], seven):
            index = _row(key, column, one, other)
            if index is None:
                unruled.append(f"{key} [{column}]\n  main: {json.dumps(one)[:400]}\n  tree: {json.dumps(other)[:400]}")
            else:
                used.add(index)
    assert unruled == [], f"{len(unruled)} differences under no row:\n" + "\n".join(unruled[:20])
    assert sorted(set(range(len(EXCEPTIONS))) - used) == [], "a row of the table that no cell needs"


def test_no_cell_is_looser_for_python_than_main(grids):
    """The absolute assertion: where a rule writes Python's limit of methods per class, it is never above main's
    recorded answer and a finding main gives is never gone; where none writes it, it is never above design A's
    built-in, and the class of 25 methods has a finding wherever it lies above the limit. Since design D Python's own
    rules govern its limit (the designer's model of 2026-12-14: the family level wins over the shared one): where they
    write it, the value is one a level of the cell wrote (init's built-in 30, the state's own, a preset's, a rule UI
    writer's), and a shared value written later no longer reaches Python, which rules check names (ruling 11)"""
    main, tree = grids
    looser = []
    for key in sorted(main):
        state, files = key.split(" | ")[0], tree[key]["files"]
        if state == K1_REFUSED:  # its rules file cannot be loaded: no file passes, which no value can loosen
            continue
        own = _effective_python_size(files).get("max_class_methods")
        if own is not None and _limit(tree[key]) == own and json.dumps(own) in _allowed(
                state, _writers(key), "max_class_methods") and bool(tree[key]["python"]["findings"]) == (
                25 > range_end(own, DEFAULT_RANGE_PERCENT)):
            continue  # Python's own value governs (design D)
        if _writes_python_class_limit(files):
            wrong = _limit(tree[key]) > _limit(main[key]) or (
                main[key]["python"]["findings"] and not tree[key]["python"]["findings"])
        else:
            wrong = _limit(tree[key]) > PY_CLASS or (_limit(tree[key]) < 25 and not tree[key]["python"]["findings"])
        looser += [key] if wrong else []
    assert looser == []


def test_a_preset_writes_the_rules_files_as_main_does(grids, seven):
    """Item 9 of the brief of round 3: wherever the last writer applies a preset (strict, relaxed, reset_config), the
    rules files, the writer's answer, rules check and Python are main's, in every state, after any writer, but where a
    row of design A or design D says how they differ"""
    main, tree = grids
    presets = ("init strict", "init relaxed", "init relaxed single-file", "init force strict", "init force relaxed",
               "ui strict", "ui relaxed", "ui reset", "generate relaxed", "generate strict")
    differ = [key for key in sorted(main) if _writers(key)[-1:] and _writers(key)[-1] in presets
              and not set(_writers(key)) & set(S2_WRITERS + RULING_4_WRITERS)
              and any(_row(key, column, one, other) is None or not EXCEPTIONS[_row(key, column, one, other)][0]
                      .startswith(("design A", "design D")) for column, one, other in _differences(key, main[key],
                                                                                                  tree[key], seven))
              and _writers(key) and key.split(" | ")[0] != K1_REFUSED]  # (design K1's row: a refused file)
    assert differ == []


# The lead's ruling 2 after the second independent look of design D: a preset now replaces a family limit an existing
# project wrote by hand (the designer's option, overwrite in place), where main left it alone; the direction is counted
# here, cell by cell, for Python's limit of methods per class written by hand at 10 (below both presets), 30 (between)
# and 60 (above both), in languages.python and in Python's family file
HAND_WRITTEN = {"languages.python 10 by hand": 10, "languages.python 30 by hand": 30, "languages.python 60 by hand": 60,
                "python's file 10 by hand": 10, "python's file 60 by hand": 60}
UI_PRESET_VALUE = {"ui strict": "strict", "ui relaxed": "relaxed", "ui reset": "strict"}


def test_a_preset_replaces_a_hand_written_family_limit_that_main_kept(grids):
    """For each state with Python's limit written by hand and the rule UI's preset as the one writer: main keeps the
    hand-written value, the tree holds the preset's; looser where the hand value lay below the preset's, stricter where
    above, the same where equal (the change notes and CONFIG.md name the change)"""
    main, tree = grids
    counted = {"looser": [], "stricter": [], "same": []}
    for state, hand in HAND_WRITTEN.items():
        for writer, preset in UI_PRESET_VALUE.items():
            key = f"{state} | {writer}"
            value = next(item for item in RuleUI.TEMPLATES if item.name == preset).config["size"]["max_class_methods"]
            assert main[key]["python"]["limit"] == hand, key
            assert tree[key]["python"]["limit"] == value, key
            counted["looser" if value > hand else "stricter" if value < hand else "same"].append(key)
    assert {name: len(keys) for name, keys in counted.items()} == {"looser": 7, "stricter": 8, "same": 0}, counted
