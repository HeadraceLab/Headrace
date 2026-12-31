"""S0 facts A-30 and A-35 (the designer's reply 6, S0 group 3): the view of headrace rules check --families names the
switch and severity of duplicate bodies (duplication.content.enabled and .severity, shared keys) for each family in the
form of every other key line, and names the layers in effect, their count and their names, whenever the view prints;
plain rules check is unchanged."""
import pytest

from headrace.cli_rules import lint_rules
from test_cli_init_families import GO, PYTHON, _write

REACH_ALL = "reach all: the shared value reaches every family"
LAYERS = ("layers:\n  - {name: app, pattern: 'app/**'}\n  - {name: svc, pattern: 'svc/**', "
          "forbidden_dependencies: [app]}\n")
FAMILY = ".headrace/rules.go.yaml"


def _messages(root, families=True) -> list:
    return [f["message"] for f in lint_rules(root, families=families)]


def _project(tmp_path, *files):
    return _write(tmp_path / "p", PYTHON, GO, *files)


def test_each_family_names_the_switch_and_severity_of_duplicate_bodies_at_their_defaults(tmp_path):
    view = _messages(_project(tmp_path, {".headrace/rules.yaml": "size: {max_file_lines: 400}\n"}))
    for family in ("python", "go"):
        assert f"{family}: duplication.content.enabled = true (built-in defaults; {REACH_ALL})" in view
        assert f"{family}: duplication.content.severity = info (built-in defaults; {REACH_ALL})" in view


def test_the_values_the_shared_rules_set_are_named_with_their_source(tmp_path):
    view = _messages(_project(tmp_path, {".headrace/rules.yaml": "duplication: {content: {enabled: false, "
                                                               "severity: warning}}\n"}))
    for family in ("python", "go"):
        assert f"{family}: duplication.content.enabled = false (.headrace/rules.yaml; {REACH_ALL})" in view
        assert f"{family}: duplication.content.severity = warning (.headrace/rules.yaml; {REACH_ALL})" in view
    assert any(line.startswith("family go: ") and "; duplication from .headrace/rules.yaml, built-in defaults;" in line
               for line in view)


@pytest.mark.parametrize("files,go,python", [
    ({FAMILY: "duplication: {enabled: false}\n"}, "true (built-in defaults", "true (built-in defaults"),
    ({".headrace/rules.yaml": "duplication: {enabled: false}\n"}, "false (.headrace/rules.yaml",
     "false (.headrace/rules.yaml"),
], ids=["family-switch", "shared-switch"])
def test_the_switch_not_set_follows_the_shared_duplicate_detection_switch(tmp_path, files, go, python):
    """duplication.content.enabled defaults to duplication.enabled (CONFIG.md section 5); the body check keeps the
    shared switch, a family's enabled concerns the duplicate names alone (ruling RW6, config_family._laid_over)"""
    view = _messages(_project(tmp_path, {".headrace/rules.yaml": "size: {max_file_lines: 400}\n"}, files))
    assert f"go: duplication.content.enabled = {go}; {REACH_ALL})" in view
    assert f"python: duplication.content.enabled = {python}; {REACH_ALL})" in view


def test_the_lines_of_duplicate_bodies_follow_the_other_keys_of_duplication(tmp_path):
    view = _messages(_project(tmp_path))
    keys = [line.split(" = ", 1)[0].split(": ", 1)[1] for line in view if line.startswith("go: duplication.")]
    assert keys == ["duplication.enabled", "duplication.severity", "duplication.skip_common_names",
                    "duplication.ignore", "duplication.content.enabled", "duplication.content.severity"]


@pytest.mark.parametrize("files,line", [
    ({}, "layers: 4 (views, services, repositories, models), from built-in defaults"),
    ({".headrace/rules.yaml": "size: {max_file_lines: 400}\n"}, "layers: 0, from .headrace/rules.yaml"),
    ({".headrace/rules.yaml": LAYERS}, "layers: 2 (app, svc), from .headrace/rules.yaml"),
    ({".headrace/rules.yaml": LAYERS, FAMILY: "size: {max_function_lines: 80}\n"},
     "layers: 2 (app, svc), from .headrace/rules.yaml"),
    ({".headrace/rules.yaml": "size: {max_file_lines: 400}\n", FAMILY: "size: {max_function_lines: 80}\n"},
     "layers: 0, from .headrace/rules.yaml"),
    ({".headrace/rules.yaml": "layers: 5\n"}, "layers: 4 (views, services, repositories, models), from built-in defaults"),
], ids=["no-rules-file", "no-layers", "layers", "layers-and-family-rules", "family-rules-no-layers",
    "layers-not-a-list"])
def test_the_view_names_the_layers_in_effect_whenever_it_prints(tmp_path, files, line):
    root = _project(tmp_path, files)
    asked = _messages(root)
    assert [message for message in asked if message.startswith("layers: ")] == [line]
    assert asked.index(line) == next(i for i, m in enumerate(asked) if m.startswith("primary family ")) + 1
    assert not any(message.startswith("layers: ") for message in _messages(root, families=False))


def test_plain_rules_check_names_no_key_of_duplicate_bodies(tmp_path):
    root = _project(tmp_path, {".headrace/rules.yaml": LAYERS, FAMILY: "size: {max_function_lines: 80}\n"})
    assert not any("duplication.content" in message for message in _messages(root, families=False))


def test_the_severity_not_written_is_the_built_in_one_whatever_duplication_severity_says(tmp_path):
    """Review L2: duplication.severity concerns the duplicate names; the body check's severity defaults to info"""
    view = _messages(_project(tmp_path, {".headrace/rules.yaml": "duplication: {enabled: false, severity: error}\n"}))
    for family in ("python", "go"):
        assert f"{family}: duplication.content.severity = info (built-in defaults; {REACH_ALL})" in view


def test_the_view_names_the_layers_of_a_project_without_source_files(tmp_path):
    """Review L3: the view prints, and names the layers, also when no family is read"""
    root = _write(tmp_path / "p", {"README.md": "# p\n",
                                   ".headrace/rules.yaml": "layers: [{name: app, pattern: 'app/**'}]\n"})
    assert "layers: 1 (app), from .headrace/rules.yaml" in _messages(root)
