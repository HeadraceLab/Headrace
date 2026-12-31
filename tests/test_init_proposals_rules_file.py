"""init's path proposals, test 10 of the refresh's "Tests to write first" (design-init-proposals-refresh-20261129.md,
section 5; ruling 10 of the design and the lead's ruling L2): generate_rules on a project that has a rules file
proposes only for a key the file leaves unwritten, judged by the key a proposal writes, whole: a file that holds
overrides or size.overrides (any value, an empty list too: the lead's confirmation of 2026-11-30) gets no proposal for
test files, one that holds exemptions none for vendored code; a file that holds none of them gets both, measured under
the rules in effect and their scope. The project is the trial t_go (test 2). Each test names the mutant it kills."""
import pytest
import yaml

from headrace import Headrace
from test_init_proposals_trial import make_t_go

NAMING_ENTRY = {"pattern": "api/**", "naming": {"functions": "PascalCase"}}
EXEMPTION = {"pattern": "api/types.go", "reason": "kept by hand"}


def _answer(root, rules):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return Headrace(str(root)).generate_rules()


def _made(answer):
    return [item["proposal"] for item in answer.get("proposals", [])]


@pytest.mark.parametrize("rules", [{"overrides": [NAMING_ENTRY]}, {"overrides": []},
                                   {"size": {"max_file_lines": 500, "overrides": []}}],
                         ids=["overrides with a naming entry", "overrides empty", "size.overrides"])
def test_a_file_that_holds_overrides_or_its_old_name_gets_no_proposal_for_test_files(rules, tmp_path):
    """Mutant: the key of the rules file not read (or read per group of keys)"""
    answer = _answer(make_t_go(tmp_path / "t_go"), rules)
    assert _made(answer) == ["vendored_code"]
    assert not any(note.startswith("proposed overrides") for note in answer["notes"])


@pytest.mark.parametrize("rules", [{"exemptions": [EXEMPTION]}, {"exemptions": []}],
                         ids=["exemptions with an entry", "exemptions empty"])
def test_a_file_that_holds_exemptions_gets_no_proposal_for_vendored_code(rules, tmp_path):
    """Mutant: the key of the rules file not read"""
    answer = _answer(make_t_go(tmp_path / "t_go"), rules)
    assert _made(answer) == ["test_files_size"]
    assert "exemptions" not in answer


def test_a_file_that_holds_none_of_them_gets_both_proposals(tmp_path):
    """Mutant: every rules file taken as holding the keys"""
    answer = _answer(make_t_go(tmp_path / "t_go"), {"size": {"max_file_lines": 500}})
    assert _made(answer) == ["test_files_size", "vendored_code"]
    assert [entry["pattern"] for entry in answer["overrides"]] == ["test/**", "**/*_test.go"]
    assert [entry["pattern"] for entry in answer["exemptions"]] == ["third_party/**"]


def test_the_need_is_measured_under_the_limits_of_the_rules_file(tmp_path):
    """Limits that no test file passes over leave the test files without a size finding: no proposal for them. Mutant:
    the need measured as if the project had no rules file (the built-in limits) instead of under the rules in effect"""
    answer = _answer(make_t_go(tmp_path / "t_go"), {"size": {"max_file_lines": 2000, "max_function_lines": 200}})
    assert "test_files_size" not in _made(answer)


def test_the_need_is_measured_under_the_scope_of_the_rules_file(tmp_path):
    """A scope that leaves the vendored directory out leaves nothing to propose for it. Mutant: the scope of the rules
    file not applied to the measurement"""
    answer = _answer(make_t_go(tmp_path / "t_go"), {"scope": ["!third_party/**"]})
    assert "vendored_code" not in _made(answer)
    assert "test_files_size" in _made(answer)
