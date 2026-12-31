"""The YAML the package loads is refused when its aliases expand it past a bound (repair line R-E, design
design-repair-re-20261212.md, its section on one YAML loader, ruling 1): what the aliases expand to may not be larger
than both the read cap of the file (1 MiB for a rules file) and the file's own written size, and an alias that leads
back into the node it names is refused. A file without aliases is never refused by this rule. The refusal takes the road
of a rules file that cannot be parsed: a rules_file error on every result, never a pass.

Each test builds small texts only: the expanded size is counted, never built."""
import importlib
import logging

import pytest

from headrace.config import ConfigManager
from headrace.config_loaded_files import PARSE, UNLOADABLE, state_of


def _module(name: str):
    try:
        return importlib.import_module(name)
    except ImportError:
        pytest.fail(f"no module {name}: the one bounded YAML loader does not exist")


def _rules(tmp_path, text: str):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    path = tmp_path / ".headrace" / "rules.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def _alias_product(layers: int, allowances: int) -> str:
    """A rules file of one shared allowances list given to many layers: small written, large expanded"""
    lines = ["big: &big"] + [f"  - {{from: src/module_{i:05d}.py, to: L, reason: shared reason}}"
                             for i in range(allowances)]
    lines += ["layers:", "  - &L {name: L, pattern: src/**, allowed_dependencies: *big}"]
    lines += ["  - *L"] * (layers - 1)
    return "\n".join(lines) + "\n"


# About 60 written characters an allowance: 1,000 allowances given to 30 layers expand to well over 1 MiB, from a
# file of about 60 KB (on main the normalizers then build 30,000 allowance dicts: small)
OVER = _alias_product(30, 1000)
UNDER = _alias_product(5, 3)


def test_aliases_that_expand_past_the_limit_make_the_rules_file_unloadable(tmp_path):
    assert len(OVER.encode()) < 100_000
    path = _rules(tmp_path, OVER)
    state = state_of(path, "yaml")
    assert state.state == UNLOADABLE, "a rules file whose aliases expand past 1 MiB was loaded"
    assert state.failure.step == PARSE
    assert "alias" in state.failure.reason and "1048576" in state.failure.reason, state.failure.reason
    manager = ConfigManager(str(tmp_path))
    manager.config  # noqa: B018 (the load)
    assert manager.loaded_from is None and manager.unreadable_from == str(path)
    assert "alias" in manager.unloaded_reason


def test_a_rules_file_whose_aliases_expand_past_the_limit_never_passes(tmp_path):
    from headrace import Headrace
    _rules(tmp_path, OVER)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("src/a.py")
    kinds = [violation.type for violation in result.violations]
    assert "rules_file" in kinds, kinds
    assert result.go_ahead is False


def test_a_recursive_alias_makes_the_rules_file_unloadable(tmp_path):
    path = _rules(tmp_path, "x-loop: &a [*a]\nlayers: []\n")
    state = state_of(path, "yaml")
    assert state.state == UNLOADABLE, "a rules file holding an alias inside itself was loaded"
    assert state.failure.step == PARSE and "alias" in state.failure.reason


def test_a_family_file_whose_aliases_expand_past_the_limit_cannot_be_loaded(tmp_path):
    from headrace.config_files import family_path
    rel = family_path("cpp")
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(OVER, encoding="utf-8")
    state = state_of(path, "yaml")
    assert state.state == UNLOADABLE and state.failure.step == PARSE


def test_shared_anchors_within_the_limit_load_as_written_out(tmp_path):
    path = _rules(tmp_path, UNDER)
    state = state_of(path, "yaml")
    assert state.failure is None
    assert [len(layer["allowed_dependencies"]) for layer in state.data["layers"]] == [3] * 5


def test_the_anchor_example_of_config_md_still_loads(tmp_path):
    text = ("naming: &shared_naming\n  functions: snake_case\nlanguages:\n  cpp:\n    naming: *shared_naming\n")
    state = state_of(_rules(tmp_path, text), "yaml")
    assert state.failure is None and state.data["languages"]["cpp"]["naming"] == {"functions": "snake_case"}


def test_the_bound_is_the_larger_of_the_limit_and_the_written_size():
    """With the limit set small for the test: a file without aliases larger than the limit loads; one whose aliases
    make it larger than both the limit and its written size is refused; within the limit it loads"""
    yaml_reading = _module("headrace.yaml_reading")
    import yaml

    class Small(yaml_reading.BoundedSafeLoader):
        expansion_limit = 100

    plain = "items: [" + ", ".join(f"item{i}" for i in range(60)) + "]\n"
    try:
        loaded = yaml_reading.load_yaml(plain, Small)
    except yaml.YAMLError as error:
        pytest.fail(f"a document without aliases was refused: {error}")
    assert len(loaded["items"]) == 60
    aliased = "a: &a [" + ", ".join(["x"] * 10) + "]\nb: [*a, *a, *a, *a, *a, *a, *a, *a, *a, *a]\n"
    with pytest.raises(yaml.YAMLError) as refused:
        yaml_reading.load_yaml(aliased, Small)
    assert "alias" in str(refused.value)
    assert len(yaml_reading.load_yaml("a: &a [x, y]\nb: [*a, *a]\n", Small)["b"]) == 2



def test_the_keys_of_a_mapping_count_as_much_as_its_values():
    """A mapping with long keys and short values, given by an alias five times: its keys are repeated at every place
    the alias reaches, so they count toward the expansion as values do"""
    yaml_reading = _module("headrace.yaml_reading")
    import yaml

    class Small(yaml_reading.BoundedSafeLoader):
        expansion_limit = 100

    keyed = "a: &a {" + "k" * 30 + ": 1}\nb: [*a, *a, *a, *a, *a]\n"
    with pytest.raises(yaml.YAMLError) as refused:
        yaml_reading.load_yaml(keyed, Small)
    assert "alias" in str(refused.value)

def test_the_refusal_comes_before_anything_is_built(monkeypatch):
    yaml_reading = _module("headrace.yaml_reading")
    import yaml
    built = []
    original = yaml.constructor.SafeConstructor.construct_document
    monkeypatch.setattr(yaml.constructor.SafeConstructor, "construct_document",
                        lambda self, node: built.append(1) or original(self, node))
    with pytest.raises(yaml.YAMLError):
        yaml_reading.load_yaml(OVER, yaml_reading.BoundedSafeLoader)
    assert built == []


def test_the_rules_ui_refuses_a_rules_file_whose_aliases_nest_past_the_limit(tmp_path):
    """C06-3: six levels of ten aliases each (325 bytes) would make a page of tens of MB"""
    from headrace.rule_ui import RuleConfigError, RuleUI
    lines = ['l0: &l0 ["x","x","x","x","x","x","x","x","x","x"]']
    lines += [f"l{n}: &l{n} [" + ",".join([f"*l{n - 1}"] * 10) + "]" for n in range(1, 6)]
    _rules(tmp_path, "\n".join(lines) + "\nnaming:\n  functions: *l5\n")
    with pytest.raises(RuleConfigError):
        RuleUI(str(tmp_path)).load_config()


def _preset_project(tmp_path, family_text: str, rules_text: str = "languages:\n  python:\n    size: {max_file_lines: 700}\n"):
    """A project whose rules file writes a size block for Python and whose C++ family file holds family_text"""
    from headrace.config_files import family_path
    _rules(tmp_path, rules_text)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    family = tmp_path / family_path("cpp")
    family.write_text(family_text, encoding="utf-8")
    return family


def test_a_preset_does_not_read_or_rewrite_a_family_file_whose_aliases_expand_past_the_limit(tmp_path):
    """The preset that writes into each family's block (rule_ui._family_blocks, _preset_in_place) reads every family
    file with the one bounded loader: a family file whose aliases expand past 1 MiB is not taken as a block and is
    not rewritten (on main e92897a5 it was loaded whole and written back through the YAML writer)"""
    from headrace.rule_ui import RuleUI
    family = _preset_project(tmp_path, OVER + "size:\n  max_file_lines: 900\n")
    before = family.read_bytes()
    assert "cpp" not in RuleUI(str(tmp_path))._family_blocks(), "a family file over the bound was read as a block"
    assert RuleUI(str(tmp_path)).apply_template("strict") is True
    assert family.read_bytes() == before, "a family file whose aliases expand past the limit was rewritten"


def test_a_preset_on_a_rules_file_whose_aliases_expand_past_the_limit_changes_nothing(tmp_path):
    """The rules file itself over the bound: no block is read from it and the preset is refused, every file kept as it
    was (on main e92897a5 the preset loaded it and wrote it back)"""
    from headrace.rule_ui import RuleUI
    family = _preset_project(tmp_path, "size:\n  max_file_lines: 900\n",
                             rules_text=OVER + "languages:\n  python:\n    size: {max_file_lines: 700}\n")
    rules = tmp_path / ".headrace" / "rules.yaml"
    before = (rules.read_bytes(), family.read_bytes())
    assert RuleUI(str(tmp_path))._family_blocks() == {}
    assert RuleUI(str(tmp_path)).apply_template("strict") is False
    assert (rules.read_bytes(), family.read_bytes()) == before


def test_a_preset_within_the_limit_still_writes_each_block(tmp_path):
    """The bound refuses only what expands past it: a family file with shared anchors within the limit is a block,
    and the preset writes into it"""
    from headrace.rule_ui import RuleUI
    family = _preset_project(tmp_path, UNDER + "size:\n  max_file_lines: 900\n")
    assert "cpp" in RuleUI(str(tmp_path))._family_blocks()
    assert RuleUI(str(tmp_path)).apply_template("strict") is True
    assert "max_file_lines: 300" in family.read_text(encoding="utf-8")


def test_a_pnpm_workspace_file_whose_aliases_expand_is_not_used(tmp_path, caplog):
    from headrace import js_workspaces
    text = "x: &s " + "a" * 1000 + "\npackages: [" + ", ".join(["*s"] * 1100) + "]\n"
    (tmp_path / "pnpm-workspace.yaml").write_text(text, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        found = js_workspaces._mapping(str(tmp_path), "pnpm-workspace.yaml", js_workspaces._parse_yaml)
    assert found is None, "a pnpm-workspace.yaml whose aliases expand past 1 MiB was used"
    assert [record.getMessage() for record in caplog.records if "aliases" in record.getMessage()] == [
        "pnpm-workspace.yaml: its aliases, each replaced by what it names, give it more than 1048576 characters of "
        "content, the size limit of the file; its workspace packages are not used to resolve JS/TS imports"]


def test_the_refusal_says_what_happened_and_what_can_be_done(tmp_path):
    """M3 of the look of 2026-12-18 (the lead's ruling; ruling 1 of 2026-12-12: "a message that says what happened in
    plain words"; the words of its row, one form with the pnpm road: the lead's ruling (b) on M2 of the second look):
    the aliases, each replaced by what it names, give the file more than the limit of content; what
    can be done works (writing the parts out would pass the read cap): fewer uses of a large part, or a smaller part.
    The rule UI's road (the Python API) says it in the same words, never a class name"""
    from headrace.rule_ui import RuleConfigError, RuleUI
    path = _rules(tmp_path, OVER)
    reason = state_of(path, "yaml").failure.reason
    assert ("its aliases, each replaced by what it names, give it more than 1048576 characters of "
            "content, the size limit of the file: use the aliases of a large part fewer times, or make that part "
            "smaller") in reason, reason
    assert "written out" not in reason
    with pytest.raises(RuleConfigError) as refused:
        RuleUI(str(tmp_path)).load_config()
    assert str(refused.value).startswith(".headrace/rules.yaml cannot be loaded: its aliases, each replaced"), refused.value
    _rules(tmp_path, "x-loop: &a [*a]\nlayers: []\n")
    with pytest.raises(RuleConfigError) as endless:
        RuleUI(str(tmp_path)).load_config()
    assert str(endless.value) == (".headrace/rules.yaml cannot be loaded: an alias leads back into the part it names, "
                                  "so the file, each alias replaced by what it names, would never end: remove that "
                                  "alias"), endless.value
    assert "Error" not in str(endless.value)
