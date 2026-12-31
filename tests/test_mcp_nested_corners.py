"""Ruling W30 of 2026-11-15: the corner cases of a target inside a linked worktree (symbolic links on the way, a
nested root inside the outer project's Git or Headrace directory, the caches, the guards of nested roots kept, a guard
that cannot be built)."""
import sys
import os

import pytest

from _mcp_client import close_all
from _nested_session import PATH_TOOLS, TOOLS, Session, arguments
from _nested_tree import KINDS, VIEW, build


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


@pytest.fixture
def outer(tmp_path):
    return build(tmp_path / "t")


def _files(directory):
    """Every file under directory with its bytes"""
    return {path.relative_to(directory).as_posix(): path.read_bytes()
            for path in sorted(directory.rglob("*")) if path.is_file()}


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_symbolic_link_on_the_way_leads_to_the_checkout_it_points_into(outer, tmp_path, monkeypatch, tool):
    (outer / "link").symlink_to(outer / KINDS["wt_ignored"], target_is_directory=True)
    client = Session("roots", outer, monkeypatch, tmp_path / "start")
    payload = client.ask(tool, arguments(tool, f"link/{VIEW}", written="link/src/views/via_link.py"))
    client.close()
    assert payload["project_path"] == str(outer / KINDS["wt_ignored"])
    assert payload.get("go_ahead", False) is False and payload.get("is_forbidden", True) is True
    assert not (outer / KINDS["wt_ignored"] / "src/views/via_link.py").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_a_link_out_of_the_project_into_a_checkout_answers_as_before(tmp_path, monkeypatch):
    """A checkout outside the session's project is never a nested one: the path violation check_file gives in its
    result (Q6 row a: a verdict tool answers an unusable path there)"""
    outer = build(tmp_path / "t")
    elsewhere = build(tmp_path / "elsewhere")
    (outer / "away").symlink_to(elsewhere / KINDS["wt_plain"], target_is_directory=True)
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    payload = client.ask("check_file", {"file_path": f"away/{VIEW}"})
    client.close()
    assert "project_path" not in payload and payload["go_ahead"] is False
    assert [(v["type"], "outside the project" in v["message"]) for v in payload["violations"]] == [("path", True)]


@pytest.mark.parametrize("inside", [".git/x", ".headrace/x"])
def test_a_nested_root_inside_the_outer_projects_git_or_headrace_directory_is_not_taken(outer, tmp_path, monkeypatch,
                                                                                    inside):
    """Even a real linked worktree there (made by git worktree add) keeps main's refusal"""
    from _nested_tree import git
    git(outer, "worktree", "add", "-q", "--detach", inside)
    assert (outer / inside / ".git").is_file()
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    payload = client.ask("safe_write", {"file_path": f"{inside}/src/views/w.py", "content": "def w():\n    return 1\n"})
    client.close()
    assert "project_path" not in payload and payload["success"] is False and payload["action"] == "rejected"
    assert payload["error"].startswith("refusing to write to a hidden path")


def test_a_nested_root_keeps_its_scan_cache_to_itself(outer, tmp_path, monkeypatch):
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    client.ask("check_file", {"file_path": "src/views/ok.py"})
    cache = outer / ".headrace" / "cache"
    held = _files(cache)
    for kind in KINDS.values():
        for tool in PATH_TOOLS[:4]:
            client.ask(tool, arguments(tool, f"{kind}/{VIEW}"))
    client.close()
    assert held and _files(cache) == held
    for kind in KINDS.values():
        assert (outer / kind / ".headrace" / "cache" / "scan_cache.json").is_file()


def test_the_guard_of_a_nested_root_is_built_once(outer, tmp_path, monkeypatch):
    from headrace import mcp_server
    built = []
    real = mcp_server._guard_at
    monkeypatch.setattr(mcp_server, "_guard_at", lambda path: built.append(path) or real(path))
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    for _ in range(3):
        for tool in TOOLS:
            client.ask(tool, arguments(tool, f"{KINDS['wt_plain']}/{VIEW}", written=f"{KINDS['wt_plain']}/n.txt"))
        client.ask("pre_flight_check", arguments("pre_flight_check", "src/views/ok.py"))
    client.close()
    assert built == [str(outer), str(outer / KINDS["wt_plain"])]


@pytest.mark.parametrize("tool", TOOLS)
def test_a_nested_root_whose_guard_cannot_be_built_checks_nothing_and_writes_nothing(outer, tmp_path, monkeypatch,
                                                                                    tool):
    from headrace import mcp_server
    real = mcp_server._guard_at

    def failing(path):
        if os.path.basename(path) == "wtplain":
            raise OSError("no access")
        return real(path)
    monkeypatch.setattr(mcp_server, "_guard_at", failing)
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    response_text = client.text(tool, arguments(tool, f"wtplain/{VIEW}", written="wtplain/src/views/w.py"))
    client.close()
    assert response_text.count("cannot check wtplain/src/views/") == 1
    assert f"the nested Git checkout {outer / 'wtplain'}: OSError: no access" in response_text
    assert not (outer / "wtplain/src/views/w.py").exists()


def test_a_path_target_of_check_dependency_is_read_in_the_same_checkout(outer, tmp_path, monkeypatch):
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    by_outer = client.ask("check_dependency", {"source": f"wtplain/{VIEW}",
                                               "target": "wtplain/src/repositories/store.py"})
    by_root = client.ask("check_dependency", {"source": f"wtplain/{VIEW}", "target": "src/repositories/store.py"})
    client.close()
    for payload in (by_outer, by_root):
        assert (payload["target"], payload["target_layer"], payload["is_forbidden"]) == (
            "src/repositories/store.py", "repositories", True)



def test_the_guards_of_nested_roots_are_the_eight_most_recently_used(outer, tmp_path, monkeypatch):
    """Follow-up (b): nine worktrees in turn drop the first one's guard; it is built again at its next use and gives
    the same answer; a checkout used again in between stays kept"""
    from headrace import mcp_server
    from _nested_tree import git, rules
    built = []
    real = mcp_server._guard_at
    monkeypatch.setattr(mcp_server, "_guard_at", lambda path: built.append(path) or real(path))
    names = [f"many/c{i}" for i in range(9)]
    for name in names:
        git(outer, "worktree", "add", "-q", name)
        (outer / name / ".headrace/rules.yaml").write_text(rules(30), encoding="utf-8")
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    ask = lambda name: client.text("pre_flight_check", arguments("pre_flight_check", f"{name}/{VIEW}"))  # noqa: E731
    first = ask(names[0])
    for name in names[1:8]:
        ask(name)
    ask(names[1])  # used again: now the most recent
    ask(names[8])  # the ninth: drops the least recently used, c0
    again = ask(names[0])
    ask(names[1])
    client.close()
    assert again == first and '"go_ahead": false' in first
    assert built == [str(outer)] + [str(outer / name) for name in names] + [str(outer / names[0])]


@pytest.mark.parametrize("tool", TOOLS)
def test_a_file_directly_at_the_top_of_a_worktree_is_checked_by_the_worktree(outer, tmp_path, monkeypatch, tool):
    """The review's survivor: the target's own directory is the worktree's root"""
    from _nested_tree import BAD
    wt = outer / KINDS["wt_plain"]
    (wt / "top.py").write_text(BAD, encoding="utf-8")
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    payload = client.ask(tool, arguments(tool, "wtplain/top.py", written="wtplain/top_w.py"))
    client.close()
    assert payload["project_path"] == str(wt)
    assert payload.get("source", payload.get("file", "top.py")) == "top.py"
    if tool == "safe_write":  # no layer covers the top: the worktree's rules let it through, into the worktree
        assert payload["message"] == "file written: top_w.py" and (wt / "top_w.py").is_file()


def test_a_worktree_inside_a_session_whose_root_is_itself_a_linked_worktree(outer, tmp_path, monkeypatch):
    """The outer root a linked worktree: its common git directory proves a worktree below it"""
    from _nested_tree import BAD, git, rules
    root = outer / KINDS["wt_plain"]
    git(outer, "worktree", "add", "-q", "--detach", str(root / "inner"))
    (root / "inner/.headrace/rules.yaml").write_text(rules(30), encoding="utf-8")
    (root / "inner" / VIEW).write_text(BAD, encoding="utf-8")
    client = Session("roots", root, monkeypatch, tmp_path / "start")
    payload = client.ask("pre_flight_check", arguments("pre_flight_check", f"inner/{VIEW}"))
    client.close()
    assert payload["project_path"] == str(root / "inner") and payload["go_ahead"] is False
    assert "file exceeds 30 lines (35 lines)" in [v["message"] for v in payload["violations"]]


@pytest.mark.parametrize("tool", ["safe_write", "enforcement_check"])
def test_a_call_into_a_worktree_does_not_make_the_outer_project_read_its_enforcement_file_again(outer, tmp_path,
                                                                                              monkeypatch, tool):
    """The outer project's enforcement layer stays as first read in the session (as on main), also after the
    enforcement layer of a worktree was used: a relaxed .headrace/enforcement.json is not applied by going back and
    forth"""
    from _nested_tree import BAD
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    first = client.ask(tool, {"file_path": "src/views/a.py", "content": BAD})
    (outer / ".headrace/enforcement.json").write_text('{"enforcement": {"enabled": false}}', encoding="utf-8")
    client.ask(tool, {"file_path": f"{KINDS['wt_plain']}/src/views/w.py", "content": "def w():\n    return 1\n"})
    again = client.ask(tool, {"file_path": "src/views/b.py", "content": BAD})
    client.close()
    key = "success" if tool == "safe_write" else "passed"
    assert first[key] is False and again[key] is False and not (outer / "src/views/b.py").exists()
    assert again.get("action", again.get("action_taken")) == first.get("action", first.get("action_taken"))


RELAXED = "size:\n  max_file_lines: 1000\nforbidden_patterns:\n  dangerous_calls: false\nlayers: []\n"


def test_a_worktree_rebuilt_on_a_changed_rules_file_says_so(outer, tmp_path, monkeypatch):
    """Review item M1 (ruling 2, the second way): a worktree's guard dropped (eight kept) and built again after its
    rules file was relaxed applies the new file, and every answer of that guard (and of the next one built after
    another drop) says so truthfully; until then the
    answers keep the rules as read and say that the file changed; the outer project keeps its rules"""
    from _nested_tree import BAD, git, rules
    from headrace.config_enforcement import RULES_FILE_CHANGED, WORKTREE_RULES_REREAD
    names = [f"many/c{i}" for i in range(9)]
    for name in names:
        git(outer, "worktree", "add", "-q", "--detach", name)
        (outer / name / ".headrace/rules.yaml").write_text(rules(30), encoding="utf-8")
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    write = lambda path: client.ask("safe_write", {"file_path": path, "content": BAD})  # noqa: E731
    first = write("many/c0/src/views/a.py")
    (outer / "many/c0/.headrace/rules.yaml").write_text(RELAXED, encoding="utf-8")
    (outer / ".headrace/rules.yaml").write_text(RELAXED, encoding="utf-8")
    kept = write("many/c0/src/views/b.py")
    for name in names[1:]:
        client.ask("check_file", {"file_path": f"{name}/src/__init__.py"})
    rebuilt = write("many/c0/src/views/c.py")
    again = client.ask("pre_flight_check", {"file_path": "many/c0/src/views/d.py", "code": BAD})
    for name in names[1:]:
        client.ask("check_file", {"file_path": f"{name}/src/__init__.py"})
    third = client.ask("pre_flight_check", {"file_path": "many/c0/src/views/d.py", "code": BAD})
    outer_answer = write("src/views/e.py")
    client.close()
    assert first["action"] == "blocked" and "rules_file_note" not in first
    assert kept["action"] == "blocked" and kept["rules_file_note"] == RULES_FILE_CHANGED
    assert rebuilt["action"] == "written" and rebuilt["rules_file_note"] == WORKTREE_RULES_REREAD
    assert again["rules_file_note"] == WORKTREE_RULES_REREAD
    assert third["rules_file_note"] == WORKTREE_RULES_REREAD  # compared with the first read, not the last
    assert outer_answer["action"] == "blocked" and outer_answer["rules_file_note"] == RULES_FILE_CHANGED
    assert "project_path" not in outer_answer


def test_the_rules_note_of_an_answer_comes_from_the_guard_that_gave_it(outer, tmp_path, monkeypatch):
    """The review's survivor: a changed worktree rules file notes the worktree's answers only, a changed outer rules
    file the outer answers only"""
    from _nested_tree import BAD
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    ask = lambda path: client.ask("pre_flight_check", {"file_path": path, "code": BAD})  # noqa: E731
    ask("src/views/a.py")
    ask(f"{KINDS['wt_plain']}/{VIEW}")
    (outer / KINDS["wt_plain"] / ".headrace/rules.yaml").write_text(RELAXED, encoding="utf-8")
    nested_changed, outer_same = ask(f"{KINDS['wt_plain']}/{VIEW}"), ask("src/views/a.py")
    (outer / ".headrace/rules.yaml").write_text(RELAXED, encoding="utf-8")
    (outer / KINDS["wt_ignored"] / ".headrace").mkdir(exist_ok=True)
    outer_changed, other_nested = ask("src/views/a.py"), ask(f"{KINDS['wt_ignored']}/{VIEW}")
    client.close()
    assert "rules_file_note" in nested_changed and "rules_file_note" not in outer_same
    assert "rules_file_note" in outer_changed and "rules_file_note" not in other_nested
