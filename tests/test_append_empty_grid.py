"""An empty `append` is valid everywhere and adds nothing (the designer's note on reading 14 of 2026-12-03): every
list of the key table that takes the form (config_lists.appends) x {the plain empty list, `{append: []}`, `{append:
[one valid entry]}`, an `append` that is no list} x every file that can hold it (the shared rules file, a `languages`
section, a family's rules file; the primary family and another) x every reader that judges it (`rules check`, a
check of a file, `enforcement_status`'s deviations, the MCP instructions, the committed JSON schema, the value in
effect, `generate_rules` through the API and the MCP tool). Each cell's verdict comes from one table (expected).

The readers are not a list made by hand: every function of src/headrace that reads a rules file as written, or the
append form itself (config_form.appended), is found in the syntax tree (rules_readers) and is held by READERS: either
a reader of the grid that a run of the grid is seen to enter (test_every_grid_reader_is_entered_by_the_grid), or a
function that hands the mapping as written to its callers (which the scan then finds), hands it to the one normalizer
of the append form, or reads keys none of which is a list that takes the form. A reader added tomorrow fails
test_every_reader_of_a_rules_file_as_written_is_held until it is put in one of these places.

- `{append: []}` is the document without the line in every reader: no error, no warning, nothing counted or named as
  changed, the same value in effect; except at the shared level of a list that takes the form in family rules alone
  (the three suppressing lists), where `append` stays an error;
- the plain empty list stays refused where it is refused today (`test_presence.patterns`: no names at all);
- `{append: [one valid entry]}` is valid and a change from the defaults where the level takes the form;
- an `append` that is no list is an error everywhere."""
import ast
import contextlib
import io
import json
import pathlib
import sys
import threading

import pytest
import yaml

from conformance.entry_calls import inside, instructions, tool
from conformance.schema_subset import errors
from headrace import Headrace
from headrace.config import ConfigManager
from headrace.config_deviations import key_deviations
from headrace.config_keys import ROWS
from headrace.config_lint import lint_rules
from headrace.config_lists import appends
from proposal_projects import make_names_project

SCHEMAS = pathlib.Path(__file__).resolve().parent.parent / "schemas"
KEYS = [key for key in ROWS if key.list_mode is not None
        and (appends(key.path, shared=True) or appends(key.path, shared=False))]
# the lists whose plain empty value is refused today (no names at all)
PLAIN_EMPTY_REFUSED = {"test_presence.patterns"}
ENTRY = {"test_presence.patterns": "check_{stem}.py"}
VALUES = ("plain empty", "append empty", "append one", "append no list")
PRIMARY, OTHER = "python", "go"
LEVELS = [("shared", PRIMARY)] + [(level, family) for level in ("section", "file") for family in (PRIMARY, OTHER)]
CELLS = [(key, level, family, value) for key in KEYS for level, family in LEVELS for value in VALUES
         if family in key.families]
SOURCES = {PRIMARY: ("pkg/a.py", "def run():\n    return 1\n"),
           OTHER: ("main.go", "package main\n\nfunc main() {\n\tprintln(1)\n}\n")}
ERROR, NOTHING, ACCEPTED, CHANGED = "error", "as without the line", "accepted", "accepted and a change"


def expected(path: str, level: str, value: str) -> str:
    if value == "append no list":
        return ERROR
    if value == "plain empty":
        return ERROR if path in PLAIN_EMPTY_REFUSED else ACCEPTED
    if not appends(path, shared=level == "shared"):
        return ERROR  # append at the shared level of a list that takes it in family rules alone
    return NOTHING if value == "append empty" else CHANGED


def _value(path: str, value: str):
    entry = ENTRY.get(path, "legacy_*")
    return {"plain empty": [], "append empty": {"append": []}, "append one": {"append": [entry]},
            "append no list": {"append": 5}}[value]


def write(root, path: str, level: str, family: str, value) -> None:
    """The project with path set to value at the level (value None: the section written without the line)"""
    section, name = path.split(".", 1)
    body = {section: {} if value is None else {name: value}}
    shared = {"language": [PRIMARY, OTHER]}
    if level == "shared":
        shared.update(body)
    elif level == "section":
        shared["languages"] = {family: body}
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(shared), encoding="utf-8")
    for name_of in (PRIMARY, OTHER):
        (root / ".headrace" / f"rules.{name_of}.yaml").unlink(missing_ok=True)
    if level == "file":
        (root / ".headrace" / f"rules.{family}.yaml").write_text(yaml.safe_dump(body), encoding="utf-8")
    for rel, text in SOURCES.values():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    # the Python files whose test files a names proposal of generate_rules names (without any line it makes one)
    make_names_project(root, PRIMARY, ("gain", "gain_2", "finding"))


def _schema_refuses(root, level: str, family: str) -> bool:
    if level == "file":
        name, document = f"rules.{family}.schema.v1.json", root / ".headrace" / f"rules.{family}.yaml"
    else:
        name, document = "rules.schema.v1.json", root / ".headrace" / "rules.yaml"
    schema = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    return errors(schema, yaml.safe_load(document.read_text(encoding="utf-8"))) != []


def readings(root, path: str, level: str, family: str) -> dict:
    """What each reader answers for the project at root"""
    section, name = path.split(".", 1)
    lint = [(finding["level"], finding["message"]) for finding in lint_rules(root) if finding["level"] != "info"]
    err = io.StringIO()
    with inside(root), contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        guard = Headrace(str(root), baseline=False)
        guard.check_file(SOURCES[family][0])
        deviations = key_deviations(guard)
        proposed = Headrace(str(root), baseline=False).generate_rules()
        if level == "shared":
            effect = (ConfigManager(root).config.get(section) or {}).get(name)
        else:
            effect = (guard.rules_for_language("go" if family == OTHER else "python").get(section) or {}).get(name)
    return {"rules check": lint, "check": [line for line in err.getvalue().splitlines() if "WARNING" in line],
            "enforcement_status": deviations, "instructions": instructions(root),
            "schema refuses": _schema_refuses(root, level, family), "in effect": effect,
            "generate_rules": proposed, "generate_rules (MCP)": tool(root, "generate_rules", {})}


def mismatches(verdict: str, path: str, found: dict, without: dict) -> list:
    named = [message for level, message in found["rules check"] if path in message]
    if verdict == ERROR:
        return [reader for reader, wrong in (
            ("rules check", not any(level == "error" and path in message for level, message in found["rules check"])),
            ("check", not any(path in line for line in found["check"])),
            ("schema", not found["schema refuses"])) if wrong]
    if verdict == NOTHING:
        return [reader for reader in found if found[reader] != without[reader]]
    wrong = [reader for reader, bad in (("rules check", named),
                                        ("check", [line for line in found["check"] if path in line]),
                                        ("schema", found["schema refuses"])) if bad]
    if verdict == CHANGED and not [entry for entry in found["enforcement_status"] if entry["key"] == path]:
        wrong.append("enforcement_status")
    return wrong


def test_the_cells_come_from_the_key_table():
    assert {key.path for key in KEYS} == {"test_presence.patterns", "naming.ignore", "duplication.ignore",
                                         "forbidden_patterns.ignore_names"}
    assert {expected(key.path, level, value) for key, level, _family, value in CELLS} == {
        ERROR, NOTHING, ACCEPTED, CHANGED}
    assert PLAIN_EMPTY_REFUSED <= {key.path for key in KEYS}


@pytest.mark.parametrize("key,level,family,value", CELLS,
                         ids=[f"{key.path}-{level}-{family}-{value}" for key, level, family, value in CELLS])
def test_every_reader_gives_the_cell_s_verdict(tmp_path, key, level, family, value):
    write(tmp_path, key.path, level, family, None)
    without = readings(tmp_path, key.path, level, family)
    write(tmp_path, key.path, level, family, _value(key.path, value))
    found = readings(tmp_path, key.path, level, family)
    verdict = expected(key.path, level, value)
    assert (verdict, mismatches(verdict, key.path, found, without)) == (verdict, [])


def test_the_designer_s_line_passes_rules_check(tmp_path):
    """The reading's line `test_presence: {patterns: {append: []}}` in the shared rules: rules check exits 0 and the
    default names apply"""
    from conformance.entry_calls import cli
    write(tmp_path, "test_presence.patterns", "shared", PRIMARY, {"append": []})
    code, out = cli(tmp_path, "rules", "check")
    assert code == 0 and "test_presence.patterns" not in out, out


@pytest.mark.parametrize("level,family", [("shared", PRIMARY), ("section", PRIMARY), ("file", PRIMARY)])
def test_generate_rules_proposes_the_names_as_without_the_line(tmp_path, level, family):
    """The review's M1: `test_presence.patterns: {append: []}` at each level is no holder of the list, so generate_rules
    (the API and the MCP tool) proposes the test-file names it proposes without the line"""
    def names(root):
        with inside(root), contextlib.redirect_stderr(io.StringIO()):
            api = Headrace(str(root), baseline=False).generate_rules()
        mcp = tool(root, "generate_rules", {})
        return [[item["entries"] for item in found.get("proposals", []) if item["proposal"] == "test_file_names"]
                for found in (api, mcp)]
    write(tmp_path, "test_presence.patterns", level, family, None)
    without = names(tmp_path)
    write(tmp_path, "test_presence.patterns", level, family, {"append": []})
    assert without[0] and without[0] == without[1], without
    assert names(tmp_path) == without


# Every function of src/headrace that reads a rules file as written, or the append form itself, is found in the syntax
# tree: a call of a primitive below, or of a function READERS marks WRITTEN (it hands the mapping as written to its
# callers, which are then found the same way)
SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "headrace"
PRIMITIVES = {"appended", "read_config_text"}  # the form's one test; the text of a rules file or enforcement file
YAML_CALLS = {"load", "safe_load", "full_load", "unsafe_load", "load_all", "safe_load_all"}
GRID, WRITTEN, NORMALIZED, KEYS_ONLY = "a reader of the grid", "written", "normalized", "keys"
# the calls that put a mapping as written through the one normalizer of the append form (config_lists.with_appended,
# by way of the family rules' reader; config_form.appended, by way of source_keys)
NORMALIZERS = {"family_rules_read", "with_appended", "is_source", "source_keys"}
# module:function -> (kind, the reader of the grid that runs it, or why it sees no raw append form)
READERS = {
    "checkers.coverage:_configured_patterns": (GRID, "check"),
    "checkers.coverage_rules:patterns_problem": (GRID, "check"),
    "config:ConfigManager._load_config": (GRID, "in effect"),
    "config_deviations:sets_something": (GRID, "enforcement_status"),
    "config_family_levels:source_keys": (GRID, "in effect"),
    "config_lint:_lint_keys": (GRID, "rules check"),  # the keys part of _lint_unknown_keys (unknown-keys)
    "config_lint_languages:_appended_as_lists": (GRID, "rules check"),
    "config_lists:laid_over_list": (GRID, "in effect"),
    "config_lists:split_appended": (GRID, "in effect"),
    "config_proposal_names:_held": (GRID, "generate_rules"),
    "config_proposal_names:_held_at": (GRID, "generate_rules"),
    "config_proposal_names:propose_names": (GRID, "generate_rules"),
    "cli_init_families:_family_files_found": (WRITTEN, "init's family files as read"),
    "cli_init_families:_kept_rules": (WRITTEN, "the rules file init keeps, as read"),
    "config:ConfigManager._load_rules_file": (WRITTEN, "the shared rules file as read"),
    "config:ConfigManager._load_yaml": (WRITTEN, "a rules file as read"),
    "config:ConfigManager._raw_rules": (WRITTEN, "the shared rules file as read, once"),
    "config:ConfigManager._read_raw_rules": (WRITTEN, "the shared rules file as read"),
    "config_family_files:_ConfigFamilyFiles._family_data": (WRITTEN, "the family files as read, to the loader"),
    "config_lint:_parse_yaml": (WRITTEN, "the lint's parse of a rules file"),
    # the one reader of YAML, with the bound on what aliases expand to (repair line R-E): its callers read as written
    "yaml_reading:load_yaml": (WRITTEN, "the one reader of YAML: a rules file, a family file or a manifest"),
    "config_lint:_read_mapping": (WRITTEN, "the lint's mapping of a rules file"),
    "config_loaded_files:loaded_configuration": (WRITTEN, "a loaded file as read"),
    "config_loaded_files:state_of": (WRITTEN, "a loaded file's state with its mapping"),
    "config_loaded_files:parsed_configuration": (WRITTEN, "a loaded file's text as parsed"),
    "config_unread_directories:_read": (WRITTEN, "a file of another hidden directory of the root as read"),
    "config_proposal_names:_family_file_data": (WRITTEN, "a family file as read, for generate_rules"),
    "config_proposal_names:_rules_in_effect": (WRITTEN, "the rules in effect as read, measured through the loader"),
    "rule_ui:RuleUI.load_config": (WRITTEN, "the preview page's rules file as read"),
    "cli_init_families:_split_by_source": (NORMALIZED, "is_source: source_keys reads the form through appended"),
    "cli_init_families:source_families": (NORMALIZED, "is_source: source_keys reads the form through appended"),
    "config_lint_families:_shared_written": (WRITTEN, "the shared rules as written, for rules check's lines"),
    "config_lint_families:shadowed_lines": (KEYS_ONLY, "a scalar the shared rules write beside a family's (ruling 11)"),
    "config_fallback:_family_rules": (NORMALIZED, "family_rules_read: the loader's normalizer"),
    "cli_init_families:_kept_languages_entries": (KEYS_ONLY, "which languages entries have a value"),
    "cli_init_families:_rules_file_languages": (KEYS_ONLY, "language"),
    "cli_init_families:family_files_read": (KEYS_ONLY, "whether each family file can be read"),
    "cli_init_families:kept_detect_by_files": (KEYS_ONLY, "scan.detect_by_files and scope"),
    "config:ConfigManager.get_scan_config": (KEYS_ONLY, "scan"),
    # the line of a refused key: the text composed again, for the place a refusal names (design K1, line A1)
    "config_not_read:item_at": (KEYS_ONLY, "the place of a refused key or of a dropped item (refused_words asks it)"),
    # the enforcement configuration read again, silently, for its refusal (design K1, line A1): no list takes the form
    "config_enforcement:enforcement_refusal": (KEYS_ONLY, "the enforcement configuration"),
    "config_enforcement:_read_enforcement_section": (KEYS_ONLY, "enforcement"),
    "config_unread_directories:_rules_file_in": (KEYS_ONLY, "the keys the table knows, counted (rules-dir-not-read)"),
    "config_enforcement:first_read": (KEYS_ONLY, "the stamps of the files read, not their keys"),
    "config_enforcement:rules_files_note": (KEYS_ONLY, "the stamps of the files read, not their keys"),
    "config_infer:_ConfigLanguages.get_languages": (KEYS_ONLY, "language"),
    "config_proposals:_set_in_file": (KEYS_ONLY, "overrides and exemptions"),
    "config_scope:detection_scope": (KEYS_ONLY, "scope"),
    "core_rules_file:enforcement_unloaded_of": (KEYS_ONLY, "whether the enforcement file loads"),
    "enforcement_policy:_EnforcementPolicy._allowed_extensions": (KEYS_ONLY, "enforcement.json"),
    "js_workspaces:_parse_yaml": (KEYS_ONLY, "pnpm-workspace.yaml, no rules file"),
    "mcp_retry:_state": (KEYS_ONLY, "whether a file tried again loads"),
    "rule_ui:RuleUI.export_config": (KEYS_ONLY, "a copy of the file as written: the line stays written, no value read"),
    "rule_ui:RuleUI.generate_html": (KEYS_ONLY, "the naming styles and size limits"),
    "rule_ui:RuleUI.update_config": (KEYS_ONLY, "the updates merged into the file as written, which keeps the line"),
    # a preset in place (the designer's ruling 6 (a)): the family blocks found by their size, each written back with
    # the preset's three limits and every other key as written
    "rule_ui:RuleUI._family_blocks": (KEYS_ONLY, "which files hold a family's size: no value read"),
    "rule_ui:RuleUI._preset_in_place": (KEYS_ONLY, "the blocks as written with the preset's limits: the lines stay"),
    # the lead's ruling 5 of 2026-12-04 (round 2 of class-methods-rules): each reads one key, a number, as written;
    # a null there is a written value (S5), and no list that takes the append form is read
    "config_class_methods:class_methods_limit": (KEYS_ONLY, "size.max_class_methods at each level, a null written"),
    # the designer's letter 11 (b) of 2026-12-22: the shared rules as written only where they are in force, handed to
    # class_methods_limit (a refused file is in force nowhere)
    "config_class_methods:_shared_in_force": (WRITTEN, "the shared rules file as written, {} where it is not in force"),
    "config_infer:_ConfigInfer.generate_rules": (KEYS_ONLY, "whether the shared rules hold size.max_class_methods"),
    "config_class_methods:size_entry_writes": (KEYS_ONLY, "whether an entry writes max_class_methods, a null written"),
    "config_class_methods:shared_writes": (KEYS_ONLY, "whether the shared size section writes max_class_methods "
                                                      "(class-methods-check: a deviation is a written value)"),
}
# the words a function that reads a list taking the form names: its key's name and its path
LIST_WORDS = {word for key in KEYS for word in (key.path, key.path.split(".", 1)[1])}


def _module_of(node: ast.ImportFrom, module: str) -> str:
    """The module of src/headrace an import names, as _functions names modules (checkers.coverage)"""
    if node.level:
        package = module.split(".")[:len(module.split(".")) - node.level]
        return ".".join(package + ([node.module] if node.module else []))
    return (node.module or "").removeprefix("headrace.")


def _functions():
    """module:qualified name -> (the function's node, its file, the module's imports by name: name -> module)"""
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        module = ".".join(path.relative_to(SRC).with_suffix("").parts)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {alias.asname or alias.name: _module_of(node, module) for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom) for alias in node.names}

        def visit(node, owner):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = f"{owner}.{child.name}" if owner else child.name
                    if not isinstance(child, ast.ClassDef):
                        found[f"{module}:{name}"] = (child, path, imported)
                    visit(child, name)
        visit(tree, "")
    return found


def _calls(node):
    """The calls a function makes itself (not those of a function defined inside it)"""
    pending = list(ast.iter_child_nodes(node))
    while pending:
        child = pending.pop()
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(child, ast.Call):
            yield child.func
        pending.extend(ast.iter_child_nodes(child))


def _hits(func, module: str, imported: dict, written) -> bool:
    """Whether a call of func (in module, with its imports) reads a rules file as written: a primitive, yaml's loader,
    or a function written holds (a bare name of its own module or imported from the writer's module; a method by its
    name)"""
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "yaml":
        return func.attr in YAML_CALLS
    if isinstance(func, ast.Attribute):
        return func.attr in PRIMITIVES or any(qualified.endswith("." + func.attr) for _, qualified in written)
    if isinstance(func, ast.Name):
        source = imported.get(func.id, module)
        return func.id in PRIMITIVES or (source, func.id) in written
    return False


def rules_readers(functions) -> set:
    """Every function that calls a primitive, yaml's loader, or a function READERS marks WRITTEN"""
    written = {tuple(name.split(":")) for name, (kind, _) in READERS.items() if kind == WRITTEN}
    return {name for name, (node, _, imported) in functions.items()
            if any(_hits(func, name.split(":")[0], imported, written) for func in _calls(node))}


def test_every_reader_of_a_rules_file_as_written_is_held():
    """The class behind the review's M1 (a reader of the raw value that the grid did not list): every function that
    reads a rules file as written or the append form is in READERS, and each entry holds: a grid reader names a reader
    the grid runs; a WRITTEN function is one whose callers the scan finds; a NORMALIZED one calls the normalizer; a
    KEYS_ONLY one names no list that takes the form"""
    functions = _functions()
    found = rules_readers(functions)
    assert (sorted(found - set(READERS)), sorted(set(READERS) - found)) == ([], [])
    wrong = []
    for name, (kind, what) in READERS.items():
        node = functions[name][0]
        called = {func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None) for func in _calls(node)}
        words = {child.value for child in ast.walk(node) if isinstance(child, ast.Constant)
                 and isinstance(child.value, str)}
        if kind == GRID and what not in READER_NAMES:
            wrong.append((name, "no reader of the grid", what))
        elif kind == NORMALIZED and not called & NORMALIZERS:
            wrong.append((name, "calls no normalizer"))
        elif kind == KEYS_ONLY and words & LIST_WORDS:
            wrong.append((name, "names a list that takes the form", sorted(words & LIST_WORDS)))
    assert wrong == []


READER_NAMES = ("rules check", "check", "enforcement_status", "instructions", "schema refuses", "in effect",
                "generate_rules", "generate_rules (MCP)")
# cells whose run enters every grid reader of READERS (an empty form, and one with an entry, which the loader lays over)
TRACED = [("test_presence.patterns", "shared", PRIMARY, "append empty"),
          ("test_presence.patterns", "file", PRIMARY, "append one"),
          ("naming.ignore", "section", PRIMARY, "append empty"),
          ("naming.ignore", "file", OTHER, "append one")]


def test_every_grid_reader_is_entered_by_the_grid(tmp_path):
    """A function READERS holds as a reader of the grid is run by the grid: the readings of a few cells enter each one
    (sys.setprofile over every thread), and the readings name exactly READER_NAMES"""
    functions = _functions()
    wanted = {name: (str(functions[name][1]), min([functions[name][0].lineno] + [
        decorator.lineno for decorator in functions[name][0].decorator_list])) for name, (kind, _) in READERS.items()
              if kind == GRID}
    entered, names = set(), set()

    def profile(frame, event, arg):
        if event == "call":
            entered.add((frame.f_code.co_filename, frame.f_code.co_firstlineno))
    threading.setprofile(profile)
    sys.setprofile(profile)
    try:
        for number, (path, level, family, value) in enumerate(TRACED):
            root = tmp_path / str(number)
            write(root, path, level, family, _value(path, value))
            names |= set(readings(root, path, level, family))
    finally:
        sys.setprofile(None)
        threading.setprofile(None)
    assert names == set(READER_NAMES)
    assert sorted(name for name, place in wanted.items() if place not in entered) == []
