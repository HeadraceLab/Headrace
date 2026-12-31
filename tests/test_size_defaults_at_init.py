"""The size defaults written at init, by language (design D of the defragmentation, 2026-12-14; the designer's principle
of 2026-12-13: "we have a default value, written into the user's project directory when the project is initialised;
the user may change it, and it takes effect at once").

headrace init writes, for each language family whose files the project holds (the primary always among them), that
family's built-in size limits under languages.<family>.size of .headrace/rules.yaml, one block for every family, in the
order of the project's languages and then the other families read by name; the shared size section holds
range_percent alone (D1 to D3). One builder (config_size_block) gives the block to every writer: init in both layouts,
generate_rules, and the presets of the rule UI, which state their limits for every family (D4). What is written is
used; the built-in table is read only where nothing is written (D5).

The acceptance points of the design are named in the tests' docstrings. Every built-in value is asked of the product
(config_keys.size_default); no test here writes a number of the table."""
import copy
import json
import re
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.config_keys import DEFAULT_RANGE_PERCENT, FAMILIES, row, size_default
from headrace.rule_ui import RuleUI

from _family_samples import R_DESCRIPTION, SAMPLES
from conformance.entry_calls import cli, tool

FILE, FUNCTION, CLASS = "max_file_lines", "max_function_lines", "max_class_methods"
LIMITS = (FILE, FUNCTION, CLASS)


def _runs(family, key):
    """Whether the check of key runs for family's files by default: the family has it (the key table's families) and
    a built-in value (size_default gives None where it is off)"""
    return family in row(f"size.{key}").families and size_default(key, family) is not None


def _built_in(family):
    """The limits of family init writes: the file and function values always, methods per class where the family's
    check runs by default"""
    return {key: size_default(key, family) for key in LIMITS if _runs(family, key)}


def _write(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# The marker of each family's sample (in the directory of the sample, so that the scan confirms the family as a
# project language) and its text
MARKERS = {"python": ("pyproject.toml", "[project]\nname = \"x\"\n"), "go": ("go.mod", "module x\n\ngo 1.21\n"),
           "rust": ("Cargo.toml", "[package]\nname = \"x\"\nversion = \"0.1.0\"\n"),
           "js": ("package.json", "{\"name\": \"x\"}\n"), "php": ("composer.json", "{\"name\": \"x/y\"}\n"),
           "jvm": ("pom.xml", "<project></project>\n"), "csharp": ("x.csproj", "<Project></Project>\n"),
           "swift": ("Package.swift", "// swift-tools-version:5.5\n"), "cpp": ("CMakeLists.txt", "project(x)\n"),
           "r": R_DESCRIPTION[0].split("/")[-1:] + [R_DESCRIPTION[1]]}


def _project(root, families, extra=None):
    """A project of the sample files of families (tests/_family_samples.py), each with its marker beside it, the first
    one's marker in the root too, making it the primary"""
    files = {SAMPLES[family][1]: SAMPLES[family][2] for family in families}
    for family in families:
        name, text = MARKERS[family]
        files[SAMPLES[family][1].split("/")[0] + "/" + name] = text
    files[MARKERS[families[0]][0]] = MARKERS[families[0]][1]
    return _write(root, {**files, **(extra or {})})


def _mixed(root):
    """The survey's mixed project: Python with a pyproject.toml, a Go module, one JS file (primary python)"""
    return _write(root, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "def f():\n    return 1\n",
                         "x.js": "function f() { return 1; }\n", "gomod/go.mod": "module m\n\ngo 1.21\n",
                         "gomod/m.go": "package m\n\nfunc F() int { return 1 }\n"})


def _init(root, *options):
    code, out = cli(root, "init", "--no-enforcement", "--no-proposals", *options, ".")
    assert code == 0, out
    return out


def _rules_text(root, name="rules.yaml"):
    return (root / ".headrace" / name).read_text(encoding="utf-8")


def _rules(root, name="rules.yaml"):
    return yaml.safe_load(_rules_text(root, name)) or {}


def _sizes(rules):
    """{family: its size section} of the languages section of rules"""
    return {family: (entry or {}).get("size") for family, entry in (rules.get("languages") or {}).items()
            if (entry or {}).get("size") is not None}


# ---------- D1 to D3: what init writes ----------

def _all_sizes(root):
    """{family: its size} of every place init writes a family's limits: languages of rules.yaml and the family files"""
    found = dict(_sizes(_rules(root)))
    for path in sorted((root / ".headrace").glob("rules.*.yaml")):
        size = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("size")
        if size is not None:
            found[path.name.split(".")[1]] = size
    return found


def test_init_writes_each_family_s_limits_where_it_writes_that_family_s_rules(tmp_path):
    """Rulings 1, 2, 3: the families scanned_languages gives (python, go; the JS file's family is read, not written,
    Q11); the primary's block in languages.python of the shared file, go's in its family file; never both places;
    the shared size holds range_percent alone"""
    root = _mixed(tmp_path)
    _init(root)
    rules = _rules(root)
    assert _sizes(rules) == {"python": _built_in("python")}
    assert _rules(root, "rules.go.yaml") == {"size": _built_in("go")}
    assert rules["size"] == {"range_percent": DEFAULT_RANGE_PERCENT}
    assert sorted(path.name for path in (root / ".headrace").glob("rules*.yaml")) == ["rules.go.yaml", "rules.yaml"]
    code, out = cli(root, "rules", "check", ".")
    assert code == 0 and "error" not in out


def test_a_family_read_but_not_written_keeps_its_built_in_values_and_the_view_says_so(tmp_path):
    """Ruling 1: the JS file of a Python project is read, its family is no project family (Q11): nothing is written
    for it, its limits come from the built-in defaults, and rules check --families names that source"""
    root = _mixed(tmp_path)
    _init(root)
    assert "js" not in _all_sizes(root)
    assert _limits_of(Headrace(str(root)).check_file("x.js").thresholds)[FILE] == size_default(FILE, "js")
    code, out = cli(root, "rules", "check", ".", "--families")
    js = [line for line in out.splitlines() if "max_file_lines" in line and "js" in line]
    assert js and all("built-in defaults" in line for line in js), out


def test_init_of_a_project_whose_primary_has_no_file_writes_no_family(tmp_path):
    """Ruling 1 (Q12): a primary language with no file is no family; the fallback is said"""
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n"})
    _init(tmp_path)
    assert _all_sizes(tmp_path) == {}


def test_a_directory_where_nothing_decides_the_language_gets_no_block(tmp_path):
    (tmp_path / "p").mkdir()
    _init(tmp_path / "p")
    assert _all_sizes(tmp_path / "p") == {} and "size" not in _rules(tmp_path / "p") and _rules(
        tmp_path / "p")["languages"] == {}  # no value in the shared section (the lead's ruling 2)


@pytest.mark.parametrize("family", FAMILIES)
def test_each_family_alone_gets_its_own_values(tmp_path, family):
    """D3: each family's file and function values, and methods per class only where its check runs by default; a
    project of one family gets its block in languages.<family> of the shared file (ruling 2's early exit)"""
    _init(_project(tmp_path, (family,)))
    sizes = _sizes(_rules(tmp_path))
    assert sizes == {family: _built_in(family)}
    assert (CLASS in sizes[family]) == (family == "python")


def test_a_family_whose_class_check_is_off_gets_a_comment_naming_the_key_that_switches_it_on(tmp_path):
    """D3: the comment in csharp's family file (off by default), none in go's (no class check)"""
    root = _project(tmp_path, ("python", "csharp", "go"))
    _init(root)
    from headrace.config_size_block import class_check_off_comment
    assert class_check_off_comment("csharp") in _rules_text(root, "rules.csharp.yaml")
    assert class_check_off_comment("go") not in _rules_text(root, "rules.go.yaml")
    assert "max_class_methods" in class_check_off_comment("csharp")


def test_the_block_has_its_one_comment_line_and_the_header_no_table(tmp_path):
    """The FINAL's shape: the one comment line above languages.python; the header keeps one sentence about sizes and
    no table of the families' values"""
    root = _mixed(tmp_path)
    _init(root)
    text = _rules_text(root)
    from headrace.config_size_block import BLOCK_COMMENT
    assert BLOCK_COMMENT in text and BLOCK_COMMENT.count("\n") == 1
    header = text.split("\n\n", 1)[0]
    assert "python 1000" not in header.replace("\u00a0", " ") and "init writes no limit" not in header
    assert str(size_default(FILE, "rust")) not in header


def test_the_header_has_no_table_of_the_families_values():
    from headrace.cli_init_header import RULES_YAML_HEADER, ROWS
    assert "init writes no limit" not in RULES_YAML_HEADER
    assert all(str(size_default(FILE, family)) not in " ".join(ROWS["size"]) for family in ("python", "rust", "cpp"))


def test_a_family_file_says_which_keys_are_its_own_and_which_are_the_built_in_values(tmp_path):
    """Ruling 3: the header of a family file init writes no longer says that it holds only the keys that differ"""
    from headrace.cli_init_families import FAMILY_FILE_HEADER
    root = _mixed(tmp_path)
    _init(root)
    text = _rules_text(root, "rules.go.yaml")
    assert text.startswith(FAMILY_FILE_HEADER.format(family="go"))
    assert "built-in" in FAMILY_FILE_HEADER and "only the keys" not in FAMILY_FILE_HEADER


def test_single_file_writes_each_family_s_block_in_its_section(tmp_path):
    """Ruling 3: with --single-file every family's block is its languages.<family> section, the template's naming
    beside go's size"""
    root = _mixed(tmp_path)
    _init(root, "--single-file", "--template", "go_standard")
    rules = _rules(root)
    assert _sizes(rules) == {family: _built_in(family) for family in ("python", "go")}
    assert "naming" in rules["languages"]["go"]
    assert sorted(path.name for path in (root / ".headrace").glob("rules*.yaml")) == ["rules.yaml"]


def test_a_template_s_family_file_holds_its_rules_and_its_size(tmp_path):
    root = _mixed(tmp_path)
    _init(root, "--template", "go_standard")
    go = _rules(root, "rules.go.yaml")
    assert go["size"] == _built_in("go") and "naming" in go
    assert list(_sizes(_rules(root))) == ["python"]
    code, out = cli(root, "rules", "check", ".")
    assert "error" not in out


def test_init_force_writes_the_family_file_it_writes_and_no_shared_entry_beside_a_primary_s_family_file(tmp_path):
    """Ruling 3: init --force never leaves a family file and a shared entry for one family: a kept family file of the
    primary that is a source gets no languages.<primary> beside it; go's family file, which init writes, holds go's
    size"""
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.python.yaml": "naming:\n  functions: snake_case\n"})
    _init(root, "--force")
    assert _sizes(_rules(root)) == {}
    assert _rules(root, "rules.go.yaml")["size"] == _built_in("go")
    code, out = cli(root, "rules", "check", ".")
    assert "error" not in out


def test_generate_rules_beside_a_family_file_that_is_a_source_gives_no_entry_for_its_family(tmp_path):
    """generate_rules' answer is saved as the rules file (CONFIG.md, section 1): go's family file holds its size,
    and the answer leaves it there"""
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.go.yaml": "size:\n  max_file_lines: 400\n"})
    assert list(_sizes(Headrace(str(root)).generate_rules(proposals=False))) == ["python"]


# ---------- acceptance 1: the same limits, findings and exit codes ----------

GRID = [(family,) for family in FAMILIES] + [("python", family) for family in FAMILIES if family != "python"] + [
    ("python", "go", "js"), ("go", "rust", "swift"), ("python", "jvm", "cpp")]
_ANNOUNCED_KEYS = ("source", "sources", "rule_source", "by_family")


def _without_announced(value):
    """value without the keys whose content names where a limit comes from (D6, announced)"""
    if isinstance(value, dict):
        return {key: _without_announced(item) for key, item in value.items() if key not in _ANNOUNCED_KEYS}
    if isinstance(value, list):
        return [_without_announced(item) for item in value]
    return value


def _main_s_rules(rules):
    """rules without the block: what init wrote before design D"""
    rules = copy.deepcopy(rules)
    for entry in (rules.get("languages") or {}).values():
        entry.pop("size", None)
    rules["languages"] = {family: entry for family, entry in (rules.get("languages") or {}).items() if entry}
    rules.get("size", {}).pop("range_percent", None)
    return {key: value for key, value in rules.items() if value not in ({}, None) or key == "layers"}


def _outputs(root):
    files = sorted(rel for _, rel, _ in SAMPLES.values() if (root / rel).exists())
    return {"check": cli(root, "check", ".", "--format", "json"), "report": cli(root, "report", ".", "--format", "json"),
            "mcp": {rel: tool(root, "check_file", {"file_path": rel}) for rel in files},
            "thresholds": {rel: Headrace(str(root)).check_file(rel).thresholds for rel in files}}


def _limits_of(thresholds):
    return {key: thresholds.get(key) for key in (*LIMITS, "range_percent")}


@pytest.mark.parametrize("layout", ("single file", "family files"))
@pytest.mark.parametrize("families", GRID, ids=["+".join(item) for item in GRID])
def test_init_changes_no_limit_no_finding_and_no_exit_code(tmp_path, families, layout):
    """Acceptance 1, in both layouts: after init, every file's limits are those of the same project with no rules
    file; and the results of check, report and the MCP tools equal those of init's rules without the block but for the
    outputs D6 announces (where a limit comes from)"""
    bare = _project(tmp_path / "bare", families)
    before = {rel: _limits_of(value) for rel, value in _outputs(bare)["thresholds"].items()}
    root = _project(tmp_path / "init", families)
    _init(root, *(("--single-file",) if layout == "single file" else ()))
    written = _rules(root)
    assert _all_sizes(root), written
    after = _outputs(root)
    assert {rel: _limits_of(value) for rel, value in after["thresholds"].items()} == before
    for path in (root / ".headrace").glob("rules.*.yaml"):  # main's family files: without the block
        rest = {key: value for key, value in (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).items()
                if key != "size"}
        path.write_text(yaml.safe_dump(rest), encoding="utf-8") if rest else path.unlink()
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(_main_s_rules(written)), encoding="utf-8")
    main = _outputs(root)
    for name in ("check", "report"):
        assert after[name][0] == main[name][0]
        assert _without_announced(json.loads(after[name][1])) == _without_announced(json.loads(main[name][1]))
    assert _without_announced(after["mcp"]) == _without_announced(main["mcp"])


def test_no_size_deviation_follows_from_the_block(tmp_path):
    """D6: deviations does not change; a family value equal to the built-in one is no deviation"""
    root = _mixed(tmp_path)
    _init(root)
    deviations = tool(root, "enforcement_status", {}).get("deviations") or []
    assert [item for item in deviations if str(item.get("key", "")).startswith("size.")] == []


# ---------- acceptance 2: each written value is used, for its family alone ----------

def _all_families(root):
    return _project(root, FAMILIES)


def test_each_written_value_changed_by_hand_changes_its_family_s_limit_and_no_other(tmp_path):
    root = _all_families(tmp_path)
    _init(root, "--single-file")
    written = _rules(root)
    files = {family: SAMPLES[family][1] for family in FAMILIES}
    base = {family: _limits_of(Headrace(str(root)).check_file(rel).thresholds) for family, rel in files.items()}
    assert set(_sizes(written)) == set(FAMILIES) - {"js"}  # JS/TS counts only for its template (Q11)
    for family, size in _sizes(written).items():
        for key in size:
            changed = copy.deepcopy(written)
            changed["languages"][family]["size"][key] = size[key] + 7
            (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(changed), encoding="utf-8")
            now = {other: _limits_of(Headrace(str(root)).check_file(rel).thresholds) for other, rel in files.items()}
            expected = copy.deepcopy(base)
            expected[family][key] = size[key] + 7
            assert now == expected, (family, key)


# ---------- acceptance 3: a change of the built-in table does not reach an initialised project ----------

def test_a_patched_built_in_table_moves_an_uninitialised_project_and_not_an_initialised_one(tmp_path, monkeypatch):
    from headrace import config_keys
    bare, root = _mixed(tmp_path / "bare"), _mixed(tmp_path / "init")
    _init(root)
    files = ("a.py", "gomod/m.go")  # the families written (the JS file's is read only, ruling 1)

    def limits(project):
        return {rel: _limits_of(Headrace(str(project)).check_file(rel).thresholds) for rel in files}
    before_bare, before_init = limits(bare), limits(root)
    original = config_keys.Key.default_for

    def patched(self, family):
        value = original(self, family)
        return value + 11 if self.path in ("size.max_file_lines", "size.max_function_lines") else value
    monkeypatch.setattr(config_keys.Key, "default_for", patched)
    assert limits(root) == before_init
    moved = limits(bare)
    assert all(moved[rel][key] == before_bare[rel][key] + 11 for rel in files for key in (FILE, FUNCTION))


# ---------- acceptance 4: the rule UI keeps the block ----------

def test_a_rule_ui_round_trip_keeps_the_block(tmp_path):
    """Acceptance 4 (as values: the byte-for-byte reading is stopped for the lead, STATE.md): load and save, an update
    of another key, and an export keep every value of the block"""
    root = _mixed(tmp_path)
    _init(root)
    block = (_sizes(_rules(root)), _rules(root)["size"])
    ui = RuleUI(str(root))
    assert ui.save_config(ui.load_config())
    assert (_sizes(_rules(root)), _rules(root)["size"]) == block
    assert ui.update_config({"naming": {"files": "snake_case"}})
    assert (_sizes(_rules(root)), _rules(root)["size"]) == block
    target = tmp_path / "exported.json"
    assert ui.export_config(str(target))
    exported = json.loads(target.read_text(encoding="utf-8"))
    assert (_sizes(exported), exported["size"]) == block


def test_the_rule_ui_keeps_a_written_value_equal_to_the_built_in_one(tmp_path):
    """D4: a written value is the user's, whatever it equals (no writer drops it)"""
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.yaml": yaml.safe_dump({"languages": {"go": {"size": _built_in("go")}}})})
    ui = RuleUI(str(root))
    assert ui.update_config({"naming": {"files": "snake_case"}}) and ui.apply_template("python_standard")
    assert _sizes(_rules(root)) == {"go": _built_in("go")}


# ---------- acceptance 5: a preset reaches every family ----------

def _preset(name):
    return next(item for item in RuleUI.TEMPLATES if item.name == name).config["size"]


def _with_effect(size, family):
    return {key: value for key, value in size.items() if family in row(f"size.{key}").families}


def _logged(capsys):
    return [line for line in capsys.readouterr().err.splitlines() if "preset" in line]


@pytest.mark.parametrize("name", ("strict", "relaxed"))
def test_a_preset_writes_its_limits_in_place_into_each_family_block_and_deletes_nothing(tmp_path, name, capsys):
    """Ruling 6 (a): the preset's three limits go into each family's block where it is (python's in rules.yaml, go's
    in its family file), a key the preset does not state stays, no key is deleted, the shared size gets no limit; go
    gets no methods-per-class value (no such check); the summary, logged (the writers return a bool), names per family
    the old and the new values, go's unwritten key, and the files rewritten without their comments"""
    root = _mixed(tmp_path)
    _init(root)
    _write(root, {".headrace/rules.yaml": _rules_text(root).replace(
        "      max_file_lines", "      warn_file_lines: 100\n      max_file_lines", 1)})  # a key no preset states
    capsys.readouterr()
    assert RuleUI(str(root)).apply_template(name)
    preset = _preset(name)
    assert _sizes(_rules(root)) == {"python": {"warn_file_lines": 100, **preset}}
    assert _rules(root, "rules.go.yaml")["size"] == _with_effect(preset, "go")
    assert _rules(root)["size"] == {"range_percent": DEFAULT_RANGE_PERCENT, **preset}  # and the shared size, as main
    for rel, family in (("a.py", "python"), ("gomod/m.go", "go"), ("x.js", "js")):  # js: read, no block
        thresholds = Headrace(str(root)).check_file(rel).thresholds
        assert {key: thresholds[key] for key in _with_effect(preset, family)} == _with_effect(preset, family), rel
    from headrace.config_size_block import preset_summary
    changes = [("python", key, _built_in("python")[key], value) for key, value in preset.items()] + [
        ("go", key, _built_in("go")[key], value) for key, value in preset.items() if key != CLASS] + [
        ("go", CLASS, None, None)]
    shared = [(key, None, value) for key, value in preset.items()]
    lines = _logged(capsys)
    effect = {(family, key): (old, "own") for family, key, old, new in changes if new is not None}  # init's values
    assert len(lines) == 1 and lines[0].endswith(preset_summary(name, changes, [".headrace/rules.yaml",
                                                                                ".headrace/rules.go.yaml"], shared,
                                                                effect))
    text = lines[0]
    assert f"max_file_lines {_built_in('python')[FILE]} -> {preset[FILE]}" in text and "comments" in text


def test_reset_config_writes_the_strict_values_in_place(tmp_path):
    root = _mixed(tmp_path)
    _init(root)
    assert RuleUI(str(root)).reset_config()
    assert _rules(root, "rules.go.yaml")["size"][FILE] == _preset("strict")[FILE]
    assert Headrace(str(root)).check_file("gomod/m.go").thresholds[FILE] == _preset("strict")[FILE]


def test_a_preset_on_a_project_without_family_blocks_writes_the_shared_size_as_before(tmp_path):
    """No family block to write in place (a rules file written before this change, or none): the preset writes the
    shared size section, as it did, and so reaches every family"""
    root = _mixed(tmp_path)
    assert RuleUI(str(root)).apply_template("strict")
    assert _rules(root)["size"] == _preset("strict") and "languages" not in _rules(root)


@pytest.mark.parametrize("name", ("strict", "relaxed"))
def test_init_and_generate_rules_with_a_preset_write_its_limits_into_each_family_block(tmp_path, name):
    """Ruling 6 (a) at init and in generate_rules: the shared size holds range_percent alone; each family's block holds
    the preset's values (no class value for go)"""
    root = _mixed(tmp_path)
    preset = _preset(name)
    generated = Headrace(str(root)).generate_rules(template=name, proposals=False)
    assert _sizes(generated) == {"python": preset, "go": _with_effect(preset, "go")}
    assert generated["size"] == {**preset, "range_percent": DEFAULT_RANGE_PERCENT}  # the shared size keeps it (H1/H2)
    _init(root, "--template", name)
    assert _all_sizes(root) == {"python": preset, "go": _with_effect(preset, "go")}
    assert _rules(root)["size"] == {**preset, "range_percent": DEFAULT_RANGE_PERCENT}
    assert Headrace(str(root)).check_file("gomod/m.go").thresholds[FILE] == preset[FILE]


# ---------- acceptance 6: generate_rules returns the block init writes ----------

@pytest.mark.parametrize("single_file", (False, True))
def test_generate_rules_returns_the_block_init_writes(tmp_path, single_file):
    """Acceptance 6: the families' limits of generate_rules' answer are those init writes, wherever init places them"""
    root = _mixed(tmp_path)
    generated = Headrace(str(root)).generate_rules(proposals=False)
    answered = tool(root, "generate_rules", {"proposals": False})
    _init(root, *(("--single-file",) if single_file else ()))
    for answer in (generated, answered):
        assert _sizes(answer) == _all_sizes(root) and answer["size"] == _rules(root)["size"]
        assert list(_sizes(answer)) == ["python", "go"]


def test_generate_rules_under_a_rules_file_returns_the_families_written_values(tmp_path):
    """D4 (survey 1b): a family's written limits are returned, the built-in ones where it writes none; a key the
    shared size section writes is not filled in for a family"""
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.yaml": yaml.safe_dump(
        {"size": {"max_function_lines": 40}, "languages": {"go": {"size": {"max_file_lines": 777}}}})})
    sizes = _sizes(Headrace(str(root)).generate_rules(proposals=False))
    assert sizes["go"] == {FILE: 777}
    assert sizes["python"] == {FILE: size_default(FILE, "python"), CLASS: size_default(CLASS, "python")}
    assert "js" not in sizes


# ---------- the one builder ----------

def test_one_builder_gives_the_values():
    """The builder's values, against the designer's three states written out here (not the product's expression):
    lines per file and per function for every family, methods per class for python alone; each value the table's"""
    from headrace import config_size_block
    keys = {family: {FILE, FUNCTION} | ({CLASS} if family == "python" else set()) for family in FAMILIES}
    for family in FAMILIES:
        sizes = config_size_block.family_sizes(family)
        assert set(sizes) == keys[family], family
        assert all(value == size_default(key, family) and isinstance(value, int) for key, value in sizes.items())
    assert config_size_block.family_sizes("go")[FILE] != config_size_block.family_sizes("python")[FILE]
    assert config_size_block.shared_size() == {"range_percent": DEFAULT_RANGE_PERCENT}


# ---------- the fallback said (the designer's ruling 1, D7): one wording in the header, init's output, the notes ----------

def _unwrapped(lines):
    """Comment lines as one text: the leading '#' and the wrapping undone"""
    return " ".join(line.lstrip("#").strip() for line in lines)


def test_the_fallback_and_the_true_ways_to_write_a_family_are_said_in_one_wording(tmp_path):
    """Ruling 1 and the FINAL: a family with no block keeps the built-in values; the true ways to write it (by hand, or
    init --force; never "run init again", which leaves the file unchanged) are said at the top of the rules file and
    by init, from one sentence"""
    from headrace.config_size_block import BLOCK_COMMENT, FALLBACK, FALLBACK_NOTE
    root = _mixed(tmp_path)
    generated = Headrace(str(root)).generate_rules(proposals=False)
    out = _init(root)
    text = _rules_text(root)
    header = text.split("\n\n", 1)[0].splitlines()
    assert FALLBACK_NOTE in _unwrapped(header) and FALLBACK[1:] in BLOCK_COMMENT and BLOCK_COMMENT in text
    assert f"note: {FALLBACK_NOTE}" in out.splitlines()
    assert FALLBACK_NOTE not in generated["notes"]  # REVISION 2/3: the header and init's output say it
    assert "init --force" in FALLBACK_NOTE and "by hand" in FALLBACK_NOTE
    assert all("init again" not in said and "re-initialis" not in said for said in (FALLBACK_NOTE, text, out))
    second = _init(root)
    assert "left unchanged" in second and f"note: {FALLBACK_NOTE}" not in second.splitlines()


def test_init_writes_the_designer_s_target_shape_in_both_layouts(tmp_path):
    """The FINAL answer's "What init writes": default init writes range_percent and languages.<primary>.size with the
    one comment line in rules.yaml, and a size section in rules.<family>.yaml for each other family; --single-file
    writes all under languages; the comment of a family whose class check is off ends its size"""
    from headrace.config_size_block import BLOCK_COMMENT, class_check_off_comment
    root = _project(tmp_path / "files", ("python", "go", "csharp"))
    _init(root)
    expected = "size:\n  range_percent: 10\n" + BLOCK_COMMENT + "languages:\n  python:\n    size:\n" + "".join(
        f"      {key}: {value}\n" for key, value in _built_in("python").items())
    assert _rules_text(root).endswith(expected)
    go = _rules_text(root, "rules.go.yaml")
    assert go.endswith("size:\n" + "".join(f"  {key}: {value}\n" for key, value in _built_in("go").items()))
    csharp = _rules_text(root, "rules.csharp.yaml")
    assert csharp.endswith("size:\n" + "".join(f"  {key}: {value}\n" for key, value in _built_in("csharp").items())
                           + "  " + class_check_off_comment("csharp"))
    single = _project(tmp_path / "single", ("python", "go", "csharp"))
    _init(single, "--single-file")
    assert _sizes(_rules(single)) == {family: _built_in(family) for family in ("python", "go", "csharp")}
    assert sorted(path.name for path in (single / ".headrace").glob("rules*.yaml")) == ["rules.yaml"]


# ---------- the designer's ruling 8: the --single-file refusal names the keys that would have to move ----------

def test_the_single_file_refusal_names_the_keys_each_family_file_would_have_to_move(tmp_path):
    """After a default init every non-primary family has a family file (its size limits), so init --force
    --single-file beside it refuses; the refusal names, per file, the keys that would have to move into languages"""
    root = _mixed(tmp_path)
    _init(root)
    import contextlib
    import io
    from headrace.cli_init import init_project
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = init_project(root, force=True, single_file=True, enforcement=False)
    assert code == 2
    out = err.getvalue()
    assert ("the family file .headrace/rules.go.yaml beside it is read as well (it holds size.max_file_lines and "
            "size.max_function_lines, which would have to move into languages.go of .headrace/rules.yaml)") in out


# ---------- the designer's version 2.0: rulings 4 (three states), 7, 11, 12, the presets' built-in, the empty
# repository, 13 ----------

@pytest.mark.parametrize("family", FAMILIES)
def test_the_three_states_of_methods_per_class_hold_for_each_family(tmp_path, family):
    """Ruling 4 with three states: python on (30; a written value replaces it), the six off until written (the key is
    read and switches the check on; the comment says so), go, rust, r without the check (no key and no comment; a
    written key is not read, and rules check warns)"""
    from headrace.config_size_block import class_check_off_comment
    root = _project(tmp_path, (family,))
    _init(root)
    text, rel = _rules_text(root).split("\nlanguages:\n", 1)[1], SAMPLES[family][1]  # the block alone
    state = ("on" if family == "python" else "off" if family in ("js", "jvm", "php", "csharp", "swift", "cpp")
             else "none")
    assert (class_check_off_comment(family) in text) == (state == "off") and "methods per class" not in text.replace(
        class_check_off_comment(family), "")
    before = Headrace(str(root)).check_file(rel).thresholds[CLASS]
    assert before == ({"on": size_default(CLASS, "python"), "off": None}.get(state, before))
    rules = _rules(root)
    assert (CLASS in rules["languages"][family]["size"]) == (state == "on")  # a value only where the check is on
    rules["languages"][family]["size"][CLASS] = 7
    _write(root, {".headrace/rules.yaml": yaml.safe_dump(rules)})
    after = Headrace(str(root)).check_file(rel).thresholds[CLASS]
    code, out = cli(root, "rules", "check", ".")
    warning = f"languages.{family}.size.max_class_methods has no effect for the files of the family {family}"
    if state == "none":
        assert after == before and warning in out
    else:
        assert after == 7 and "has no effect" not in out


def test_the_view_shows_the_drift_the_family_s_value_and_the_class_state(tmp_path):
    """Rulings 7 and 12: beside a family's own written limit the view says that the family's value governs and the
    current built-in value where it differs; each family's methods-per-class state is said"""
    root = _project(tmp_path, ("python", "go", "csharp"))
    _init(root)
    _write(root, {".headrace/rules.go.yaml": _rules_text(root, "rules.go.yaml").replace(
        f"max_file_lines: {size_default(FILE, 'go')}", "max_file_lines: 777")})
    code, out = cli(root, "rules", "check", ".", "--families")
    lines = out.splitlines()
    assert (f"info: go: size.max_file_lines = 777 (.headrace/rules.go.yaml; the family's own value governs; the "
            f"family's built-in value is {size_default(FILE, 'go')})") in lines
    assert (f"info: go: size.max_function_lines = {size_default(FUNCTION, 'go')} (.headrace/rules.go.yaml; the "
            "family's own value governs)") in lines
    assert "info: go: size.max_class_methods = no methods-per-class check for this family" in lines
    assert any(line.startswith("info: csharp: size.max_class_methods = off") for line in lines)


def test_rules_check_names_a_shared_value_a_family_s_own_value_shadows(tmp_path):
    """Ruling 11: for every key a family writes itself while the shared section also holds a value, a line of its own
    names the key, the family, the shared value and the family's value (output only)"""
    root = _mixed(tmp_path)
    _init(root)
    _write(root, {".headrace/rules.yaml": _rules_text(root).replace("  range_percent: 10\n",
                                                                     "  range_percent: 10\n  max_file_lines: 400\n")})
    code, out = cli(root, "rules", "check", ".")
    for family in ("python", "go"):
        own = size_default(FILE, family)
        assert (f"info: size.max_file_lines of the family {family}: its own value {own} governs; the shared value 400 "
                "does not reach its files") in out.splitlines()


def test_a_list_both_levels_write_and_that_merges_is_not_named_as_shadowed(tmp_path):
    """Ruling 11, scalars only: a value that is a mapping or a list (the severity of size per kind here; such values
    merge or are read as a whole) is not named as shadowed; a scalar the same family writes is"""
    root = _mixed(tmp_path)
    _init(root)
    _write(root, {".headrace/rules.yaml": _rules_text(root).replace(
        "  range_percent: 10\n", "  range_percent: 10\n  max_file_lines: 400\n  severity:\n    file: warning\n"),
                  ".headrace/rules.go.yaml": _rules_text(root, "rules.go.yaml").replace(
                      "size:\n", "size:\n  severity:\n    file: error\n")})
    code, out = cli(root, "rules", "check", ".")
    shadowed = [line for line in out.splitlines() if "does not reach its files" in line]
    assert any("size.max_file_lines of the family go" in line for line in shadowed), out
    assert not [line for line in shadowed if "severity" in line], shadowed


def test_a_preset_s_summary_names_each_family_s_built_in_value(tmp_path, capsys):
    """The presets of version 2.0: the per-family old and new also names that family's built-in value"""
    root = _mixed(tmp_path)
    _init(root)
    capsys.readouterr()
    assert RuleUI(str(root)).apply_template("relaxed")
    text = [line for line in capsys.readouterr().err.splitlines() if "preset" in line][0]
    assert (f"go: max_file_lines {size_default(FILE, 'go')} -> {_preset('relaxed')[FILE]} (the value written for this "
            f"family replaced; built-in {size_default(FILE, 'go')})") in text  # init wrote it: the family's own value


def test_a_preset_switches_on_the_class_check_of_the_six_and_names_go_rust_r_without_one():
    """The third version, section 8: a preset writes max_class_methods for the six families whose check is off by default
    (which switches it on, as the template's description says) and not for go, rust, r, whose names the summary gives"""
    from headrace.config_size_block import class_check_off, preset_in_place, preset_summary
    families = [family for family in FAMILIES if family != "python"]
    off = [family for family in families if class_check_off(family)]
    assert sorted(off) == sorted(["js", "jvm", "php", "csharp", "swift", "cpp"])
    languages, changes = preset_in_place({}, _preset("strict"), families)
    for family in families:
        assert ("max_class_methods" in languages[family]["size"]) == (family in off), family
    text = preset_summary("strict", changes)
    names = "|".join(families)
    parts = dict(re.findall(rf"(?:^|; )({names}): (.*?)(?=; (?:{names}): |$)", text.split("block: ", 1)[1]))
    for family in off:
        assert (f"max_class_methods not set -> {_preset('strict')[CLASS]} (off by default; the check was off and is "
                "switched on)") in parts[family], parts[family]
    for family in ("go", "rust", "r"):
        assert f"max_class_methods not written ({family} has no methods-per-class check)" in text


def test_an_empty_repository_is_said_by_init_and_by_rules_check(tmp_path):
    """Version 2.0, the empty repository: nothing guessed, no error, no value in the shared size, no family block;
    init says so in words with the true ways, and rules check names the case"""
    from headrace.config_size_block import NO_LANGUAGE_NOTE
    (tmp_path / "p").mkdir()
    out = _init(tmp_path / "p")
    assert f"note: {NO_LANGUAGE_NOTE}" in out.splitlines()
    assert "init --force" in NO_LANGUAGE_NOTE and "by hand" in NO_LANGUAGE_NOTE and "init again" not in NO_LANGUAGE_NOTE
    assert _all_sizes(tmp_path / "p") == {} and "size" not in _rules(tmp_path / "p")  # no value in the shared section
    from headrace.config_size_block import EMPTY_BLOCK
    assert _rules(tmp_path / "p")["languages"] == {} and EMPTY_BLOCK in _rules_text(tmp_path / "p")
    assert len(EMPTY_BLOCK.splitlines()) == 3  # two comment lines and the empty languages part
    code, out = cli(tmp_path / "p", "rules", "check", ".")
    from headrace.config_lint_families import NO_LANGUAGE_LINE
    assert code == 0 and f"info: {NO_LANGUAGE_LINE}" in out.splitlines()  # third version, 9.3; later third version, section 3, part 4


def test_rules_check_names_a_family_read_without_written_limits(tmp_path):
    root = _mixed(tmp_path)
    _init(root)
    code, out = cli(root, "rules", "check", ".")
    assert ("info: the family js = JavaScript + TypeScript is read but has no size limits written: it is held to the "
            "built-in defaults") in out.splitlines()


@pytest.mark.parametrize("level, files, rel, expected", [
    ("built-in", {}, "x.js", "built-in defaults"),
    ("languages", {}, "a.py", ".headrace/rules.yaml: languages.python"),
    ("family file", {}, "gomod/m.go", ".headrace/rules.go.yaml"),
    ("shared", {".headrace/rules.yaml": "size:\n  max_file_lines: 2\n"}, "x.js", ".headrace/rules.yaml"),
    ("override", {".headrace/rules.yaml": "size:\n  overrides:\n  - pattern: 'x.js'\n    max_file_lines: 2\n"},
     "x.js", "size.overrides 'x.js'")])
def test_a_size_finding_s_rule_source_names_the_level_its_limit_comes_from(tmp_path, level, files, rel, expected):
    """The third version, section 10: no new field; rule_source already names the level of a size finding's limit, one of
    the five: the built-in defaults, the shared file, its languages.<family> section, a family file by its path, an
    entry of size.overrides (or overrides) by its pattern"""
    root = _mixed(tmp_path)
    if level in ("languages", "family file"):
        _init(root)
        rules_name = "rules.go.yaml" if level == "family file" else "rules.yaml"
        key = "max_file_lines"  # file length, measured without the tree-sitter extra as well
        text = _rules_text(root, rules_name)
        family = "go" if level == "family file" else "python"
        _write(root, {f".headrace/{rules_name}": text.replace(f"{key}: {size_default(FILE, family)}", f"{key}: 1")})
    _write(root, {**files, "x.js": "function f() {\n  let a = 1;\n  let b = 2;\n  return a + b;\n}\n",
                  "a.py": "def f():\n    a = 1\n    b = 2\n    return a + b\n",
                  "gomod/m.go": "package m\n\nfunc F() int {\n\ta := 1\n\tb := 2\n\treturn a + b\n}\n"})
    if level == "built-in":
        _write(root, {"x.js": "".join(f"// {n}\n" for n in range(size_default(FILE, "js") * 2))})
    found = [v for v in Headrace(str(root)).check_file(rel).violations if v.type == "size"]
    assert found and all(v.__dict__.get("rule_source") == expected for v in found), [v.__dict__ for v in found]
    assert all("limit_level" not in v.__dict__ for v in found)  # no second carrier (third version, section 10)


def test_the_singular_source_is_the_rules_file_read_while_sources_name_each_limit_s_level(tmp_path):
    """The third version, section 10, the risk, and the lead's choice: both fields are kept; thresholds.source is the rules
    file the run read, thresholds.sources the level of each value; a Go file whose limits come from its family file
    holds the two apart, each meaning what docs/API.md says"""
    root = _mixed(tmp_path)
    _init(root)
    thresholds = Headrace(str(root)).check_file("gomod/m.go").thresholds
    assert thresholds["source"] == ".headrace/rules.yaml"  # the rules file the run read
    assert thresholds["sources"]["max_file_lines"] == ".headrace/rules.go.yaml"  # where that value is written
    assert thresholds["source"] != thresholds["sources"]["max_file_lines"]
    api = (Path(__file__).parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("`source`, which is \"built-in defaults\" when no rules file was read and otherwise the path of the rules "
            "file that was read") in api
    assert "`source` is the rules file the run read, also where a family file writes the values" in api


def test_every_writer_that_drops_a_comment_says_so_before_writing(tmp_path, capsys):
    """Ruling 12: the rule UI's save and update, a preset, and init --force say, before they write, that a file's
    comments are not kept, naming the file"""
    from headrace.rule_ui import COMMENTS_DROPPED
    root = _mixed(tmp_path)
    _init(root)
    said = COMMENTS_DROPPED.format(file=".headrace/rules.yaml")
    for write in (lambda ui: ui.save_config(ui.load_config()), lambda ui: ui.update_config({"naming": {}})):
        _write(root, {".headrace/rules.yaml": "# a comment of the user\n" + _rules_text(root)})
        capsys.readouterr()
        assert write(RuleUI(str(root)))
        assert said in capsys.readouterr().err
    _write(root, {".headrace/rules.yaml": "# a comment of the user\n" + _rules_text(root)})
    out = _init(root, "--force").splitlines()
    from headrace.cli_init import INIT_REPLACES  # init writes its own text, not through the YAML writer (L1)
    said = INIT_REPLACES.format(file=".headrace/rules.yaml")
    assert "comments and the values edited in it are not kept" in said and "YAML writer" not in said
    assert f"note: {said}" in out and out.index(f"note: {said}") < out.index("overwrote .headrace/rules.yaml")


def test_a_writer_says_nothing_of_comments_where_the_file_holds_none(tmp_path, capsys):
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.yaml": "size:\n  max_file_lines: 400\n"})
    capsys.readouterr()
    assert RuleUI(str(root)).update_config({"naming": {}})
    assert "comments" not in capsys.readouterr().err

# ---------- the designer's rulings 9 and 10 (third version, section 11): the load-time judge reads the limits in effect ----------

def test_a_shared_soft_threshold_is_judged_against_the_limits_in_effect(tmp_path):
    """Ruling 9, his test: a project that pinned Python at 1200 keeps a shared warn_file_lines: 1100 (main's table
    alone gave 1000 and dropped it); above every limit in effect it is dropped, and the error names the limits it was
    judged against and where they came from"""
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n",
                      ".headrace/rules.yaml": "size:\n  warn_file_lines: 1100\nlanguages:\n  python:\n    size:\n"
                                              "      max_file_lines: 1200\n"})
    assert Headrace(str(tmp_path)).check_file("a.py").thresholds["warn_file_lines"] == 1100
    code, out = cli(tmp_path, "rules", "check", ".")
    assert "warn_file_lines" not in out
    _write(tmp_path, {".headrace/rules.yaml": "size:\n  warn_file_lines: 1300\nlanguages:\n  python:\n    size:\n"
                                              "      max_file_lines: 1200\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert code == 1 and ("size.warn_file_lines should be a positive integer less than max_file_lines (1200), ignored "
                          f"(judged against the largest of: {size_default(FILE, 'python')} from built-in defaults of "
                          "python, 1200 from .headrace/rules.yaml: languages.python)") in out


def test_the_judge_names_a_family_file_s_limit_and_the_built_in_values_it_was_judged_against(tmp_path):
    """Ruling 9 by the lead's reading (a): main's limit (the largest built-in value of the project languages'
    families, named with its family) and the family's own limit that raises it, the family file's by its path"""
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.yaml": "size:\n  warn_file_lines: 1300\n",
                  ".headrace/rules.go.yaml": "size:\n  max_file_lines: 1200\n"})
    code, out = cli(root, "rules", "check", ".")
    assert code == 1 and (f"size.warn_file_lines should be a positive integer less than max_file_lines (1200), ignored "
                          f"(judged against the largest of: {size_default(FILE, 'python')} from built-in defaults of "
                          f"python, 1200 from .headrace/rules.go.yaml)") in out


def test_a_shared_limit_with_a_soft_threshold_above_it_is_dropped_as_on_main(tmp_path):
    """The third version, section 11's risk: shared max_file_lines 200 with warn_file_lines 300 and no family's own limit; main
    judges it against the written shared limit, so it is dropped there too, and the words say the limit it was judged
    against and where it came from (the lead's ruling 5 after the review)"""
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n",
                      ".headrace/rules.yaml": "size:\n  max_file_lines: 200\n  warn_file_lines: 300\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert code == 1 and ("size.warn_file_lines should be a positive integer less than max_file_lines (200), "
                          "ignored (judged against 200 from .headrace/rules.yaml)") in out  # the lead's ruling 5


def test_the_judge_and_the_warning_name_the_families_one_set_has_and_the_other_not(tmp_path):
    """Ruling 10: in this piece the two family sets are not unified; rules check names, by family, those in one set
    only"""
    root = _mixed(tmp_path)
    _write(root, {".headrace/rules.yaml": "size:\n  warn_file_lines: 400\n"})
    code, out = cli(root, "rules", "check", ".")
    assert ("info: size.warn_file_lines is judged when the rules are read for the families of the project languages "
            "and warned for each family whose files are read; in the second set only: js = JavaScript + "
            "TypeScript") in out.splitlines()


def test_a_family_s_own_limit_below_main_s_never_lowers_the_judgement(tmp_path):
    """The lead's reading (a): a family's own written limit raises the limit a shared soft threshold is judged
    against, never lowers it; a shared warn_file_lines 900 under a shared max_file_lines 1000 stays kept beside
    Python's own 400 (as on main), and the per-family warning names Python"""
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n",
                      ".headrace/rules.yaml": "size:\n  max_file_lines: 1000\n  warn_file_lines: 900\nlanguages:\n"
                                              "  python:\n    size:\n      max_file_lines: 400\n"})
    assert Headrace(str(tmp_path)).config["size"]["warn_file_lines"] == 900
    code, out = cli(tmp_path, "rules", "check", ".")
    assert "error" not in " ".join(line for line in out.splitlines() if "warn_file_lines" in line)
    assert ("size.warn_file_lines should be a positive integer less than max_file_lines (400) for the family python, "
            "ignored for that family's files") in out


# ---------- the lead's rulings after the independent look (2026-12-14) ----------

def _strict_main_s(root):
    """What main writes for init --template strict: the preset's limits in the shared size, no family block"""
    return {"size": _preset("strict")}


def test_a_preset_reaches_a_family_read_without_a_block_as_on_main(tmp_path, capsys):
    """Rulings 1 (H1, H2): after init --template strict, a TypeScript file of a Python project (read, no block) is held
    to the preset as on main: a file over 300 lines is flagged; the same through the rule UI on a plainly initialised
    project, whose summary names the shared section and the families that take the preset from it"""
    preset = _preset("strict")
    for how in ("init", "rule ui"):
        root = _mixed(tmp_path / how.replace(" ", "-"))
        _write(root, {"web/big.ts": "".join(f"export const v{n} = {n};\n" for n in range(preset[FILE] + 40))})
        if how == "init":
            _init(root, "--template", "strict")
        else:
            _init(root)
            capsys.readouterr()
            assert RuleUI(str(root)).apply_template("strict")
            text = _logged(capsys)[0]
            assert (f"the shared size section: max_file_lines not set -> {preset[FILE]}" in text
                    and "takes the preset from the shared size section: js" in text), text
        result = Headrace(str(root)).check_file("web/big.ts")
        assert result.thresholds[FILE] == preset[FILE], how
        assert [v for v in result.violations if v.type == "size" and "file exceeds" in v.message], how


def test_a_preset_in_an_empty_directory_is_written_as_on_main(tmp_path):
    """Ruling 1 (H1): init --template strict and generate_rules(template="strict") where init finds no family keep the
    preset in the shared size, as main writes it; no range_percent where no block is written (ruling 2)"""
    root = tmp_path / "p"
    root.mkdir()
    generated = Headrace(str(root)).generate_rules(template="strict", proposals=False)
    assert generated["size"] == _preset("strict") and not _sizes(generated)
    _init(root, "--template", "strict")
    assert _rules(root)["size"] == _strict_main_s(root)["size"] and _all_sizes(root) == {}


def test_a_preset_s_limits_are_main_s_for_every_family_after_init(tmp_path):
    """Ruling 9 (M2): the acceptance grid runs a template: after init --template strict every file's limits are those
    of the same project under main's rules for the template (the preset in the shared size)"""
    for families in (("python", "go", "js"), ("go", "rust", "swift"), ("python", "jvm", "cpp")):
        name = "+".join(families)
        main = _project(tmp_path / f"main-{name}", families)
        _write(main, {".headrace/rules.yaml": yaml.safe_dump(_strict_main_s(main))})
        root = _project(tmp_path / f"init-{name}", families)
        _init(root, "--template", "strict")
        for rel in sorted(rel for _, rel, _ in SAMPLES.values() if (root / rel).exists()):
            assert (_limits_of(Headrace(str(root)).check_file(rel).thresholds)
                    | {"range_percent": None}) == (_limits_of(Headrace(str(main)).check_file(rel).thresholds)
                                                   | {"range_percent": None}), (name, rel)


def test_each_way_the_fallback_names_writes_the_limits(tmp_path):
    """Ruling 3 (M1): the sentence is true for every family it is said of: by hand for any family; init --force for
    the families init writes rules for (it writes their blocks again); each way run, the limits are written"""
    from headrace.config_size_block import FALLBACK_NOTE, WAYS
    assert "by hand" in WAYS and "keeps the family files it does not write" not in WAYS
    assert "headrace init --force writes again the blocks of the families init writes rules for" in WAYS
    root = _mixed(tmp_path)
    _init(root)
    text = _rules_text(root).replace("languages:\n", "languages:\n  js:\n    size:\n      max_file_lines: 123\n", 1)
    _write(root, {".headrace/rules.yaml": text})  # by hand, for a family init does not write
    assert Headrace(str(root)).check_file("x.js").thresholds[FILE] == 123
    rules = _rules(root)
    del rules["languages"]["python"]["size"]
    _write(root, {".headrace/rules.yaml": yaml.safe_dump(rules)})
    _init(root, "--force")  # init --force, for a family init writes rules for
    assert _sizes(_rules(root))["python"] == _built_in("python")
    assert FALLBACK_NOTE.endswith(WAYS)


def test_the_header_says_a_shared_limit_reaches_the_families_without_their_own():
    """Ruling 4 (M3): the size row of the header says what is true after init"""
    from headrace.cli_init_header import ROWS
    row_text = " ".join(ROWS["size"])
    assert "a limit for every family" not in row_text
    assert "a limit in this section reaches each family that writes none of its own" in row_text


def test_a_dropped_shared_soft_threshold_always_says_what_it_was_judged_against(tmp_path):
    """Ruling 5: a shared soft threshold dropped at load says which limit it was judged against and where it came
    from, also where main's limit alone decided: the built-in value of the project's family"""
    _write(tmp_path, {"go.mod": "module m\n\ngo 1.21\n", "m.go": "package m\n",
                      ".headrace/rules.yaml": f"language: go\nsize:\n  warn_file_lines: {size_default(FILE, 'go')}\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert code == 1 and (f"size.warn_file_lines should be a positive integer less than max_file_lines "
                          f"({size_default(FILE, 'go')}), ignored (judged against {size_default(FILE, 'go')} from "
                          "built-in defaults of go)") in out


def test_a_configuration_read_with_no_project_names_python_s_built_in_defaults(tmp_path, caplog):
    """REVISION 2's last item (ruling 7): a ConfigManager made without the project's languages judges against Python's
    built-in value and says so"""
    from headrace.config import ConfigManager
    above = size_default(FILE, "python") + 100
    _write(tmp_path, {".headrace/rules.yaml": f"size:\n  warn_file_lines: {above}\n"})
    manager = ConfigManager(str(tmp_path))
    assert "warn_file_lines" not in manager.config["size"]
    assert any(f"(judged against {size_default(FILE, 'python')} from built-in defaults of python)" in r.getMessage()
               for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_the_families_view_names_the_shared_value_a_family_s_own_value_shadows(tmp_path):
    """Ruling 6 (REVISION 5): rules check --families names, on the line of a key the family writes itself, the shared
    value that does not reach the family and the family's value that governs"""
    root = _mixed(tmp_path)
    _init(root)
    _write(root, {".headrace/rules.yaml": _rules_text(root).replace("  range_percent: 10\n",
                                                                     "  range_percent: 10\n  max_file_lines: 400\n")})
    code, out = cli(root, "rules", "check", ".", "--families")
    own = size_default(FILE, "go")
    assert any(line.startswith(f"info: go: size.max_file_lines = {own} (.headrace/rules.go.yaml; the family's own value "
                               "governs; the shared value 400 from .headrace/rules.yaml does not reach its files")
               for line in out.splitlines()), out


def test_only_the_project_languages_families_raise_the_judged_limit(tmp_path):
    """Ruling 8: a family read but outside the project's languages does not raise the limit a shared soft threshold
    is judged against (this piece reports the two sets and does not unify them)"""
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n", "web/b.ts": "export {};\n",
                      ".headrace/rules.yaml": "size:\n  warn_file_lines: 1100\nlanguages:\n  js:\n    size:\n"
                                              "      max_file_lines: 1200\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert code == 1 and "judged against 1000 from built-in defaults of python)" in out


def test_the_judged_sets_line_names_a_family_in_the_first_set_only(tmp_path):
    """Ruling 10, the other form: a project language whose family has no file read"""
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n",
                      ".headrace/rules.yaml": "language: [python, go]\nsize:\n  warn_file_lines: 400\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert ("info: size.warn_file_lines is judged when the rules are read for the families of the project languages "
            "and warned for each family whose files are read; in the first set only: go") in out.splitlines(), out


def test_no_family_is_said_to_be_without_limits_where_the_shared_section_writes_one(tmp_path):
    """The view's which-case lines: where the shared size writes a limit, it reaches the families without their own,
    so no family read is said to be held to the built-in defaults (the reviewer's mutant d)"""
    root = _mixed(tmp_path)
    _init(root)
    code, out = cli(root, "rules", "check", ".")
    assert "the family js = JavaScript + TypeScript is read but has no size limits written" in out
    _write(root, {".headrace/rules.yaml": _rules_text(root).replace("  range_percent: 10\n",
                                                                     "  range_percent: 10\n  max_file_lines: 400\n")})
    code, out = cli(root, "rules", "check", ".")
    assert "is read but has no size limits written" not in out and "no language family has size limits" not in out


# ---------- the designer's later third version (2026-12-14), through the lead ----------

def test_source_is_not_the_source_of_any_one_value_and_the_two_cases_without_sources(tmp_path):
    """Section 3, part 1: the documented reading where sources is absent: source names the rules file the run read and is no value's
    source; where a value comes from another level, sources or override names it. The two cases: a file that only
    meets an entry of size.overrides (override, no sources), and max_class_methods written for go (no effect for the
    family's files, so no sources)"""
    api = (Path(__file__).parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("`source` names the rules file the run read and is not the source of any one value; where a value comes "
            "from another level, `sources` or `override` names it") in api
    assert "that has an effect for the family's files" in api
    assert "their absence means that `source` applies to every value" not in api
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n", "gomod/go.mod": "module m\n",
                      "gomod/m.go": "package m\n",
                      ".headrace/rules.yaml": "language: [python, go]\nsize:\n  overrides:\n  - pattern: 'a.py'\n"
                                              "    max_file_lines: 40\nlanguages:\n  go:\n    size:\n"
                                              "      max_class_methods: 7\n"})
    entry = Headrace(str(tmp_path)).check_file("a.py").thresholds
    assert entry["override"] == "a.py" and entry[FILE] == 40 and "sources" not in entry
    go = Headrace(str(tmp_path)).check_file("gomod/m.go").thresholds
    assert "sources" not in go and go["source"] == ".headrace/rules.yaml"


def test_a_shared_value_equal_to_the_family_s_own_is_not_called_shadowed(tmp_path):
    """Section 3, part 2: after a preset the same value stands in the shared size and in each block; the view says so instead of a
    line that implies a difference (plain rules check and --families)"""
    root = _mixed(tmp_path)
    _init(root, "--template", "strict")
    code, out = cli(root, "rules", "check", ".")
    assert "does not reach its files" not in out
    preset = _preset("strict")
    assert (f"info: size.max_file_lines of the family go: its own value {preset[FILE]} is also the shared value"
            in out.splitlines()), out
    code, out = cli(root, "rules", "check", ".", "--families")
    assert any(line.startswith(f"info: go: size.max_file_lines = {preset[FILE]} (.headrace/rules.go.yaml; the family's "
                               "own value governs; the shared value is the same") for line in out.splitlines()), out


def test_rules_check_says_the_fallback_after_a_save_drops_the_comments(tmp_path):
    """Section 3, part 3: a one-family project's comments are gone after one rule-UI save; rules check still says the fallback
    sentence, and --families each family's methods-per-class state"""
    from headrace.config_size_block import FALLBACK
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n"})
    _init(tmp_path)
    ui = RuleUI(str(tmp_path))
    assert ui.save_config(ui.load_config())
    assert "#" not in _rules_text(tmp_path)
    code, out = cli(tmp_path, "rules", "check", ".")
    assert f"info: {FALLBACK[0].upper()}{FALLBACK[1:]}" in out.splitlines(), out
    code, out = cli(tmp_path, "rules", "check", ".", "--families")
    assert f"info: python: size.max_class_methods = {size_default(CLASS, 'python')}" in out


def test_no_language_detected_is_said_by_init_generate_rules_and_rules_check_after_a_save(tmp_path):
    """Section 3, part 4: where init found no language, init's output, generate_rules' notes (the value the writer returns) and
    rules check say it, also after a save that rewrote the file"""
    from headrace.config_lint_families import NO_LANGUAGE_LINE
    from headrace.config_size_block import NO_LANGUAGE_NOTE
    root = tmp_path / "p"
    root.mkdir()
    assert any(NO_LANGUAGE_NOTE in note for note in Headrace(str(root)).generate_rules(proposals=False)["notes"])
    assert f"note: {NO_LANGUAGE_NOTE}" in _init(root).splitlines()
    ui = RuleUI(str(root))
    assert ui.save_config(ui.load_config())
    code, out = cli(root, "rules", "check", ".")
    assert code == 0 and f"info: {NO_LANGUAGE_LINE}" in out.splitlines(), out
    assert "no language was detected" in NO_LANGUAGE_LINE and "built-in defaults" in NO_LANGUAGE_LINE


def test_the_change_notes_say_the_judge_s_pinning_is_one_directional_and_the_largest_value_s_scope():
    """The later third version, sections 1, 2 (part 1) and 2 (part 3): the one-directional sentence, new info findings without a verdict change, the
    looser cells as a correction; "the largest built-in value" always among the project languages' families"""
    root = Path(__file__).parents[1]
    notes = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ("a shared soft threshold is judged against the built-in values unless a family writes a higher limit of its "
            "own; a lower written limit does not lower the judgement") in notes
    assert "may see new info-level findings" in notes and "no verdict changes" in notes
    assert "a correction: main rejected a valid configuration" in notes
    for path in (root / "CONFIG.md", root / "docs" / "CHANGELOG.md", root / "docs" / "API.md"):
        text = path.read_text(encoding="utf-8")
        assert "largest built-in value of the families" not in text, path


def test_no_language_note_where_a_preset_is_written_in_an_empty_directory(tmp_path):
    """The note of no language's limits written is not said where a preset's limits are written in the shared size
    (an empty directory with init --template strict), by init or generate_rules"""
    from headrace.config_size_block import FALLBACK_NOTE, NO_LANGUAGE_NOTE
    root = tmp_path / "p"
    root.mkdir()
    assert NO_LANGUAGE_NOTE not in Headrace(str(root)).generate_rules(template="strict", proposals=False)["notes"]
    out = _init(root, "--template", "strict").splitlines()
    assert f"note: {NO_LANGUAGE_NOTE}" not in out and f"note: {FALLBACK_NOTE}" in out


# ---------- the lead's rulings after the second independent look (2026-12-14) ----------

def test_the_fallback_sentence_is_true_under_a_preset(tmp_path):
    """Ruling 1 (its M1): after init --template strict the shared size holds the preset, which reaches a language
    without its own limits; the note, the comment above languages (also in an empty directory) and the header say
    so, from one wording: a shared limit, else the built-in default"""
    from headrace.config_size_block import FALLBACK
    assert "takes the limits the shared size section writes, else the built-in defaults" in FALLBACK
    for name, root in (("mixed", _mixed(tmp_path / "m")), ("empty", tmp_path / "e")):
        root.mkdir(exist_ok=True)
        out = _init(root, "--template", "strict")
        text = " ".join(line.lstrip("#").strip() for line in _rules_text(root).splitlines())
        assert FALLBACK in out and FALLBACK in text, name
        assert "is held to the built-in defaults" not in text.replace(
            "else the built-in defaults", ""), name
    result = Headrace(str(tmp_path / "m")).check_file("x.js")
    assert result.thresholds[FILE] == _preset("strict")[FILE]  # the sentence's claim, checked


def test_a_preset_over_a_hand_written_family_limit_says_it_replaces_the_project_s_own_value(tmp_path, capsys):
    """Ruling 2 (its M2): a preset replaces a family limit a project wrote by hand (the designer's choice: overwrite in
    place); the summary says so for exactly those values; the documents say it as a change for existing projects"""
    _write(tmp_path, {"go.mod": "module m\n\ngo 1.21\n", "m.go": "package m\n",
                      ".headrace/rules.yaml": "language: go\nlanguages:\n  go:\n    size:\n      max_file_lines: 200\n"})
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("relaxed")
    text = _logged(capsys)[0]
    relaxed = _preset("relaxed")
    assert (f"go: max_file_lines 200 -> {relaxed[FILE]} (the value written for this family replaced; built-in "
            f"{size_default(FILE, 'go')})") in text, text
    assert (f"max_function_lines {size_default(FUNCTION, 'go')} -> {relaxed[FUNCTION]} (built-in "
            f"{size_default(FUNCTION, 'go')})") in text  # the built-in value, not the project's own: plain words
    assert Headrace(str(tmp_path)).check_file("m.go").thresholds[FILE] == relaxed[FILE]
    root = Path(__file__).parents[1]
    for path in (root / "CONFIG.md", root / "docs" / "CHANGELOG.md"):
        text = path.read_text(encoding="utf-8")
        assert "replaces a value written for a family" in text and "by hand" not in text.split(
            "replaces a value written for a family")[1][:200], path


def test_no_language_detected_is_not_said_where_the_scope_leaves_files_out(tmp_path):
    """Ruling 3 (its M3): a Python file outside the scope is a source file the project holds; the line is not said"""
    from headrace.config_lint_families import NO_LANGUAGE_LINE
    _write(tmp_path, {"a.py": "x = 1\n", ".headrace/rules.yaml": "scope:\n  - 'nothing/**'\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert NO_LANGUAGE_LINE not in out


def test_generate_rules_says_no_language_only_where_its_answer_holds_no_size_limit(tmp_path):
    """Ruling 3: no note of no language's limits where the answer holds a shared limit or a family's limit"""
    from headrace.config_size_block import NO_LANGUAGE_NOTE
    _write(tmp_path, {".headrace/rules.yaml": "size:\n  max_file_lines: 400\nlanguages:\n  go:\n    size:\n"
                                              "      max_file_lines: 777\n"})
    answer = Headrace(str(tmp_path)).generate_rules(proposals=False)
    assert answer["size"].get("max_file_lines") == 400
    assert NO_LANGUAGE_NOTE not in answer["notes"]


def test_the_families_view_after_a_preset_names_the_built_in_value_without_saying_it_moved(tmp_path):
    """The second look's L1: beside a written value that differs from the family's built-in one, the view names the
    built-in value; it does not say the table moved"""
    root = _mixed(tmp_path)
    _init(root, "--template", "strict")
    code, out = cli(root, "rules", "check", ".", "--families")
    assert "the built-in value is now" not in out
    assert f"the family's built-in value is {size_default(FILE, 'go')}" in out


# ---------- the lead's follow-up after the third look (2026-12-14) ----------

def test_generate_rules_says_no_source_file_was_found_only_where_none_was(tmp_path):
    """The third look's M1: a Python project whose family file is a source of its rules (naming only) holds a.py; the
    answer holds no size limit (Python's block is left out beside its family file), but a source file was found, so
    the note of no source file is not said"""
    from headrace.config_size_block import NO_LANGUAGE_NOTE
    _write(tmp_path, {"pyproject.toml": "[project]\nname = \"x\"\n", "a.py": "x = 1\n",
                      ".headrace/rules.python.yaml": "naming:\n  functions: snake_case\n"})
    answer = Headrace(str(tmp_path)).generate_rules(proposals=False)
    assert NO_LANGUAGE_NOTE not in answer["notes"], answer["notes"]


def test_a_preset_says_the_class_check_s_state_truly_and_marks_a_written_value_of_the_six(tmp_path, capsys):
    """The third look's M2: a written max_class_methods of a family whose check is off by default is the project's
    own value; a preset replaces it and says so, and that the check was on at that value and stays on; where none was
    written, that the check was off and is switched on"""
    root = _mixed(tmp_path)
    _init(root)
    text = _rules_text(root).replace("languages:\n", "languages:\n  js:\n    size:\n      max_class_methods: 25\n", 1)
    _write(root, {".headrace/rules.yaml": text})
    capsys.readouterr()
    assert RuleUI(str(root)).apply_template("strict")
    line = _logged(capsys)[0]
    strict = _preset("strict")[CLASS]
    assert (f"max_class_methods 25 -> {strict} (the value written for this family replaced; off by default, the check was on "
            f"at 25 and stays on)") in line, line
    from headrace.config_size_block import preset_summary
    said = preset_summary("strict", [("cpp", CLASS, None, strict)])
    assert f"max_class_methods not set -> {strict} (off by default; the check was off and is switched on)" in said


def test_the_documents_say_the_mark_s_scope_and_show_the_comment_init_writes():
    """The third look's lows: CONFIG.md's example shows the comment line init writes now; the CHANGELOG says the mark
    covers a value of the project's own that differs from the built-in value"""
    from headrace.config_size_block import BLOCK_COMMENT
    root = Path(__file__).parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    assert "# A language with nothing written here and no rules file of its own is held to the built-in" not in config
    assert BLOCK_COMMENT.strip() in config
    notes = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "a value of the project's own" not in notes and "the value written for this family replaced" in notes


# ---------- the designer's answer of the evening of 2026-12-14, through the lead ----------

def test_a_preset_s_summary_says_it_can_make_a_project_stricter_and_how_to_keep_a_value(tmp_path, capsys):
    """B7: a preset replaces written family values, which can make a project stricter as well as looser; the printed
    summary and the change notes say so, and how a project keeps its own value (write it again after the preset)"""
    _write(tmp_path, {"go.mod": "module m\n\ngo 1.21\n", "m.go": "package m\n",
                      ".headrace/rules.yaml": "language: go\nlanguages:\n  go:\n    size:\n      max_file_lines: 800\n"})
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("strict")
    line = _logged(capsys)[0]
    from headrace.config_size_block import PRESET_REPLACES
    assert PRESET_REPLACES in line
    assert "stricter as well as looser" in PRESET_REPLACES and "write it again after the preset" in PRESET_REPLACES
    notes = (Path(__file__).parents[1] / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "can make a project stricter as well as looser" in notes and "write it again after the preset" in notes


@pytest.mark.parametrize("written", (False, True))
def test_a_project_whose_source_files_are_all_out_of_scope_is_said_so(tmp_path, written):
    """B8: every source file outside the scope: rules check says so in a line of its own, at the level of the no
    language line (info), true to whether size limits are written"""
    from headrace.config_lint_families import NO_LANGUAGE_LINE, OUT_OF_SCOPE_LINES
    rules = "scope:\n  - 'nothing/**'\n" + ("languages:\n  python:\n    size:\n      max_file_lines: 900\n"
                                              if written else "")
    _write(tmp_path, {"a.py": "x = 1\n", ".headrace/rules.yaml": rules})
    code, out = cli(tmp_path, "rules", "check", ".")
    lines = out.splitlines()
    assert f"info: {OUT_OF_SCOPE_LINES[written]}" in lines, out
    assert NO_LANGUAGE_LINE not in out
    assert ("built-in defaults" in OUT_OF_SCOPE_LINES[False]) and ("written" in OUT_OF_SCOPE_LINES[True])


# ---------- the designer's closing question, through the lead ----------

@pytest.mark.parametrize("family", ("go", "rust", "r"))
@pytest.mark.parametrize("place", ("languages", "family file"))
@pytest.mark.parametrize("action", ("strict", "relaxed", "reset"))
def test_a_preset_leaves_a_written_class_value_of_a_family_without_the_check_and_says_so(tmp_path, capsys, family,
                                                                                          place, action):
    """Go, rust and r have no methods-per-class check: a preset leaves a max_class_methods written for them as it is
    (it is not read), and the summary says that the family has no such check and that the written key is left; it
    never says the check is switched on or stays on"""
    name, rel = SAMPLES[family][0], SAMPLES[family][1]
    size = "size:\n  max_file_lines: 333\n  max_class_methods: 7\n"
    files = {SAMPLES[family][1]: SAMPLES[family][2], MARKERS[family][0]: MARKERS[family][1]}
    if place == "languages":
        files[".headrace/rules.yaml"] = (f"language: {name}\nlanguages:\n  {family}:\n"
                                         + "".join(f"    {line}\n" for line in size.splitlines()))
    else:
        files[".headrace/rules.yaml"] = f"language: {name}\n"
        files[f".headrace/rules.{family}.yaml"] = size
    _write(tmp_path, files)
    code, out = cli(tmp_path, "rules", "check", ".")  # the pointer below must stay true: rules check reports the key
    assert f"size.max_class_methods has no effect for the files of the family {family}" in out, out
    capsys.readouterr()
    ui = RuleUI(str(tmp_path))
    assert ui.reset_config() if action == "reset" else ui.apply_template(action)
    line = _logged(capsys)[0]
    part = line.split(f"{family}: ", 1)[1].split("; the shared size section", 1)[0]
    assert (f"max_class_methods 7 left as written ({family} has no methods-per-class check: the key is not read; "
            "rules check reports it as having no effect)" in part), part
    assert "switched on" not in part and "stays on" not in part
    written = _rules(tmp_path) if place == "languages" else _rules(tmp_path, f"rules.{family}.yaml")
    size_written = written["languages"][family]["size"] if place == "languages" else written["size"]
    assert size_written[CLASS] == 7
    assert rel  # the family's file is there: the family is the project's


# ---------- the fourth look, through the lead: the summary's "before" from the resolver the check uses ----------

_STATE_OF = {"python": "on", "cpp": "off", "go": "none"}


def _summary_case(root, family, key, place):
    """A one-family project whose family block (in rules.yaml, or its family file for place "file") always holds
    max_function_lines 66, and the value 7 (class) or 333 (file) of key written nowhere, in the shared size, in the
    block, or in the family file"""
    name = SAMPLES[family][0]
    value = 7 if key == CLASS else 333
    block = {"max_function_lines": 66, **({key: value} if place in ("block", "file") else {})}
    shared = {key: value} if place == "shared" else {}
    rules = {"language": name, **({"size": shared} if shared else {})}
    files = {SAMPLES[family][1]: SAMPLES[family][2], MARKERS[family][0]: MARKERS[family][1]}
    if place == "file":
        files[f".headrace/rules.{family}.yaml"] = yaml.safe_dump({"size": block})
    else:
        rules["languages"] = {family: {"size": block}}
    files[".headrace/rules.yaml"] = yaml.safe_dump(rules)
    _write(root, files)
    return SAMPLES[family][1]


def _expected_clause(family, key, place, before, after):
    """The clause the summary must print for key of family, from the value in effect before and after the preset
    (the resolver the check uses) and where the value stood before (the case's construction)"""
    state = _STATE_OF[family] if key == CLASS else "on"
    if state == "none":
        return (f"{key} 7 left as written ({family} has no methods-per-class check: the key is not read; rules check "
                "reports it as having no effect)"
                if place in ("block", "file") else f"{key} not written ({family} has no methods-per-class check)")
    if before is None:
        return f"{key} not set -> {after} (off by default; the check was off and is switched on)"
    if before == after:
        return f"{key} already {after}"
    origin = {"block": "the value written for this family replaced", "file": "the value written for this family replaced",
              "shared": "from the shared size section", "nowhere": None}[place]
    built_in = size_default(key, family)
    tail = (f"off by default, the check was on at {before} and stays on" if built_in is None
            else f"built-in {built_in}")
    return f"{key} {before} -> {after} ({origin + '; ' if origin else ''}{tail})"


@pytest.mark.parametrize("family", ("python", "cpp", "go"))
@pytest.mark.parametrize("key", (CLASS, FILE))
@pytest.mark.parametrize("place", ("nowhere", "shared", "block", "file"))
def test_each_clause_of_a_preset_s_summary_says_what_the_resolver_says_before_and_after(tmp_path, capsys, family,
                                                                                          key, place):
    """The lead's ruling after the fourth look: every clause of the summary follows from the value in effect for the
    family before and after the preset (the thresholds the check reports) and where the value stood; a fifth corner
    cannot hide in a table of (family state) x (where the value stood) x (key)"""
    if key == FILE and family != "python":
        pytest.skip("the file limit has one state for every family; python stands for it")
    rel = _summary_case(tmp_path, family, key, place)
    before = Headrace(str(tmp_path)).check_file(rel).thresholds.get(key)
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("strict")
    after = Headrace(str(tmp_path)).check_file(rel).thresholds.get(key)
    line = _logged(capsys)[0]
    part = line.split(f"{family}: ", 1)[1].split("; the shared size section", 1)[0]
    expected = _expected_clause(family, key, place, before, after if _STATE_OF[family] != "none" or key != CLASS
                                else None)
    assert expected in part, (expected, part, before, after)
    from headrace.config_size_block import PRESET_REPLACES  # said exactly where a written value was replaced
    assert (PRESET_REPLACES in line) == ("the value written for this family replaced" in part)


def test_a_shared_class_value_before_a_preset_is_named_as_such(tmp_path, capsys):
    """The fourth look's M1: a shared max_class_methods 25 reaches C# (its check on at 25) before strict; the summary
    says the check was on at 25 from the shared size section and stays on at 15, not that it was off"""
    rel = _summary_case(tmp_path, "csharp", CLASS, "shared")
    assert Headrace(str(tmp_path)).check_file(rel).thresholds[CLASS] == 7
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("strict")
    part = _logged(capsys)[0].split("csharp: ", 1)[1]
    assert "the check was off" not in part.split("; the shared size section", 1)[0]
    assert (f"max_class_methods 7 -> {_preset('strict')[CLASS]} (from the shared size section; off by default, the check "
            "was on at 7 and stays on)") in part


def test_a_value_already_the_preset_s_is_not_called_replaced(tmp_path, capsys):
    """The fourth look's L1: php's written 15 under strict (15): already 15, nothing replaced, no stricter sentence"""
    _summary_case(tmp_path, "php", CLASS, "block")
    text = _rules_text(tmp_path).replace("max_class_methods: 7", f"max_class_methods: {_preset('strict')[CLASS]}")
    _write(tmp_path, {".headrace/rules.yaml": text})
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("strict")
    line = _logged(capsys)[0]
    assert f"max_class_methods already {_preset('strict')[CLASS]}" in line
    php = line.split("php: ", 1)[1].split("; the shared size section", 1)[0]
    assert "max_class_methods" in php and "replaced" not in php.split("max_class_methods", 1)[1].split(",", 1)[0]
    from headrace.config_size_block import preset_summary
    alone = preset_summary("strict", [("php", CLASS, 15, 15)], effect={("php", CLASS): (15, "own")})
    assert "already 15" in alone and "stricter as well as looser" not in alone  # no stricter sentence for it


def test_the_out_of_scope_line_counts_a_limit_written_in_an_overrides_entry(tmp_path):
    """The fourth look's L2: limits written only in a size.overrides entry, every source file outside the scope: the
    line says limits are written (one function answers it for every line that asks)"""
    from headrace.config_lint_families import OUT_OF_SCOPE_LINES
    _write(tmp_path, {"src/a.py": "x = 1\n", ".headrace/rules.yaml": "scope:\n  - 'nothing/**'\nsize:\n  overrides:\n"
                                                                    "  - pattern: 'src/**'\n    max_file_lines: 2\n"})
    code, out = cli(tmp_path, "rules", "check", ".")
    assert f"info: {OUT_OF_SCOPE_LINES[True]}" in out.splitlines(), out


# ---------- the fifth look's lows, through the lead (defrag-f): a value written but not valid; overrides entries ----------

_NOT_VALID = ("abc", 0, None, "400")
# A wrong value of a limit refuses the file that holds it, which is in force nowhere (design K1, line A1; the designer's
# letter 11 (b) of 2026-12-22): where a family's methods-per-class check is off by default, it stays off; the words
# of S5 (a wrong value switched the check on at Python's built-in value, the lead's ruling L3 on the look at defrag/f)
# are gone with it
NOT_IN_USE = "not valid, so not in use"


def _as_written(value):
    """A value as the rules file shows it: a string in quotes, as written (the look at defrag/f, L2), null bare"""
    return "null" if value is None else f"'{value}'" if isinstance(value, str) else str(value)


def _not_valid_case(root, family, key, place, value):
    """A one-family project whose family block (in rules.yaml, or its family file for place "file") always holds a valid
    value of another limit, and value of key written in the shared size section, in the block, or in the family file"""
    other = FUNCTION if key != FUNCTION else FILE
    block = {other: 66 if other == FUNCTION else 444, **({key: value} if place in ("block", "file") else {})}
    rules = {"language": SAMPLES[family][0], **({"size": {key: value}} if place == "shared" else {})}
    files = {SAMPLES[family][1]: SAMPLES[family][2], MARKERS[family][0]: MARKERS[family][1]}
    if place == "file":
        files[f".headrace/rules.{family}.yaml"] = yaml.safe_dump({"size": block})
    else:
        rules["languages"] = {family: {"size": block}}
    files[".headrace/rules.yaml"] = yaml.safe_dump(rules)
    _write(root, files)
    return SAMPLES[family][1]


@pytest.mark.parametrize("family", ("python", "cpp", "go"))
@pytest.mark.parametrize("key", LIMITS)
@pytest.mark.parametrize("place", ("shared", "block", "file"))
@pytest.mark.parametrize("value", _NOT_VALID)
def test_a_value_written_but_not_valid_is_named_and_before_is_the_value_the_check_held(tmp_path, capsys, family, key,
                                                                                        place, value):
    """The fifth look's L1: where the value written for a limit is not valid, the check holds the level below it (the
    shared value, the built-in one, or for a check off by default the value a wrong one falls back to); the summary's
    "before" is the value the check itself held (its thresholds, asked of the check before and after), and the clause
    says what was written and that it was not in use; the shared section's part says the same of a value written there.
    With the grid of valid values above, every family state (on, off by default, none) is held for valid and invalid
    written values"""
    if family == "go" and key == CLASS:
        pytest.skip("go has no methods-per-class check: a written key is left as written (the closing question's test)")
    rel = _not_valid_case(tmp_path, family, key, place, value)
    before = Headrace(str(tmp_path)).check_file(rel).thresholds.get(key)
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("strict")
    after = Headrace(str(tmp_path)).check_file(rel).thresholds.get(key)
    line = _logged(capsys)[0]
    part = line.split(f"{family}: ", 1)[1].split("; the shared size section", 1)[0]
    clauses = re.split(", (?=(?:" + "|".join(LIMITS) + ") )", part)
    clause = next(item for item in clauses if item.startswith(f"{key} "))
    assert after == _preset("strict")[key]
    built_in = size_default(key, family)
    assert before == built_in  # the file that holds the wrong value is refused: the built-in state, off included
    written = (f"the value written for this family, {_as_written(value)}, was not valid, so not in use, and is "
               "replaced; " if place in ("block", "file") else "")
    if before is None:  # a check off by default stays off under a refused file (letter 11 (b))
        expected = f"{key} not set -> {after} ({written}off by default; the check was off and is switched on)"
    else:
        expected = (f"{key} already {after}" + (f" ({written[:-2]})" if written else "") if before == after
                    else f"{key} {before} -> {after} ({written}built-in {built_in})")
    assert clause == expected, (clause, expected, line)
    shared = line.split("; the shared size section: ", 1)[1]
    if place == "shared":
        assert f"{key} {_as_written(value)} ({NOT_IN_USE}) -> {after}" in shared, shared
    else:
        assert "not valid" not in shared, shared


@pytest.mark.parametrize("where", ("size.overrides", "overrides"))
def test_a_preset_says_the_files_an_overrides_entry_matches_keep_that_entry_s_value(tmp_path, capsys, where):
    """The fifth look's L2: an overrides entry (of size.overrides or of the top-level list) that writes a limit keeps
    its files at its own value through a preset; the summary says so in one clause naming the entries' patterns, and
    names no entry that writes no limit of the preset (a soft threshold only; an entry whose limit is not valid, which
    was here, makes the rules file one that cannot be loaded: design K1, line A1)"""
    entries = [{"pattern": "svc/**", FILE: 50}, {"pattern": "docs/**", "warn_file_lines": 10}]
    rules = {"language": "go", "languages": {"go": {"size": {FILE: 800}}}}
    if where == "overrides":
        rules["overrides"] = entries
    else:
        rules["size"] = {"overrides": entries}
    _write(tmp_path, {"go.mod": "module m\n\ngo 1.21\n", "m.go": "package m\n", "svc/s.go": "package svc\n",
                      ".headrace/rules.yaml": yaml.safe_dump(rules)})
    held = Headrace(str(tmp_path)).check_file("svc/s.go").thresholds[FILE]
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("relaxed")
    line = _logged(capsys)[0]
    assert Headrace(str(tmp_path)).check_file("svc/s.go").thresholds[FILE] == held == 50  # the clause's claim
    assert Headrace(str(tmp_path)).check_file("m.go").thresholds[FILE] == _preset("relaxed")[FILE]
    assert (f"the files an overrides entry matches keep that entry's value, which the preset does not change: "
            f"{where} 'svc/**' (max_file_lines)") in line, line
    assert "docs/**" not in line
    root = Path(__file__).parents[1]
    for path in (root / "CONFIG.md", root / "docs" / "CHANGELOG.md"):  # the documents say both lows' words
        text = path.read_text(encoding="utf-8")
        assert "that is not valid, which the check does not use, as written and not in use" in text, path
        assert "whose files keep the entry's value" in text, path
        # L3's words are gone with S5: a wrong value refuses its file (the designer's letter 11 (b) of 2026-12-22)
        assert "switches the check on at Python's built-in value" not in text, path
        assert "such a value refuses the file that holds it, which is in force nowhere" in text, path
        assert "that writes one of the preset's limits and in fact keeps a file of the project" in text, path  # L1


def test_a_preset_names_only_the_entries_that_in_fact_keep_a_file_at_their_value(tmp_path, capsys):
    """The look at defrag/f, L1 (the lead's ruling: list what in fact keeps a file at its own limit, by the check's own
    resolution of a path): the first entry that matches a file takes its size group, so a later entry for the same
    files keeps none of them, and an entry that matches no file of the project keeps none either; neither is named"""
    rules = {"language": "go", "languages": {"go": {"size": {FILE: 800}}}, "overrides": [
        {"pattern": "svc/**", FUNCTION: 40}, {"pattern": "svc/**", FILE: 60}, {"pattern": "src/**", FILE: 70, FUNCTION: 20},
        {"pattern": "nothing/**", FILE: 90}]}
    _write(tmp_path, {"go.mod": "module m\n\ngo 1.21\n", "svc/s.go": "package svc\n", "src/a.go": "package src\n",
                      ".headrace/rules.yaml": yaml.safe_dump(rules)})
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("strict")
    line = _logged(capsys)[0]
    assert ("the files an overrides entry matches keep that entry's value, which the preset does not change: "
            "overrides 'svc/**' (max_function_lines), overrides 'src/**' (max_file_lines, max_function_lines)"
            + ";") in line + ";", line
    assert "nothing/**" not in line
    after = Headrace(str(tmp_path)).check_file("svc/s.go").thresholds  # the second entry's 60 holds for no file
    assert (after[FILE], after[FUNCTION]) == (_preset("strict")[FILE], 40)


def test_a_preset_says_nothing_of_overrides_entries_where_none_writes_a_limit(tmp_path, capsys):
    """The fifth look's L2: no entry, no clause"""
    _write(tmp_path, {"go.mod": "module m\n\ngo 1.21\n", "m.go": "package m\n",
                      ".headrace/rules.yaml": "language: go\nlanguages:\n  go:\n    size:\n      max_file_lines: 800\n"})
    capsys.readouterr()
    assert RuleUI(str(tmp_path)).apply_template("relaxed")
    assert "overrides entry" not in _logged(capsys)[0]
