"""The one reader of a file whose path the repository can shape (repository_files.read_repository_file, line R-C of
2026-12-12): before any open it looks at the path and refuses everything that is not a regular file once links are
resolved; it opens non-blocking and checks that the file it opened is the one it looked at; it reads up to the cap
of the file's kind; and it records every refusal itself, so that no caller can turn one into "nothing found".

A named pipe here is made in tmp_path and only looked at by this test, never opened by it; the calls that could
open one run under a hard time limit."""
import os
import stat
import sys
import threading

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="named pipes and symbolic links of POSIX")

LIMIT = 10


def _within_limit(work):
    """work() in a thread; the test fails, and never hangs, when it is still running after LIMIT seconds"""
    found = {}

    def run():
        try:
            found["value"] = work()
        except BaseException as error:  # noqa: BLE001 - handed to the test thread
            found["error"] = error

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(LIMIT)
    if thread.is_alive():
        pytest.fail(f"the reader blocked for more than {LIMIT} s")
    if "error" in found:
        raise found["error"]
    return found["value"]


def _kind(**changes):
    from headrace.repository_files import FILE_KINDS
    return FILE_KINDS["cargo_manifest"]._replace(**changes)


def test_a_regular_file_is_read(tmp_path):
    from headrace.repository_files import read_repository_file
    (tmp_path / "Cargo.toml").write_bytes(b"[package]\n")
    got = read_repository_file(tmp_path, "Cargo.toml", _kind())
    assert (got.data, got.refusal) == (b"[package]\n", None)


def test_an_absent_file_is_absent_and_not_recorded(tmp_path):
    from headrace.repository_files import read_repository_file, recorded_refusals
    with recorded_refusals() as refusals:
        got = read_repository_file(tmp_path, "Cargo.toml", _kind())
    assert (got.data, got.refusal.kind) == (None, "absent")
    assert refusals == []


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("through_link", [False, True], ids=["pipe", "link-to-pipe"])
def test_a_named_pipe_is_refused_before_it_is_opened(tmp_path, monkeypatch, through_link):
    from headrace import repository_files
    opened = []
    real_open = os.open
    monkeypatch.setattr(repository_files.os, "open", lambda path, *a, **k: opened.append(path) or real_open(path, *a, **k))
    os.mkfifo(tmp_path / "x.pipe")
    if through_link:
        (tmp_path / "Cargo.toml").symlink_to("x.pipe")
    name = "Cargo.toml" if through_link else "x.pipe"

    def read():
        with repository_files.recorded_refusals() as found:  # in the thread that reads (a context of its own)
            return repository_files.read_repository_file(tmp_path, name, _kind()), found

    got, refusals = _within_limit(read)
    assert (got.data, got.refusal.kind, got.refusal.reason) == (None, "not_regular", "not a regular file")
    assert opened == []
    assert [(r.kind, r.rel) for r in refusals] == [("not_regular", name)]


def test_a_directory_of_the_name_is_no_file_and_is_recorded_and_said(tmp_path, caplog):
    """A directory of a manifest's name is "no file" for the reader that looks for one, and is recorded and said as
    every other refusal is (the lead's ruling on L2 of the look, 2026-12-12: one behaviour for every kind); raised as
    "not a regular file" for a reader that needs the file (a rules file)"""
    import logging
    from headrace.repository_files import read_repository_file, recorded_refusals
    from headrace.safe_io import NotRegularFile
    (tmp_path / "Cargo.toml").mkdir()
    with recorded_refusals() as refusals, caplog.at_level(logging.WARNING, logger="headrace"):
        got = read_repository_file(tmp_path, "Cargo.toml", _kind())
    assert (got.refusal.kind, got.no_file, got.absent) == ("directory", True, False)
    assert [(refusal.kind, refusal.rel) for refusal in refusals] == [("directory", "Cargo.toml")]
    assert [record.getMessage() for record in caplog.records] == [
        "cannot read Cargo.toml: not a regular file; its crates are not used to resolve Rust imports"]
    with pytest.raises(NotRegularFile, match="not a regular file"):
        got.raise_for_refusal()


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_pipe_that_appears_after_the_look_is_opened_non_blocking_and_refused(tmp_path, monkeypatch):
    """The look says regular (a file swapped for a pipe between the look and the open): the open does not block,
    and the open file is refused as not the file that was looked at"""
    from headrace import repository_files
    regular = tmp_path / "regular"
    regular.write_bytes(b"x")
    os.mkfifo(tmp_path / "Cargo.toml")
    real_stat = os.stat
    monkeypatch.setattr(repository_files.os, "stat",
                        lambda path, *a, **k: real_stat(regular) if str(path).endswith("Cargo.toml") else real_stat(path, *a, **k))
    got = _within_limit(lambda: repository_files.read_repository_file(tmp_path, "Cargo.toml", _kind()))
    assert (got.data, got.refusal.kind, got.refusal.reason) == (None, "not_regular", "not a regular file")


def test_a_file_swapped_for_another_after_the_look_is_refused_as_changed(tmp_path, monkeypatch):
    from headrace import repository_files
    (tmp_path / "looked").write_bytes(b"looked at")
    (tmp_path / "Cargo.toml").write_bytes(b"opened")
    real_stat = os.stat
    monkeypatch.setattr(repository_files.os, "stat", lambda path, *a, **k: real_stat(tmp_path / "looked")
                        if str(path).endswith("Cargo.toml") else real_stat(path, *a, **k))
    got = repository_files.read_repository_file(tmp_path, "Cargo.toml", _kind())
    assert (got.data, got.refusal is not None) == (None, True), got
    assert (got.refusal.kind, got.refusal.reason) == ("changed", "changed while it was read")


def test_a_file_swapped_after_the_look_is_refused_as_changed_whatever_its_kind(tmp_path, monkeypatch):
    """Every kind of the table (repository_files.FILE_KINDS) refuses a file that is not the one that was looked at,
    whatever its link rule. A kind that follows links inside the project only has a second check that refuses the
    same swap, so the test above, which reads one such kind, does not hold the check of the opened file's identity
    by itself (found when lines rc and rc2 met on the join of 2026-12-19: a mutant of that check survived there)"""
    from headrace import repository_files
    (tmp_path / "looked").write_bytes(b"looked at")
    (tmp_path / "opened-file").write_bytes(b"opened")
    real_stat = os.stat
    monkeypatch.setattr(repository_files.os, "stat", lambda path, *a, **k: real_stat(tmp_path / "looked")
                        if str(path).endswith("opened-file") else real_stat(path, *a, **k))
    kinds = repository_files.FILE_KINDS
    rules = {kind.links for kind in kinds.values()}
    assert rules == {repository_files.ANYWHERE, repository_files.INSIDE, repository_files.NO_LINK}, rules
    answers = {}
    for name in sorted(kinds):
        got = repository_files.read_repository_file(tmp_path, "opened-file", kinds[name])
        answers[name] = (got.data, got.refusal.kind if got.refusal is not None else None)
    assert answers == {name: (None, "changed") for name in kinds}, answers


def test_a_file_over_the_cap_is_refused_not_cut_short(tmp_path):
    from headrace.repository_files import read_repository_file
    (tmp_path / "Cargo.toml").write_bytes(b"a" * 65)
    got = read_repository_file(tmp_path, "Cargo.toml", _kind(cap=64))
    assert (got.data, got.refusal is not None) == (None, True), got
    assert (got.refusal.kind, got.refusal.reason) == ("too_large", "larger than 64 bytes")
    (tmp_path / "Cargo.toml").write_bytes(b"a" * 64)
    assert read_repository_file(tmp_path, "Cargo.toml", _kind(cap=64)).data == b"a" * 64


def test_a_file_over_the_cap_is_refused_by_its_size_before_it_is_read(tmp_path, monkeypatch):
    """A file whose size is above the cap is not read at all (no byte of it)"""
    from headrace import repository_files
    (tmp_path / "Cargo.toml").write_bytes(b"a" * 65)
    reads = []
    real_read = os.read
    monkeypatch.setattr(repository_files.os, "read", lambda fd, n: reads.append(n) or real_read(fd, n))
    got = repository_files.read_repository_file(tmp_path, "Cargo.toml", _kind(cap=64))
    assert (got.data, got.refusal is not None and got.refusal.kind, reads) == (None, "too_large", [])


def test_a_head_kind_reads_the_head_of_a_larger_file(tmp_path):
    from headrace.repository_files import read_repository_file
    (tmp_path / "build.gradle").write_bytes(b"a" * 100)
    got = read_repository_file(tmp_path, "build.gradle", _kind(cap=64, head=True))
    assert (got.data, got.refusal) == (b"a" * 64, None)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_the_warning_of_a_refusal_has_the_words_of_an_oversize_manifest_and_no_content(tmp_path):
    from headrace.repository_files import read_repository_file
    (tmp_path / "Cargo.toml").write_bytes(b"secret = 1\n" * 10)
    got = read_repository_file(tmp_path, "Cargo.toml", _kind(cap=64))
    assert got.refusal.warning("its crates are not used") == "Cargo.toml is larger than 64 bytes; its crates are not used"
    (tmp_path / "Cargo.toml").unlink()
    os.mkfifo(tmp_path / "Cargo.toml")  # only looked at: the reader never opens what is no regular file
    got = _within_limit(lambda: read_repository_file(tmp_path, "Cargo.toml", _kind()))
    assert got.refusal.warning("its crates are not used") == "cannot read Cargo.toml: not a regular file; its crates are not used"
    assert str(tmp_path) not in got.refusal.warning("x")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_warning_road_kind_is_said_by_the_reader_itself(tmp_path, caplog):
    import logging
    from headrace.repository_files import read_repository_file
    os.mkfifo(tmp_path / "Cargo.toml")  # only looked at: the reader never opens what is no regular file
    with caplog.at_level(logging.WARNING, logger="headrace"):
        _within_limit(lambda: read_repository_file(tmp_path, "Cargo.toml", _kind()))
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == [
        "cannot read Cargo.toml: not a regular file; its crates are not used to resolve Rust imports"]


def test_a_no_link_kind_refuses_a_link_as_safe_read_text_does(tmp_path):
    from headrace.repository_files import FILE_KINDS, read_repository_file
    from headrace.safe_io import UnsafePath
    (tmp_path / "real.json").write_text("{}")
    (tmp_path / "team.json").symlink_to("real.json")
    got = read_repository_file(tmp_path, "team.json", FILE_KINDS["team_data"])
    assert got.refusal is not None and got.refusal.kind == "link", got
    with pytest.raises(UnsafePath):
        got.raise_for_refusal()


@pytest.mark.parametrize("code", ["ELOOP", "EMLINK"])
@pytest.mark.parametrize("nofollow", ["none on the system", "the system's"])
def test_a_loop_error_of_the_open_is_a_link_only_where_the_open_asked_not_to_follow(tmp_path, monkeypatch, nofollow,
                                                                                   code):
    """A NO_LINK kind's open asks not to follow the file's link with O_NOFOLLOW; an ELOOP or EMLINK of that open is the
    link refused. Where the system has no O_NOFOLLOW (_NOFOLLOW is 0, Windows) the open asked nothing of the kind, so
    the same error is the error of the open, not "a symbolic link" (as line R-C built it; the look at the repair join of
    2026-12-19, its commit e0ca7510)"""
    import errno

    from headrace import repository_files
    from headrace.repository_files import FILE_KINDS, LINK, UNREADABLE, read_repository_file
    number = getattr(errno, code)
    (tmp_path / "team.json").write_text("{}")
    real_open = os.open

    def refusing(path, flags, *args, **kwargs):
        if os.fspath(path).endswith("team.json"):
            raise OSError(number, os.strerror(number), os.fspath(path))
        return real_open(path, flags, *args, **kwargs)

    if nofollow == "none on the system":
        monkeypatch.setattr(repository_files, "_NOFOLLOW", 0)
    monkeypatch.setattr(repository_files.os, "open", refusing)
    got = read_repository_file(tmp_path, "team.json", FILE_KINDS["team_data"])
    if nofollow == "none on the system":
        assert (got.refusal.kind, getattr(got.refusal.error, "errno", None)) == (UNREADABLE, number), got
    else:
        assert got.refusal.kind == LINK and "symlink" in got.refusal.reason, got


def test_the_kinds_follow_links_as_the_designer_answered(tmp_path):
    """The designer's answer 3 of 2026-12-12 (repair/rc2): the files a person names follow a link wherever it leads;
    the manifests, build files, rules files and graph files the repository holds only inside the project, and so do
    the source files since his letter 8 (a) of 2026-12-22 ("a file the project does not hold is not read"); the tool's own files and the files read without links before keep refusing them. Git's own files (line
    R-C's git_pointer and git_config: a .git file, commondir, gitdir, Git's config) are none of the kinds his answer
    names; a worktree's .git file leads to Git's directory outside the project by Git's design"""
    from headrace.repository_files import ANYWHERE, FILE_KINDS, INSIDE, NO_LINK
    follow = {name for name, kind in FILE_KINDS.items() if kind.links == ANYWHERE}
    assert follow == {"named_input", "named_rules_file", "named_graph_json", "graph_json_validate",
                      "git_pointer", "git_config", "program"}
    assert {"cargo_manifest", "go_mod", "go_work", "composer", "msbuild", "r_description", "r_namespace", "renv_lock",
            "rbuildignore", "swift_manifest", "pbxproj", "compile_db", "gradle_head", "solution", "detect_composer",
            "js_manifest", "js_config", "rules_file", "graph_json", "source"} == \
        {name for name, kind in FILE_KINDS.items() if kind.links == INSIDE}
    assert {FILE_KINDS[name].links for name in ("team_data", "rules_preview", "rules_like", "scan_cache")} == {NO_LINK}


def test_the_caps_are_those_of_the_code_before_the_reader_and_the_cap_on_a_source_file():
    from headrace.repository_files import FILE_KINDS
    assert {name: kind.cap for name, kind in FILE_KINDS.items() if kind.cap is not None} == {
        "cargo_manifest": 1 << 20, "go_mod": 1 << 20, "go_work": 1 << 20, "composer": 1 << 20, "msbuild": 1 << 20,
        "r_description": 1 << 20, "r_namespace": 1 << 20, "renv_lock": 4 << 20,
        "rbuildignore": 64 << 10, "swift_manifest": 1 << 20, "pbxproj": 8 << 20, "compile_db": 16 << 20,
        "gradle_head": 64 << 10, "solution": 1 << 20, "detect_composer": 1 << 20, "js_manifest": 1 << 20,
        "js_config": 1 << 20, "rules_file": 1 << 20, "named_rules_file": 1 << 20, "rules_preview": 1 << 20,
        "rules_like": 1 << 20, "framework_marker": 1 << 20, "graph_json_validate": 256 << 20, "history": 4 << 20,
        "baseline": 64 << 20, "graph_export": 256 << 20, "git_pointer": 4096, "git_config": 1 << 20,
        "git_hook": 1 << 20, "gitignore": (64 << 10) + 1,
        "source": 16 << 20,  # the designer's answer 4 of 2026-12-12 (repair/rc2)
        "program": 16 << 20}  # the program kept in the project a second opinion starts (design K9, line A)


def test_stat_is_never_followed_by_a_blocking_open(tmp_path):
    """The open the reader makes carries O_NONBLOCK (the second wall behind the look)"""
    from headrace import repository_files
    flags = []
    real_open = os.open
    (tmp_path / "Cargo.toml").write_bytes(b"")
    original = repository_files.os.open
    try:
        repository_files.os.open = lambda path, f, *a, **k: flags.append(f) or real_open(path, f, *a, **k)
        repository_files.read_repository_file(tmp_path, "Cargo.toml", _kind())
    finally:
        repository_files.os.open = original
    assert flags and all(f & os.O_NONBLOCK for f in flags)
    if hasattr(os, "O_NOCTTY"):  # a file swapped for a terminal never becomes the controlling terminal (second look's L6)
        assert all(f & os.O_NOCTTY for f in flags)
    assert stat.S_ISREG(os.stat(tmp_path / "Cargo.toml").st_mode)


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root reads a file of mode 000")
def test_a_file_that_cannot_be_read_is_refused_and_check_file_gives_the_file_error(tmp_path):
    """A real mode-000 file (not a patched read): refused as unreadable with the system's reason, and check_file
    gives the `file` error at 100 points (README: a file that cannot be read does not pass)"""
    from headrace import Headrace
    from headrace.repository_files import FILE_KINDS, read_repository_file
    (tmp_path / ".git").mkdir()
    locked = tmp_path / "locked.py"
    locked.write_text("X = 1\n", encoding="utf-8")
    locked.chmod(0)
    try:
        got = read_repository_file(tmp_path, "locked.py", FILE_KINDS["source"])
        assert (got.data, got.refusal.kind, got.refusal.reason) == (None, "unreadable", "Permission denied")
        result = Headrace(str(tmp_path)).check_file("locked.py")
        assert (result.risk_score, [v.type for v in result.violations]) == (100, ["file"])
    finally:
        locked.chmod(0o644)


def test_the_writer_s_reads_of_a_rules_file_get_the_capped_read_of_the_check(tmp_path, monkeypatch):
    """rule_ui reads the rules file whole in holds_comments and in load_config (through which _family_blocks and
    _preset_in_place read it): the read is the one reader's with the 1 MB cap of the check's rules file (the lead's
    ruling of 2026-12-17 on rc2's question; CONFIG.md: a rules file larger than 1 MB is not loaded). Shown with the
    cap lowered to 64 bytes in the product's one table, on a rules file of about 270 bytes"""
    from headrace import repository_files, rule_ui
    assert repository_files.FILE_KINDS["rules_preview"].cap == repository_files.FILE_KINDS["rules_file"].cap == 1 << 20
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    text = "# a comment\nscope:\n" + "".join(f"  - lib{i}/**\n" for i in range(20))
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    assert len(text.encode()) > 64
    assert rule_ui.holds_comments(str(root), ".headrace/rules.yaml")  # read whole under the real cap
    monkeypatch.setitem(repository_files.FILE_KINDS, "rules_preview",
                        repository_files.FILE_KINDS["rules_preview"]._replace(cap=64))
    assert not rule_ui.holds_comments(str(root), ".headrace/rules.yaml")
    ui = rule_ui.RuleUI(str(root))
    with pytest.raises(rule_ui.RuleConfigError, match="64 bytes"):
        ui.load_config()
    assert ui._family_blocks() == {}


def test_a_refusal_of_a_once_kind_is_said_once_per_state_of_the_file(tmp_path, caplog):
    """A kind marked once (Cargo.toml, go.mod, compile_commands.json: read by several readers on every check) says a
    refusal of a file in one state once in the process, and says it again when the file's state changes (the second
    look's M2: its mutants m02, said every time, and m03, never said again)"""
    import logging
    from headrace.repository_files import FILE_KINDS, read_repository_file
    (tmp_path / "Cargo.toml").mkdir()
    words = "cannot read Cargo.toml: not a regular file; its crates are not used to resolve Rust imports"

    def said() -> int:
        with caplog.at_level(logging.WARNING, logger="headrace"):
            caplog.clear()
            for _ in range(3):
                read_repository_file(tmp_path, "Cargo.toml", FILE_KINDS["cargo_manifest"])
            return [record.getMessage() for record in caplog.records].count(words)
    assert said() == 1
    assert said() == 0
    (tmp_path / "Cargo.toml").rmdir()
    (tmp_path / "Cargo.toml").mkdir(mode=0o700)  # another directory of the name: another state
    os.utime(tmp_path / "Cargo.toml", ns=(1, 1))
    assert said() == 1


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="no symbolic links")
def test_an_inside_kind_refuses_a_link_into_a_sibling_whose_name_begins_with_the_projects(tmp_path):
    """INSIDE (the Xcode project file) takes a link that stays in the project, and refuses one into proj2 beside proj:
    a sibling whose name begins with the project's is outside (the second look's L3, its mutant m01)"""
    from headrace.repository_files import FILE_KINDS, LINK_OUTSIDE, read_repository_file
    project, sibling = tmp_path / "proj", tmp_path / "proj2"
    (project / "App.xcodeproj").mkdir(parents=True)
    sibling.mkdir()
    (sibling / "project.pbxproj").write_bytes(b"// !$*UTF8*$!\n{}\n")
    (project / "kept.pbxproj").write_bytes(b"// !$*UTF8*$!\n{}\n")
    try:
        os.symlink(sibling / "project.pbxproj", project / "App.xcodeproj" / "project.pbxproj")
        os.symlink(project / "kept.pbxproj", project / "inside.pbxproj")
    except OSError:
        pytest.skip("cannot make a symbolic link here")
    outside = read_repository_file(project, "App.xcodeproj/project.pbxproj", FILE_KINDS["pbxproj"])
    assert outside.data is None and outside.refusal is not None, "a link into proj2 was read as inside proj"
    assert outside.refusal.kind == LINK_OUTSIDE
    assert read_repository_file(project, "inside.pbxproj", FILE_KINDS["pbxproj"]).data.startswith(b"// !$*UTF8*$!")


def test_the_look_neither_opens_nor_reads_a_file_it_does_not_refuse(tmp_path, monkeypatch):
    """look_repository_file's promise (the look's m01): the reader's look decides without an open or a read, also
    for a file it would read"""
    from headrace import repository_files
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "external-graph.json").write_text('{"nodes": []}', encoding="utf-8")
    opened = []
    real_open = os.open
    monkeypatch.setattr(os, "open", lambda path, *args, **kwargs: opened.append(os.fspath(path)) or real_open(
        path, *args, **kwargs))
    assert repository_files.look_repository_file(tmp_path, ".headrace/external-graph.json",
                                                 repository_files.FILE_KINDS["graph_json"]) is None
    assert not [path for path in opened if path.endswith("external-graph.json")], opened


def test_the_look_records_its_refusal_as_a_read_does(tmp_path):
    """look_repository_file's promise (the look's m08): its refusal is recorded (recorded_refusals) and said as
    read_repository_file records and says it"""
    from headrace import repository_files
    (tmp_path / "proj" / ".headrace").mkdir(parents=True)
    (tmp_path / "outside.json").write_text("{}", encoding="utf-8")
    (tmp_path / "proj" / ".headrace" / "external-graph.json").symlink_to(tmp_path / "outside.json")
    with repository_files.recorded_refusals() as found:
        refusal = repository_files.look_repository_file(tmp_path / "proj", ".headrace/external-graph.json",
                                                        repository_files.FILE_KINDS["graph_json"])
    assert refusal is not None and found == [refusal], found


def test_a_file_that_grew_over_the_cap_during_the_read_is_refused_with_the_size_read(tmp_path):
    """_read_open's promise (the look's m02): a file that grew over its cap after it was looked at is refused as too
    large with the size read so far (at least that many bytes), which the cap's parse_error names"""
    from headrace import repository_files
    path = tmp_path / "grown.py"
    path.write_bytes(b"x" * 100)
    kind = repository_files.FILE_KINDS["source"]._replace(cap=64)
    fd = os.open(path, os.O_RDONLY)
    read = repository_files._read_open(fd, os.stat(path), kind, "grown.py")
    assert read.data is None and read.refusal.kind == "too_large" and read.refusal.size == 65, read
