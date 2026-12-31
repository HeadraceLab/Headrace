"""The scanning and analysis of the Headrace class (guard_analysis.py): the mixin _HeadraceAnalysis holds the methods that
docs/API.md documents under "Scanning and analysis", moved out of guard.py unchanged, and Headrace keeps each of them
through its bases (self-compliance design E-rest, the Headrace section). The behaviour tests run on a project of two
files that import each other."""
import logging

from headrace import Headrace, guard_analysis
from test_guard_checks import assert_mixin

METHODS = ("get_supported_extensions", "scan_project", "scan_incremental", "suggest_refactoring", "generate_rules",
           "visualize", "get_dependency_report", "unread_files", "links_not_entered", "directories_not_entered",
           "dependency_cycles", "dependency_diagram",
           "benchmark", "visualize_dependencies", "visualize_cycles")


def _guard(tmp_path):
    (tmp_path / "a.py").write_text("import b\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("import a\n", encoding="utf-8")
    return Headrace(str(tmp_path))


def test_the_mixin_holds_the_scanning_and_analysis():
    """Planted change: visualize_cycles renamed in the mixin"""
    assert_mixin(guard_analysis._HeadraceAnalysis, METHODS)


def test_the_cycle_of_two_files_is_found_and_drawn(tmp_path):
    guard = _guard(tmp_path)
    assert guard.dependency_cycles() == [["a.py", "b.py"]]
    text, kind, *_ = guard.dependency_diagram("Two files")
    assert kind == "file" and "%% Two files" in text and '["a.py"]' in text
    assert guard.get_dependency_report()["total_files"] == 2


def test_the_aliases_give_what_they_name(tmp_path):
    """Planted change: visualize_dependencies drops its title"""
    guard = _guard(tmp_path)
    assert guard.visualize_cycles() == guard.visualize("cycles")
    assert guard.visualize_dependencies("Title") == guard.visualize("dependencies", "Title")
    assert "%% Title" in guard.visualize_dependencies("Title")


def test_a_scan_inside_a_snapshot_is_the_snapshot(tmp_path):
    guard = _guard(tmp_path)
    with guard.scan_snapshot():
        assert guard.scan_project() is guard._snapshot
    assert sorted(guard.get_supported_extensions()) == sorted(guard._scanner.get_supported_extensions())


def test_a_failing_auto_sync_is_logged_and_the_scan_still_returns(tmp_path, caplog):
    """Planted change: the auto sync's exception passed on"""
    guard = _guard(tmp_path)

    class BrokenSync:
        @property
        def sync(self):
            raise RuntimeError("no sync")

        def scanned(self, guard, result):  # the sync after a scan asks the second opinion first (M1), then syncs
            return self.sync.sync_bidirectional(result)

    guard._auto_sync_enabled, guard._sync_manager = True, BrokenSync()
    with caplog.at_level(logging.INFO, logger="headrace"):
        result = guard.scan_project()
    assert len(result["files"]) == 2
    assert ("WARNING", "auto sync failed: no sync") in [(r.levelname, r.getMessage()) for r in caplog.records]


def test_the_benchmark_runs_on_the_instance(tmp_path):
    assert type(_guard(tmp_path).benchmark(1)).__name__ == "BenchmarkSuite"
