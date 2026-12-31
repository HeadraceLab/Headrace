"""The note that the rules changed, for the set of rules files (step D2 of rules per language; design 0.3, section 6;
the brief's list, line "The note that the rules changed"): every family file in use is watched with the same stamp,
a family file that appears or disappears after the session read the rules counts as a change, and the sentence names
the family file that changed; the worktree notes (first read, read again) cover the set. Without a family file the
sentences are main's."""
import json
import os

from headrace import Headrace, mcp_server
from headrace.config_enforcement import (BOTH_FILES_CHANGED, ENFORCEMENT_FILE_CHANGED, RULES_FILE_CHANGED,
                                       WORKTREE_RULES_REREAD, first_read, reread_note, rules_files_note)
from headrace.tools import get_all_tools

GO = "size:\n  max_file_lines: 400\n"
TAIL = "the session applies the rules as read at its start, and a restart of the MCP server applies the"


def _project(root, family=True):
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 300\n", encoding="utf-8")
    if family:
        (root / ".headrace" / "rules.go.yaml").write_text(GO, encoding="utf-8")
    return root


def _manager(root):
    guard = Headrace(str(root))
    guard.config  # the session reads its rules
    return guard._config_manager


def test_a_changed_family_file_is_noted_by_its_name(tmp_path):
    root = _project(tmp_path)
    manager = _manager(root)
    assert rules_files_note(manager) is None
    os.utime(root / ".headrace" / "rules.go.yaml", ns=(1, 1))  # a touch is no change
    assert rules_files_note(manager) is None
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 90\n", encoding="utf-8")
    assert rules_files_note(manager) == f"The rules file .headrace/rules.go.yaml changed after this session read it; {TAIL} file."
    (root / ".headrace" / "rules.go.yaml").write_text(GO, encoding="utf-8")
    assert rules_files_note(manager) is None


def test_a_family_file_that_appears_or_disappears_counts_as_a_change(tmp_path):
    root = _project(tmp_path)
    manager = _manager(root)
    (root / ".headrace" / "rules.js.yaml").write_text("naming:\n  files: kebab-case\n", encoding="utf-8")
    assert rules_files_note(manager) == f"The rules file .headrace/rules.js.yaml changed after this session read it; {TAIL} file."
    (root / ".headrace" / "rules.js.yaml").unlink()
    (root / ".headrace" / "rules.go.yaml").unlink()
    assert rules_files_note(manager) == f"The rules file .headrace/rules.go.yaml changed after this session read it; {TAIL} file."


def test_a_file_of_a_reserved_or_unknown_name_is_no_rules_file_in_use(tmp_path):
    root = _project(tmp_path)
    manager = _manager(root)
    (root / ".headrace" / "rules.java.yaml").write_text(GO, encoding="utf-8")
    (root / ".headrace" / "rules.old.yaml").write_text(GO, encoding="utf-8")
    assert rules_files_note(manager) is None


def test_several_changed_files_are_named_together(tmp_path):
    root = _project(tmp_path)
    manager = _manager(root)
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 90\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 200\n", encoding="utf-8")
    assert rules_files_note(manager) == ("The rules files .headrace/rules.yaml and .headrace/rules.go.yaml changed after "
                                         f"this session read them; {TAIL} files.")
    (root / ".headrace" / "rules.js.yaml").write_text(GO, encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text("{}", encoding="utf-8")
    assert rules_files_note(manager) == (
        "The rules files .headrace/rules.yaml, .headrace/rules.js.yaml and .headrace/rules.go.yaml and the enforcement file "
        f"(.headrace/enforcement.json) changed after this session read them; {TAIL} files.")


def test_a_family_file_and_the_enforcement_file(tmp_path):
    root = _project(tmp_path)
    manager = _manager(root)
    (root / ".headrace" / "rules.go.yaml").unlink()
    (root / ".headrace" / "enforcement.json").write_text("{}", encoding="utf-8")
    assert rules_files_note(manager) == ("The rules file .headrace/rules.go.yaml and the enforcement file "
                                         f"(.headrace/enforcement.json) changed after this session read them; {TAIL} files.")


def test_without_a_changed_family_file_the_sentences_are_main_s(tmp_path):
    for family in (True, False):
        root = _project(tmp_path / str(family), family)
        manager = _manager(root)
        (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 200\n", encoding="utf-8")
        assert rules_files_note(manager) == RULES_FILE_CHANGED
        (root / ".headrace" / "enforcement.json").write_text("{}", encoding="utf-8")
        assert rules_files_note(manager) == BOTH_FILES_CHANGED
        (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 300\n", encoding="utf-8")
        assert rules_files_note(manager) == ENFORCEMENT_FILE_CHANGED


def test_the_worktree_notes_cover_the_set(tmp_path):
    root = _project(tmp_path)
    first = first_read(_manager(root))
    assert reread_note(first) is None
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 90\n", encoding="utf-8")
    assert reread_note(first) == ("The rules file .headrace/rules.go.yaml of this worktree changed during the session, "
                                  "and its new content is applied to this worktree.")
    (root / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 200\n", encoding="utf-8")
    assert reread_note(first) == ("The rules files .headrace/rules.yaml and .headrace/rules.go.yaml of this worktree "
                                  "changed during the session, and their new content is applied to this worktree.")
    other = first_read(_manager(_project(tmp_path / "plain", family=False)))
    (tmp_path / "plain" / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 1\n", encoding="utf-8")
    assert reread_note(other) == WORKTREE_RULES_REREAD


def test_the_checking_tools_and_enforcement_status_carry_the_note(tmp_path, capsys):
    root = _project(tmp_path)
    guard = Headrace(str(root))
    mcp_server.server_instructions(guard)
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 90\n", encoding="utf-8")
    registry = {tool.get_name(): tool for tool in get_all_tools()}
    for name, args in (("enforcement_status", {}), ("check_file", {"file_path": "src/app.py"})):
        mcp_server.handle_request({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                                   "params": {"name": name, "arguments": args}}, guard, registry)
        answer = json.loads(json.loads(capsys.readouterr().out.strip())["result"]["content"][0]["text"])
        assert answer["rules_file_note"] == ("The rules file .headrace/rules.go.yaml changed after this session read "
                                             f"it; {TAIL} file."), name
