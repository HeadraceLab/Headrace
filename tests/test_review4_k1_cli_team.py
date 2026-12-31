"""Round 4, K1: team rules (team.py).

- FA-2: an unreadable or invalid rules or history file is not treated as an empty store; writes are refused and the original file stays unchanged; unknown fields are ignored;
- FA-3: writes do not follow symbolic links under .headrace (files outside the project are not overwritten), and export files are replaced atomically;
- FA-17: construction and read-only operations do not create .headrace; a missing project directory raises a clear exception;
- FA-18: a version that is not x.y.z, content that is not an object, get_history(limit=0) and similar cases return False / an empty list instead of raising.
"""
import json
import os
import sys

import pytest

from headrace.team import TeamCollaboration

needs_symlinks = pytest.mark.skipif(sys.platform == "win32", reason="requires symbolic links")


def rules_file(root):
    return root / ".headrace" / "team_rules.json"


def history_file(root):
    return root / ".headrace" / "rule_history.json"


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    team = TeamCollaboration(str(root))
    assert team.create_rule("naming", "d", {"functions": "snake_case"}, author="a")
    assert team.create_rule("size", "d", {"max_file_lines": 500}, author="a")
    return root


def edit_json(path, change):
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


# ---------- FA-2: a read failure does not wipe the rules ----------

def test_unknown_fields_are_ignored(project):
    edit_json(rules_file(project), lambda d: d["naming"]["versions"][0].update(signature="x"))
    edit_json(rules_file(project), lambda d: d["naming"].update(owner="team-a"))
    team = TeamCollaboration(str(project))
    assert team.load_error is None
    assert {r["name"] for r in team.list_rules()} == {"naming", "size"}
    assert team.create_rule("other", "d", {}, author="b") is True
    assert set(json.loads(rules_file(project).read_text(encoding="utf-8"))) == {"naming", "size", "other"}


BROKEN_RULES = {
    "not_json": "{broken",
    "top_level_list": "[1, 2]",
    "rule_not_object": json.dumps({"naming": [1]}),
    "versions_not_list": json.dumps({"naming": {"versions": {"a": 1}}}),
    "version_missing_field": json.dumps({"naming": {"versions": [{"version": "1.0.0"}]}}),
    "content_not_object": json.dumps({"naming": {"versions": [
        {"version": "1.0.0", "content": [1], "author": "a", "timestamp": "t", "hash": "h"}]}}),
    "bad_current_version": json.dumps({"naming": {"current_version": "2", "versions": [
        {"version": "1.0.0", "content": {}, "author": "a", "timestamp": "t", "hash": "h"}]}}),
    "authors_not_list": json.dumps({"naming": {"authors": "a"}}),
    "not_utf8": b"\xff\xfe{}",
}


@pytest.mark.parametrize("key", sorted(BROKEN_RULES))
def test_unreadable_rules_file_is_never_overwritten(project, key):
    content = BROKEN_RULES[key]
    if isinstance(content, bytes):
        rules_file(project).write_bytes(content)
    else:
        rules_file(project).write_text(content, encoding="utf-8")
    before = rules_file(project).read_bytes()
    history_before = history_file(project).read_bytes()
    team = TeamCollaboration(str(project))
    assert team.load_error, key
    assert "team_rules.json" in team.load_error
    assert str(project) not in team.load_error
    assert team.create_rule("new_rule", "d", {}, author="b") is False
    assert team.update_rule("naming", {"x": 1}, author="b") is False
    assert team.import_rules(str(project / "nothing.json"), author="b") is False
    assert rules_file(project).read_bytes() == before
    assert history_file(project).read_bytes() == history_before


@pytest.mark.parametrize("content", ["{broken", '{"a": 1}', "[1, 2]"])
def test_unreadable_history_file_is_never_overwritten(project, content):
    history_file(project).write_text(content, encoding="utf-8")
    rules_before = rules_file(project).read_bytes()
    team = TeamCollaboration(str(project))
    assert team.load_error and "rule_history.json" in team.load_error
    assert team.create_rule("new_rule", "d", {}, author="b") is False
    assert history_file(project).read_text(encoding="utf-8") == content
    assert rules_file(project).read_bytes() == rules_before
    # The rules themselves can still be viewed after a read failure
    assert {r["name"] for r in team.list_rules()} == {"naming", "size"}


def test_failed_write_leaves_memory_unchanged(project, monkeypatch):
    team = TeamCollaboration(str(project))
    from headrace import team as team_module

    def fail(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(team_module, "safe_write_text", fail)
    assert team.create_rule("new_rule", "d", {}, author="b") is False
    assert team.get_rule("new_rule") is None
    assert team.update_rule("naming", {"x": 1}, author="b") is False
    assert team.get_rule("naming")["current_version"] == "1.0.0"
    assert len(team.get_history()) == 2


# ---------- FA-3: symbolic links are not followed ----------

@needs_symlinks
@pytest.mark.parametrize("name", ["team_rules.json", "rule_history.json"])
def test_symlinked_data_file_is_not_followed(tmp_path, name):
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    os.symlink(outside, root / ".headrace" / name)
    team = TeamCollaboration(str(root))
    assert team.create_rule("r", "d", {}, author="a") is False
    assert outside.read_text(encoding="utf-8") == "{}"
    assert os.path.islink(root / ".headrace" / name)


@needs_symlinks
def test_symlinked_guard_directory_is_not_followed(tmp_path):
    outside = tmp_path / "outside_dir"
    outside.mkdir()
    root = tmp_path / "proj"
    root.mkdir()
    os.symlink(outside, root / ".headrace")
    team = TeamCollaboration(str(root))
    assert team.create_rule("r", "d", {}, author="a") is False
    assert list(outside.iterdir()) == []


@needs_symlinks
def test_export_replaces_a_symlink_instead_of_writing_through_it(project, tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    link = tmp_path / "export.json"
    os.symlink(victim, link)
    assert TeamCollaboration(str(project)).export_rules(str(link)) is True
    assert victim.read_text(encoding="utf-8") == "keep"
    assert not link.is_symlink()
    assert set(json.loads(link.read_text(encoding="utf-8"))["rules"]) == {"naming", "size"}


# ---------- FA-17: construction writes no files ----------

def test_construction_and_reads_do_not_create_files(tmp_path):
    root = tmp_path / "empty"
    root.mkdir()
    team = TeamCollaboration(str(root))
    assert team.list_rules() == [] and team.get_history() == [] and team.get_rule("x") is None
    assert list(root.iterdir()) == []
    assert team.create_rule("r", "d", {}, author="a") is True
    assert rules_file(root).is_file() and history_file(root).is_file()


def test_missing_project_directory_raises_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError) as info:
        TeamCollaboration(str(tmp_path / "missing"))
    assert "missing" in str(info.value)
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        TeamCollaboration(str(tmp_path / "file.txt"))
    assert not (tmp_path / "missing").exists()


# ---------- FA-18: robust against arbitrary content ----------

def test_update_and_resolve_with_malformed_version_do_not_raise(project):
    edit_json(rules_file(project), lambda d: d["naming"].update(current_version="2"))
    team = TeamCollaboration(str(project))
    assert team.update_rule("naming", {"a": 2}, author="b") is False
    assert team.resolve_conflict("naming", "1.0.0", "1.0.0", "merge", author="b") is False


@pytest.mark.parametrize("content", [[1, 2], "text", None, {"a": object()}, {1: "a", "b": 2}])
def test_non_object_or_unserialisable_content_is_rejected(project, content):
    team = TeamCollaboration(str(project))
    before = rules_file(project).read_bytes()
    assert team.create_rule("bad", "d", content, author="a") is False
    assert team.update_rule("naming", content, author="a") is False
    assert rules_file(project).read_bytes() == before
    assert team.get_rule("bad") is None


@pytest.mark.parametrize("limit, expected", [(0, 0), (-1, 0), (1, 1), (50, 2)])
def test_history_limit(project, limit, expected):
    assert len(TeamCollaboration(str(project)).get_history(limit=limit)) == expected


def test_update_does_not_reuse_an_existing_version_number(project):
    team = TeamCollaboration(str(project))
    assert team.update_rule("naming", {"v": 2}, author="b")  # 1.0.1
    edit_json(rules_file(project), lambda d: d["naming"].update(current_version="1.0.0"))
    team = TeamCollaboration(str(project))
    assert team.update_rule("naming", {"v": 3}, author="b") is True
    versions = [v["version"] for v in json.loads(rules_file(project).read_text(encoding="utf-8"))["naming"]["versions"]]
    assert len(versions) == len(set(versions)), versions


@pytest.mark.parametrize("payload", [
    "[1]",
    json.dumps({"rules": [1]}),
    json.dumps({"rules": {"r": [1]}}),
    json.dumps({"rules": {"r": {"content": [1]}}}),
    json.dumps({"rules": {"r": {"content": {}, "tags": "x"}}}),
    json.dumps({"rules": {"ok": {"content": {}}, "bad": {"content": "x"}}}),
])
def test_import_rejects_malformed_files_without_writing(project, tmp_path, payload):
    source = tmp_path / "import.json"
    source.write_text(payload, encoding="utf-8")
    before = rules_file(project).read_bytes()
    team = TeamCollaboration(str(project))
    assert team.import_rules(str(source), author="i") is False
    assert rules_file(project).read_bytes() == before
    assert team.get_rule("ok") is None


def test_import_writes_all_new_rules(project, tmp_path):
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"rules": {"a": {"content": {"x": 1}, "tags": ["t"]},
                                            "naming": {"content": {"y": 2}}}}), encoding="utf-8")
    team = TeamCollaboration(str(project))
    assert team.import_rules(str(source), author="i") is True
    reloaded = TeamCollaboration(str(project))
    assert reloaded.get_rule("a")["content"] == {"x": 1} and reloaded.get_rule("a")["tags"] == ["t"]
    assert reloaded.get_rule("naming")["content"] == {"functions": "snake_case"}  # existing rules are not overwritten
