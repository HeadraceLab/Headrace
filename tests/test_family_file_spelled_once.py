"""The name of a family file is spelled once (class A; the second look's N3 on init-names): file_view.FAMILY_FILE,
which config_files takes from there; config_files.family_path remains the one function for its path, which init
(cli_init_proposals.family_file), RuleUI and the message of a languages entry a family file replaces all use. A module that writes `rules.{...}.yaml` itself is
a second spelling; the ones that still do are named here with the stream whose file it is, and the lead decides them.
Mutant: cli_init_families spelling the path again"""
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
SPELLED = re.compile(r"rules\.\{[^}]*\}\.yaml")
# file_view.py: the place of the template since line S: the interface a listing is asked through needs the form of the
# name, and imports nothing that reaches the system; config_files takes it from there (the lead's word of 2026-12-27:
# the template's place alone moves; his ruling of 2026-12-01 21:20, one config_files.family_path for every site, stands)
KNOWN = {"file_view.py",
         # the conflict message, whose words CONFIG.md and the CHANGELOG quote and the doc-quote guard holds to the
         # source text (KEPT_FOR_THE_DOCUMENTS of tests/test_doc_quotes_match_source.py; queue row DQ-2)
         "config_family.py"}


def test_no_module_but_the_known_ones_spells_the_family_file():
    found = sorted(str(path.relative_to(SRC)) for path in SRC.rglob("*.py")
                   if SPELLED.search(path.read_text(encoding="utf-8")))
    assert [name for name in found if name not in KNOWN] == []


def test_init_writes_the_family_file_where_the_step_names_it():
    from headrace.cli_init_families import family_files
    from headrace.cli_init_proposals import family_file
    assert family_files({"php": {"naming": {"classes": "PascalCase"}}})[0][0] == family_file("php") == \
        ".headrace/rules.php.yaml"


def test_rule_ui_names_the_file_init_writes(tmp_path):
    from headrace.cli_init_proposals import family_file
    from headrace.config_files import family_path
    from headrace.rule_ui import RuleUI
    assert RuleUI(str(tmp_path), "php").rules_file == family_file("php") == family_path("php")


@pytest.mark.parametrize("family, marker", [("go", ("go.mod", "module m\n")),
                                            ("rust", ("Cargo.toml", '[package]\nname = "c"\nversion = "0.1.0"\n')),
                                            ("php", ("composer.json", '{"autoload": {"psr-4": {"A\\\\": "src/"}}}\n'))])
def test_the_conflict_message_names_the_file_init_writes(tmp_path, family, marker):
    """The message of a languages entry that a family file replaces names that file as it lies beside the shared file:
    the name init writes below .headrace/ (a run's message, held for three families; review L3 of doc-quotes)"""
    from headrace.config_files import family_path
    from headrace.config_lint import rules_problems
    write = (tmp_path / ".headrace")
    write.mkdir()
    style = "functions: snake_case"
    (write / "rules.yaml").write_text(f"languages:\n  {family}:\n    naming:\n      {style}\n", encoding="utf-8")
    (write / family_path(family, beside="")).write_text(f"naming:\n  {style.split(':')[0]}: camelCase\n",
                                                        encoding="utf-8")
    (tmp_path / marker[0]).write_text(marker[1], encoding="utf-8")
    found = [str(item) for item in rules_problems(str(tmp_path))]
    assert any(f"languages.{family} is not read: {family_path(family, beside='')} is used" in item
               for item in found), found
