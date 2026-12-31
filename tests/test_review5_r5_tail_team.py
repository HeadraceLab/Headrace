"""Review round 5, r5-tail B-6: a team rules write either succeeds for both files, or leaves disk and
memory exactly as they were.

Previously _commit wrote team_rules.json and then rule_history.json: when the second step failed it
returned False, yet the new rule was already on disk but not in memory; the next successful write
then overwrote the disk with the old in-memory rules and silently deleted it.
"""
import errno
import json
import os
import sys

import pytest

from headrace import team as team_module
from headrace.team import HISTORY_FILE, RULES_FILE, TeamCollaboration


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    team = TeamCollaboration(str(root))
    assert team.create_rule("naming", "naming", {"style": "snake_case"}, author="a")
    assert team.create_rule("size", "size", {"max": 500}, author="a")
    return root


def _rules_on_disk(root):
    return sorted(json.loads((root / RULES_FILE).read_text(encoding="utf-8")))


def _snapshot(root):
    return {name: (root / name).read_bytes() if (root / name).exists() else None
            for name in (RULES_FILE, HISTORY_FILE)}


def _fail_writes(monkeypatch, *, history=True, rollback=False):
    """Make the history-file write fail; when rollback is True, the write that restores the rules file fails too (the first rules-file write succeeds as usual)"""
    real = team_module.safe_write_text
    rule_writes = []

    def fake(root, path, text, *args, **kwargs):
        name = os.fspath(path).replace("\\", "/")
        if history and name.endswith(HISTORY_FILE):
            raise OSError(errno.ENOSPC, "No space left on device")
        if name.endswith(RULES_FILE):
            rule_writes.append(text)
            if rollback and len(rule_writes) > 1:
                raise OSError(errno.ENOSPC, "No space left on device")
        return real(root, path, text, *args, **kwargs)

    monkeypatch.setattr(team_module, "safe_write_text", fake)
    return rule_writes


OPERATIONS = {
    "create": lambda t: t.create_rule("new1", "d", {"k": 1}, author="b"),
    "update": lambda t: t.update_rule("naming", {"style": "camelCase"}, author="b"),
    "resolve": lambda t: t.resolve_conflict("naming", "1.0.0", "1.0.0", "accept1", author="b"),
}


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_history_failure_restores_rules_file(project, monkeypatch, operation):
    team = TeamCollaboration(str(project))
    before = _snapshot(project)
    memory_before = (team.list_rules(), team.get_history())
    _fail_writes(monkeypatch)
    assert OPERATIONS[operation](team) is False
    assert _snapshot(project) == before, "the rules file must be restored when the history write fails"
    assert (team.list_rules(), team.get_history()) == memory_before


def test_import_history_failure_restores_rules_file(project, tmp_path, monkeypatch):
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"rules": {"imported": {"description": "d", "content": {"x": 1}}}}),
                      encoding="utf-8")
    team = TeamCollaboration(str(project))
    before = _snapshot(project)
    _fail_writes(monkeypatch)
    assert team.import_rules(str(source), author="b") is False
    assert _snapshot(project) == before
    assert team.get_rule("imported") is None


def test_next_successful_write_does_not_drop_anything(project, monkeypatch):
    """Review reproduction (V5): after a failed create and a later successful write, the rules on disk match what the user was told"""
    team = TeamCollaboration(str(project))
    _fail_writes(monkeypatch)
    assert team.create_rule("new1", "d", {}, author="b") is False
    assert _rules_on_disk(project) == ["naming", "size"]
    monkeypatch.undo()
    assert team.create_rule("new2", "d", {}, author="b") is True
    assert _rules_on_disk(project) == ["naming", "new2", "size"]
    fresh = TeamCollaboration(str(project))
    assert fresh.load_error is None
    assert {r["name"] for r in fresh.list_rules()} == {"naming", "new2", "size"}
    assert [h["rule"] for h in fresh.get_history()] == ["naming", "size", "new2"]


def test_first_write_failure_removes_the_new_rules_file(tmp_path, monkeypatch):
    """The project had no rules file before: when the history write fails, the freshly written rules file must be removed as well"""
    root = tmp_path / "fresh"
    root.mkdir()
    team = TeamCollaboration(str(root))
    _fail_writes(monkeypatch)
    assert team.create_rule("r", "d", {}, author="a") is False
    assert not os.path.lexists(root / RULES_FILE)
    assert not os.path.lexists(root / HISTORY_FILE)
    assert team.list_rules() == []


def test_rules_write_failure_touches_nothing(project, monkeypatch):
    team = TeamCollaboration(str(project))
    before = _snapshot(project)

    def fail(*args, **kwargs):
        raise OSError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(team_module, "safe_write_text", fail)
    assert team.create_rule("new1", "d", {}, author="b") is False
    assert _snapshot(project) == before


def test_failed_rollback_makes_the_instance_read_only(project, monkeypatch):
    """When restoring the rules file fails too, the rules on disk no longer match memory: the instance becomes read-only, so later writes cannot silently delete the rules on disk"""
    team = TeamCollaboration(str(project))
    _fail_writes(monkeypatch, rollback=True)
    assert team.create_rule("new1", "d", {}, author="b") is False
    assert _rules_on_disk(project) == ["naming", "new1", "size"]
    assert team.load_error and "team_rules.json" in team.load_error
    assert str(project) not in team.load_error, "the reason contains no absolute path"
    monkeypatch.undo()
    assert team.create_rule("new2", "d", {}, author="b") is False
    assert _rules_on_disk(project) == ["naming", "new1", "size"], "rules already on disk were not overwritten"


def test_failed_removal_on_first_write_makes_the_instance_read_only(tmp_path, monkeypatch):
    root = tmp_path / "fresh"
    root.mkdir()
    team = TeamCollaboration(str(root))
    _fail_writes(monkeypatch)

    def cannot_remove(path):
        raise OSError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(team_module, "_discard_file", cannot_remove)
    assert team.create_rule("r", "d", {}, author="a") is False
    assert team.load_error
    assert team.create_rule("s", "d", {}, author="a") is False


def test_unreadable_current_rules_file_aborts_before_writing(project, monkeypatch):
    """Before writing, the existing rules file must be read for recovery; if it cannot be read, nothing is written (no risk of an unrecoverable state)"""
    team = TeamCollaboration(str(project))
    before = _snapshot(project)

    def unreadable(root, path, *args, **kwargs):
        from headrace.repository_files import UNREADABLE, Loaded, Refusal
        error = OSError(errno.EIO, "Input/output error")
        return Loaded(None, Refusal(UNREADABLE, str(path), "Input/output error", error=error))

    # the one load of repository files (line K4), which answers a read that fails with its refusal
    monkeypatch.setattr(team_module, "load_repository_file", unreadable)
    assert team.create_rule("new1", "d", {}, author="b") is False
    assert _snapshot(project) == before


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="relies on POSIX permission bits; root ignores read-only restrictions")
def test_read_only_history_file_end_to_end(project):
    """No stubs: the history file is read-only (the exact scenario of review reproduction V5)"""
    history = project / HISTORY_FILE
    os.chmod(history, 0o444)
    try:
        team = TeamCollaboration(str(project))
        before = _snapshot(project)
        assert team.create_rule("new1", "d", {}, author="b") is False
        assert _snapshot(project) == before
    finally:
        os.chmod(history, 0o644)
    assert team.create_rule("new2", "d", {}, author="b") is True
    assert _rules_on_disk(project) == ["naming", "new2", "size"]
