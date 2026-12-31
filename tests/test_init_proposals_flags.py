"""init's path proposals, tests 9 and 11 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; ruling 7 of the design and the lead's ruling L5): `init --no-proposals` and `generate_rules(proposals=False)`
give today's file and answer; `init` removes the key proposals as it removes notes, and the rules file equals
generate_rules without its report keys. Each test names the mutant it kills."""
import json

import yaml

from headrace import Headrace
from headrace.config import RulesYamlLoader
from proposal_projects import make_project
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from headrace.tree_sitter_parser import TREE_SITTER_AVAILABLE
from test_init_proposals_trial import COUNTED, make_t_go, run
from test_init_proposals_unmarked import init_outputs

# languages is no report key: its size limits are written into the rules file (design D), and in this project of one
# family it holds nothing else
REPORT_KEYS = ("notes", "layer_inference", "proposals")


def test_init_without_proposals_writes_the_file_of_a_project_without_them(tmp_path, monkeypatch, capsys):
    """The trial with --no-proposals writes what init writes once its marked files have no finding (main's file).
    Mutant: --no-proposals not read"""
    t_go = make_t_go(tmp_path / "t_go")
    assert run(monkeypatch, capsys, "init", str(t_go), "--no-proposals")[0] == 0
    text = (t_go / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    rules = yaml.load(text, Loader=RulesYamlLoader)
    assert "exemptions" not in rules and "overrides" not in rules and "Proposed by headrace init" not in text


def test_init_without_proposals_prints_no_note_and_the_review_step_of_today(tmp_path, monkeypatch, capsys):
    t_go = make_t_go(tmp_path / "t_go")
    lines = run(monkeypatch, capsys, "init", str(t_go), "--no-proposals")[1].splitlines()
    assert not any(line.startswith("note: proposed") for line in lines)
    assert lines[lines.index("next steps:") + 1].startswith("  - review the layers in .headrace/rules.yaml")


def test_generate_rules_without_proposals_answers_as_today(tmp_path):
    """Mutant: the argument proposals not passed on"""
    t_go = make_t_go(tmp_path / "t_go")
    answer = Headrace(str(t_go)).generate_rules(proposals=False)
    assert "proposals" not in answer and "exemptions" not in answer and "overrides" not in answer
    assert not any(note.startswith("proposed ") for note in answer["notes"])


def test_generate_rules_without_a_proposal_has_no_proposals_key(tmp_path):
    """Ruling L5: present only when a proposal is made. Mutant: an empty list"""
    root = make_project(tmp_path / "p", "go", ("own_big", "test_dir_small"))
    assert "proposals" not in Headrace(str(root)).generate_rules()


def test_generate_rules_reports_the_proposals_before_notes(tmp_path):
    """The report of 1.2. Mutant: proposals after notes, or another shape"""
    answer = Headrace(str(make_t_go(tmp_path / "t_go"))).generate_rules()
    keys = list(answer)
    assert keys.index("proposals") == keys.index("notes") - 1
    findings = 10 if TREE_SITTER_AVAILABLE else 2  # without tree-sitter, Go's function length is not measured (L3)
    assert answer["proposals"][0] == {"proposal": "test_files_size", "key": "overrides", "files": 2, "findings": findings,
                                      "entries": [{"pattern": "test/**", "reason": "test files", "severity": "info"},
                                                  {"pattern": "**/*_test.go", "reason": "test files",
                                                   "severity": "info"}], "not_named": 0}
    assert [item["proposal"] for item in answer["proposals"]] == ["test_files_size", "vendored_code"]


def test_generate_rules_says_each_proposal_in_notes(tmp_path):
    answer = Headrace(str(make_t_go(tmp_path / "t_go"))).generate_rules()
    assert [note for note in answer["notes"] if note.startswith("proposed ")] == [
        f"proposed overrides for test files: {COUNTED} (test/**, **/*_test.go)", "proposed exemptions for vendored code: 2 findings in 1 file (third_party/**)"]


def test_the_rules_file_equals_generate_rules_without_its_report_keys(tmp_path, monkeypatch, capsys):
    """Test 11. Mutant: init writes the key proposals into the rules file"""
    t_go = make_t_go(tmp_path / "t_go")
    expected = {key: value for key, value in Headrace(str(t_go)).generate_rules().items() if key not in REPORT_KEYS}
    run(monkeypatch, capsys, "init", str(t_go))
    text = (t_go / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert yaml.load(text, Loader=RulesYamlLoader) == expected
    assert "proposals" not in text.split("\noverrides:")[0].split("# Full reference")[1]


def test_the_written_file_keeps_the_order_of_the_table(tmp_path, monkeypatch, capsys):
    """Ruling L11: layers, naming, size, exemptions, overrides (size holding range_percent, and the families' size
    limits under languages last: design D). Mutant: overrides straight after size"""
    t_go = make_t_go(tmp_path / "t_go")
    run(monkeypatch, capsys, "init", str(t_go))
    rules = yaml.load((t_go / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), Loader=RulesYamlLoader)
    assert list(rules) == ["layers", "naming", "size", "exemptions", "overrides", "languages"]


def test_init_no_proposals_on_an_unmarked_project_equals_mains_output(tmp_path, monkeypatch, capsys):
    """--no-proposals on a project with marks without findings: main's file and console (test 1's record)"""
    from test_init_proposals_unmarked import OUTPUTS, PROJECTS
    root = make_project(tmp_path / "go", "go", PROJECTS["go"])
    monkeypatch.setattr("sys.argv", ["headrace", "init", str(root), "--no-proposals"])
    expected = json.loads(OUTPUTS.read_text(encoding="utf-8"))["go"]
    from headrace import cli
    capsys.readouterr()
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert [line for line in out.splitlines() if str(root) not in line] == expected["console"]
    assert (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == expected["files"]["rules.yaml"]
    assert init_outputs is not None
