"""Invariant C of the lead's ruling of 2026-11-30 23:44 (the review's H3; the designer's Q3, reading 12): asking whether
a loaded file is there has three answers, yes, no and "cannot tell", and "cannot tell" is the state "cannot be loaded".
A `.headrace` that cannot be searched (mode 0, or listed and not searched), or any parent of a named rules file that
cannot be searched, gives the `rules_file` finding of each file it may hold, naming the directory that cannot be
searched, at every entry point the finding reaches: no file passes on the built-in defaults, and no command stops with
exit 2 for it any more (main f9d3107f: exit 2 and one sentence). Skipped where the mode does not stop a search (root)."""
import contextlib
import io
import json
import os
import stat
import sys

import pytest

from conformance.entry_calls import cli, git_staged, inside, instructions, tool
from headrace import Headrace

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")

RULES = ("language: [python, go]\nenforcement:\n  rules:\n    - {name: strict, check_type: pre-write, threshold: 10, "
         "blocking: true}\n")
STRICT = '{"enforcement": {"rules": [{"name": "strict", "check_type": "pre-write", "threshold": 10, "blocking": true}]}}'
GO = "package main\n\nfunc main() {\n\tprintln(1)\n}\n"
REASON = "the directory .headrace cannot be searched (Permission denied)"
RULES_WORDS = f"the rules file .headrace/rules.yaml cannot be loaded ({REASON}): no file passes"
ENFORCEMENT_WORDS = f"the enforcement file .headrace/enforcement.json cannot be loaded ({REASON}): no file passes"
FAMILY_WORDS = f"the rules file .headrace/rules.go.yaml cannot be loaded ({REASON}): no file of the family go passes"
# A directory of family files that cannot be listed: whether any is there cannot be told (the lead's ruling 2 of
# 2026-12-01 after 6e06840d): the finding on every file, no family named
UNLISTED = "the directory .headrace cannot be listed (Permission denied)"
LISTING_WORDS = (f"the family files .headrace/rules.<family>.yaml cannot be loaded ({UNLISTED}): no file passes until a "
                 "person repairs it")
CODE = "def other():\n    return 2\n"


def _unsearchable(directory) -> bool:
    try:
        os.stat(os.path.join(directory, "x"))
    except PermissionError:
        return True
    except OSError:
        return False
    return False


@contextlib.contextmanager
def closed(directory, mode):
    os.chmod(directory, mode)
    try:
        if not _unsearchable(directory):
            pytest.skip("the mode does not stop a search here")
        yield
    finally:
        os.chmod(directory, stat.S_IRWXU)


def make(root, enforcement=True, family=True):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    if family:
        (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_function_lines: 5\n", encoding="utf-8")
    if enforcement:
        (root / ".headrace" / "enforcement.json").write_text(STRICT, encoding="utf-8")
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "lib.py").write_text("def BadName():\n    return 2\n", encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "main.go").write_text(GO, encoding="utf-8")
    return root


MODES = pytest.mark.parametrize("mode", [0, 0o444], ids=["mode-0", "listed-not-searched"])


def _messages(violations):
    return [v["message"] for v in violations if v["type"] == "rules_file"]


def _expected(mode, file):
    """The findings a file's result carries: the rules file's and the enforcement file's; at mode 0 the directory
    cannot be listed either, so the family files' finding is on every file (no family named); the family file's for a
    Go file when the directory can be listed"""
    found = [RULES_WORDS, ENFORCEMENT_WORDS]
    return found + ([LISTING_WORDS] if not mode else [FAMILY_WORDS] if file.endswith(".go") else [])


# ---------- the one function: is it there (yes / no / cannot tell) ----------

def test_is_it_there_has_three_answers(tmp_path):
    from headrace.config_loaded_files import ABSENT, CANNOT_TELL, PRESENT, loaded_presence as presence
    make(tmp_path / "p")
    headrace_dir = tmp_path / "p" / ".headrace"
    assert presence(headrace_dir / "rules.yaml").answer == PRESENT
    assert presence(headrace_dir / "nothing.yaml").answer == ABSENT
    with closed(headrace_dir, 0):
        told = presence(headrace_dir / "rules.yaml")
        assert told.answer == CANNOT_TELL and told.reason == (
            f"the directory {headrace_dir} cannot be searched (Permission denied)"), told
        assert presence(headrace_dir / "rules.yaml", base=tmp_path / "p").reason == REASON


def test_cannot_tell_is_the_state_cannot_be_loaded(tmp_path):
    from headrace.config_loaded_files import UNLOADABLE, state_of
    root = make(tmp_path / "p")
    with closed(root / ".headrace", 0):
        state = state_of(root / ".headrace" / "rules.yaml", base=root)
        assert state.state == UNLOADABLE and state.failure.reason == REASON, state


# ---------- every entry point ----------

@MODES
@pytest.mark.parametrize("file", ["app.py", "main.go"])
def test_check_file(tmp_path, mode, file):
    root = make(tmp_path / "p")
    with closed(root / ".headrace", mode):
        code, out = cli(root, "check", file, "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), out
    found = _messages(answer["violations"])
    assert len(found) == len(_expected(mode, file)) and all(
        message.startswith(words) for message, words in zip(found, _expected(mode, file))), found


@MODES
def test_check_directory_and_report(tmp_path, mode):
    root = make(tmp_path / "p")
    with closed(root / ".headrace", mode):
        code, out = cli(root, "check", ".", "--format", "json")
        report_code, report = cli(root, "report", "--format", "markdown")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), out
    assert RULES_WORDS in report and report_code == 0, report  # report exits 0, as for every cause


@MODES
def test_pre_commit_refuses(tmp_path, mode):
    root = make(tmp_path / "p")
    git_staged(root, "app.py")
    with closed(root / ".headrace", mode):
        code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and "the rules file .headrace/rules.yaml cannot be loaded" in out, out


def _run_err(root, *argv):
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with inside(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved
    return code, out.getvalue(), err.getvalue()


@MODES
def test_rules_check_names_the_directory(tmp_path, mode):
    root = make(tmp_path / "p")
    with closed(root / ".headrace", mode):
        code, out, err = _run_err(root, "rules", "check")
    text = out + err
    assert code == 1 and "internal error" not in text, text
    assert ".headrace/rules.yaml" in text and REASON in text, text
    assert "no rules file" not in text, text


@MODES
def test_baseline_refuses_with_the_words(tmp_path, mode):
    root = make(tmp_path / "p")
    with closed(root / ".headrace", mode):
        code, out, err = _run_err(root, "baseline")
    assert code == 1 and f"error: {RULES_WORDS}" in err, out + err


@MODES
def test_the_mcp_tools(tmp_path, mode):
    root = make(tmp_path / "p")
    with closed(root / ".headrace", mode):
        said = instructions(root)
        checked = tool(root, "check_file", {"file_path": "lib.py"})
        written = tool(root, "safe_write", {"file_path": "new.py", "content": CODE})
        named = tool(root, "check_naming", {"code": CODE, "file_path": "new.py"})
    assert "built-in default rules (no rules file was found)" not in said, said
    assert "While" in said and "cannot be loaded" in said, said
    assert checked["go_ahead"] is False and checked["risk_score"] == 100, checked
    assert written.get("success") is not True and not (root / "new.py").exists(), written
    assert [note for note in named.get("notes", []) if note.startswith(RULES_WORDS)], named


@MODES
def test_the_api(tmp_path, mode):
    root = make(tmp_path / "p")
    with closed(root / ".headrace", mode):
        with inside(root):
            result = Headrace(str(root)).check_file("lib.py")
    assert not result.go_ahead and [v.message for v in result.violations if v.type == "rules_file"][:1] == [
        RULES_WORDS + " until a person repairs it (the agent's tools cannot write it); headrace rules check tells what "
        "is wrong"], result.violations


def test_a_named_rules_file_in_a_directory_that_cannot_be_searched(tmp_path):
    root = make(tmp_path / "p", enforcement=False, family=False)
    (root / "cfg").mkdir()
    (root / "cfg" / "custom.yaml").write_text(RULES, encoding="utf-8")
    with closed(root / "cfg", 0):
        code, out = cli(root, "check", "app.py", "--config", "cfg/custom.yaml", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), out
    assert _messages(answer["violations"]) == [
        "the rules file cfg/custom.yaml cannot be loaded (the directory cfg cannot be searched (Permission denied)): "
        "no file passes until a person repairs it (the agent's tools cannot write it); headrace rules check tells "
        "what is wrong",  # and the family files beside it, whose directory cannot be listed either (ruling 2)
        "the family files cfg/rules.<family>.yaml cannot be loaded (the directory cfg cannot be listed (Permission "
        "denied)): no file passes until a person repairs it (the agent's tools cannot write it); headrace rules check "
        "tells what is wrong"], answer["violations"]


def test_a_project_whose_headrace_can_be_searched_is_unchanged(tmp_path):
    root = make(tmp_path / "p")
    code, out = cli(root, "check", "app.py", "--format", "json")
    assert (code, _messages(json.loads(out)["violations"])) == (0, []), out


def test_the_directory_is_named_relative_to_the_project_from_any_current_directory(tmp_path):
    """The API asked from another directory names `.headrace`, not a path relative to where it runs"""
    root = make(tmp_path / "p")
    (tmp_path / "elsewhere").mkdir()
    with closed(root / ".headrace", 0):
        with inside(tmp_path / "elsewhere"):
            result = Headrace(str(root)).check_file(str(root / "lib.py"))
    found = [v.message for v in result.violations if v.type == "rules_file"]
    assert [message[:len(words)] for message, words in zip(found, (RULES_WORDS, ENFORCEMENT_WORDS))] == [
        RULES_WORDS, ENFORCEMENT_WORDS], found


GO_LONG = "package main\n\nfunc main() {\n\tx := 1\n\tx++\n\tx++\n\tx++\n\tx++\n\tx++\n\tprintln(x)\n}\n"


def test_a_session_that_could_not_list_headrace_finds_its_family_files_once_it_can(tmp_path, monkeypatch):
    """A listing that cannot be made is "cannot tell", not "no family file": the session, which tries the rules file
    again, lists the directory again and loads the family file that was there all along (Q2: it existed and could not
    be loaded), instead of holding the failed listing as empty"""
    from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload
    root = make(tmp_path / "p", enforcement=False)
    (root / "main.go").write_text(GO_LONG, encoding="utf-8")
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 3\n", encoding="utf-8")  # no parser needed
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    try:
        with closed(root / ".headrace", 0):
            client = Client()
            client.send(initialize(roots=False))
            client.recv()
            client.send(INITIALIZED)
        client.send(call(1, "check_file", {"file_path": "main.go"}))
        answer = tool_payload(client.recv(timeout=60))
    finally:
        close_all()
    assert "size" in [v["type"] for v in answer.get("violations", [])], answer  # rules.go.yaml: 3 lines a file



# ---------- a directory of family files that can be searched and not listed (mode 0o111): ruling 2 ----------

@contextlib.contextmanager
def unlisted(directory):
    os.chmod(directory, 0o111)
    try:
        try:
            os.listdir(directory)
            pytest.skip("the mode does not stop a listing here")
        except PermissionError:
            pass
        yield
    finally:
        os.chmod(directory, stat.S_IRWXU)


@pytest.mark.parametrize("file", ["app.py", "main.go"])
def test_an_unlisted_directory_holds_every_file_back_and_names_no_family(tmp_path, file):
    root = make(tmp_path / "p")
    with unlisted(root / ".headrace"):
        code, out = cli(root, "check", file, "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"]) == (1, False), out
    found = _messages(answer["violations"])
    assert len(found) == 1 and found[0].startswith(LISTING_WORDS), found


def test_an_unlisted_directory_in_rules_check_and_baseline(tmp_path):
    root = make(tmp_path / "p")
    with unlisted(root / ".headrace"):
        code, out, err = _run_err(root, "rules", "check")
        refused, _, said = _run_err(root, "baseline")
    assert code == 1 and UNLISTED in out + err, out + err
    assert refused == 1 and f"error: {LISTING_WORDS}" in said, said


def test_an_unlisted_directory_in_the_mcp_tools(tmp_path):
    root = make(tmp_path / "p")
    with unlisted(root / ".headrace"):
        said = instructions(root)
        checked = tool(root, "check_file", {"file_path": "lib.py"})
        named = tool(root, "check_naming", {"code": CODE, "file_path": "new.py"})
    assert "the family files .headrace/rules.<family>.yaml cannot be loaded" in said, said
    assert checked["go_ahead"] is False and LISTING_WORDS in json.dumps(checked), checked
    assert [note for note in named.get("notes", []) if note.startswith(LISTING_WORDS)], named


def test_a_session_that_could_not_list_loads_the_family_files_once_it_can_and_says_so(tmp_path, monkeypatch):
    from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload
    root = make(tmp_path / "p")
    (root / "main.go").write_text(GO_LONG, encoding="utf-8")
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  max_file_lines: 3\n", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    monkeypatch.chdir(root)
    try:
        with unlisted(root / ".headrace"):
            client = Client()
            client.send(initialize(roots=False))
            client.recv()
            client.send(INITIALIZED)
        client.send(call(1, "check_file", {"file_path": "main.go"}))
        answer = tool_payload(client.recv(timeout=60))
    finally:
        close_all()
    types = [v["type"] for v in answer.get("violations", [])]
    assert "size" in types and "rules_file" not in types, answer
    assert any("can now be listed" in note for note in answer.get("notes", [])), answer


@pytest.mark.parametrize("loop", [False, True], ids=["dead-link", "link-loop"])
def test_a_headrace_that_is_a_link_to_nowhere_holds_each_file_of_the_rules_back(tmp_path, loop):
    """The lead's ruling of 2026-12-02 06:10: the rules file, the enforcement file and the family files under such a
    .headrace cannot be told to be there; each gives its finding, naming the directory"""
    root = tmp_path / "p"
    root.mkdir()
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    os.symlink(".headrace" if loop else "nowhere", root / ".headrace")
    code, out = cli(root, "check", "app.py", "--format", "json")
    found = _messages(json.loads(out)["violations"])
    assert code == 1 and [m[:m.index(" (")] for m in found] == [
        "the rules file .headrace/rules.yaml cannot be loaded", "the enforcement file .headrace/enforcement.json cannot be loaded",
        "the family files .headrace/rules.<family>.yaml cannot be loaded"], found
    assert all("(the directory .headrace is a symbolic link that leads nowhere (" in m for m in found), found
