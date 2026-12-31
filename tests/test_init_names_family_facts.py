"""The family facts of the test-file names proposal (stream init-names, milestone 1; the refresh's section 3,
"Languages": two columns of the family row; the lead's ruling N2): test 8 of the brief. For each family whose row
says a pattern list can stand for its default lookup (Python, JS/TS, PHP), that list as test_presence.patterns gives
the test-file findings of no list, on the generated projects of the family, in the environment the suite runs in (both
environments run it); every other family says no list can. Each test names the mutant it kills."""
import pytest

from headrace import Headrace
from headrace.config import rules_in_memory
from headrace.language_table import FAMILY_ROWS
from proposal_projects import FAMILIES, NAMES_SHAPES, make_names_project, make_project, write

STANDS = ("python", "js", "php")
_JS_EXTRA = {"src/menu.ts": "export const m = 1;\n", "test/menu.test.js": "test('m', () => {});\n",
             "src/cart.mts": "export const c = 1;\n", "src/cart.spec.cts": "test('c', () => {});\n",
             "src/lone.jsx": "export const l = 1;\n"}


def _test_findings(root, rules) -> dict:
    with rules_in_memory(rules):
        guard = Headrace(str(root))
        files = [entry["path"] for entry in guard.project_map["files"]]
        return {path: [item.message for item in guard.check_file(str(root / path)).violations
                       if item.type == "test_presence"] for path in sorted(files)}


def test_the_columns_say_which_families_a_list_can_stand_for():
    """Mutant: a family outside Python, JS/TS and PHP marked yes, or one of them marked no"""
    assert sorted(row.name for row in FAMILY_ROWS if row.test_names_list) == sorted(STANDS)
    assert FAMILY_ROWS[0].test_name_candidates == ("test_{stem}_*.py", "test_*_{stem}.py", "{stem}_*_test.py")
    by_name = {row.name: row for row in FAMILY_ROWS}
    assert by_name["js"].test_name_candidates == ("{stem}-test.{ext}", "{stem}.*.test.{ext}", "{stem}.*.spec.{ext}",
                                                  "{stem}-spec.{ext}")
    assert by_name["php"].test_name_candidates == ("*{stem}Test.php",)
    assert by_name["go"].test_name_candidates == ("{stem}_*_test.go",)  # H11; never proposed (ruling 6)


@pytest.mark.parametrize("family", STANDS)
@pytest.mark.parametrize("shape", ["layout", "names"])
def test_the_default_names_as_a_list_give_the_findings_of_no_list(family, shape, tmp_path):
    """Mutant: a default name left out of the family's list (JS/TS: .ts sources tested by .js tests and the m/c
    extensions)"""
    if shape == "layout":
        root = make_project(tmp_path, family, ("test_dir_small", "test_beside_small"))
        lone = "<?php\n\nclass Lone\n{\n}\n" if family == "php" else "x = 1\n"
        write(root, FAMILIES[family].own.replace("core", "lone").replace("Core", "Lone"), lone)
    else:
        root = make_names_project(tmp_path, family, sorted(set(NAMES_SHAPES[family]) - {"own", "lost"}))
    if family == "js":
        for rel, text in _JS_EXTRA.items():
            write(root, rel, text)
    row = next(row for row in FAMILY_ROWS if row.name == family)
    without = _test_findings(root, {})
    assert any(without.values())  # the project has findings to compare
    assert _test_findings(root, {"test_presence": {"patterns": list(row.test_names_list)}}).keys() == without.keys()
    assert {path: bool(items) for path, items in _test_findings(
        root, {"test_presence": {"patterns": list(row.test_names_list)}}).items()} == {
        path: bool(items) for path, items in without.items()}


def test_the_default_names_of_several_families_as_one_list_on_a_mixed_project(tmp_path):
    """Test 8 on a mixed project (the review's H1): Python's and JS/TS's default names as one shared list give the
    findings of no list where no test file of one family carries the stem of a file of the other; where one does
    (tests/test_util.py beside web/util.js), the union finds a test the lookup does not, which is why the proposal
    measures the union before it writes one. Mutant: none (a fact of the checker, which this stream reads only)"""
    from headrace.language_table import FAMILY_ROW
    root = make_names_project(tmp_path, "python", ("gain", "finding"))
    for rel, text in _JS_EXTRA.items():
        write(root, rel, text)
    union = list(FAMILY_ROW["python"].test_names_list) + list(FAMILY_ROW["js"].test_names_list)
    without = _test_findings(root, {})
    assert {path: bool(items) for path, items in _test_findings(
        root, {"test_presence": {"patterns": union}}).items()} == {path: bool(items) for path, items in without.items()}
    write(root, "tests/test_lone.py", "X = 1\n")
    with_union = _test_findings(root, {"test_presence": {"patterns": union}})
    assert _test_findings(root, {})["src/lone.jsx"] and not with_union["src/lone.jsx"]
