"""The designer's letter 10 (a) of 2026-12-22 (section 10): when a project
marker that is no rules file (an empty sub/package.json) makes its own directory the project root below a directory
whose rules file is therefore not used, EVERY result says so, not standard error alone: the text, the JSON, the SARIF
and the MCP answers each carry a record naming the marker, the root it chose and the rules file not used ("a silence
never reads as a pass"). No verdict moves. The record is decided in one place, where the root is chosen
(project_roots.root_below_rules), and reaches every output by the road of every other record (result_notes: skips, and
its line among skipped_checks). The twins: no record where the marker's directory has a rules file of its own, where
no project above has one, where --config names that very file, and on the roads that do not take such a root (the MCP
tools of the project's own workspace root, and the hook, which takes git's top).

The tree is the one of the question (section 10): .headrace/rules.yaml at the top forbids views -> repositories with
views = sub/**; sub/package.json is {}; sub/x.py imports src.repositories.store."""
import json
import subprocess
import sys

import pytest

from headrace.cli import main

RULES = ('layers:\n  - name: views\n    pattern: "sub/**"\n    forbidden_dependencies: [repositories]\n'
         '  - name: repositories\n    pattern: "src/repositories/**"\n    forbidden_dependencies: []\n')
VIEW = "from src.repositories.store import get\n\n\ndef show():\n    return get()\n"
TREE = {".headrace/rules.yaml": RULES, "sub/package.json": "{}", "sub/x.py": VIEW,
        "src/__init__.py": "", "src/repositories/__init__.py": "",
        "src/repositories/store.py": "def get():\n    return 1\n"}
# The record's line among skipped_checks, as its note gives it (result_notes.Cut.note: its source, its words and what is
# not used), and the fields that name the marker, the root it chose and the rules file not used
NOTE = ("sub/package.json: makes sub the project root; the rules file .headrace/rules.yaml of the project above it is "
        "not used")
FIELDS = {"cause": "role", "source": "sub/package.json", "covers": "sub",
          "words": "makes sub the project root",
          "consequence": "the rules file .headrace/rules.yaml of the project above it is not used", "note": NOTE}


def _tree(root, files=None):
    for rel, text in (TREE if files is None else files).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _run(cwd, monkeypatch, capsys, *args):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _records(skips):
    """The records among skips that name a root chosen below a rules file (by their fields, never by their words)"""
    return [record for record in skips or ()
            if record.get("covers") == "sub" and record.get("source") == "sub/package.json"]


def _named(record):
    return {key: record.get(key) for key in FIELDS}


# ---------- the command line: a single file ----------

def test_the_json_of_a_single_file_carries_the_record_and_no_verdict_moves(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj")
    code, out, _ = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--format", "json")
    answer = json.loads(out)
    assert code == 0 and answer["go_ahead"] is True  # the built-in defaults judge, as before: no verdict moves
    assert [_named(record) for record in _records(answer.get("skips"))] == [FIELDS]
    assert answer["skipped_checks"].count(NOTE) == 1


def test_the_text_of_a_single_file_says_it_on_standard_output(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj")
    code, out, err = _run(root, monkeypatch, capsys, "check", "sub/x.py")
    assert code == 0
    assert f"Skipped: {NOTE}" in out.splitlines(), out
    # the note on standard error stays as it was (rule 4: add, keep the old)
    assert ("note: sub/package.json makes sub the project root; the rules file .headrace/rules.yaml of the project "
            "above it is not used") in err.splitlines()


def test_the_sarif_of_a_single_file_carries_the_record(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj")
    code, out, _ = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--format", "sarif")
    log = json.loads(out)
    notes = log["runs"][0]["invocations"][0]["toolExecutionNotifications"]
    found = [item for item in notes if item["message"]["text"] == NOTE]
    assert code == 0 and len(found) == 1, notes
    assert {key: found[0]["properties"].get(key) for key in FIELDS if key != "note"} == \
        {key: value for key, value in FIELDS.items() if key != "note"}


def test_report_of_a_single_file_names_it(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj")
    code, out, _ = _run(root, monkeypatch, capsys, "report", "sub/x.py", "--format", "json")
    assert code == 0 and NOTE in out, out


# ---------- the command line: check . from below the marker, and check of the directory ----------

@pytest.mark.parametrize("cwd,target", [("sub", "."), (".", "sub")], ids=["check_dot_below", "check_sub"])
def test_the_answer_of_a_directory_and_each_of_its_files_carry_the_record(tmp_path, monkeypatch, capsys, cwd,
                                                                          target):
    root = _tree(tmp_path / "proj")
    code, out, _ = _run(root / cwd, monkeypatch, capsys, "check", target, "--format", "json")
    answer = json.loads(out)
    assert code == 0 and answer["go_ahead"] is True
    assert [_named(record) for record in _records(answer.get("skips"))] == [FIELDS]  # the whole: once
    assert answer["skipped_checks"].count(NOTE) == 1
    files = answer.get("files") or []
    assert files and all([_named(record) for record in _records(entry.get("skips"))] == [FIELDS] for entry in files)


def test_the_text_of_check_dot_below_the_marker_says_it(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj")
    code, out, _ = _run(root / "sub", monkeypatch, capsys, "check", ".")
    assert code == 0 and out.splitlines().count(f"Skipped: {NOTE}") == 1, out


# ---------- the twins: no record where the rules above are used, or there are none ----------

def _no_record(answer):
    return not [record for record in answer.get("skips") or () if record.get("covers") == "sub"] and \
        not [note for note in answer.get("skipped_checks") or () if "the project root" in note]


def test_no_record_where_the_marker_has_rules_of_its_own(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj", {**TREE, "sub/.headrace/rules.yaml": "layers: []\n"})
    code, out, err = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--format", "json")
    assert code == 0 and _no_record(json.loads(out)) and "the project root" not in err


def test_no_record_where_no_project_above_has_rules(tmp_path, monkeypatch, capsys):
    files = {rel: text for rel, text in TREE.items() if rel != ".headrace/rules.yaml"}
    root = _tree(tmp_path / "proj", {**files, "pyproject.toml": ""})
    code, out, err = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--format", "json")
    assert code == 0 and _no_record(json.loads(out)) and "the project root" not in err


def test_no_record_where_config_names_the_rules_above(tmp_path, monkeypatch, capsys):
    """--config names the rules above, so they are in use: their dangerous-call error judges sub/x.py (a layer of the
    question's rules would not: its pattern sub/** is read under the root sub, where the file is x.py)"""
    rules = "layers: []\nforbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"
    root = _tree(tmp_path / "proj", {".headrace/rules.yaml": rules, "sub/package.json": "{}",
                                     "sub/x.py": "def f(x):\n    return eval(x)\n"})
    code, out, _ = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--format", "json",
                        "--config", ".headrace/rules.yaml")
    answer = json.loads(out)
    assert code == 1 and answer["go_ahead"] is False and _no_record(answer)  # the named rules judge


def test_without_the_marker_the_rules_judge_and_there_is_no_record(tmp_path, monkeypatch, capsys):
    """The control case of the question: sub/package.json away, the project's rules judge the file"""
    files = {rel: text for rel, text in TREE.items() if rel != "sub/package.json"}
    root = _tree(tmp_path / "proj", files)
    code, out, _ = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--format", "json")
    answer = json.loads(out)
    assert code == 1 and answer["go_ahead"] is False and _no_record(answer)


# ---------- the one place: the decider of the root gives the record ----------

def test_the_decider_gives_the_record_and_none_for_its_twins(tmp_path):
    from headrace.project_roots import root_below_rules
    root = _tree(tmp_path / "proj").resolve()
    record = root_below_rules(root / "sub", "package.json")
    assert record is not None and (record.cause, record.source, record.covers, record.note()) == \
        ("role", "sub/package.json", "sub", NOTE)
    assert record.checks == ()  # every check of every file below it was made under the built-in rules
    assert root_below_rules(root / "sub") == record  # the marker the directory holds, when not given
    assert root_below_rules(root / "sub", ".headrace/rules.yaml") is None
    assert root_below_rules(root / "sub", "package.json", lambda _: str(root / ".headrace/rules.yaml")) is None
    alone = _tree(tmp_path / "alone", {"sub/package.json": "{}", "sub/x.py": VIEW}).resolve()
    assert root_below_rules(alone / "sub", "package.json") is None


# ---------- the hook takes git's top: a planted marker moves no root there ----------

@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def test_the_hook_judges_by_the_project_s_rules_and_says_no_root(tmp_path, monkeypatch, capsys, git_env):
    root = _tree(tmp_path / "repo")
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True, capture_output=True)
    code, out, err = _run(root, monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 1, out  # git's top is the root: the project's rules forbid the import
    assert "the project root" not in out and "the project root" not in err


# ---------- the MCP tools ----------

def test_the_mcp_tools_of_the_workspace_root_judge_by_its_rules_and_say_no_root(tmp_path, monkeypatch):
    """The MCP server's root is its workspace root (mcp_roots): a planted marker below it chooses no root there"""
    from _mcp_client import close_all
    from _nested_session import Session
    root = _tree(tmp_path / "proj").resolve()
    try:
        client = Session("env", root, monkeypatch, tmp_path / "start")
        payload = client.ask("check_file", {"file_path": "sub/x.py"})
        client.close()
    finally:
        close_all()
    assert payload["go_ahead"] is False and _no_record(payload)


@pytest.fixture(scope="module")
def nested(tmp_path_factory):
    from _nested_tree import build
    return build(tmp_path_factory.mktemp("k5l1b"))


def test_a_nested_checkout_without_rules_is_named_in_the_mcp_answer_as_on_the_command_line(nested, tmp_path,
                                                                                           monkeypatch):
    """A linked worktree with no rules file of its own (wtnorules) below the project's root is the root of a call into
    it on both roads (ruling W30); the project's rules file is then not used, and both answers name it alike"""
    from _mcp_client import close_all
    from _nested_session import SESSIONS, Session
    from _nested_tree import NO_RULES, VIEW, cli_json
    expected = {"cause": "role", "source": f"{NO_RULES}/.git", "covers": NO_RULES,
                "note": (f"{NO_RULES}/.git: makes {NO_RULES} the project root; the rules file .headrace/rules.yaml of "
                         "the project above it is not used")}
    cli = cli_json(nested, f"{NO_RULES}/{VIEW}")
    assert [{key: record.get(key) for key in expected} for record in cli.get("skips") or ()
            if record.get("covers") == NO_RULES] == [expected]
    for session in SESSIONS:
        try:
            client = Session(session, nested, monkeypatch, tmp_path / f"start-{session}")
            payload = client.ask("check_file", {"file_path": f"{NO_RULES}/{VIEW}"})
            client.close()
        finally:
            close_all()
        assert [{key: record.get(key) for key in expected} for record in payload.get("skips") or ()
                if record.get("covers") == NO_RULES] == [expected], session
        assert payload["skipped_checks"].count(expected["note"]) == 1


def test_a_nested_checkout_with_rules_of_its_own_is_not_named(nested, tmp_path, monkeypatch):
    from _mcp_client import close_all
    from _nested_session import Session
    from _nested_tree import KINDS, VIEW
    path = KINDS["wt_plain"]
    try:
        client = Session("env", nested, monkeypatch, tmp_path / "start")
        payload = client.ask("check_file", {"file_path": f"{path}/{VIEW}"})
        client.close()
    finally:
        close_all()
    assert payload["go_ahead"] is False
    assert not [note for note in payload.get("skipped_checks") or () if "the project root" in note]


# ---------- pre-commit inside a git submodule (row N-224): git's top is the submodule's, below the rules above ----------

def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), "-c", "protocol.file.allow=always", *args], check=True,
                   capture_output=True)


def _submodule(tmp_path, rules_above=True, own_rules=False):
    """A superproject (with the question's rules file, or none) holding the git submodule sub, in which x.py (the
    question's file) is staged; the submodule has a rules file of its own with own_rules"""
    lib = _tree(tmp_path / "lib", {"README": "lib\n", **({".headrace/rules.yaml": "layers: []\n"} if own_rules else {})})
    _git(lib, "init", "-q")
    _git(lib, "add", "-A")
    _git(lib, "commit", "-qm", "lib")
    files = {rel: text for rel, text in TREE.items() if not rel.startswith("sub/")}
    if not rules_above:
        files = {**{rel: text for rel, text in files.items() if rel != ".headrace/rules.yaml"}, "pyproject.toml": ""}
    top = _tree(tmp_path / "super", files)
    _git(top, "init", "-q")
    _git(top, "add", "-A")
    _git(top, "commit", "-qm", "super")
    _git(top, "submodule", "add", "-q", str(lib), "sub")
    _git(top, "commit", "-qm", "the submodule")
    (top / "sub" / "x.py").write_text(VIEW, encoding="utf-8")
    _git(top / "sub", "add", "x.py")
    # and changed again after it was staged, so that pre-commit without --staged (the working tree against the
    # staging area) has a file to check too
    (top / "sub" / "x.py").write_text(VIEW + "\n\ndef more():\n    return 2\n", encoding="utf-8")
    return top


# What chose the root is told by the road that chose it (the lead's ruling on N-223): for pre-commit, git's top; no
# file is named as the chooser
SUB_NOTE = ("the project root sub was taken from the top of its git repository; the rules file .headrace/rules.yaml of "
            "the project above it is not used")


@pytest.mark.parametrize("mode", [("--staged",), ()], ids=["staged", "working_tree"])
def test_pre_commit_in_a_submodule_says_the_rules_above_are_not_used(tmp_path, monkeypatch, capsys, git_env, mode):
    top = _submodule(tmp_path)
    code, out, _ = _run(top / "sub", monkeypatch, capsys, "pre-commit", *mode)
    assert code == 0, out  # the submodule's top is the root, judged by the built-in rules as before: no verdict moves
    assert out.splitlines().count(f"Skipped: {SUB_NOTE}") == 1, out


def test_the_decider_names_git_s_top_for_pre_commit(tmp_path, git_env):
    from headrace.project_roots import root_below_rules
    top = _submodule(tmp_path).resolve()
    from headrace.project_roots import BY_GIT_TOP
    record = root_below_rules(top / "sub", taken_from=BY_GIT_TOP)
    assert record is not None and (record.source, record.covers, record.note()) == ("", "sub", SUB_NOTE)
    marker = root_below_rules(top / "sub")  # the single-file road: the marker the directory holds chose it
    assert (marker.source, marker.covers) == ("sub/.git", "sub")


@pytest.mark.parametrize("rules_above,own_rules", [(True, True), (False, False)], ids=["own_rules", "no_rules_above"])
def test_pre_commit_in_a_submodule_says_nothing_of_a_root_in_the_twins(tmp_path, monkeypatch, capsys, git_env,
                                                                       rules_above, own_rules):
    top = _submodule(tmp_path, rules_above=rules_above, own_rules=own_rules)
    code, out, err = _run(top / "sub", monkeypatch, capsys, "pre-commit", "--staged")
    assert code == 0 and "the project root" not in out and "the project root" not in err, out


def test_pre_commit_still_says_a_switched_off_directory_once(tmp_path, monkeypatch, capsys, git_env):
    """The filter that keeps a directory not entered off pre-commit's Skipped lines (its file's summary says it) is
    asked by the record's kind (source_walk.not_entered), so it keeps the root's record on them"""
    from headrace.source_walk import not_entered
    from headrace.project_roots import root_below_rules
    top = _submodule(tmp_path).resolve()
    assert not_entered(root_below_rules(top / "sub")) is False
    from headrace.core_scope import skipped_directory_reason
    (top / "src" / "views").mkdir(parents=True)
    (top / "src" / "views" / "CMakeCache.txt").write_text("", encoding="utf-8")
    reason = skipped_directory_reason(top, "src/views/page.py")
    assert reason is not None and not_entered(reason) is True


# ---------- the MCP server's own root below a rules file (row N-223): what chose it is told by the session ----------

MCP_WORDS = {"start": "the directory the MCP server was started in", "env": "HEADRACE_PROJECT",
             "roots": "the MCP client's workspace root"}


def _mcp_answer(kind, root, monkeypatch, tmp_path, rel="x.py"):
    """check_file of rel in a session whose root is root, chosen by kind: the start directory (no roots, no
    HEADRACE_PROJECT), HEADRACE_PROJECT, or the client's workspace root"""
    from _mcp_client import INITIALIZED, Client, call, close_all, initialize
    from _nested_session import Session
    try:
        if kind == "start":
            monkeypatch.delenv("HEADRACE_PROJECT", raising=False)
            monkeypatch.chdir(root)
            client = Client()
            client.send(initialize(roots=False), INITIALIZED)
            assert client.recv()["id"] == 1
            client.send(call(7, "check_file", {"file_path": rel}))
            payload = json.loads(client.recv(timeout=60)["result"]["content"][0]["text"])
        else:
            session = Session(kind, root, monkeypatch, tmp_path / "start")
            payload = session.ask("check_file", {"file_path": rel})
        return payload
    finally:
        close_all()


@pytest.mark.parametrize("kind", ["start", "env", "roots"])
def test_an_mcp_root_below_a_rules_file_is_named_with_what_chose_it(tmp_path, monkeypatch, kind):
    files = {rel: text for rel, text in TREE.items() if rel != "sub/package.json"}  # no marker below the rules
    root = _tree(tmp_path / "proj", files).resolve()
    payload = _mcp_answer(kind, root / "sub", monkeypatch, tmp_path)
    note = (f"the project root sub was taken from {MCP_WORDS[kind]}; the rules file .headrace/rules.yaml of the "
            "project above it is not used")
    records = [record for record in payload.get("skips") or () if record.get("covers") == "sub"]
    assert [(record["cause"], record["source"], record["note"]) for record in records] == [("role", "", note)]
    assert payload["skipped_checks"].count(note) == 1
    assert payload["go_ahead"] is True  # the built-in rules judge, as before: no verdict moves


@pytest.mark.parametrize("kind", ["start", "env", "roots"])
@pytest.mark.parametrize("twin", ["own_rules", "no_rules_above"])
def test_an_mcp_root_says_nothing_in_the_twins(tmp_path, monkeypatch, kind, twin):
    files = {rel: text for rel, text in TREE.items() if rel != "sub/package.json"}
    if twin == "own_rules":
        files["sub/.headrace/rules.yaml"] = "layers: []\n"
    else:
        files = {**{rel: text for rel, text in files.items() if rel != ".headrace/rules.yaml"}, "pyproject.toml": ""}
    root = _tree(tmp_path / "proj", files).resolve()
    payload = _mcp_answer(kind, root / "sub", monkeypatch, tmp_path)
    assert "error" not in payload and _no_record(payload)


# ---------- the independent look of 2026-12-22 (k5l1b-1, -2, -7) ----------

def test_a_nested_checkout_under_headrace_config_naming_the_rules_above_says_nothing(nested, tmp_path, monkeypatch):
    """k5l1b-1: HEADRACE_CONFIG names the project's rules file, so the nested checkout's guard reads it: the record
    asks the guard's own rules in use, as --config is asked on the command line, and says nothing"""
    from _mcp_client import close_all
    from _nested_session import SESSIONS, Session
    from _nested_tree import NO_RULES, VIEW
    monkeypatch.setenv("HEADRACE_CONFIG", str(nested / ".headrace" / "rules.yaml"))
    for session in SESSIONS:
        try:
            client = Session(session, nested, monkeypatch, tmp_path / f"start-{session}")
            payload = client.ask("check_file", {"file_path": f"{NO_RULES}/{VIEW}"})
            client.close()
        finally:
            close_all()
        assert payload["go_ahead"] is False, session  # the named rules judge
        assert not [note for note in payload.get("skipped_checks") or () if "the project root" in note], session


API_NOTE = ("the project root sub was taken from the path given to the Python API; the rules file .headrace/rules.yaml "
            "of the project above it is not used")


def test_the_python_api_names_a_root_below_an_unused_rules_file(tmp_path):
    """k5l1b-2: the API's root is the path its caller gives, as HEADRACE_PROJECT's is the path a person sets: the same
    record, telling what chose it"""
    from headrace import Headrace
    files = {rel: text for rel, text in TREE.items() if rel != "sub/package.json"}
    root = _tree(tmp_path / "proj", files).resolve()
    result = Headrace(str(root / "sub")).check_file("x.py")
    assert [(record.cause, record.source, record.covers, record.note()) for record in result.skips
            if record.covers == "sub"] == [("role", "", "sub", API_NOTE)]
    assert result.skipped_checks.count(API_NOTE) == 1 and result.go_ahead is True
    named = Headrace(str(root / "sub"), config_path=str(root / ".headrace" / "rules.yaml")).check_file("x.py")
    assert not [record for record in named.skips if record.covers == "sub"]  # the rules above are in use: none


def test_a_record_of_the_root_does_not_outlive_its_cause_in_a_session(tmp_path, monkeypatch):
    """k5l1b-7: the record is decided for each call, never kept by the scan's map: once the rules file above is gone,
    the next answer of the same session says nothing of it"""
    from _mcp_client import close_all
    from _nested_session import Session
    files = {rel: text for rel, text in TREE.items() if rel != "sub/package.json"}
    root = _tree(tmp_path / "proj", files).resolve()
    try:
        client = Session("roots", root / "sub", monkeypatch, tmp_path / "start")
        first = client.ask("check_file", {"file_path": "x.py"})
        (root / ".headrace" / "rules.yaml").unlink()
        second = client.ask("check_file", {"file_path": "x.py"})
        client.close()
    finally:
        close_all()
    assert [record for record in first.get("skips") or () if record.get("covers") == "sub"]
    assert _no_record(second)
