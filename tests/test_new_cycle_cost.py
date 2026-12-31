"""The cost of the dependency_cycle step (design section 2): the graph of the last scan ("before") is searched once per
scan result and kept, and the graph after the write is the scan result rebuilt with the one file replaced, searched in
full; four times the files cost at most eight times the time (the recipe of tests/_timing.py)."""
from headrace import Headrace
from headrace.core import CoreChecker

from _timing import in_turn
from cycle_projects import write


def _chain(root, count):
    """A project of count Python modules, each importing the next: no cycle until the last imports the first"""
    files = {".headrace/rules.yaml": "language: python\n", "app/__init__.py": ""}
    files.update({f"app/m{i}.py": f"from app import m{i + 1}\n\n\ndef f{i}():\n    return m{i + 1}\n"
                  for i in range(count - 1)})
    files[f"app/m{count - 1}.py"] = "VALUE = 1\n"
    return write(root, files)


def test_the_graph_of_the_scan_is_searched_once_per_scan_result(tmp_path, monkeypatch):
    root = _chain(tmp_path, 6)
    guard = Headrace(str(root))
    guard.project_map  # the first scan (its trend snapshot counts the cycles of the scan)
    calls = []
    original = CoreChecker._cycle_edges
    monkeypatch.setattr(CoreChecker, "_cycle_edges", lambda self, pm: calls.append(pm) or original(self, pm))
    closing = "from app import m0\n\nVALUE = 1\n"
    assert [v.type for v in guard.check_new_code("app/m5.py", closing).violations if v.type == "dependency_cycle"]
    assert len(calls) == 2  # the scan's graph and the graph after the write
    guard.check_new_code("app/m5.py", closing)
    assert len(calls) == 3  # the scan's graph is kept


def test_four_times_the_files_cost_at_most_eight_times_the_time(tmp_path):
    small, large = Headrace(str(_chain(tmp_path / "small", 50))), Headrace(str(_chain(tmp_path / "large", 200)))
    small.project_map, large.project_map
    closing = "from app import m0\n\nVALUE = 1\n"

    def check(guard, last):
        found = guard.check_new_code(f"app/m{last}.py", closing).violations
        assert [v for v in found if v.type == "dependency_cycle"]
    small_time, large_time = in_turn(lambda: check(small, 49), lambda: check(large, 199))
    assert large_time < 8 * max(small_time, 0.1)
