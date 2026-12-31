"""Ruling W30 of 2026-11-15 (items 1 and 2): a target inside a nested Git checkout below the session's project (a
linked worktree, a submodule, a nested repository: the nearest directory between the target and the project root that
holds a .git entry) is checked by every MCP checking tool against that directory as its root, with its rules, as the
command line does; the answer names the root used (project_path). Both kinds of session: the server bound by
HEADRACE_PROJECT and a roots session whose root is the outer project."""
import pytest

from _mcp_client import close_all
from _nested_session import PATH_TOOLS, SESSIONS, TOOLS, Session, arguments
from _nested_tree import KINDS, NO_RULES, VIEW, build, cli_json, findings


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


@pytest.fixture(scope="module")
def tree(tmp_path_factory):
    """The trial project and what the command line answers for each nested checkout's bad file, asked from the outer
    project as `headrace check <path>` (the command line takes the nearest root on the way up)"""
    outer = build(tmp_path_factory.mktemp("w30"))
    from headrace.core_result_json import bounded_skips  # as an MCP answer gives the records of cuts (design K3)
    cli = {kind: bounded_skips(cli_json(outer, f"{path}/{VIEW}"))
           for kind, path in {**KINDS, "no_rules": NO_RULES}.items()}
    return outer, cli


def _verdict(payload):
    return (payload.get("go_ahead"), payload.get("risk_score"), payload.get("risk_level"))


def _cli_verdict(cli):
    return (cli["go_ahead"], cli["risk_score"], cli["risk_level"])


@pytest.mark.parametrize("tool", ("pre_flight_check", "check_new_code", "check_file", "enforcement_check"))
@pytest.mark.parametrize("kind", (*KINDS, "no_rules"))
@pytest.mark.parametrize("session", SESSIONS)
def test_a_file_in_a_nested_checkout_answers_as_the_command_line(tree, tmp_path, monkeypatch, session, kind, tool):
    outer, cli = tree
    nested = outer / (KINDS.get(kind) or NO_RULES)
    client = Session(session, outer, monkeypatch, tmp_path / "start")
    payload = client.ask(tool, arguments(tool, f"{nested.relative_to(outer).as_posix()}/{VIEW}"))
    client.close()
    assert payload["project_path"] == str(nested)
    assert _verdict(payload) == _cli_verdict(cli[kind]) and payload["go_ahead"] is False
    assert findings(payload) == findings(cli[kind])
    if tool == "check_file":
        assert {k: v for k, v in payload.items() if k != "project_path"} == cli[kind]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("session", SESSIONS)
def test_check_dependency_uses_the_nested_checkouts_layers(tree, tmp_path, monkeypatch, session, kind):
    outer, _ = tree
    client = Session(session, outer, monkeypatch, tmp_path / "start")
    payload = client.ask("check_dependency", arguments("check_dependency", f"{KINDS[kind]}/{VIEW}"))
    client.close()
    assert payload == {"source": VIEW, "target": "src.repositories.store", "source_layer": "views",
                       "target_layer": "repositories", "is_forbidden": True,
                       "recommendation": "the layer rules forbid this dependency; decouple through an interface",
                       "project_path": str(outer / KINDS[kind])}


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("session", SESSIONS)
def test_safe_write_writes_only_after_the_nested_checkouts_check(tmp_path, monkeypatch, session, kind):
    outer = build(tmp_path / "t")
    nested = outer / KINDS[kind]
    client = Session(session, outer, monkeypatch, tmp_path / "start")
    blocked = client.ask("safe_write", arguments("safe_write", f"{KINDS[kind]}/{VIEW}", written=f"{KINDS[kind]}/src/views/new.py"))
    good = client.ask("safe_write", {"file_path": f"{KINDS[kind]}/src/views/fine.py", "content": "def fine():\n    return 2\n"})
    client.close()
    assert blocked["success"] is False and blocked["action"] == "blocked" and blocked["project_path"] == str(nested)
    assert {"dependency", "size", "pattern"} <= {v["type"] for v in blocked["violations"]}
    assert "file exceeds 30 lines (35 lines)" in [v["message"] for v in blocked["violations"]]
    assert not (nested / "src/views/new.py").exists()
    assert good["success"] is True and good["action"] == "written" and good["project_path"] == str(nested)
    assert good["message"] == "file written: src/views/fine.py"
    assert (nested / "src/views/fine.py").read_text(encoding="utf-8") == "def fine():\n    return 2\n"


@pytest.mark.parametrize("tool", TOOLS)
def test_an_absolute_path_into_a_nested_checkout_is_checked_there(tree, tmp_path, monkeypatch, tool):
    outer, _ = tree
    nested = outer / KINDS["wt_ignored"]
    client = Session("roots", outer, monkeypatch, tmp_path / "start")
    written = str(nested / "src/views/abs_written.py")
    payload = client.ask(tool, arguments(tool, str(nested / VIEW), written=written))
    client.close()
    assert payload["project_path"] == str(nested)
    assert payload.get("is_forbidden", True) is True and payload.get("go_ahead", False) is False
    assert not (nested / "src/views/abs_written.py").exists()


@pytest.mark.parametrize("tool", PATH_TOOLS)
def test_a_new_file_in_a_new_directory_of_a_worktree_is_checked_there(tree, tmp_path, monkeypatch, tool):
    """A target that does not exist yet (nor its directory): the nearest checkout above it decides"""
    outer, _ = tree
    nested = outer / KINDS["wt_plain"]
    client = Session("env", outer, monkeypatch, tmp_path / "start")
    path = f"{KINDS['wt_plain']}/src/views/brand_new/{tool}.py"
    payload = client.ask(tool, arguments(tool, path, written=path) if tool != "check_file"
                         else arguments(tool, f"{KINDS['wt_plain']}/{VIEW}"))
    client.close()
    assert payload["project_path"] == str(nested)
    assert payload.get("go_ahead", False) is False and payload.get("success", False) is False
    assert not (nested / "src/views/brand_new").exists()


def test_a_roots_session_whose_root_is_the_worktree_answers_unchanged(tree, tmp_path, monkeypatch):
    """The session root itself is never a nested checkout of itself: no project_path, the answers as before"""
    outer, cli = tree
    client = Session("roots", outer / KINDS["wt_ignored"], monkeypatch, tmp_path / "start")
    payloads = {tool: client.ask(tool, arguments(tool, VIEW, written="src/views/unchanged.py")) for tool in TOOLS}
    client.close()
    assert all("project_path" not in payload for payload in payloads.values())
    assert payloads["check_file"] == cli["wt_ignored"]
    assert payloads["check_dependency"]["is_forbidden"] is True
    assert (payloads["pre_flight_check"]["go_ahead"], payloads["pre_flight_check"]["risk_score"]) == (False, 55)


def test_agents_md_says_a_file_in_a_worktree_is_checked_against_its_own_rules():
    """Item 4 of ruling W30, narrowed to linked worktrees after the review of wave 2"""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "docs" / "AGENTS.md").read_text(encoding="utf-8")
    assert ("- A file inside a linked worktree of the project's own Git repository below the project directory (for "
            "example the worktree you work in) is checked against that worktree's own root and rules, as `headrace "
            "check` does there; the result then names that root in `project_path`. A file inside a submodule or "
            "another nested repository is treated as a file of the project itself.\n") in text
