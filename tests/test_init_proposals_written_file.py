"""init's path proposals, test 12 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; its section 4, oracle points 1 and 8, and note 1.4 e): the rules file init writes with its proposals holds no
YAML anchor, no size.overrides and no test_coverage, validates against the schema of `headrace rules schema` (with
--schema, the copy beside it is the schema it validates against), rules_problems is empty, and `rules check` prints
nothing but its usual info lines and one per overrides entry. Over the trial t_go, a project of each family of the
generator with both proposals, and a project whose test files all lie in one test directory (a name glob would be
shadowed by the directory's entry: rule 4 of the cover). Each test names the mutant it kills."""
import json

import pytest
import yaml

from _size_block import without_rules_check_fallback  # the fallback sentence of rules check (design D)
from conformance.schema_subset import errors
from proposal_projects import BIG
from headrace.config import RulesYamlLoader
from headrace.config_lint import rules_problems
from headrace.config_schema import rules_schema
from proposal_projects import FAMILIES, make_project, write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import make_t_go, run

BOTH = ("own_big", "test_dir_big", "test_beside_big", "vendored_big")
# The info lines rules check prints whatever the proposals, before the lines of the overrides entries
USUAL_INFO = ("info: Headrace ", "info: rules file: ", "info: enforcement configuration: ",
              "info: the layer dependency check is off because no layers are configured",
              # without the tree-sitter extra (class-methods-check, NS4)
              "info: the tree-sitter extra is not installed: ")
# The one line per language of the seven the project declares or detects whose methods per class is off (the
# designer's 11f, 2026-12-08), pinned per project (the look's L2): init writes no max_class_methods
OFF = "info: methods per class: off by default for {} (set size.max_class_methods)"
OFF_LINES = {"cpp_both": [OFF.format("C++")], "csharp_both": [OFF.format("C#")], "js_both": [OFF.format("JavaScript")],
             "jvm_both": [OFF.format("Java")], "php_both": [OFF.format("PHP")], "swift_both": [OFF.format("Swift")]}


def _go_tests_in_one_directory(root):
    write(root, "go.mod", "module example.com/p\n\ngo 1.22\n")
    write(root, "pkg/store/store.go", "package store\n\nvar Store = 1\n")
    write(root, "test/e2e/big_test.go", "package e2e\n\n" + "".join(f"var V{i} = {i}\n" for i in range(BIG)))
    return root


PROJECTS = {"t_go": make_t_go, "go_tests_in_one_directory": _go_tests_in_one_directory,
            **{f"{family}_both": (lambda root, family=family: make_project(root, family, BOTH)) for family in FAMILIES}}


def _anchors(text: str) -> list:
    return [event for event in yaml.parse(text) if getattr(event, "anchor", None) or isinstance(event, yaml.AliasEvent)]


@pytest.mark.parametrize("name", sorted(PROJECTS))
def test_the_written_file_is_plain_valid_and_the_lint_has_nothing_to_say(name, tmp_path, monkeypatch, capsys):
    """Mutants: an entry object written twice (an anchor); the cover's rule 4 left out (a shadowed entry, which the
    lint names)"""
    root = PROJECTS[name](tmp_path / name)
    assert run(monkeypatch, capsys, "init", str(root))[0] == 0
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert _anchors(text) == []
    data = yaml.load(text, Loader=RulesYamlLoader)
    assert "test_coverage" not in data and "overrides" not in (data.get("size") or {})
    assert errors(rules_schema(), yaml.safe_load(text)) == []
    assert rules_problems(str(root)) == []
    code, out = run(monkeypatch, capsys, "rules", "check", str(root))
    lines = without_rules_check_fallback(out.splitlines())
    entries = [f"info: overrides '{entry['pattern']}' sets size: severity" for entry in data.get("overrides") or []]
    # and one info per family whose size limits init writes under languages (design D), in the order of the families
    from headrace.languages import FAMILY_NAMES, family_label
    entries += [f"info: family {family_label(family)}: rules from .headrace/rules.yaml: languages.{family}; the view: "
                "rules check --families" for family in FAMILY_NAMES if family in (data.get("languages") or {})]
    off = [line for line in lines if line.startswith(OFF.split("{}")[0])]
    assert off == OFF_LINES.get(name, []), off
    assert code == 0 and [line for line in lines if not line.startswith(USUAL_INFO) and line not in off] == entries, lines


def test_with_schema_the_copy_beside_the_file_is_the_schema_it_validates_against(tmp_path, monkeypatch, capsys):
    """Oracle point 8. Mutant: the proposals' entries written in a form the schema refuses"""
    root = make_t_go(tmp_path / "t_go")
    assert run(monkeypatch, capsys, "init", str(root), "--schema")[0] == 0
    copies = sorted(path for path in (root / ".headrace").iterdir() if path.suffix == ".json" and "schema" in path.name)
    assert copies, sorted(path.name for path in (root / ".headrace").iterdir())
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "overrides:" in text and "exemptions:" in text
    schema = json.loads(copies[0].read_text(encoding="utf-8"))
    assert schema == rules_schema()
    assert errors(schema, yaml.safe_load(text)) == []
