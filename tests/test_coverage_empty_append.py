"""An empty append given to the test-file check directly (queue row TP-4): readings-13 made `{append: []}` valid
everywhere, read as if the line were not written, and its loader drops it before any reader sees it; a caller that
gives the checker its section without the loader (TestCoverageChecker's own constructor) gets the same: no warning,
the default names, the words of no key."""
from headrace.checkers.coverage import TestCoverageChecker
from headrace.checkers.coverage_rules import patterns_problem

PY = "def run():\n    return 1\n"


def test_an_empty_append_is_no_problem():
    assert patterns_problem({"append": []}) is None


def test_the_checker_given_an_empty_append_warns_nothing_and_reads_as_no_key(tmp_path, capfd):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text(PY, encoding="utf-8")
    capfd.readouterr()
    empty = TestCoverageChecker(tmp_path, "python", {"patterns": {"append": []}}, gitignore=None)
    assert "WARNING" not in capfd.readouterr().err
    assert (empty.patterns, empty.adds_to_lookup) == (None, False)
    unwritten = TestCoverageChecker(tmp_path, "python", {}, gitignore=None)
    assert [(v.type, v.severity, v.message) for v in empty.check("pkg/a.py")] == \
        [(v.type, v.severity, v.message) for v in unwritten.check("pkg/a.py")]
