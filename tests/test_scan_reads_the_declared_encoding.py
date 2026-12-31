"""The scan reads a Python file by the encoding it declares, as the check of the file does (ledger row N-286, and a part
of N-361). Read as UTF-8, a file saved in latin-1 with an accent in a NAME could not be parsed: the scan held none of its
imports, so a commit that closed a circle of imports through it passed with no word, and a plain check of it refused a
circle that was old.

Where the declared encoding does not exist, cannot be used for source, does not decode the bytes or decodes them to a text
that cannot be parsed, the scan reads the file as it did (as UTF-8, the mark dropped, a byte that does not decode
replaced; the lead's ruling L11a of 2026-12-26), and the file's own check refuses it.
The check hands the scan the bytes that are, or would be, on disk: a file's own bytes for a file, the UTF-8 of the text for
code about to be written."""
import json
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.file_info import describe_error
from headrace.parse_isolation import TooComplex
from headrace.source_decoding import Source, read_source

import _cache_tokens
from cycle_commits import committed, cycle_lines, entry_points, git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import path, project, source, write
from test_commit_step_not_run import ROADS, _run
from test_key_by_the_code import ROADS as ROADS_OF_THE_SCAN, _scan

SRC = Path(__file__).resolve().parents[1] / "src"
ALPHA, BETA = path("python", "alpha"), path("python", "beta")
# Names with an accent. The UTF-8 bytes of the first, read as latin-1, are a name again, so a file read twice hides
# with it; those of the other two are none (a copyright sign, a plus-minus sign)
NAMES = ("n\u00famero", "\u00e9lan", "\u00f1u")
IDS = ("u acute", "e acute", "n tilde")
names = pytest.mark.parametrize("name", NAMES, ids=IDS)


def _text(name, deps=("beta",), encoding="latin-1", family_name="alpha"):
    """The text of a file that declares encoding, depends on deps and defines a function of that name"""
    return (f"# -*- coding: {encoding} -*-\n"
            + source("python", family_name, deps, extra=f"\n\ndef {name}():\n    return 1\n"))


def _put(root, rel, text, encoding="latin-1"):
    (root / rel).write_bytes(text.encode(encoding))


def _main_s_reading(data):
    return data.decode("utf-8-sig", errors="replace")


def _of(results, rel=ALPHA):
    """What scan results hold of a file: its entry, with its imports"""
    [entry] = [entry for entry in results["files"] if entry["path"] == rel]
    return dict(entry, imports=results["imports"].get(rel))


def _entry(root):
    return _of(Headrace(str(root)).project_map)


def _found(result, kind="dependency_cycle"):
    return [v.message for v in result.violations if v.type == kind]


# ---------- E1: a new circle through the file is found on every road that judges a commit ----------

@names
@pytest.mark.parametrize("road", ROADS)
def test_a_commit_that_closes_a_circle_through_the_file_is_refused(tmp_path, monkeypatch, capsys, git_env, road, name):  # noqa: F811
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    _put(repo, ALPHA, _text(name))
    code, out = _run(road, monkeypatch, capsys, repo)
    words = "the changes since HEAD close a circular dependency" if road.startswith("base") else \
        "this commit closes a circular dependency"
    assert code == 1 and [words in line for line in cycle_lines(out)] == [True], out
    assert "cannot parse" not in out and "did not run" not in out, out


def test_the_circle_is_found_where_only_the_staged_content_is_in_the_encoding(tmp_path, monkeypatch, capsys, git_env):  # noqa: F811
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    held = (repo / ALPHA).read_bytes()
    _put(repo, ALPHA, _text(NAMES[0]))
    git(repo, "add", "-A")
    (repo / ALPHA).write_bytes(held)
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and len(cycle_lines(out)) == 1, out


@names
def test_the_circle_is_found_through_such_a_file_that_the_commit_does_not_change(tmp_path, monkeypatch, capsys, git_env, name):  # noqa: F811
    """The wider measured case: the file is in HEAD, and the change of another file, plain UTF-8, closes the circle"""
    repo = project(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    _put(repo, ALPHA, _text(name))
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    write(repo, {BETA: source("python", "beta", ["alpha"])})
    outputs = entry_points(monkeypatch, capsys, repo)
    assert {road: (code, len(cycle_lines(out))) for road, (code, out) in outputs.items()} == {
        "staged": (1, 1), "tree": (1, 1), "base": (1, 1)}, outputs


@names
def test_a_commit_of_such_a_file_that_closes_nothing_passes(tmp_path, monkeypatch, capsys, git_env, name):  # noqa: F811
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    _put(repo, ALPHA, _text(name))
    outputs = entry_points(monkeypatch, capsys, repo)
    assert {road: (code, cycle_lines(out)) for road, (code, out) in outputs.items()} == {
        "staged": (0, []), "tree": (0, []), "base": (0, [])}, outputs


# ---------- E2: a circle the project has already is no finding of a plain check ----------

@names
def test_a_plain_check_does_not_refuse_an_old_circle_through_the_file(tmp_path, monkeypatch, capsys, git_env, name):  # noqa: F811
    repo = project(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    _put(repo, ALPHA, _text(name))
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    for argv in (("check", "."), ("check", ALPHA), ("check", ".", "--base", "HEAD")):
        code, out = run(monkeypatch, capsys, repo, *argv)
        assert (code, cycle_lines(out)) == (0, []), (argv, out)
    result = Headrace(str(repo)).check_file(ALPHA)
    assert result.go_ahead is True and _found(result) == []


@names
def test_the_scan_entry_is_that_of_the_same_text_in_utf_8(tmp_path, name):
    entries = []
    for encoding in ("latin-1", "utf-8"):
        root = project(tmp_path / encoding, "python", {"alpha": [], "beta": []})
        _put(root, ALPHA, _text(name, encoding=encoding), encoding)
        entries.append(_entry(root))
    assert name in entries[0]["functions"] and entries[0].get("parse_error") is None
    assert entries[0] == entries[1]


# ---------- the text: the declared encoding where it decodes ----------

@pytest.mark.parametrize("encoding, name", [
    ("latin-1", "\u00e9lan"), ("iso-8859-15", "\u0153uvre"), ("cp1252", "\u0153uvre"), ("cp1251", "\u0438\u043c\u044f"),
    ("koi8-r", "\u0438\u043c\u044f"), ("shift_jis", "\u540d\u524d"), ("euc-jp", "\u540d\u524d"), ("gbk", "\u540d\u5b57"),
    ("mac-roman", "\u00e9lan")])
def test_the_text_is_what_the_declared_encoding_gives(encoding, name):
    text = _text(name, encoding=encoding)
    assert read_source(text.encode(encoding), "python")[:3] == (text, None, 0)


def test_a_byte_that_is_not_utf_8_on_the_declaration_line_is_read_with_it():
    text = "# coding: latin-1 J\u00f6rg\nx = '\u00e9'\n"
    assert read_source(text.encode("latin-1"), "python").text == text


def test_a_file_saved_in_another_encoding_than_it_declares_is_read_as_declared_where_that_is_python(tmp_path):
    """Declared latin-1, saved in UTF-8: every byte is a latin-1 character, and this name's give a name again"""
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": []})
    _put(root, ALPHA, _text(NAMES[0]), "utf-8")
    as_latin_1 = NAMES[0].encode("utf-8").decode("latin-1")
    assert _entry(root)["functions"] == [unicodedata.normalize("NFKC", as_latin_1)]  # as Python writes a name
    assert _found(Headrace(str(root)).check_file(ALPHA), "parse_error") == []


# ---------- E3: UTF-8 is read as it was ----------

@pytest.mark.parametrize("data", [
    b"", b"x = 1\n", "x = '\u00e9'\n".encode(), "def \u00e9lan():\n    return 1\n".encode(), b"\xef\xbb\xbfx = 1\n",
    "\ufeff# coding: utf-8\ndef \u00e9lan():\n    return 1\n".encode(), "# coding: utf-8\nx = '\u00e9'\n".encode(),
    "# -*- coding: utf-8-unix -*-\r\nx = '\u00e9'\r\n".encode(), "x = 1\n# coding: latin-1\ny = '\u00e9'\n".encode(),
    b"# a\x00b\nx = 1\n", "x = '\ufffd\u2028\x0c'\n".encode()])
def test_a_file_in_utf_8_is_read_byte_for_byte_as_before(data):
    assert read_source(data, "python") == Source(_main_s_reading(data))


# ---------- E4, E5: where the declared encoding cannot be used or does not decode, nothing moves ----------

REFUSED = {
    "no such encoding": b"# coding: nosuchcodec\n",
    "not a text encoding": b"# coding: base64\n",
    "not ASCII-compatible": b"# coding: utf-16\n",
    "an encoding against the mark": b"\xef\xbb\xbf# coding: latin-1\n",
    "a byte that is not ASCII in a comment": b"# coding: ascii\n# caf\xc3\xa9\n",
    "a byte that is not UTF-8 in a comment": b"# coding: utf-8\n# caf\xe9\n",
    "no declaration, a byte that is not UTF-8 in line one": b"# caf\xe9\n",
    "no declaration, a byte that is not UTF-8 further down": b"#\n#\n# caf\xe9\n",
    "a broken double byte in a comment": b"# coding: shift_jis\n# \x81\n",
}
refused = pytest.mark.parametrize("head", REFUSED.values(), ids=REFUSED)


@refused
def test_a_file_whose_declared_encoding_does_not_read_it_keeps_its_text_and_its_imports(tmp_path, head):
    data = head + source("python", "alpha", ["beta"]).encode()
    assert read_source(data, "python") == Source(_main_s_reading(data), lenient=True)
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": []})
    (root / ALPHA).write_bytes(data)
    entry = _entry(root)
    assert entry.get("parse_error") is None and entry["imports"] == [".beta"]
    result = Headrace(str(root)).check_file(ALPHA)
    assert len(_found(result, "parse_error")) == 1 and result.go_ahead is False


@refused
def test_a_circle_through_such_a_file_that_nobody_changed_is_still_found(tmp_path, monkeypatch, capsys, git_env, head):  # noqa: F811
    repo = project(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    (repo / ALPHA).write_bytes(head + source("python", "alpha", ["beta"]).encode())
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    write(repo, {BETA: source("python", "beta", ["alpha"])})
    git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and len(cycle_lines(out)) == 1, out


# ---------- L11a: where the declared encoding decodes to a text that cannot be parsed, nothing moves either ----------

NO_PYTHON = {
    "latin-1 saved in UTF-8, e acute": _text(NAMES[1]).encode("utf-8"),
    "latin-1 saved in UTF-8, n tilde": _text(NAMES[2]).encode("utf-8"),
    "unicode_escape, a line break in a text": (_text("elan", encoding="unicode_escape") + "WORD = 'a\\n'\n").encode("ascii"),
}
no_python = pytest.mark.parametrize("data", NO_PYTHON.values(), ids=NO_PYTHON)


def _with_alpha(root, data, beta=("alpha",)):
    """A project, committed, whose alpha holds data, which depends on beta"""
    repo = project(root, "python", {"alpha": [], "beta": beta})
    (repo / ALPHA).write_bytes(data)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo


@no_python
def test_the_scan_entry_is_the_one_of_the_text_read_as_utf_8(tmp_path, monkeypatch, data):
    from headrace import scanner
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": []})
    (root / ALPHA).write_bytes(data)
    entry, result = _entry(root), Headrace(str(root)).check_file(ALPHA)
    assert entry.get("parse_error") is None and entry["imports"] == [".beta"]
    assert len(_found(result, "parse_error")) == 1 and result.go_ahead is False  # the file's own check refuses it
    parser = scanner.ProjectScanner(root, "python", gitignore=None)
    held = parser.parse_path(ALPHA)
    monkeypatch.setattr(scanner, "read_source", lambda data, language, path=None: Source(_main_s_reading(data)))
    assert held == parser.parse_path(ALPHA)  # field for field


@no_python
def test_a_circle_through_it_that_the_change_of_another_file_closes_is_found(tmp_path, monkeypatch, capsys, git_env, data):  # noqa: F811
    repo = _with_alpha(tmp_path / "repo", data, beta=())
    write(repo, {BETA: source("python", "beta", ["alpha"])})
    outputs = entry_points(monkeypatch, capsys, repo)
    # "base" checks the file itself too, whose parse_error gives 1 in any case: its exit status would prove nothing
    assert {road: (code, len(cycle_lines(out))) for road, (code, out) in outputs.items() if road != "base"} == {
        "staged": (1, 1), "tree": (1, 1)}, outputs
    assert len(cycle_lines(outputs["base"][1])) == 1, outputs


@no_python
def test_the_mend_of_the_file_is_not_refused_for_its_old_circle(tmp_path, monkeypatch, capsys, git_env, data):  # noqa: F811
    repo = _with_alpha(tmp_path / "repo", data)
    mended = _text(NAMES[1], encoding="utf-8")
    result = Headrace(str(repo)).check_new_code(ALPHA, mended)
    assert _found(result) == [] and result.go_ahead is True
    _put(repo, ALPHA, mended, "utf-8")
    outputs = entry_points(monkeypatch, capsys, repo)
    assert {road: (code, cycle_lines(out)) for road, (code, out) in outputs.items()} == {
        "staged": (0, []), "tree": (0, []), "base": (0, [])}, outputs


@no_python
def test_a_commit_of_the_file_that_closes_a_circle_names_both_faults(tmp_path, monkeypatch, capsys, git_env, data):  # noqa: F811
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    (repo / ALPHA).write_bytes(data)
    git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and len(cycle_lines(out)) == 1 and "cannot parse Python code" in out, out


def test_only_a_file_whose_declared_reading_fails_is_parsed_a_second_time(tmp_path, monkeypatch):
    from headrace import scanner
    asked, original = [], scanner.parse_python_source

    def counted(content, *rest):
        asked.append(content)
        return original(content, *rest)
    monkeypatch.setattr(scanner, "parse_python_source", counted)
    parser = scanner.ProjectScanner(tmp_path, "python", gitignore=None)

    def parses(data):
        del asked[:]
        scanner.parse_data(parser, scanner.FileInfo(path="a.py", language="python"), data)
        return len(asked)
    assert parses(b"x = 1\n") == parses(b"def f(:\n") == parses(b"# coding: latin-1\ndef f(:\n") == 1
    assert parses(_text(NAMES[1]).encode("latin-1")) == parses(_text(NAMES[0]).encode("utf-8")) == 1
    assert parses(_text(NAMES[1]).encode("utf-8")) == 2


def test_a_declared_reading_stopped_by_the_machine_is_not_kept_in_the_caches(tmp_path, monkeypatch):
    """A parse that ran into a limit says nothing of the file: the text read as UTF-8 stands for this scan alone"""
    from headrace import scanner
    original = scanner.parse_python_source

    def stopped(content, *rest):
        if NAMES[1] in content:
            error = MemoryError("code too complex: stopped by the test")
            error.transient = True
            raise error
        return original(content, *rest)
    monkeypatch.setattr(scanner, "parse_python_source", stopped)
    parser = scanner.ProjectScanner(tmp_path, "python", gitignore=None)
    info = scanner.parse_data(parser, scanner.FileInfo(path="a.py", language="python"), _text(NAMES[1]).encode("latin-1"))
    assert info.parse_error and info.transient is True


def _marked(error):
    """error, as one that depends on the machine or on a setting carries it"""
    error.transient = True
    return error


# What a parse stopped by a limit raises, each made by hand: no text that nests deep is ever given to a parser here
LIMITS = {
    "the time of the trial parse": lambda: _marked(MemoryError("code too complex: trial parse exceeded 1 seconds")),
    "the parser's own stack": lambda: MemoryError("Parser stack overflowed - Python source too complex to parse"),
    "the parser's own stack, before Python 3.12": lambda: MemoryError(),
    "the depth of the tree": lambda: RecursionError("maximum recursion depth exceeded during ast construction"),
    "the trial parse, nested too deep": lambda: TooComplex("code too complex: nesting too deep", transient=False),
}


@pytest.mark.parametrize("encoding, second", [("latin-1", "fails"), ("utf-8", "is read")])
@pytest.mark.parametrize("limit", LIMITS.values(), ids=LIMITS)
def test_a_limit_that_stopped_the_declared_reading_is_the_reason_named(tmp_path, monkeypatch, limit, encoding, second):
    """The syntax error of the text read as UTF-8 is no fault of a file that is what it declares: a run without the
    limit does not find it. So for every limit: one of the machine (marked transient), a fixed one of the interpreter"""
    from headrace import scanner
    data, original = _text(NAMES[1]).encode(encoding), scanner.parse_python_source
    declared = data.decode("latin-1")

    def stopped(content, *rest):
        if content == declared:
            raise limit()
        return original(content, *rest)
    monkeypatch.setattr(scanner, "parse_python_source", stopped)
    parser = scanner.ProjectScanner(tmp_path, "python", gitignore=None)
    info = scanner.parse_data(parser, scanner.FileInfo(path="a.py", language="python"), data)
    assert info.parse_error == (describe_error(limit()) if second == "fails" else None)
    assert info.transient is getattr(limit(), "transient", False)
    assert info.functions == ([] if second == "fails" else [NAMES[1]])


IN_A_CHILD = """
import json, sys
from headrace import Headrace
guard = Headrace(sys.argv[1])
results = guard.project_map
result = guard.check_file(sys.argv[2])
print(json.dumps({"options": sys.warnoptions, "files": results["files"], "imports": results["imports"],
                  "go_ahead": result.go_ahead,
                  "errors": [v.message for v in result.violations if v.type == "parse_error"]}))
"""


def test_a_codec_s_warning_ends_no_scan_where_warnings_are_errors(tmp_path):
    """unicode_escape warns of a backslash before a letter it does not know; where the person makes warnings errors, that
    is a declared encoding that does not read the file, and its imports are kept. The backslash stands in a comment, of
    which Python's own parser does not warn, so the text read as UTF-8 is parsed. The setting is a child's own"""
    env = {**os.environ, "PYTHONWARNINGS": "error", "PYTHONPATH": str(SRC)}
    found = {}
    for encoding in ("unicode_escape", "utf-8"):  # the second: the text main reads, whatever the file declares
        root = project(tmp_path / encoding, "python", {"alpha": [], "beta": ["alpha"]})
        (root / ALPHA).write_bytes((_text("elan", encoding=encoding) + "# \\d\n").encode("ascii"))
        done = subprocess.run([sys.executable, "-c", IN_A_CHILD, str(root), ALPHA], env=env, cwd=tmp_path,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert done.returncode == 0, done.stderr
        found[encoding] = json.loads(done.stdout)
    of_the_child = found["unicode_escape"]
    assert of_the_child["options"] == ["error"] and of_the_child["imports"][BETA] == [".alpha"]
    assert _of(of_the_child) == _of(found["utf-8"])
    assert of_the_child["imports"][ALPHA] == [".beta"] and "parse_error" not in _of(of_the_child)
    assert len(of_the_child["errors"]) == 1 and of_the_child["go_ahead"] is False


# ---------- E6: the bytes the check hands to the scan ----------

def _handed(monkeypatch, guard):
    """The bytes the cycle step of guard's checks hands to the scan"""
    handed, original = [], guard._checker.scan_with

    def noted(rel, data, project_map):
        handed.append(data)
        return original(rel, data, project_map)
    monkeypatch.setattr(guard._checker, "scan_with", noted)
    return handed


@names
def test_the_check_of_a_file_hands_the_scan_the_file_s_own_bytes(tmp_path, monkeypatch, name):
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": ["alpha"]})
    _put(root, ALPHA, _text(name))
    guard = Headrace(str(root))
    handed = _handed(monkeypatch, guard)
    assert _found(guard.check_file(ALPHA)) == []
    assert handed == [(root / ALPHA).read_bytes()]


def test_the_check_of_a_file_of_another_language_hands_its_own_bytes_too(tmp_path, monkeypatch):
    root = project(tmp_path / "p", "csharp", {"alpha": [], "beta": ["alpha"]})
    rel = path("csharp", "alpha")
    _put(root, rel, source("csharp", "alpha", ["beta"]), "utf-16")
    guard = Headrace(str(root))
    handed = _handed(monkeypatch, guard)
    assert _found(guard.check_file(rel)) == [] and handed == [(root / rel).read_bytes()]


@pytest.mark.parametrize("code", [_text(NAMES[0]), _text("elan") + "WORD = '\u00e9lan'\n",
                                  _text(NAMES[1], encoding="utf-8"), _text(NAMES[1]).split("\n", 1)[1]],
                         ids=["a name", "a text", "declared utf-8", "no declaration"])
def test_code_about_to_be_written_hands_the_utf_8_that_would_be_written(tmp_path, monkeypatch, code):
    """safe_write writes UTF-8 whatever the text declares; the scan reads those bytes as it will read the file, so the
    answer before the write is that of the file after it"""
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": ["alpha"]})
    guard = Headrace(str(root))
    handed = _handed(monkeypatch, guard)
    [message] = _found(guard.check_new_code(ALPHA, code))
    assert "this change closes a circular dependency" in message and handed == [code.encode("utf-8")]
    (root / ALPHA).write_bytes(code.encode("utf-8"))
    after = Headrace(str(root))
    assert _entry(root).get("parse_error") is None and _found(after.check_file(ALPHA)) == []


@pytest.mark.parametrize("name", NAMES[1:], ids=IDS[1:])
def test_a_write_that_python_could_not_read_back_is_a_parse_error_as_before(tmp_path, name):
    """Declared latin-1 and written in UTF-8, the name is none: the checks stop there. That no step asks the scan is
    not asserted"""
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": ["alpha"]})
    result = Headrace(str(root)).check_new_code(ALPHA, _text(name))
    assert len(_found(result, "parse_error")) == 1 and _found(result) == [] and result.go_ahead is False


# ---------- the disk caches ----------

@pytest.mark.parametrize("road", ROADS_OF_THE_SCAN)
def test_an_entry_that_a_program_reading_utf_8_alone_has_cached_is_not_taken(tmp_path, monkeypatch, road):
    """The key of a cached entry holds the token of the program, so the entry without imports is not used again"""
    from headrace import scanner
    root = project(tmp_path / "p", "python", {"alpha": [], "beta": []})
    _put(root, ALPHA, _text(NAMES[0]))
    past = time.time() - 3600  # a file written just now is not kept in the caches
    for file in root.rglob("*.py"):
        os.utime(file, (past, past))
    with monkeypatch.context() as earlier:
        _cache_tokens.another_program(earlier)
        earlier.setattr(scanner, "read_source", lambda data, language, path=None: Source(_main_s_reading(data)))
        assert _of(_scan(root, road))["parse_error"]
        earlier.setattr(scanner, "read_source", None)  # a parse would fail: this entry comes from the cache
        assert _of(_scan(root, road))["parse_error"]
    entry = _of(_scan(root, road))
    assert entry.get("parse_error") is None and entry["imports"] == [".beta"]
