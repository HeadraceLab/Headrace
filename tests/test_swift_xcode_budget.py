"""The budget of read_pbxproj (swift_xcode._Budget): the order and the amounts of its draws for one project, pinned
before the per-target loop is cut into steps (self-compliance design B-swift, section 4.5), so that the cut keeps
every draw where it was. read_pbxproj reads _Budget as a global of swift_xcode, so a recording subclass reaches it.
Then the steps of the cut, each stopping when the budget runs out inside it."""
import pytest

from _xcode_projects import FRAMEWORK, UNIT, folder, target, xcode_project
from headrace import swift_xcode
from headrace.swift_xcode import read_pbxproj


def _recording(draws):
    class _Recording(swift_xcode._Budget):
        def spend(self, count):
            draws.append(("spend", count))
            return super().spend(count)

        def produce(self, characters):
            draws.append(("produce", characters))
            return super().produce(characters)

    return _Recording


# Two targets: Core compiles a file and owns the folder Shared, which excludes one entry for it and names one for
# Tests; Tests compiles a file, adds the entry of Shared it is named in, and depends on Core
PROJECT = xcode_project(
    [target("Core", ["Core/Core.swift"], FRAMEWORK, owns=["Shared"]),
     target("Tests", ["Tests/CoreTests.swift"], UNIT, dependencies=["Core"])],
    [folder("Shared", {"Core": ["Old.swift"], "Tests": ["Fixtures/Data.swift"]}, explicit=["Assets"])])


def test_the_budget_is_drawn_in_the_same_order_and_amounts(monkeypatch):
    draws = []
    monkeypatch.setattr(swift_xcode, "_Budget", _recording(draws))
    model = read_pbxproj(PROJECT)
    assert model["targets"]["Tests"]["additions"] == {"Shared": ["Fixtures/Data.swift"]}
    assert model["targets"]["Core"]["folders"] == {"Shared": ["Old.swift", "Assets"]}
    assert model["targets"]["Tests"]["dependencies"] == ["Core"]
    assert draws == EXPECTED


# The resolved paths of the main group's children (the group itself, the two files, the folder); then per target: its
# Sources phase and its file; the folders it adds to, then the folders it owns, each with its entries; its dependencies
EXPECTED = [
    ("produce", 0), ("produce", 15), ("produce", 21), ("produce", 6),
    # Core
    ("spend", 1), ("produce", 15),
    ("spend", 3), ("produce", 6), ("produce", 10), ("produce", 7),
    ("spend", 0),
    # Tests
    ("spend", 1), ("produce", 21),
    ("spend", 2), ("produce", 6), ("produce", 20),
    ("spend", 1),
]


# The steps of the per-target read (self-compliance design B-swift, section 4.5): each returns None (_add_members
# False) when the budget runs out inside it, and read_pbxproj then gives no targets and over_budget
class _Failing(swift_xcode._Budget):
    """An ample budget whose draw number fail_at (counted from 1) fails; 0 never fails"""

    def __init__(self, fail_at: int = 0):
        super().__init__(len(PROJECT))
        self.draws, self.fail_at = 0, fail_at

    def _draw(self, allowed: bool) -> bool:
        self.draws += 1
        return allowed and self.draws != self.fail_at

    def spend(self, count):
        return self._draw(super().spend(count))

    def produce(self, characters):
        return self._draw(super().produce(characters))


def _read():
    """The records, the project, the resolved paths, the synchronized folders and exception sets of PROJECT, and its
    target ids by name"""
    records, root_object = swift_xcode._objects(PROJECT)
    project = swift_xcode._project(records, root_object)
    resolved = swift_xcode._paths(records, project.get("mainGroup"), "", _Failing())
    folders, exceptions = swift_xcode._synchronized(records, resolved)
    ids = {records[ident]["name"]: ident for ident in project["targets"]}
    return records, project, resolved, folders, exceptions, ids


def _owned(records, folders, ident):
    groups = records[ident].get("fileSystemSynchronizedGroups") or ()
    return dict.fromkeys(group for group in groups if group in folders)


def test_the_target_names_are_the_named_native_targets_in_order():
    records, project, _, _, _, ids = _read()
    assert swift_xcode._target_names(records, project) == {ids["Core"]: "Core", ids["Tests"]: "Tests"}


@pytest.mark.parametrize("fail_at", [1, 2])
def test_the_source_files_stop_when_the_budget_runs_out(fail_at):
    records, _, resolved, _, _, ids = _read()
    budget = _Failing(fail_at)
    assert swift_xcode._source_files(records, resolved, records[ids["Core"]], budget) is None
    assert budget.draws == fail_at
    assert swift_xcode._source_files(records, resolved, records[ids["Core"]], _Failing()) == ["Core/Core.swift"]


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_the_additions_stop_when_the_budget_runs_out(fail_at):
    records, _, _, folders, exceptions, ids = _read()
    sets, owned = exceptions[ids["Tests"]], _owned(records, folders, ids["Tests"])
    budget = _Failing(fail_at)
    assert swift_xcode._additions(folders, sets, owned, budget) is None and budget.draws == fail_at
    assert swift_xcode._additions(folders, sets, owned, _Failing()) == {"Shared": ["Fixtures/Data.swift"]}


@pytest.mark.parametrize("fail_at", [1, 2, 3, 4])
def test_the_exclusions_stop_when_the_budget_runs_out(fail_at):
    records, _, _, folders, exceptions, ids = _read()
    sets, owned = exceptions[ids["Core"]], _owned(records, folders, ids["Core"])
    budget = _Failing(fail_at)
    assert swift_xcode._exclusions(records, folders, sets, owned, budget) is None and budget.draws == fail_at
    assert swift_xcode._exclusions(records, folders, sets, owned, _Failing()) == {"Shared": ["Old.swift", "Assets"]}


def test_the_members_are_added_once_each_until_the_budget_runs_out():
    entries = ["A.swift"]
    assert swift_xcode._add_members(entries, "Shared", ["A.swift", "B.swift", "B.swift", "../x"], _Failing()) is True
    assert entries == ["A.swift", "B.swift"]
    budget = _Failing(2)
    assert swift_xcode._add_members(entries, "Shared", ["C.swift", "D.swift", "E.swift"], budget) is False
    assert entries == ["A.swift", "B.swift", "C.swift"] and budget.draws == 2


def test_the_dependencies_stop_when_the_budget_runs_out():
    records, project, _, _, _, ids = _read()
    names = swift_xcode._target_names(records, project)
    assert swift_xcode._dependencies(records, names, records[ids["Tests"]], _Failing(1)) is None
    assert swift_xcode._dependencies(records, names, records[ids["Tests"]], _Failing()) == ["Core"]


@pytest.mark.parametrize("fail_at", range(1, len(EXPECTED) + 1))
def test_a_budget_that_runs_out_at_any_draw_reads_as_over_budget(monkeypatch, fail_at):
    budgets = []
    monkeypatch.setattr(swift_xcode, "_Budget", lambda size: budgets.append(_Failing(fail_at)) or budgets[-1])
    assert read_pbxproj(PROJECT) == {"targets": {}, "over_budget": True}
    assert budgets[0].draws == fail_at
    if fail_at > 4:
        records, project, resolved, _, _, _ = _read()
        assert swift_xcode._targets(records, project, resolved, _Failing(fail_at - 4)) is None
