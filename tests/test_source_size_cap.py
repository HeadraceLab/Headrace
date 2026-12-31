"""A cap on the size of a source file (the designer's answer 4 of 2026-12-12, D at 16 MB): counted in bytes before
decode, the same number and the same unit as the cap on a C++ compilation database; a source file over it is never
read, and is a `parse_error` that names the file, its size and the cap, with `skipped_checks` naming every check that
did not run. It is exempted by `enforcement.ignore_patterns` only, and the result says so; in every other case where a
file is left out whole it is left out as before, as Python 3.10's 4 MB `parse_error` is (the lead's ruling Q2 of
repair/rc2).

The tests lower the cap through the product's one table of file kinds (FILE_KINDS["source"]) to 64 bytes and write
files of about a hundred bytes; the one test of the real cap uses a sparse file of 17 MB that is never read (its
blocks are never written, and the test asserts that no read opens it)."""
import json
import os
import subprocess
import sys

import pytest

from conformance.entry_calls import inside, quiet, tool
from test_scope_empty import run

CAP = 64
BIG_PY = "x = 1\n" * 20          # 120 bytes
SMALL_PY = "x = 1\n" * 10        # 60 bytes
BIG_JS = "export const x = 1;\n" * 6  # 120 bytes


@pytest.fixture
def lowered(monkeypatch):
    """The cap of a source file lowered to CAP bytes through the one table of file kinds"""
    from headrace import repository_files
    monkeypatch.setitem(repository_files.FILE_KINDS, "source", repository_files.FILE_KINDS["source"]._replace(cap=CAP))


@pytest.fixture
def opened(monkeypatch):
    """Every path os.open is asked to open, as given"""
    seen = []
    real = os.open

    def spy(path, *args, **kwargs):
        seen.append(os.fspath(path))
        return real(path, *args, **kwargs)
    monkeypatch.setattr(os, "open", spy)
    return seen


def _project(root, files, rules=None):
    (root / ".git").mkdir(parents=True, exist_ok=True)
    for rel, text in {"pyproject.toml": "", "src/a.py": "def f():\n    return 1\n", **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _check_file(root, rel):
    from headrace import Headrace
    with inside(root):
        return quiet(quiet(Headrace, str(root)).check_file, rel)


def _made(language):
    """The checks made for a file of language: the table's, and the cycles"""
    from headrace.language_checks import CHECK_NAMES, checks_not_made
    return [check for check in CHECK_NAMES if check not in checks_not_made(language)] + ["dependency cycles"]


def _never_opened(seen, rel):
    assert not [path for path in seen if path.replace(os.sep, "/").endswith(rel)], seen


def test_the_cap_is_the_compile_database_cap_one_definition_above_python_s_threshold():
    from headrace import parse_isolation
    from headrace.repository_files import FILE_KINDS, SOURCE_CAP
    assert FILE_KINDS["source"].cap == FILE_KINDS["compile_db"].cap == SOURCE_CAP == 16 * 1024 * 1024
    assert SOURCE_CAP > parse_isolation.ISOLATE_ABOVE_CHARS


@pytest.mark.parametrize("rel, text, language", [("src/big.py", BIG_PY, "python"),
                                                 ("src/big.js", BIG_JS, "javascript")], ids=["python", "javascript"])
def test_a_source_file_over_the_cap_is_a_parse_error_naming_file_size_and_cap(tmp_path, lowered, opened, rel, text,
                                                                              language):
    root = _project(tmp_path / "p", {rel: text})
    result = _check_file(root, rel)
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1, result.violations
    message = errors[0].message
    assert rel in message and "120 bytes" in message and f"{CAP} bytes" in message, message
    assert result.go_ahead is False and result.score_points.get("parse_error") == 30
    assert [v.type for v in result.violations] == ["parse_error"]  # no check ran on a file not read
    for check in _made(language):
        assert any(note.startswith(check + " (") and "not read" in note for note in result.skipped_checks), \
            (check, result.skipped_checks)
    _never_opened(opened, rel)


def test_the_cap_counts_bytes_before_decode(tmp_path, lowered):
    """40 characters of é are 80 bytes: over a cap of 64 bytes, under 64 characters"""
    root = _project(tmp_path / "p", {"src/wide.py": "#" + "é" * 40 + "\n", "src/small.py": SMALL_PY})
    assert [v.type for v in _check_file(root, "src/wide.py").violations] == ["parse_error"]
    assert "parse_error" not in {v.type for v in _check_file(root, "src/small.py").violations}
    from headrace import Headrace
    with inside(root):  # staged bytes alike
        staged = quiet(quiet(Headrace, str(root)).check_bytes, "src/wide.py", ("#" + "é" * 40 + "\n").encode())
    assert [v.type for v in staged.violations] == ["parse_error"]


def test_the_directory_check_and_the_mcp_tools_give_the_same_parse_error(tmp_path, lowered, opened):
    root = _project(tmp_path / "p", {"src/big.py": BIG_PY})
    code, text, _ = run(root, "check", str(root), "--format", "json")
    rows = {row["file"]: row for row in json.loads(text)["files"]}
    assert code == 1 and rows["src/big.py"]["score_points"] == {"parse_error": 30}
    answer = tool(root, "check_file", {"file_path": "src/big.py"})
    assert [v["type"] for v in answer["violations"]] == ["parse_error"] and answer["go_ahead"] is False
    project = tool(root, "check_project", {})
    assert {row["file"]: row["score_points"] for row in project["files"]}["src/big.py"] == {"parse_error": 30}
    _never_opened(opened, "src/big.py")


def test_the_scan_records_the_cap_as_the_file_s_parse_error(tmp_path, lowered, opened):
    from pathlib import Path
    from headrace.scanner import ProjectScanner
    root = _project(tmp_path / "p", {"src/big.py": BIG_PY})
    info = ProjectScanner(Path(root), gitignore=False).parse_path("src/big.py")
    assert "src/big.py" in info.parse_error and "120 bytes" in info.parse_error and f"{CAP} bytes" in info.parse_error
    _never_opened(opened, "src/big.py")


def test_staged_bytes_over_the_cap_get_the_same_parse_error(tmp_path, lowered):
    from headrace import Headrace
    root = _project(tmp_path / "p", {})
    with inside(root):
        result = quiet(quiet(Headrace, str(root)).check_bytes, "src/big.py", BIG_PY.encode())
    assert [v.type for v in result.violations] == ["parse_error"] and "120 bytes" in result.violations[0].message


def test_staged_bytes_of_exactly_the_cap_are_checked(tmp_path, lowered):
    """the cap is a bound the content may reach: CAP bytes are checked, only CAP + 1 and more are over it"""
    from headrace import Headrace
    root = _project(tmp_path / "p", {})
    exact = (SMALL_PY + "#xy\n").encode()
    assert len(exact) == CAP
    with inside(root):
        result = quiet(quiet(Headrace, str(root)).check_bytes, "src/big.py", exact)
    assert not [v for v in result.violations if v.type == "parse_error"], result.violations


def test_a_file_that_grows_during_the_read_is_refused_and_the_read_stops_at_the_cap_and_one_byte(tmp_path,
                                                                                                monkeypatch):
    """the size asked before the open is not trusted: the read itself is bounded by the cap plus one byte, and a file
    that is over the cap once read is refused as too large"""
    from headrace import repository_files
    kind = repository_files.FILE_KINDS["source"]._replace(cap=CAP)
    path = tmp_path / "grows.py"
    path.write_text(SMALL_PY, encoding="utf-8")  # under the cap when it is looked at
    real_open, real_read, read = os.open, os.read, []

    def open_after_growing(name, *args, **kwargs):
        if os.fspath(name) == str(path):
            with open(path, "a", encoding="utf-8") as handle:  # it grows between the look and the open
                handle.write(BIG_PY)
        return real_open(name, *args, **kwargs)

    def counted(fd, size):
        chunk = real_read(fd, size)
        read.append(len(chunk))
        return chunk
    monkeypatch.setattr(os, "open", open_after_growing)
    monkeypatch.setattr(os, "read", counted)
    # a source file is read in its project since the row follows a link only inside it (letter 8 (a) of 2026-12-22)
    found = repository_files.read_repository_file(tmp_path, str(path), kind)
    assert found.data is None and found.refusal.kind == repository_files.TOO_LARGE, found
    assert sum(read) == CAP + 1, read


def _git(root, *args):
    import subprocess
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True, timeout=30).stdout


@pytest.fixture
def git_alone(tmp_path, monkeypatch):
    """git without the user's global and system configuration"""
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1"}.items():
        monkeypatch.setenv(key, value)


def test_staged_content_over_the_cap_is_never_fetched_from_git(tmp_path, lowered, git_alone, monkeypatch, capsys):
    """git is asked the size of a staged object before its content: content over the cap is never read, and the
    staged check gives the parse_error of the cap with the staged size"""
    from headrace import cli, cli_git
    root = _project(tmp_path / "p", {"src/big.py": BIG_PY, "src/ok.py": SMALL_PY})
    (root / ".git").rmdir()
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    big = _git(root, "rev-parse", ":src/big.py").decode().strip()
    fetched = []
    real = cli_git.run_git

    def spy(args, *rest, **kwargs):
        if list(args) == ["cat-file", "--batch"]:
            fetched.append((rest[1] if len(rest) > 1 else kwargs.get("stdin")) or b"")
        return real(args, *rest, **kwargs)
    monkeypatch.setattr(cli_git, "run_git", spy)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    code = cli.main()
    out = capsys.readouterr()
    assert code == 1 and "120 bytes" in out.out and f"{CAP} bytes" in out.out, out.out
    assert not [stdin for stdin in fetched if big.encode() in stdin], fetched


def test_the_commit_time_cycle_check_never_fetches_an_object_over_the_cap(tmp_path, lowered, git_alone, monkeypatch):
    """the cycle check parses git's objects (the index, a revision): one over the cap is never fetched, and its result
    is the scan's of a file over the cap"""
    from types import SimpleNamespace
    from headrace import Headrace, cli_git
    from headrace.cli_cycles import _Sides
    root = _project(tmp_path / "p", {"src/big.py": BIG_PY, "src/ok.py": SMALL_PY})
    (root / ".git").rmdir()
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    big, ok = (_git(root, "rev-parse", f":src/{name}.py").decode().strip() for name in ("big", "ok"))
    fetched, real = [], cli_git.run_git

    def spy(args, *rest, **kwargs):
        if list(args) == ["cat-file", "--batch"]:
            fetched.append(rest[1] if len(rest) > 1 else kwargs.get("stdin"))
        return real(args, *rest, **kwargs)
    monkeypatch.setattr(cli_git, "run_git", spy)
    sides = _Sides.__new__(_Sides)
    with inside(root):
        sides.repository, sides.scanning = SimpleNamespace(top=root), quiet(Headrace, str(root))._scanner
        infos = sides._parsed({"src/big.py": big, "src/ok.py": ok}, "the index")
    error = infos["src/big.py"].parse_error or ""  # an assertion, not a TypeError, when the object was parsed
    assert "120 bytes" in error and f"{CAP} bytes" in error, infos["src/big.py"]
    assert not infos["src/ok.py"].parse_error, infos["src/ok.py"]
    assert fetched and not [stdin for stdin in fetched if big.encode() in stdin], fetched


def test_ignore_patterns_exempts_the_file_and_the_result_says_it_was_exempted_from_the_cap(tmp_path, lowered, opened):
    from headrace.core_scope import IGNORE_PATTERNS_NOTE
    root = _project(tmp_path / "p", {"src/big.py": BIG_PY},
                    rules="enforcement:\n  ignore_patterns: [src/big.py]\n")
    result = _check_file(root, "src/big.py")
    assert result.violations == [] and result.risk_level == "not_checked"
    assert result.skipped_checks[0] == IGNORE_PATTERNS_NOTE
    assert any("cap" in note and "120 bytes" in note and f"{CAP} bytes" in note for note in result.skipped_checks), \
        result.skipped_checks
    _never_opened(opened, "src/big.py")


@pytest.mark.parametrize("rel, rules, note", [
    ("other/big.py", 'scope: ["src/**"]\n', "file outside scope"),
    ("src/big.py", "exemptions:\n  - pattern: src/big.py\n    reason: generated\n", "file exempt: generated"),
    ("node_modules/big.py", "", "file under a directory the scan skips (node_modules)"),
    ("src/big.min.js", "", None),
], ids=["outside scope", "every check exempted", "skipped directory", "minified"])
def test_a_file_left_out_whole_stays_left_out_without_the_note_of_the_cap(tmp_path, lowered, opened, rel, rules, note):
    """as Python 3.10's 4 MB parse_error: left out whole, never read, no word of the cap (the lead's ruling Q2)"""
    root = _project(tmp_path / "p", {rel: BIG_PY}, rules=rules)
    result = _check_file(root, rel)
    assert result.violations == [] and result.risk_level == "not_checked", result.violations
    if note is not None:
        assert result.skipped_checks == [note]
    assert not any("cap" in text for text in result.skipped_checks)
    _never_opened(opened, rel)


def test_a_gitignored_file_over_the_cap_stays_left_out(tmp_path, lowered, opened):
    root = _project(tmp_path / "p", {"src/big.py": BIG_PY, ".gitignore": "src/big.py\n"})
    result = _check_file(root, "src/big.py")
    assert result.violations == [] and result.skipped_checks == ["file ignored by .gitignore"]
    _never_opened(opened, "src/big.py")


@pytest.mark.skipif(sys.platform == "win32", reason="a sparse file by truncate is a POSIX file system's")
def test_the_real_cap_on_a_sparse_file_that_is_never_read(tmp_path, opened):
    root = _project(tmp_path / "p", {})
    with open(root / "src" / "huge.py", "wb") as handle:
        handle.truncate(17 * 1024 * 1024)  # no block written
    result = _check_file(root, "src/huge.py")
    assert [v.type for v in result.violations] == ["parse_error"]
    assert f"{17 * 1024 * 1024} bytes" in result.violations[0].message
    assert f"{16 * 1024 * 1024} bytes" in result.violations[0].message
    _never_opened(opened, "src/huge.py")


# three- and four-byte characters (the second look's n04): fewer than cap / 2 characters, more than cap bytes
@pytest.mark.parametrize("text", [BIG_PY, "#" + "é" * (CAP // 2 + 1) + "\n", "#" + "\u4e2d" * (CAP // 3 + 1) + "\n",
                                  "#" + "\U0001F600" * (CAP // 4 + 1) + "\n"],
                         ids=["ascii", "two-bytes-a-character", "three-bytes-a-character", "four-bytes-a-character"])
def test_the_pre_write_gate_gives_the_verdict_of_the_file_check_for_content_over_the_cap(tmp_path, lowered, text):
    """The lead's ruling 4 of w74 (the look's F5): content over the cap on a source file gets at the gate
    (check_new_code, behind pre_flight_check and safe_write) the verdict and the words the file check gives for a file
    of that size (counted in the bytes safe_write would write), so the gate and the file check never give two verdicts
    for one content; and safe_write does not write it"""
    from headrace import Headrace
    root = _project(tmp_path / "p", {})
    subprocess.run(["git", "init", "-q", str(root)], check=True)  # a real one: the refusal below is the check's
    with inside(root):
        guard = quiet(Headrace, str(root))
        gate = quiet(guard.check_new_code, "src/big.py", text)
        for answer in (tool(root, "pre_flight_check", {"file_path": "src/big.py", "code": text}),
                       tool(root, "check_new_code", {"file_path": "src/big.py", "code": text})):
            assert answer["go_ahead"] is False and [v["type"] for v in answer["violations"]] == ["parse_error"], answer
        written = tool(root, "safe_write", {"file_path": "src/big.py", "content": text})
        assert written.get("action") == "blocked" and not (root / "src" / "big.py").exists(), written
        (root / "src" / "big.py").write_bytes(text.encode("utf-8"))
        checked = quiet(guard.check_file, "src/big.py")
    assert gate.go_ahead is False
    assert [(v.type, v.severity, v.message) for v in gate.violations] == \
        [(v.type, v.severity, v.message) for v in checked.violations], (gate, checked)
    assert gate.skipped_checks == checked.skipped_checks and gate.risk_score == checked.risk_score


def test_an_r_file_over_the_cap_names_the_checks_of_the_r_section_as_not_run(tmp_path, lowered):
    """The look's m03: the checks of the r section that run for an R file (the table's R_SECTION_CELLS) are named
    among the checks that did not run for one over the cap"""
    from headrace.language_checks import OWN, R_SECTION_CELLS, R_SECTION_CHECKS
    root = _project(tmp_path / "p", {"src/big.R": "x <- 1\n" * 20}, rules="language: r\n")
    skipped = " ".join(_check_file(root, "src/big.R").skipped_checks)
    owned = [check for check in R_SECTION_CHECKS if R_SECTION_CELLS.get(("r", check)) == OWN]
    assert owned and all(f"{check} (not read:" in skipped for check in owned), (owned, skipped)


def test_no_staged_content_is_fetched_when_git_cannot_give_the_sizes(tmp_path, monkeypatch):
    """The promise of the reading of objects (the look's m07): with a cap, git is asked the sizes first; when it cannot
    give them, nothing is fetched, never the whole content: the staged read and the commit-time cycle step get the
    failure"""
    import subprocess
    from headrace import cli_git
    asked = []

    def no_sizes(args, root, data=None, **limits):
        asked.append(args)
        raise subprocess.CalledProcessError(128, ["git", *args], b"", b"fatal: gone")
    monkeypatch.setattr(cli_git, "run_git", no_sizes)
    for read in (cli_git.read_objects, cli_git.objects_of_step):
        with pytest.raises(subprocess.CalledProcessError):
            read(tmp_path, ["0" * 40], cap=64)
    assert asked == [["cat-file", "--batch-check"]] * 2, asked
