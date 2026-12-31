"""The test-file names proposal for PHP, where a rules file holds the key, and the flags (stream init-names): tests 5,
7 and 10 of the brief's "Tests to write first" (the refresh's L2, L6, L11, 1.4 e; the lead's rulings N6, N7 and 12 of
the design; the first build's rules carried to the names). Each test names the mutant it kills."""
import json
import shutil

import pytest
import yaml

from conformance.schema_subset import errors
from headrace import Headrace
from headrace.config_lint import rules_problems
from headrace.config_schema import rules_schema
from proposal_projects import make_names_project, write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run

PHP_LIST = {"append": ["*{stem}Test.php"]}  # the candidate alone, added to the default name (stream append)
GO_FILES = {"go.mod": "module example.com/shop\n\ngo 1.22\n", **{
    f"{name}/{name}.go": f"package {name}\n" for name in ("store", "api", "auth", "cart", "user")}, **{
    f"{name}/{name}_test.go": f"package {name}\n" for name in ("store", "api", "auth", "cart", "user")}}


def _names(root) -> list:
    return [item for item in Headrace(str(root)).generate_rules().get("proposals", [])
            if item["proposal"] == "test_file_names"]


def _go_with_php(root, parts=("gain",)):
    for rel, text in GO_FILES.items():
        write(root, rel, text)
    make_names_project(root / "web", "php", parts)
    shutil.move(str(root / "web" / "composer.json"), str(root / "composer.json"))
    return root


def _clean(root, text: str) -> None:
    """rules check reports nothing, the file validates against the schema and holds no YAML anchor"""
    assert rules_problems(str(root)) == []
    assert errors(rules_schema(), yaml.safe_load(text)) == []
    assert "&id" not in text and "*id" not in text


def test_php_as_the_primary(tmp_path, monkeypatch, capsys):
    """Test 5. Mutant: PHP left out of the families a list stands for"""
    root = make_names_project(tmp_path, "php", ("gain", "gain_2", "finding"))
    assert run(monkeypatch, capsys, "init", str(root))[0] == 0
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert yaml.safe_load(text)["test_presence"]["patterns"] == PHP_LIST
    assert "test_presence:\n  # Proposed by headrace init from this project: 2 more source files" in text
    _clean(root, text)


def test_php_beside_a_go_primary_in_its_family_file(tmp_path, monkeypatch, capsys):
    """Test 5 (L6). Mutants: the PHP list written into the shared file; its comment left out of the family file"""
    root = _go_with_php(tmp_path)
    code, out = run(monkeypatch, capsys, "init", str(root))
    assert code == 0
    shared = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    family = (root / ".headrace" / "rules.php.yaml").read_text(encoding="utf-8")
    assert "test_presence" not in yaml.safe_load(shared)
    assert yaml.safe_load(family)["test_presence"]["patterns"] == PHP_LIST
    assert "test_presence:\n  # Proposed by headrace init from this project: 1 more source file has a test file" in family
    assert "note: proposed test_presence.patterns for the PHP files: 1 more source file has" in out
    # the review step names the file the list was written to (the review's M1)
    assert "  - review the layers in .headrace/rules.yaml and the proposal in .headrace/rules.php.yaml (" in out
    _clean(root, shared)
    assert "&id" not in family


def test_php_beside_a_go_primary_in_one_file(tmp_path, monkeypatch, capsys):
    """Test 5 with --single-file. Mutant: the comment left out of the languages section"""
    root = _go_with_php(tmp_path)
    code, out = run(monkeypatch, capsys, "init", str(root), "--single-file")
    assert code == 0
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert yaml.safe_load(text)["languages"]["php"]["test_presence"]["patterns"] == PHP_LIST
    assert "  - review the layers and the proposal in .headrace/rules.yaml (" in out  # the review's M1
    assert ("    test_presence:\n      # Proposed by headrace init from this project: 1 more source file has a test "
            "file") in text
    _clean(root, text)


HELD = {"a list": "test_presence:\n  patterns: ['x_{stem}.py']\n", "[]": "test_presence:\n  patterns: []\n",
        "null": "test_presence:\n  patterns: null\n", "empty": "test_presence:\n  patterns:\n",
        "the old name": "test_coverage:\n  patterns: ['x_{stem}.py']\n",
        "the old name, null": "test_coverage:\n  patterns: null\n"}


@pytest.mark.parametrize("held", sorted(HELD))
def test_a_rules_file_that_holds_the_key_gets_none(held, tmp_path):
    """Test 7 (L2, D-h). Mutant: the key held with an empty, null or old-named value not counted as held"""
    root = make_names_project(tmp_path, "python", ("gain",))
    write(root, ".headrace/rules.yaml", "layers: []\n" + HELD[held])
    assert _names(root) == []


def test_a_rules_file_without_the_key_gets_the_proposal(tmp_path):
    """Test 7 (ruling 10): measured under the rules in effect"""
    root = make_names_project(tmp_path, "python", ("gain",))
    write(root, ".headrace/rules.yaml", "layers: []\nsize:\n  max_file_lines: 400\n")
    found = _names(root)
    assert [(item["family"], item["files"]) for item in found] == [("python", 1)]


@pytest.mark.parametrize("where", ["the family file", "the family file, the old name", "the languages section"])
def test_a_php_family_rule_that_holds_the_key_gets_none(where, tmp_path):
    """Test 7 (L2 for another family). Mutant: the family's own file or section not read for the key"""
    root = _go_with_php(tmp_path)
    if where.startswith("the family file"):
        write(root, ".headrace/rules.yaml", "layers: []\n")
        section = "test_coverage" if where.endswith("old name") else "test_presence"
        write(root, ".headrace/rules.php.yaml", f"{section}:\n  patterns: []\n")
    else:
        write(root, ".headrace/rules.yaml", "layers: []\nlanguages:\n  php:\n    test_presence:\n      patterns: null\n")
    assert _names(root) == []
    write(root, ".headrace/rules.yaml", "layers: []\n")
    (root / ".headrace" / "rules.php.yaml").unlink(missing_ok=True)
    assert [item["family"] for item in _names(root)] == ["php"]


def test_a_family_file_that_cannot_be_loaded_gets_none(tmp_path):
    """Test 10 (N7). Mutant: a family file that cannot be loaded read as one without the key"""
    root = _go_with_php(tmp_path)
    write(root, ".headrace/rules.yaml", "layers: []\n")
    write(root, ".headrace/rules.php.yaml", "test_presence: [unclosed\n")
    assert _names(root) == []


def test_a_rules_file_that_cannot_be_loaded_gets_none(tmp_path):
    """Test 10 (the first build's rule). Mutant: names proposed while the rules file cannot be loaded"""
    root = make_names_project(tmp_path, "python", ("gain",))
    write(root, ".headrace/rules.yaml", "layers: [unclosed\n")
    assert _names(root) == []


def test_no_proposals_and_a_second_init(tmp_path, monkeypatch, capsys):
    """Test 10. Mutants: the names measured with --no-proposals or by a second init; the measurement saying anything
    on standard error"""
    import headrace.config_proposal_names as names
    w = make_names_project(tmp_path / "w", "python", ("gain", "finding"))
    n = make_names_project(tmp_path / "n", "python", ("gain", "finding"))
    calls = []
    real = names.propose_names
    monkeypatch.setattr(names, "propose_names", lambda *args: calls.append(1) or real(*args))
    monkeypatch.setattr(sys_module(), "argv", ["headrace", "init", str(n), "--no-proposals"])
    capsys.readouterr()
    from headrace import cli
    assert cli.main() == 0
    no_err = capsys.readouterr().err
    assert calls == []
    monkeypatch.setattr(sys_module(), "argv", ["headrace", "init", str(w)])
    assert cli.main() == 0
    assert capsys.readouterr().err == no_err
    assert calls == [1]
    assert run(monkeypatch, capsys, "init", str(w))[0] == 0
    assert calls == [1]
    assert "test_presence" not in yaml.safe_load((n / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert json.loads(json.dumps(Headrace(str(n)).generate_rules(proposals=False))).get("proposals") is None


def sys_module():
    import sys
    return sys


def test_the_review_step_without_layers_names_the_family_file():
    """The review's M1, the step init inserts where the review step names no layers: it names the file each proposal
    was written to, in one line. Mutant: the step names .headrace/rules.yaml whatever file holds the list"""
    from headrace.cli_init_proposals import counted_review_step
    from headrace.config_proposal_names import NAMES, KEY, NamesProposal
    steps = ("next steps:", "  - run headrace check .")
    php = NamesProposal(NAMES, KEY, ["{stem}Test.php"], 1, 1, "php", False)
    assert counted_review_step(steps, [php], False)[1] == "  - review the proposal in .headrace/rules.php.yaml"
    assert counted_review_step(steps, [php], True)[1] == "  - review the proposal in .headrace/rules.yaml"


def test_generate_rules_beside_a_bad_value_says_its_warning_once(tmp_path, capfd):
    """The review's L2: the names measurement adds nothing to standard error; a rules file with a bad value is warned
    about once, by the guard that reads it, not again by each guard the measurement makes. Mutant: the measurement
    outside the first build's filter (r-2-measurement-stderr)"""
    root = make_names_project(tmp_path, "python", ("gain",))
    # a bad value whose fallback checks as much (one that would loosen the gate is a refusal: design K1, line A1)
    write(root, ".headrace/rules.yaml", "layers: []\nnaming:\n  ignore: 5\n")
    capfd.readouterr()
    found = _names(root)
    err = capfd.readouterr().err
    assert [item["family"] for item in found] == ["python"]
    assert err.count("naming.ignore") == 1, err


# Every form a section on the way to the key can take but a mapping (the lead's message of 2026-12-02, 07:45: class C,
# the L2 reading "a key held in any form counts as held" meeting a section that is not a mapping)
FORMS = {"a string": "'off'", "a boolean": "off", "a list": "[a, b]", "null": "null", "a number": "5"}
PYTHON_PLACES = {"test_presence": ("test_presence: {form}\n", "test_presence"),
                 "the old name": ("test_coverage: {form}\n", "test_coverage"),
                 "languages": ("languages: {form}\n", "languages"),
                 "languages.python": ("languages:\n  python: {form}\n", "languages.python"),
                 "languages.python.test_presence": ("languages:\n  python:\n    test_presence: {form}\n",
                                                    "languages.python.test_presence")}


def _skipped_note(rules: dict, label: str, place: str, file: str) -> None:
    """The proposal is not made, and the note says why: the section is not a mapping, or (a section that holds a key
    that loosens, design K1, line A1) the file that holds it cannot be loaded"""
    assert (f"test_presence.patterns is not proposed for the {label} files: {place} in {file} is not a mapping"
            in rules["notes"]) or any(f"{file} cannot be loaded ({place} at line " in note for note in rules["notes"]), \
        rules["notes"]


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("where", sorted(PYTHON_PLACES))
def test_a_section_on_the_way_that_is_not_a_mapping_holds_the_key(where, form, tmp_path):
    """Class C. Mutants: a section that is not a mapping read as one without the key (a crash, or a proposal written
    over it); the skip not said"""
    root = make_names_project(tmp_path, "python", ("gain",))
    text, place = PYTHON_PLACES[where]
    write(root, ".headrace/rules.yaml", "layers: []\n" + text.format(form=FORMS[form]))
    rules = Headrace(str(root)).generate_rules()
    assert [item for item in rules.get("proposals", []) if item["proposal"] == "test_file_names"] == []
    # a null old section is read under the new name (config_renamed: it counts as not written)
    _skipped_note(rules, "Python", "test_presence" if (where, form) == ("the old name", "null") else place,
                  ".headrace/rules.yaml")


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("where", ["the family file", "languages.php", "languages.php.test_presence"])
def test_a_php_section_that_is_not_a_mapping_holds_the_key(where, form, tmp_path):
    """Class C for another family: its own file and its languages entry"""
    root = _go_with_php(tmp_path)
    if where == "the family file":
        write(root, ".headrace/rules.yaml", "layers: []\n")
        write(root, ".headrace/rules.php.yaml", f"test_presence: {FORMS[form]}\n")
        place, file = "test_presence", ".headrace/rules.php.yaml"
    else:
        tail = "\n    test_presence: {}" if where.endswith("test_presence") else " {}"
        write(root, ".headrace/rules.yaml", "layers: []\nlanguages:\n  php:" + tail.format(FORMS[form]) + "\n")
        place, file = where, ".headrace/rules.yaml"
    rules = Headrace(str(root)).generate_rules()
    assert _names(root) == []
    _skipped_note(rules, "PHP", place, file)


def test_a_rules_file_holding_the_key_says_nothing(tmp_path):
    """Class C: only a section that is not a mapping is said; the key itself held says nothing (L2)"""
    root = make_names_project(tmp_path, "python", ("gain",))
    write(root, ".headrace/rules.yaml", "layers: []\ntest_presence:\n  patterns: null\n")
    assert not any("is not proposed" in note for note in Headrace(str(root)).generate_rules()["notes"])
