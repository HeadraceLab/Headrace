"""Python files over a base that holds the marks of a merge conflict (ledger row N-459, step 5), beside another question that a
commit puts to the same comparison: which stated entry kept a cycle open (row C07-5). The marks stand in strings, so that the scan
reads the file, with the imports of both sides."""
import pytest

from _python_layouts import NO_LAYERS
from _python_statements import rules_text
from conflict_texts import in_strings
from cycle_commits import git_env  # noqa: F401  (git_env: a fixture)
from old_side_unread import BASE, CANNOT, STAGED, judged, project
from test_python_statement_lines import CLOSED, OPEN
from test_python_statement_lines import CLOSES as CLOSING

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
REDIS = "proj/redis.py"
F = "\n\ndef f():\n    return 1\n"


def _over_marks(tmp_path, base: str, change: str, stated: bool = True):
    """proj/a.py imports redis, a name that the rules state as installed or not; the base holds proj/redis.py with this text"""
    rules = rules_text(NO_LAYERS, (".",), ("redis",)) if stated else NO_LAYERS
    return project(tmp_path, {**OPEN, REDIS: base}, change={REDIS: change}, rules=rules, name="stated" if stated else "plain")


@both
def test_the_entry_that_keeps_a_cycle_open_has_its_line_over_a_marked_base(tmp_path, monkeypatch, capsys, road):
    """Without the entry the change is refused, as one of which the marked file leaves open whether it is new: its text names the
    module that closes the cycle, in a comment, which is no import as the scan reads it"""
    marked = in_strings("", "", "# from a import X" + F)
    code, out = judged(monkeypatch, capsys, _over_marks(tmp_path, marked, CLOSING[REDIS], False), road)
    assert code == 1 and CANNOT in out and CLOSED not in out, out
    code, out = judged(monkeypatch, capsys, _over_marks(tmp_path, marked, CLOSING[REDIS]), road)
    assert code == 0 and CANNOT not in out and out.count(CLOSED) == 1, out


@both
def test_two_equal_graphs_over_a_marked_base_are_judged_with_an_entry_stated(tmp_path, monkeypatch, capsys, road):
    """The change takes the marks away and moves no import: no edge is compared, and no entry is asked for its line"""
    marked = in_strings("", "", F)
    code, out = judged(monkeypatch, capsys, _over_marks(tmp_path, marked, OPEN[REDIS]), road)
    assert code == 0 and CANNOT not in out and CLOSED not in out, out
