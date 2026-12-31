"""The fold of the rules file's finding in the outputs for a person, unit by unit (headrace.cli_rules_fold; stream
rules-unloadable, milestone 9; by groups, one per file that cannot be loaded, since stream three-files): which results
it counts, what it keeps, the words of a family's group, and the group pre-commit prints first."""
from types import SimpleNamespace

from headrace.checkers.base import Violation
from headrace.cli_rules_fold import BLOCK, entries, fold_of, folded_count, group_first, own_violations
from headrace.cli_rules_fold import failing_words as listing


def _rules(file, message="the rules file r cannot be loaded (x)"):
    """A finding of a file that cannot be loaded as the program makes it (core_rules_file.finding: the file it was made
    for travels with it, and the fold reads its kind and family from there; the second look's M1)"""
    from headrace.core_rules_file import Unloaded, finding
    made = finding(Unloaded("r", "x", family="go" if "family go" in message else None))
    made.file, made.message = file, message
    return made


def _result(file, *violations):
    return SimpleNamespace(file=file, violations=list(violations))


NAMING = Violation(type="naming", severity="warning", message="m", file="b.py")
RESULTS = [_result("a.py", _rules("a.py")), _result("b.py", _rules("b.py"), NAMING)]


def test_the_count_is_of_the_file_results_that_carry_it_on_themselves():
    assert folded_count(RESULTS) == 2
    assert folded_count(RESULTS, projects=("a.py",)) == 1
    assert folded_count([{"file": "r", "project": True, "violations": [_rules("r")]}]) == 0
    assert folded_count([_result("b.py", NAMING)]) == 0


def test_the_fold_keeps_the_first_and_every_other_finding():
    first, others = entries([v for r in RESULTS for v in r.violations], fold_of(RESULTS))
    assert [(v.file, tag) for v, tag in first] == [("a.py", "every file: 2")] and others == [NAMING]
    assert entries([NAMING], fold_of([])) == ([], [NAMING]) and own_violations(RESULTS[1].violations) == [NAMING]


GO = ("the rules file .headrace/rules.go.yaml cannot be loaded (x): no file of the family go passes until a person "
      "repairs it")


def test_a_family_s_group_names_its_files_beside_the_others():
    results = [_result("m.go", _rules("m.go", GO)), _result("b.py", NAMING)]
    folded = fold_of(results)
    assert [(group.label, group.count, group.tag()) for group in folded] == [("go", 1, "every file of the family go: 1")]
    assert listing(folded, [("m.go", "m.go"), ("b.py", "b.py")]) == ("every file of the family go (its rules file "
                                                                      "cannot be loaded), b.py")
    assert listing(fold_of(RESULTS), [("a.py", "a.py")]) == "every file (the rules file cannot be loaded)"


def test_pre_commit_s_group_comes_first(capsys):
    results = []

    def call():
        print("\nfile lines")
        results.extend(RESULTS)
        return 7
    assert group_first(call, results) == 7
    assert capsys.readouterr().out == ("\n" + BLOCK.format(count=2, what="the rules file") + "\n   - the rules file r cannot be loaded (x)\n"
                                       "\nfile lines\n")
    assert group_first(lambda: print("plain"), []) is None and capsys.readouterr().out == "plain\n"
