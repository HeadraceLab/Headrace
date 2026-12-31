"""A manifest the one reader refuses is named in the result (line R-C; the lead's ruling of 2026-12-18 on M1 of the
second look, on the designer's sentences "non-regular non-source files refused with a warning", "Each is either
'cannot be loaded' or 'not used, and said so'" and whole: "The
recurring condition is the one you already wrote into the list: a pattern dropped, a budget reached or a file not used
must be **named in the result**, never dropped in silence."). A Cargo.toml, go.mod, composer.json or package.json that is a socket or a directory at its place (made by
stat only: a socket's open fails at once, a directory is never opened) is named, with the reason and never its
contents, in the result of every road: the command line's text, JSON and Markdown of check and report, the MCP tools
check_project and check_file, and the Python API; once for a check; the verdict and the exit code are those of the
same run with the note muted (a warning: "not used, and said so"; the lead's ruling F of 2026-12-18 on F6 of the third
look)."""
import json
import socket
import sys

import pytest

from headrace import Headrace, cli

pytestmark = pytest.mark.skipif(not hasattr(socket, "AF_UNIX") or sys.platform == "win32",
                                reason="UNIX sockets (POSIX)")

CASES = {
    "rust": ("Cargo.toml", "src/lib.rs", "pub fn a() -> i32 { 1 }\n", "its crates are not used to resolve Rust imports"),
    "go": ("go.mod", "main.go", "package main\n\nfunc main() {}\n", "its module is not used to resolve Go imports"),
    "php": ("composer.json", "src/A.php", "<?php\nnamespace App;\nclass A {}\n",
            "its autoload tables are not used to resolve PHP imports"),
    "js": ("package.json", "index.js", "module.exports = 1;\n",
           "its workspace packages are not used to resolve JS/TS imports"),
}
SHAPES = ("socket", "directory")


@pytest.fixture
def project(tmp_path, monkeypatch, request):
    """(root, the manifest's name, the source file, the note expected) for request.param = (language, shape); the
    socket is bound by a relative name in the project (a UNIX socket's path is short) and closed at the end"""
    language, shape = request.param
    manifest, source, text, what = CASES[language]
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / source).parent.mkdir(parents=True, exist_ok=True)
    (root / source).write_text(text, encoding="utf-8")
    monkeypatch.chdir(root)
    holder = None
    if shape == "socket":
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind(manifest)
    else:
        (root / manifest).mkdir()
    yield root, manifest, source, f"cannot read {manifest}: not a regular file; {what}"
    if holder is not None:
        holder.close()


PARAMS = [(language, shape) for language in CASES for shape in SHAPES]
IDS = [f"{language}-{shape}" for language, shape in PARAMS]


def _cli(argv, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


@pytest.mark.parametrize("project", PARAMS, ids=IDS, indirect=True)
@pytest.mark.parametrize("argv", [["check", "."], ["check", ".", "--format", "markdown"],
                                  ["report", "--format", "markdown"]], ids=["check-text", "check-markdown", "report-md"])
def test_the_command_line_names_the_refused_manifest_once_and_keeps_the_exit_code(project, argv, monkeypatch, capsys):
    root, manifest, _, note = project
    code, out = _cli(argv, monkeypatch, capsys)
    assert out.count(note) == 1, out
    assert code == 0


@pytest.mark.parametrize("project", PARAMS, ids=IDS, indirect=True)
def test_the_json_of_check_names_the_refused_manifest_once_and_keeps_the_verdict(project, monkeypatch, capsys):
    root, manifest, _, note = project
    code, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys)
    result = json.loads(out)
    assert result["skipped_checks"].count(note) == 1, result["skipped_checks"]
    assert (code, result["go_ahead"]) == (0, True)


@pytest.mark.parametrize("project", PARAMS, ids=IDS, indirect=True)
def test_the_json_of_report_names_the_refused_manifest(project, monkeypatch, capsys):
    root, manifest, _, note = project
    code, out = _cli(["report", "--format", "json"], monkeypatch, capsys)
    assert note in out and code == 0


@pytest.mark.parametrize("project", PARAMS, ids=IDS, indirect=True)
def test_the_mcp_tools_name_the_refused_manifest_and_keep_the_verdict(project):
    from headrace.tools import get_all_tools
    root, manifest, source, note = project
    tools = {tool.get_name(): tool for tool in get_all_tools()}
    guard = Headrace(str(root))
    answer = tools["check_project"].execute(guard, {})
    assert note in json.dumps(answer, default=str) and answer["go_ahead"] is True
    answer = tools["check_file"].execute(guard, {"file_path": source})
    assert note in json.dumps(answer, default=str) and answer["go_ahead"] is True


@pytest.mark.parametrize("project", PARAMS, ids=IDS, indirect=True)
def test_the_python_api_names_the_refused_manifest_in_a_result(project):
    root, manifest, source, note = project
    guard = Headrace(str(root))
    result = guard.check_file(source)
    assert result.skipped_checks.count(note) == 1 and result.go_ahead is True
    # Outside a check, Headrace.not_read_notes holds the notes every result of the guard has (the rules' settings, the
    # detection's); a manifest the scan refused is named in the results of the checks that use the scan (ruling A)


@pytest.mark.parametrize("project", [("rust", "directory")], ids=["rust-directory"], indirect=True)
def test_the_same_guard_names_a_mended_manifest_no_more_once_its_scan_has_read_it(project):
    """A note is as old as the data the check used (ruling A): the same guard, as an MCP session keeps it, names the
    refused manifest while its scan's map was built without it, and no more once the manifest is mended and the map
    has been built again from it (detection keeps no note for a name it does not read: brief w73, ruling 1)"""
    root, manifest, source, note = project
    guard = Headrace(str(root))
    assert note in guard.check_file(source).skipped_checks
    (root / manifest).rmdir()
    (root / manifest).write_text('[package]\nname = "p"\nversion = "0.1.0"\n', encoding="utf-8")
    assert note not in guard.check_file(source).skipped_checks
    assert note not in guard.not_read_notes


@pytest.mark.parametrize("shape", SHAPES)
def test_a_solution_file_that_is_no_regular_file_is_said_and_named(tmp_path, monkeypatch, capsys, shape):
    """The lead's ruling on L1 of the second look: a .sln at the root that is no regular file is no marker, and is said
    (a warning) and named in the result as every other manifest is"""
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "A.cs").write_text("namespace App { class A {} }\n", encoding="utf-8")
    monkeypatch.chdir(root)
    holder = None
    if shape == "socket":
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind("App.sln")
    else:
        (root / "App.sln").mkdir()
    try:
        code, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys)
    finally:
        if holder is not None:
            holder.close()
    note = "cannot read App.sln: not a regular file; its projects are not used to tell the project's languages"
    assert note in json.loads(out)["skipped_checks"] and code == 0


def test_a_note_of_given_content_is_named_in_that_checks_result_only(tmp_path, monkeypatch):
    """A fact about code GIVEN to a check (check_new_code, pre_flight_check, safe_write before it writes) is not a fact
    about the file on disk: result_notes.note_in_hand names it in the result of the check in hand, and in no later
    check (the lead's remark (a) of 2026-12-18)"""
    from headrace import core
    from headrace.result_notes import note_in_hand
    (tmp_path / ".git").mkdir()
    (tmp_path / "a.py").write_text("X = 1\n", encoding="utf-8")
    words = "a.py: a bound was reached in the given code; that part is not checked"
    real = core.CoreChecker._prepared_source
    calls = []

    def prepared(self, rel, code, language, project_map):
        if "BOUND" in code:
            calls.append(note_in_hand(words))
        return real(self, rel, code, language, project_map)
    monkeypatch.setattr(core.CoreChecker, "_prepared_source", prepared)
    guard = Headrace(str(tmp_path))
    assert words in guard.check_new_code("a.py", "BOUND = 1\n").skipped_checks and calls == [True]
    assert words not in guard.check_new_code("a.py", "Y = 2\n").skipped_checks
    assert words not in guard.check_file("a.py").skipped_checks
    assert note_in_hand(words) is False  # no check in hand: nothing to carry it


def test_a_note_leaves_the_road_in_the_one_character_rule(tmp_path, monkeypatch, capsys):
    """Text of the repository in a note (a file's name, words a caller hands in) leaves result_notes as visible.visible
    writes it: a control character or a line feed as its escape, on one line, at the road's one exit (notes_in_hand), for
    a note of a file and a note in hand alike (the lead's word of 2026-12-18, line R-A's cause)"""
    from headrace.result_notes import check_in_hand, note_in_hand, notes_in_hand
    with check_in_hand():
        note_in_hand("cannot read A\x1b[31m\nB.sln: not a regular file; \x07said\nhere")
        note_in_hand("in hand \x1b[0m\nline")
        found = notes_in_hand()
    assert found == ("cannot read A\\x1b[31m\\nB.sln: not a regular file; \\x07said\\nhere", "in hand \\x1b[0m\\nline")
    holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    (tmp_path / "q" / ".git").mkdir(parents=True)
    (tmp_path / "q" / "A.cs").write_text("namespace App { class A {} }\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path / "q")
    holder.bind("X\x1b\n.sln")
    try:
        code, out = _cli(["check", "."], monkeypatch, capsys)
        code, raw = _cli(["check", ".", "--format", "json"], monkeypatch, capsys)
    finally:
        holder.close()
    assert "cannot read X\\x1b\\n.sln: not a regular file" in out and "\x1b" not in out
    # JSON would carry the raw character as its own escape (\u001b); the note gives the visible form there too
    assert any(item.startswith("cannot read X\\x1b\\n.sln: ") for item in json.loads(raw)["skipped_checks"])


@pytest.mark.parametrize("language", ["rust", "go", "php"])
def test_a_manifest_larger_than_its_cap_is_named_in_the_result(tmp_path, language):
    """A manifest over its cap is refused with the warning of an oversize manifest (the designer: manifests over 1 MB
    refused with a warning) and, as every refused manifest, named in the result ("a budget reached or a file not used
    must be named in the result"), with the same words; the verdict is that of the project without it"""
    from headrace.repository_files import FILE_KINDS
    manifest, source, text, what = CASES[language]
    kind = {"rust": "cargo_manifest", "go": "go_mod", "php": "composer"}[language]
    cap = FILE_KINDS[kind].cap
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / source).parent.mkdir(parents=True, exist_ok=True)
    (root / source).write_text(text, encoding="utf-8")
    (root / manifest).write_bytes(b" " * (cap + 1))
    result = Headrace(str(root)).check_file(source)
    note = f"{manifest} is larger than {cap} bytes; {what}"
    assert result.skipped_checks.count(note) == 1, result.skipped_checks
    assert result.go_ahead is True


MUTED_ROADS = ["check-text", "check-json", "check-markdown", "report-json", "report-markdown", "mcp", "api"]


def _verdict(road, root, source, monkeypatch, capsys):
    """(exit code or None, the verdict) of one road: the go-ahead and risk score where the output carries them"""
    if road == "mcp":
        from headrace.tools import get_all_tools
        answer = {t.get_name(): t for t in get_all_tools()}["check_project"].execute(Headrace(str(root)), {})
        return None, (answer["go_ahead"], answer.get("risk_score"))
    if road == "api":
        result = Headrace(str(root)).check_file(source)
        return None, (result.go_ahead, result.risk_score)
    command, fmt = road.split("-")
    argv = [command, "."] if command == "check" else [command]
    code, out = _cli(argv + ([] if fmt == "text" else ["--format", fmt]), monkeypatch, capsys)
    if fmt == "json":
        data = json.loads(out)
        return code, (data.get("go_ahead"), data.get("risk_score"), data.get("verdict"))
    return code, None


@pytest.mark.parametrize("project", [("rust", "directory"), ("php", "socket")], ids=["rust-directory", "php-socket"],
                         indirect=True)
@pytest.mark.parametrize("road", MUTED_ROADS)
def test_the_verdict_and_exit_code_are_those_of_the_same_run_with_the_note_muted(project, road, monkeypatch, capsys):
    """The note changes nothing but itself: each road's exit code and verdict with the note are those of the same run
    with the note muted (the reader's hand-off of the refusal to the collector in hand made a no-op)"""
    from headrace import repository_files
    root, manifest, source, note = project
    named = _verdict(road, root, source, monkeypatch, capsys)
    monkeypatch.setattr(repository_files, "_hand", lambda words: False)
    muted = _verdict(road, root, source, monkeypatch, capsys)
    assert named == muted


def test_detections_composer_json_is_said_and_named_without_a_path_of_this_machine(tmp_path, monkeypatch, caplog,
                                                                                    capsys):
    """The composer.json detection reads at the root, refused (a directory), is said and named by its name in the
    project, never by a path of this machine (the second look's L1 and the account's "warnings name the file without a
    machine path"; the third look's l-01)"""
    import logging
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "A.php").write_text("<?php\nnamespace App;\nclass A {}\n", encoding="utf-8")
    (root / "composer.json").mkdir()
    monkeypatch.chdir(root)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        code, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys)
    said = [record.getMessage() for record in caplog.records if "composer.json" in record.getMessage()]
    words = "cannot read composer.json: not a regular file; its autoload tables are not used to tell the project's languages"
    assert words in json.loads(out)["skipped_checks"]
    assert str(tmp_path) not in out and not any(str(tmp_path) in message for message in said), said


@pytest.mark.parametrize("shape", SHAPES)
def test_a_refused_source_file_is_the_checks_file_error_and_no_note(tmp_path, monkeypatch, capsys, shape):
    """Only a kind marked named is noted: a source file that is no regular file is the check's own file error in a
    directory check, never also a note "cannot read b.py: ..." (the third look's l-02)"""
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "a.py").write_text("X = 1\n", encoding="utf-8")
    monkeypatch.chdir(root)
    holder = None
    if shape == "socket":
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind("b.py")
    else:
        (root / "b.py").mkdir()
    try:
        code, out = _cli(["check", ".", "--format", "json"], monkeypatch, capsys)
        notes = Headrace(str(root)).not_read_notes
    finally:
        if holder is not None:
            holder.close()
    assert not [item for item in json.loads(out)["skipped_checks"] if "b.py" in item]
    assert not [item for item in notes if "b.py" in item]


def test_a_refused_solution_file_is_said_once_per_state_in_the_process(tmp_path, caplog):
    """detection reads the root solution file on every guard; refused (a directory), it is said once while its state
    holds, as every kind marked once (the third look's l-03)"""
    import logging
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "A.cs").write_text("namespace App { class A {} }\n", encoding="utf-8")
    (root / "App.sln").mkdir()
    words = "cannot read App.sln: not a regular file; its projects are not used to tell the project's languages"
    with caplog.at_level(logging.WARNING, logger="headrace"):
        for _ in range(3):
            Headrace(str(root)).check_file("src/A.cs")
    assert [record.getMessage() for record in caplog.records].count(words) == 1


def test_a_kind_named_in_the_result_is_read_in_its_project():
    """A refusal of a named kind is named by its path in the project; read with no project (root None) it would carry
    a path of this machine, so the one reader refuses the call itself"""
    from headrace.repository_files import FILE_KINDS, read_repository_file
    named = [name for name, kind in FILE_KINDS.items() if kind.named]
    assert named
    for name in named:
        with pytest.raises(TypeError):
            read_repository_file(None, "/nowhere/" + name, FILE_KINDS[name])



@pytest.mark.parametrize("project", [("rust", "directory")], ids=["rust-directory"], indirect=True)
@pytest.mark.parametrize("detail", ["summary", "full"])
def test_mcp_scan_project_names_the_refused_manifest(project, detail):
    """scan_project's edges are built without the refused manifest: its answer ends with skipped_checks, the notes, as
    suggest_refactoring and analyze_architecture give them (the lead's ruling C of 2026-12-18)"""
    from headrace.tools import get_all_tools
    root, manifest, source, note = project
    from headrace.core_road import road
    tool = {t.get_name(): t for t in get_all_tools()}["scan_project"]
    with road():  # one tool call, as the MCP server opens it
        answer = tool.execute(Headrace(str(root)), {"detail": detail})
    assert note in answer.get("skipped_checks", []), answer.get("skipped_checks")


def test_every_kind_named_in_the_result_holds_its_words_in_its_own_row():
    """What a refused file of a named kind leaves unused is said in the kind's own row (FILE_KINDS), not at each caller,
    so no note is ever a cut sentence ending in "; " (the fourth look's F6, the lead's ruling 8 of w73)"""
    from headrace.repository_files import FILE_KINDS
    assert [name for name, kind in FILE_KINDS.items() if kind.named and not kind.what.strip()] == []


def test_the_one_reader_refuses_a_named_kind_with_no_words(tmp_path):
    from headrace.repository_files import FILE_KINDS, read_repository_file
    (tmp_path / "go.mod").mkdir()
    with pytest.raises(TypeError):
        read_repository_file(tmp_path, "go.mod", FILE_KINDS["go_mod"]._replace(what=""))


@pytest.mark.parametrize("blank", [" ", "\t\n"], ids=["spaces", "tab-and-newline"])
def test_the_one_reader_refuses_a_named_kind_whose_words_are_blank(tmp_path, blank):
    """Words of blanks only are no words: a note would end in "; " and say nothing (the fifth look's o5-11), whether
    the blanks are the row's or the caller's what"""
    from headrace.repository_files import FILE_KINDS, read_repository_file
    (tmp_path / "go.mod").mkdir()
    with pytest.raises(TypeError):
        read_repository_file(tmp_path, "go.mod", FILE_KINDS["go_mod"]._replace(what=blank))
    with pytest.raises(TypeError):
        read_repository_file(tmp_path, "go.mod", FILE_KINDS["go_mod"], what=blank)


@pytest.mark.parametrize("project", [("rust", "directory")], ids=["rust-directory"], indirect=True)
@pytest.mark.parametrize("detail", ["summary", "full"])
def test_mcp_dependency_report_names_the_refused_manifest(project, detail):
    """dependency_report's answer is built from the scan's map: it ends with the notes in either detail (w73 ruling 4)"""
    from headrace.core_road import road
    from headrace.tools import get_all_tools
    root, manifest, source, note = project
    tool = {t.get_name(): t for t in get_all_tools()}["dependency_report"]
    with road():
        answer = tool.execute(Headrace(str(root)), {"detail": detail})
    assert note in answer.get("skipped_checks", []), answer.get("skipped_checks")
