"""The candidates of a template as a proposal of generate_rules (stream init-candidates, milestone 2; the brief's tests
2, 4, 5, 6 and 7; design-init-proposals.md, section 3 on templates and ruling 5, its refresh 1.2 and L2; the lead's
rulings C2, C3 and C4 of 2026-11-30): a third proposal, template_candidates, key exemptions, made only with a template
that holds candidates, after the two path proposals and measured under the same rules; a candidate is written verbatim,
only when it matches a scanned file with a finding of the checks it names, and counts those findings; with a rules file
that holds exemptions at all none is made. Each test names the mutant it kills."""
import pytest
import yaml

from headrace import Headrace
from proposal_projects import BIG, make_framework_project, write

DJANGO = {"pattern": "**/migrations/**", "reason": "no test file expected (django)", "checks": ["test_presence"]}
MANAGE = {"pattern": "manage.py", "reason": "no test file expected (django)", "checks": ["test_presence"]}
SEEDERS = {"pattern": "database/**", "reason": "no test file expected (laravel)", "checks": ["test_presence"]}
PROVIDERS = {"pattern": "app/Providers/**", "reason": "no test file expected (laravel)", "checks": ["test_presence"]}


def _answer(root, template, **kwargs):
    return Headrace(str(root)).generate_rules(template=template, **kwargs)


def _items(answer, name="template_candidates"):
    return [item for item in answer.get("proposals", []) if item["proposal"] == name]


@pytest.mark.parametrize("template, parts, entries", [
    ("django", ("manage", "migration", "own_finding"), [DJANGO, MANAGE]),
    ("laravel", ("seeder", "provider", "own_finding"), [SEEDERS, PROVIDERS]),
])
def test_a_template_proposes_its_candidates_that_cover_a_finding(template, parts, entries, tmp_path):
    """Mutant: the candidates not read, or not written verbatim (through the cover rule)"""
    answer = _answer(make_framework_project(tmp_path / template, template, parts), template)
    assert answer["proposals"] == [{"proposal": "template_candidates", "key": "exemptions", "files": 2, "findings": 2,
                                    "entries": entries, "not_named": 0}]
    assert answer["exemptions"] == entries
    assert answer["exemptions"][0] is not answer["proposals"][0]["entries"][0]


@pytest.mark.parametrize("parts", [(), ("migration_package",), ("own_finding",)],
                         ids=["no file", "a matched file without a finding", "a finding in no candidate's file"])
def test_a_candidate_without_a_finding_in_its_files_is_not_written(parts, tmp_path):
    """Needed. Mutant: a candidate written when it matches a scanned file, or always"""
    answer = _answer(make_framework_project(tmp_path / "p", "django", parts), "django")
    assert "proposals" not in answer and "exemptions" not in answer
    assert not any("candidates" in note for note in answer["notes"])


def test_one_finding_writes_its_candidate_alone(tmp_path):
    """Mutant: every candidate of the template written once one of them is needed"""
    answer = _answer(make_framework_project(tmp_path / "p", "django", ("manage", "migration_package")), "django")
    assert _items(answer) == [{"proposal": "template_candidates", "key": "exemptions", "files": 1, "findings": 1,
                               "entries": [MANAGE], "not_named": 0}]


def test_no_proposal_without_a_template_or_with_one_without_candidates(tmp_path):
    """Mutant: the candidates of every framework template read whatever the template"""
    root = make_framework_project(tmp_path / "p", "django", ("manage", "migration"))
    for template in (None, "fastapi", "strict"):
        assert "exemptions" not in _answer(root, template)


def test_proposals_false_makes_none(tmp_path):
    """Mutant: the candidates proposed whatever proposals says"""
    root = make_framework_project(tmp_path / "p", "django", ("manage", "migration"))
    answer = _answer(root, "django", proposals=False)
    assert "proposals" not in answer and "exemptions" not in answer


@pytest.mark.parametrize("held", ["exemptions:\n- pattern: shop/views.py\n  reason: kept by hand\n", "exemptions: []\n",
                                  "exemptions: null\n", "exemptions:\n"],
                         ids=["a list", "[]", "null", "empty"])
def test_a_rules_file_that_holds_exemptions_gets_no_candidate(held, tmp_path):
    """L2: the key, whole, whatever its value. Mutant: the key of the rules file not read for the candidates"""
    root = make_framework_project(tmp_path / "p", "django", ("manage", "migration"))
    write(root, ".headrace/rules.yaml", "size:\n  max_file_lines: 500\n" + held)
    assert _items(_answer(root, "django")) == []


def test_a_rules_file_without_exemptions_gets_the_candidates(tmp_path):
    """Measured under the rules in effect. Mutant: every rules file taken as holding the key"""
    root = make_framework_project(tmp_path / "p", "django", ("manage", "migration"))
    write(root, ".headrace/rules.yaml", "size:\n  max_file_lines: 500\n")
    assert [item["entries"] for item in _items(_answer(root, "django"))] == [[DJANGO, MANAGE]]


def test_a_rules_file_that_turns_test_presence_off_gets_no_candidate(tmp_path):
    """No finding of the check the candidates name. Mutant: the need judged by the matched files alone"""
    root = make_framework_project(tmp_path / "p", "django", ("manage", "migration"))
    write(root, ".headrace/rules.yaml", "test_presence:\n  enabled: false\n")
    assert _items(_answer(root, "django")) == []


@pytest.mark.parametrize("template, parts, earlier", [
    ("django", ("manage", "migration", "vendored"), [DJANGO, MANAGE]),
    ("laravel", ("seeder", "provider", "vendored"), [SEEDERS, PROVIDERS]),
])
def test_beside_vendored_code_one_list_the_vendored_entries_first(template, parts, earlier, tmp_path):
    """C3. Mutant: the candidates placed before the vendored entries, or in a list of their own"""
    answer = _answer(make_framework_project(tmp_path / template, template, parts), template)
    assert [item["proposal"] for item in answer["proposals"]] == ["vendored_code", "template_candidates"]
    assert answer["exemptions"] == [{"pattern": "lib/third_party/**", "reason": "vendored code"}] + earlier
    assert answer["proposals"][1]["findings"] == 2


def test_a_candidate_whose_only_file_with_a_finding_is_vendored_is_not_written(tmp_path):
    """C3, rule 4 read per check: the vendored exemption takes the file out of every check. Mutant: the candidates
    measured without the vendored files taken out"""
    root = make_framework_project(tmp_path / "p", "django", ("manage", "vendored", "vendored_migration"))
    answer = _answer(root, "django")
    assert _items(answer) == [{"proposal": "template_candidates", "key": "exemptions", "files": 1, "findings": 1,
                               "entries": [MANAGE], "not_named": 0}]


def test_a_vendored_file_a_candidate_matches_is_not_counted(tmp_path):
    """The candidate is written for its own file; its count excludes the vendored one. Mutant: the count of every
    matched file"""
    root = make_framework_project(tmp_path / "p", "laravel", ("provider", "vendored_provider"))
    answer = _answer(root, "laravel")
    vendored = _items(answer, "vendored_code")
    assert [entry["pattern"] for item in vendored for entry in item["entries"]] == ["app/Providers/third_party/**"]
    assert _items(answer) == [{"proposal": "template_candidates", "key": "exemptions", "files": 1, "findings": 1,
                               "entries": [PROVIDERS], "not_named": 0}]


def test_the_note_names_the_template_and_the_counts(tmp_path):
    """Said: one sentence in notes. Mutant: no sentence, or another count"""
    answer = _answer(make_framework_project(tmp_path / "p", "django", ("manage", "migration")), "django")
    assert [note for note in answer["notes"] if "candidates" in note] == [
        "proposed exemptions from test_presence for the candidates of the template django: 2 findings in 2 files "
        "(**/migrations/**, manage.py)"]


def test_the_rules_with_the_candidates_add_no_problem_and_no_anchor(tmp_path):
    """Oracle 1 and 8: the file written from the answer has the problems of the file without proposals (the template's
    layers that match no file of a small shape: main's warnings) and none more, and no anchor"""
    from headrace.config_lint import rules_problems
    from headrace.rule_ui import dump_rules_yaml
    root = make_framework_project(tmp_path / "p", "django", ("manage", "migration", "vendored"))
    texts = []
    for proposals in (False, True):
        answer = _answer(root, "django", proposals=proposals)
        texts.append(dump_rules_yaml({key: value for key, value in answer.items()
                                      if key not in ("notes", "proposals", "layer_inference")}))
    problems = []
    for text in texts:
        write(root, ".headrace/rules.yaml", text)
        problems.append(rules_problems(str(root)))
    assert problems[1] == problems[0]
    assert "&id" not in texts[1] and "*id" not in texts[1]
    assert yaml.safe_load(texts[1])["exemptions"][1:] == [DJANGO, MANAGE]


def _with_candidates(monkeypatch, template, *candidates):
    from headrace.rule_templates_frameworks import TemplateCandidate
    from headrace.rule_ui import RuleUI
    used = next(item for item in RuleUI.TEMPLATES if item.name == template)
    monkeypatch.setattr(used, "candidates", tuple(TemplateCandidate("exemptions", pattern, "r", values)
                                                  for pattern, values in candidates))


def test_a_candidate_whose_files_an_earlier_candidate_takes_out_of_its_checks_is_not_written(tmp_path, monkeypatch):
    """C3, rule 4 read per check, between candidates: shop/migrations/** after **/migrations/** for the same check is
    not written, while one for another check is. Mutant: an earlier candidate's files not taken out"""
    presence, size = {"checks": ["test_presence"]}, {"checks": ["size"]}
    _with_candidates(monkeypatch, "django", ("**/migrations/**", presence), ("shop/migrations/**", presence),
                     ("shop/migrations/**", size))
    root = make_framework_project(tmp_path / "p", "django", ("migration",))
    write(root, "shop/migrations/0002_big.py", "".join(f"value_{i} = {i}\n" for i in range(BIG)))
    [item] = _items(_answer(root, "django"))
    assert [(entry["pattern"], entry["checks"]) for entry in item["entries"]] == [
        ("**/migrations/**", ["test_presence"]), ("shop/migrations/**", ["size"])]
    assert (item["files"], item["findings"]) == (2, 3)


def test_the_count_is_every_finding_of_the_checks_named(tmp_path, monkeypatch):
    """A file with a long file and a long function: two size findings. Mutant: one counted per file"""
    _with_candidates(monkeypatch, "django", ("shop/big.py", {"checks": ["size"]}))
    root = make_framework_project(tmp_path / "p", "django", ())
    body = "".join(f"    value_{i} = {i}\n" for i in range(BIG))
    write(root, "shop/big.py", f"def big():\n{body}    return 0\n")
    [item] = _items(_answer(root, "django"))
    assert (item["files"], item["findings"]) == (1, 2)
