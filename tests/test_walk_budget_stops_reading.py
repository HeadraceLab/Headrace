"""A walk with a budget stops reading a directory when the budget runs out (review finding L2 of 2026-11-20): the
four places that list a directory under a WalkBudget read the whole directory and counted afterwards, so one
directory with a very large number of entries was read in full before the budget stopped the walk. WalkBudget.take
reads at most the entries the budget has left plus one; the results, the cases that raise BudgetSpent and the
sorting stay as they were. Planted change for each place: back to reading the whole directory first"""
import os
from pathlib import Path

import pytest

from headrace.detected_languages import BudgetSpent, WalkBudget, detect_languages
from headrace.detection import _csharp_markers
from headrace.source_walk import walk_source_files

BIG = 300
SIZE = 20


class _Counting:
    """An iterator that counts what is drawn from it"""

    def __init__(self, count):
        self.count, self.drawn = count, 0

    def __iter__(self):
        return self

    def __next__(self):
        if self.drawn >= self.count:
            raise StopIteration
        self.drawn += 1
        return self.drawn


def test_take_raises_past_the_budget_and_draws_at_most_one_more():
    entries = _Counting(50)
    with pytest.raises(BudgetSpent):
        WalkBudget(10).take(entries)
    assert entries.drawn <= 11


def test_take_returns_a_listing_that_fits_exactly_then_raises_on_one_more():
    budget = WalkBudget(10)
    assert budget.take(iter(range(10))) == list(range(10))
    one = _Counting(1)
    with pytest.raises(BudgetSpent):
        budget.take(one)
    assert one.drawn <= 1


def test_take_of_an_empty_listing_on_an_exactly_used_budget_does_not_raise():
    budget = WalkBudget(3)
    budget.spend(3)
    assert budget.take(iter(())) == []


def test_take_on_an_overdrawn_budget_reads_nothing_and_raises():
    budget = WalkBudget(3)
    with pytest.raises(BudgetSpent):
        budget.spend(4)
    entries = _Counting(5)
    with pytest.raises(BudgetSpent):
        budget.take(entries)
    assert entries.drawn == 0


class _CountedScandir:
    """os.scandir's iterator with what is drawn counted per directory (the context-manager protocol and close kept)"""

    def __init__(self, inner, drawn: list):
        self._inner, self._drawn = inner, drawn

    def __iter__(self):
        return self

    def __next__(self):
        entry = next(self._inner)
        self._drawn.append(1)
        return entry

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._inner.close()


@pytest.fixture
def drawn_from(monkeypatch):
    """drawn_from(directory) -> the list that grows by one per entry drawn from that directory's listings"""
    real = os.scandir
    watched = {}

    def scandir(path="."):
        drawn = watched.get(os.path.realpath(os.fspath(path)))
        return real(path) if drawn is None else _CountedScandir(real(path), drawn)

    def watch(directory: Path) -> list:
        return watched.setdefault(os.path.realpath(directory), [])

    monkeypatch.setattr(os, "scandir", scandir)
    return watch


def _big(directory: Path, suffix: str = ".txt") -> Path:
    directory.mkdir(parents=True)
    for number in range(BIG):
        (directory / f"f{number:03}{suffix}").write_text("x\n", encoding="utf-8")
    return directory


def test_walk_source_files_stops_reading_the_directory_that_exhausts_the_budget(tmp_path, drawn_from):
    drawn = drawn_from(_big(tmp_path / "big", ".py"))
    with pytest.raises(BudgetSpent):
        walk_source_files(str(tmp_path), (".py",), gitignore=None, budget=WalkBudget(SIZE))
    assert 0 < len(drawn) <= SIZE + 1


def test_the_detection_walk_stops_reading_the_directory_that_exhausts_the_budget(tmp_path, drawn_from):
    """Three levels down, below the build files the root steps look for outside the budget (levels 1 and 2)"""
    drawn = drawn_from(_big(tmp_path.joinpath("a", "b", "c", "big")))
    assert detect_languages(tmp_path, gitignore=None, budget=SIZE).truncated
    assert 0 < len(drawn) <= SIZE + 1


def test_the_root_files_of_a_predicate_stop_reading_when_the_budget_runs_out(tmp_path, drawn_from):
    """detection._root_files lists a candidate directory the detection walk has already listed with the same budget,
    so detect_languages cannot reach it with the big directory unread: driven through its caller, the C# predicate"""
    drawn = drawn_from(_big(tmp_path / "big"))
    with pytest.raises(BudgetSpent):
        _csharp_markers(tmp_path, gitignore=None, at="big", budget=WalkBudget(SIZE))
    assert 0 < len(drawn) <= SIZE + 1


def test_the_search_below_a_candidate_stops_reading_when_the_budget_runs_out(tmp_path, drawn_from):
    """The level search (detection._source_file_within) below a C# candidate three levels down (below what the root
    steps look at) reaches a directory deeper than the detection walk lists (levels 0-5)"""
    candidate = tmp_path.joinpath("x", "y", "cs")
    candidate.mkdir(parents=True)
    (candidate / "app.csproj").write_text("<Project/>\n", encoding="utf-8")
    drawn = drawn_from(_big(candidate.joinpath("1", "2", "3", "big")))
    assert detect_languages(tmp_path, gitignore=None, budget=SIZE).truncated
    assert 0 < len(drawn) <= SIZE + 1
