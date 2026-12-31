"""The counts and the verdict words of the files no check ran for, below both front ends (core_not_checked, stream
dir-move of 2026-11-29); cli_not_checked keeps pre-commit's closing line and re-exports every name it moved, as the
very same objects."""
from types import SimpleNamespace

from headrace.core_not_checked import common_reason, no_file_checked, not_checked_counts, not_checked_line, \
    nothing_checked


def _skipped(file, note, summary=""):
    return SimpleNamespace(file=file, risk_level="not_checked", skipped_checks=[note], summary=summary)


def test_the_counts_and_the_words_of_the_files_no_check_ran_for():
    results = [_skipped("a.py", "file exempt: generated", "⏭️ exempt from checks: a.py (generated)"),
               _skipped("b.lua", "no checks"), SimpleNamespace(file="c.py", risk_level="low", skipped_checks=[])]
    counts = not_checked_counts(results)
    assert counts == {"total": 2, "by_kind": {"exempt": 1, "no checks for its type": 1}}
    assert not_checked_line(counts) == "2 files not checked (exempt 1, no checks for its type 1)"
    assert common_reason(results[:1]) == "exempt from checks (generated)"
    assert nothing_checked("src", "exempt") == "⏭️ not checked: no file under src was checked, exempt"
    assert no_file_checked("src") == "no file under src was checked"


def test_cli_not_checked_re_exports_every_name_as_the_same_object():
    from headrace import cli_not_checked, core_not_checked
    for name in ("NOTHING_CHECKED", "NOT_CHECKED_COUNT", "NO_CHECKS_KIND", "SKIPPED_DIRECTORY_KIND", "is_not_checked",
                 "not_checked_kind", "not_checked_reason", "not_checked_counts", "not_checked_line",
                 "checked_files_pass", "no_file_checked", "nothing_checked", "common_reason"):
        assert getattr(cli_not_checked, name) is getattr(core_not_checked, name), name


def test_the_outside_note_and_kind_are_written_in_one_place():
    """A2 of the second look at answers-small (class A): the note of a file outside the scope is a string constant of
    core_scope alone, where the note is made, and its kind one of core_not_checked alone; every other module reads
    them (core_scope made the note as a literal beside the constant)"""
    import ast
    from pathlib import Path
    from headrace import core_not_checked, core_scope
    package = Path(core_not_checked.__file__).parent
    for word, home in ((core_scope.OUTSIDE_SCOPE_NOTE, "core_scope.py"),
                       (core_not_checked.OUTSIDE_SCOPE_KIND, "core_not_checked.py")):
        found = sorted(f"{path.relative_to(package)}:{node.lineno}" for path in package.rglob("*.py")
                       for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                       if isinstance(node, ast.Constant) and node.value == word)
        assert len(found) == 1 and found[0].startswith(home + ":"), (word, found)


def test_every_reader_takes_the_outside_note_from_core_scope():
    """N2 of the review of small-2 (class A): one name for the note, core_scope's; core_not_checked gives no second
    name, and no module of the package or of the tests imports it from there"""
    import re
    from pathlib import Path
    from headrace import core_not_checked
    assert "__getattr__" not in vars(core_not_checked)
    root = Path(core_not_checked.__file__).parents[2]
    pattern = re.compile(r"core_not_checked import [^\n]*OUTSIDE_SCOPE_NOTE"
                         r"|core_not_checked import \([^)]*OUTSIDE_SCOPE_NOTE")
    found = sorted(str(path.relative_to(root)) for base in ("src", "tests") for path in (root / base).rglob("*")
                   if path.suffix in (".py", ".patch") and path.name != Path(__file__).name
                   and pattern.search(path.read_text(encoding="utf-8")))
    assert found == []
