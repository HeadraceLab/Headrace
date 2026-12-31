"""DependencyChecker.supports decides (queue row SUPPORTS-NAME, ruled 2026-12-04): it asks the language table whether
a language's imports are checked against the layer rules, and the check and the skipped checks' note use that one
answer. On main 465ac826 supports fed the note alone, from a constant taken from the table at import, while check
chose by names of its own; the two could disagree (a cell changed, or a family name such as "jvm" given as a
language: check ran the JVM check while the note said the language is not checked)."""
import pytest

from headrace import Headrace
from headrace.checkers.dependency import DependencyChecker
from headrace.language_checks import CELLS
from headrace.language_table import FAMILY_ROWS, ROWS

LAYERS = [{"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
          {"name": "views", "pattern": "src/views/**"}]
RULES = ("layers:\n  - name: services\n    pattern: \"src/services/**\"\n    forbidden_dependencies: [views]\n"
         "  - name: views\n    pattern: \"src/views/**\"\n")
CODE = "from src.views.user_view import UserView\n"
NOTE = "layer dependencies (not checked for python)"
OUTSIDE = ("", None, "Python", "py", "jsx", "tsx", "js", "jvm", "R", "Go", "cobol", "zig")


def _not_checked(monkeypatch, language):
    cell = CELLS[(language, "layer dependencies")]
    monkeypatch.setitem(CELLS, (language, "layer dependencies"), cell._replace(engine=None))


def _dependency_findings(violations):
    return [violation for violation in violations if violation.type == "dependency"]


def test_a_layer_violation_is_found_where_the_table_checks_the_language():
    """The control of the tests below: the file breaks the layer rules"""
    assert _dependency_findings(DependencyChecker(LAYERS, "python").check("src/services/user.py", CODE, {}))


def test_supports_asks_the_table(monkeypatch):
    """Mutant: supports reads a constant taken at import (main's _LAYER_LANGUAGES)"""
    assert DependencyChecker.supports("python")
    _not_checked(monkeypatch, "python")
    assert not DependencyChecker.supports("python")


def test_the_check_checks_no_file_of_a_language_it_does_not_support(monkeypatch):
    """Mutant: check chooses by the language's name without asking supports (main)"""
    monkeypatch.setattr(DependencyChecker, "supports", staticmethod(lambda language: False))
    assert DependencyChecker(LAYERS, "python").check("src/services/user.py", CODE, {}) == []


def test_the_check_and_the_note_give_one_answer(tmp_path, monkeypatch):
    """A cell of the table that checks no layer dependencies of Python: no finding, and the note says so"""
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "src" / "services").mkdir(parents=True)
    (tmp_path / "src" / "services" / "user.py").write_text(CODE, encoding="utf-8")
    checked = Headrace(str(tmp_path)).check_file("src/services/user.py")
    assert _dependency_findings(checked.violations) and NOTE not in checked.skipped_checks
    _not_checked(monkeypatch, "python")
    unchecked = Headrace(str(tmp_path)).check_file("src/services/user.py")
    assert not _dependency_findings(unchecked.violations) and NOTE in unchecked.skipped_checks


@pytest.mark.parametrize("language", [row.name for row in ROWS])
def test_every_language_of_the_table_is_supported_as_on_main(language):
    """Main: every language of the table had a cell of layer dependencies with an engine"""
    assert DependencyChecker.supports(language)


@pytest.mark.parametrize("language", OUTSIDE + tuple(family.name for family in FAMILY_ROWS
                                                      if family.name not in {row.name for row in ROWS} | set(OUTSIDE)))
def test_a_name_outside_the_table_is_not_supported_and_not_checked(language):
    """supports answers a name outside the table as main did (False); check now gives that answer too. Main's check
    gave [] for every such name but "jvm", a family's name, for which it ran the JVM check (getattr over the
    families): the one answer the ruling changes, reached by no entry point (the CLI's --language takes the table's
    names; a fake language of the tests, "zig", gets [] on both)"""
    assert not DependencyChecker.supports(language)
    assert DependencyChecker(LAYERS, language).check("src/services/User.java", "import src.views.Page;\n", {}) == []
