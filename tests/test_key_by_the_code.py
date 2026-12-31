"""The key of a cached scan entry is made from Headrace's own code (design K15, D2; the designer's answer 24 of
2026-12-22): headrace.derived gives a token of the program and one of the interpreter, both stand in the key of the two
disk caches of the scan (.headrace/cache/scan_cache.json and .headrace/cache/files/), and no number stepped by hand is
left to forget.

Held, for each of the two caches:
- an entry another program or another interpreter wrote is not reused, and one the same two wrote is;
- a process that outlives an upgrade (its files changed after it was loaded) writes no entry, says so once, and leaves
  what the disk holds as it was;
- where no token can be made, no cache file is read or written, and the log says so once;
- the token is looked at once before a cache is written, not once a file, and not at all by a scan that writes nothing;
  a parallel scan writes its entries in batches, one look before each, and one that is killed keeps the batches written.
And of the token: one changed byte, an added and a removed file change it; the same files elsewhere give the same one;
an install's RECORD gives it when it lists every source file with its hash, else the files are hashed.

The tests of whole processes run a copy of the package in processes of their own (_run), so that the copy can be edited.
"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning

import _cache_tokens

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"
SOURCES = {"app/alpha.py": "def alpha():\n    return 1\n", "app/beta.py": "import app.alpha\n\n\ndef beta():\n    return 2\n"}
ROADS = ("incremental", "parallel")

# argv: the project, the road, then what happens, in order: "scan" (a scan by a new ProjectScanning) or "edit:<file>"
# (a line added to that file of the running package). Printed: the files each scan parsed
DRIVER = r"""
import json, os, sys
import headrace
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
project, road, steps = sys.argv[1], sys.argv[2], sys.argv[3:]
package = os.path.dirname(headrace.__file__)
parsed, real = [], ProjectScanner.parse_path
def counted(self, path):
    parsed[-1].append(path)
    return real(self, path)
ProjectScanner.parse_path = counted
for step in steps:
    if step == "scan":
        parsed.append([])
        scanning = ProjectScanning(project, "python", gitignore=None)
        found = scanning.project_map if road == "incremental" else scanning.scan_parallel()
        assert sorted(found["functions"]) == ["alpha", "beta"], found["functions"]
    else:
        with open(os.path.join(package, step.split(":", 1)[1]), "a", encoding="utf-8") as handle:
            handle.write("# edited\n")
print(json.dumps({"package": package, "parsed": [sorted(names) for names in parsed]}))
"""


def _project(root: Path) -> Path:
    """The files of SOURCES, written an hour ago (a file written just now is not kept: RACY_WINDOW)"""
    past = time.time() - 3600
    for rel, text in SOURCES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (past, past))
    return root


@pytest.fixture
def project(tmp_path):
    return _project(tmp_path / "project")


@pytest.fixture
def site(tmp_path):
    """A directory that holds a copy of the package, as a site-packages does"""
    shutil.copytree(PACKAGE, tmp_path / "site" / "headrace", ignore=shutil.ignore_patterns("__pycache__"))
    return tmp_path / "site"


def _run(site: Path, project: Path, road: str, *steps: str):
    """(the files each scan parsed, standard error) of one process that runs the package copied to site"""
    env = {**os.environ, "PYTHONPATH": str(site), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-c", DRIVER, str(project), road, *steps], cwd=str(site), env=env,
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-4000:]
    answer = json.loads(done.stdout)
    assert Path(answer["package"]).resolve() == (site / "headrace").resolve()  # the copy ran, not the package under test
    return answer["parsed"], done.stderr


def _cache_files(project: Path):
    """The scan's cache files on disk, each with its content"""
    cache = project / ".headrace" / "cache"
    files = [cache / "scan_cache.json", *(cache / "files").glob("*.json")]
    return {path.relative_to(cache).as_posix(): path.read_bytes() for path in files if path.exists()}


def _scan(project: Path, road: str):
    scanning = ProjectScanning(project, "python", gitignore=None)
    return scanning.project_map if road == "incremental" else scanning.scan_parallel()


@pytest.fixture
def parsed(monkeypatch):
    """The files the scans of this test parse, in the order they parse them"""
    names, real = [], ProjectScanner.parse_path

    def counted(self, path):
        names.append(path)
        return real(self, path)

    monkeypatch.setattr(ProjectScanner, "parse_path", counted)
    return names


# ---------- whole processes ----------

@pytest.mark.parametrize("road", ROADS)
def test_an_entry_the_same_program_wrote_is_reused(road, site, project):
    first, _ = _run(site, project, road, "scan")
    again, _ = _run(site, project, road, "scan")
    assert (first, again) == ([sorted(SOURCES)], [[]])


@pytest.mark.parametrize("road", ROADS)
def test_an_entry_an_edited_program_finds_is_parsed_again(road, site, project):
    _run(site, project, road, "scan")
    with open(site / "headrace" / "scan_entries" / "go.py", "a", encoding="utf-8") as handle:
        handle.write("#\n")
    again, _ = _run(site, project, road, "scan")
    then, _ = _run(site, project, road, "scan")
    assert (again, then) == ([sorted(SOURCES)], [[]])


@pytest.mark.parametrize("road", ROADS)
def test_a_process_that_outlives_an_upgrade_writes_no_entry(road, site, project):
    """The files of the program change between its load and its first scan: what it reads is read by the old code, and
    an entry of it under the key of the new code would be the new program's own for as long as the file stays"""
    parsed, err = _run(site, project, road, "edit:scan_entries/go.py", "scan", "scan")
    assert _cache_files(project) == {}
    assert parsed == [sorted(SOURCES)] * 2
    assert err.count("not using the disk caches of the scan") == 1, err
    fresh, err = _run(site, project, road, "scan")
    assert fresh == [sorted(SOURCES)] and "disk caches" not in err


@pytest.mark.parametrize("road", ROADS)
def test_an_upgrade_after_a_first_scan_leaves_the_disk_as_it_was(road, site, project):
    _run(site, project, road, "scan")
    before = _cache_files(project)
    assert before
    changed = project / "app" / "alpha.py"
    changed.write_text(SOURCES["app/alpha.py"] + "# more\n", encoding="utf-8")
    past = time.time() - 1800
    os.utime(changed, (past, past))
    parsed, err = _run(site, project, road, "edit:scan_entries/go.py", "scan")
    assert parsed == [["app/alpha.py"]]  # what this program itself wrote is still its own to read
    assert _cache_files(project) == before
    assert err.count("not using the disk caches of the scan") == 1, err


# ---------- one process, its tokens set ----------

@pytest.mark.parametrize("road", ROADS)
@pytest.mark.parametrize("token", ["program_token", "interpreter_token"])
def test_an_entry_under_another_token_is_not_reused(road, token, project, parsed, monkeypatch):
    from headrace import derived
    with monkeypatch.context() as earlier:
        earlier.setattr(derived, token, lambda: "another")
        _scan(project, road)
    assert sorted(parsed) == sorted(SOURCES) and _cache_files(project)
    del parsed[:]
    _scan(project, road)
    assert sorted(parsed) == sorted(SOURCES)
    del parsed[:]
    _scan(project, road)
    assert parsed == []


@pytest.mark.parametrize("road", ROADS)
def test_no_token_means_no_cache_file_is_read_or_written(road, project, parsed, monkeypatch, capsys):
    from headrace import derived
    _scan(project, road)
    before = _cache_files(project)
    assert before
    del parsed[:]
    capsys.readouterr()
    _cache_tokens.no_program_token(monkeypatch)
    assert derived.program_token() is None
    _scan(project, road)
    _scan(project, road)
    assert sorted(parsed) == sorted(list(SOURCES) * 2)  # nothing read
    assert _cache_files(project) == before  # nothing written
    assert capsys.readouterr().err.count("not using the disk caches of the scan") == 1


@pytest.mark.parametrize("road", ROADS)
def test_no_token_writes_nothing_into_an_empty_project(road, project, monkeypatch):
    _cache_tokens.no_program_token(monkeypatch)
    _scan(project, road)
    assert _cache_files(project) == {}


@pytest.mark.parametrize("road", ROADS)
def test_the_token_is_looked_at_once_before_a_cache_is_written(road, project, monkeypatch):
    from headrace import derived
    made, real = [], derived._token_of

    def counted(package):
        made.append(package)
        return real(package)

    monkeypatch.setattr(derived, "_token_of", counted)
    token = derived.program_token()
    _scan(project, road)
    assert len(made) == 1  # two files written, one look
    _scan(project, road)
    assert len(made) == 1  # nothing to write: no look
    assert derived.program_token() is token


def _batch_project(root: Path, count: int) -> Path:
    past = time.time() - 3600
    root.mkdir()
    for number in range(count):
        path = root / f"m{number}.py"
        path.write_text(f"def f{number}():\n    return {number}\n", encoding="utf-8")
        os.utime(path, (past, past))
    return root


def test_the_token_is_looked_at_once_a_batch(tmp_path, monkeypatch):
    """Five entries in batches of two: a look before each of the two full batches and one before the last entry"""
    from headrace import derived, parallel
    assert parallel.BATCH_ENTRIES == 200
    root, made, real = _batch_project(tmp_path / "project", 5), [], derived._token_of
    monkeypatch.setattr(parallel, "BATCH_ENTRIES", 2)
    monkeypatch.setattr(derived, "_token_of", lambda package: made.append(package) or real(package))
    scanning = ProjectScanning(root, "python", gitignore=None)
    scanning._parallel.max_workers = 1
    scanning.scan_parallel()
    assert len(made) == 3 and len(_cache_files(root)) == 5


KILLED = r"""
import os, sys
from headrace import parallel
from headrace.scanner import ProjectScanner
from headrace.scanning import ProjectScanning
parallel.BATCH_ENTRIES = 2
parsed, real = [], ProjectScanner.parse_path
def dies(self, path):
    if len(parsed) == 3:
        os._exit(9)
    parsed.append(path)
    return real(self, path)
ProjectScanner.parse_path = dies
scanning = ProjectScanning(sys.argv[1], "python", gitignore=None)
scanning._parallel.max_workers = 1
scanning.scan_parallel()
"""


def test_a_parallel_scan_that_is_killed_keeps_the_batches_it_wrote(tmp_path, parsed):
    """Killed at its fourth file: the first two entries were written as a batch, the third waited in memory"""
    root = _batch_project(tmp_path / "project", 5)
    env = {**os.environ, "PYTHONPATH": str(PACKAGE.parent), "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-c", KILLED, str(root)], env=env, capture_output=True, text=True, timeout=300)
    assert done.returncode == 9, done.stderr[-4000:]
    assert len(_cache_files(root)) == 2
    _scan(root, "parallel")
    assert sorted(parsed) == ["m2.py", "m3.py", "m4.py"]


def test_a_parallel_scan_that_is_interrupted_writes_what_it_made(tmp_path, monkeypatch):
    """Interrupted at its third file: the entries made are written as the scan ends, though they fill no batch"""
    root, real = _batch_project(tmp_path / "project", 5), ProjectScanner.parse_path

    def interrupted(self, path):
        if path == "m2.py":
            raise KeyboardInterrupt
        return real(self, path)

    monkeypatch.setattr(ProjectScanner, "parse_path", interrupted)
    scanning = ProjectScanning(root, "python", gitignore=None)
    scanning._parallel.max_workers = 1
    with pytest.raises(KeyboardInterrupt):
        scanning.scan_parallel()
    monkeypatch.undo()
    assert {"m0.py", "m1.py"} <= _kept(root) and "m2.py" not in _kept(root)


# A file name that is not valid UTF-8, as Python reads it from a disk that allows one (Linux; the disks of macOS refuse
# it, so the tests put it in place of another file's name where the cache makes the name of its own file)
UNWRITABLE = "m\udcff.py"


def _unwritable(monkeypatch, *keys: str) -> None:
    from headrace import parallel
    real = parallel.OptimizedCache._file_name
    monkeypatch.setattr(parallel.OptimizedCache, "_file_name",
                        staticmethod(lambda name: real(UNWRITABLE if name in keys else name)))


def _kept(root: Path):
    return {json.loads(data)["key"] for data in _cache_files(root).values()}


@pytest.mark.parametrize("batch, bad", [(200, ["m0.py"]), (2, ["m0.py"]), (2, ["m1.py"]), (1, ["m0.py"]),
                                        (200, ["m1.py", "m3.py"]), (2, ["m0.py", "m1.py"]), (2, ["m4.py"])],
                         ids=["written as the scan ends", "in a batch another file fills", "in a batch it fills", "alone",
                              "two in one batch", "two that are a batch", "the last file"])
def test_an_entry_that_cannot_be_written_costs_itself_alone(batch, bad, tmp_path, parsed, monkeypatch, capsys):
    """The scan gives every file and raises nothing, a warning names each file whose entry was not written, every other
    entry is on disk, and the next scan parses those files alone again"""
    from headrace import parallel
    count = 5
    root, names = _batch_project(tmp_path / "project", count), {f"m{number}.py" for number in range(count)}
    monkeypatch.setattr(parallel, "BATCH_ENTRIES", batch)
    _unwritable(monkeypatch, *bad)
    functions = sorted(f"f{number}" for number in range(count))
    for expected in (sorted(names), bad):
        del parsed[:]
        scanning = ProjectScanning(root, "python", gitignore=None)
        scanning._parallel.max_workers = 1
        assert sorted(scanning.scan_parallel()["functions"]) == functions
        assert sorted(parsed) == expected and _kept(root) == names - set(bad)
        said = [line for line in capsys.readouterr().err.splitlines() if "was not written to the file cache" in line]
        assert len(said) == len(bad) and all(any(f"the entry of {key} was not written" in line for line in said)
                                             for key in bad), said


@pytest.mark.skipif(sys.platform == "win32", reason="names with * ? \\ or trailing spaces, FIFOs and symlinks are "
                                                    "POSIX-only here")
def test_a_real_file_whose_name_is_not_utf8_costs_its_entry_alone(tmp_path, parsed, capsys):
    """The same with a real file, where the file system takes such a name (Linux; the disks of macOS refuse it)"""
    root = _batch_project(tmp_path / "project", 2)
    name = os.fsdecode(b"caf\xe9.py")
    try:
        (root / name).write_bytes(b"def named():\n    return 1\n")
    except OSError:
        pytest.skip("this file system refuses names that are not UTF-8")
    past = time.time() - 3600
    os.utime(root / name, (past, past))
    for expected in ({"m0.py", "m1.py", name}, {name}):
        del parsed[:]
        assert sorted(_scan(root, "parallel")["functions"]) == ["f0", "f1", "named"]
        assert set(parsed) == expected and _kept(root) == {"m0.py", "m1.py"}
        said = [line for line in capsys.readouterr().err.splitlines() if "was not written to the file cache" in line]
        assert len(said) == 1 and "the entry of caf" in said[0], said


def test_a_whole_batch_of_200_keeps_all_but_the_entry_that_cannot_be_written(tmp_path, monkeypatch):
    """At the size a scan uses, with four threads: 201 files, one full batch and one entry left"""
    from headrace import parallel
    assert parallel.BATCH_ENTRIES == 200
    root = _batch_project(tmp_path / "project", 201)
    _unwritable(monkeypatch, "m7.py")
    assert len(_scan(root, "parallel")["files"]) == 201
    assert _kept(root) == {f"m{number}.py" for number in range(201)} - {"m7.py"}


def test_an_entry_nested_too_deep_to_write_costs_itself_alone(tmp_path, monkeypatch, capsys):
    from headrace import parallel
    root, real = _batch_project(tmp_path / "project", 3), parallel.sign_record

    def signed(secret, purpose, payload):
        if payload[0] == "m1.py":
            raise RecursionError("maximum recursion depth exceeded")
        return real(secret, purpose, payload)

    monkeypatch.setattr(parallel, "sign_record", signed)
    found = _scan(root, "parallel")
    assert sorted(found["functions"]) == ["f0", "f1", "f2"] and len(_cache_files(root)) == 2
    assert capsys.readouterr().err.count("the entry of m1.py was not written to the file cache") == 1


@pytest.mark.parametrize("road", ROADS)
def test_a_process_that_saw_its_files_change_reads_no_disk_cache(road, project, parsed, monkeypatch):
    from headrace import derived
    _scan(project, road)
    del parsed[:]
    monkeypatch.setattr(derived, "_off", derived.CHANGED)
    monkeypatch.setattr(derived, "_said", True)
    _scan(project, road)
    assert sorted(parsed) == sorted(SOURCES)


@pytest.mark.parametrize("token, words", [("another", "have changed since this process loaded them"),
                                          (None, "no digest of Headrace's own files could be made")])
def test_the_log_says_whether_the_files_changed_or_could_not_be_read(token, words, project, monkeypatch, capsys):
    from headrace import derived
    monkeypatch.setattr(derived, "_off", "")
    monkeypatch.setattr(derived, "_said", False)
    monkeypatch.setattr(derived, "_token_of", lambda package: token)
    _scan(project, "incremental")
    assert _cache_files(project) == {} and words in capsys.readouterr().err


def test_the_deprecated_version_of_the_body_hashes_takes_part_in_no_key(tmp_path, monkeypatch):
    """CONTENT_HASH_VERSION stays for one release (docs/COMPATIBILITY.md) as a name to read; its value decides nothing"""
    from headrace import content_hash
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    key = scanning._entry_key()
    assert isinstance(content_hash.CONTENT_HASH_VERSION, int)
    monkeypatch.setattr(content_hash, "CONTENT_HASH_VERSION", content_hash.CONTENT_HASH_VERSION + 1)
    assert scanning._entry_key() == key


def test_the_key_holds_both_tokens_and_no_number():
    from headrace import derived, scanning
    key = ProjectScanning(Path.cwd(), "python", gitignore=None)._entry_key()
    assert key.startswith(f"{derived.program_token()}:{derived.interpreter_token()}:python:")
    assert not [name for name in vars(scanning) if name.endswith("_FORMAT")]


def test_the_interpreter_token_is_the_implementation_and_its_full_version():
    from headrace import derived
    version = sys.version_info
    assert derived.interpreter_token() == (f"{sys.implementation.name}-{version.major}.{version.minor}."
                                           f"{version.micro}-{version.releaselevel}{version.serial}")


# ---------- the token ----------

FILES = {"__init__.py": "x = 1\n", "core.py": "y = 2\n", "checkers/size.py": "z = 3\n"}


def _package(root: Path, files=None) -> str:
    for rel, text in (files or FILES).items():
        path = root / "headrace" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return str(root / "headrace")


def _recorded(root: Path, rows) -> Path:
    """The RECORD of an install beside the package under root, with these rows"""
    info = root / "headrace-0.1.3.dist-info"
    info.mkdir()
    (info / "RECORD").write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")
    return info / "RECORD"


def _row(rel: str, text: str) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii").rstrip("=")
    return f"headrace/{rel},sha256={digest},{len(text)}"


OTHER_ROWS = ["../../../bin/headrace,sha256=abc,210", "headrace-0.1.3.dist-info/RECORD,,",
              "headrace/__pycache__/core.cpython-312.pyc,,", "headrace/py.typed,sha256=47DEQpj8HBSa,0"]


def test_the_same_files_elsewhere_give_the_same_token(tmp_path):
    from headrace import derived
    here, there = _package(tmp_path / "a"), _package(tmp_path / "b")
    os.makedirs(os.path.join(there, "__pycache__"))
    Path(there, "__pycache__", "core.cpython-312.pyc").write_bytes(b"bytecode")
    assert derived._token_of(here) == derived._token_of(there) is not None


@pytest.mark.parametrize("files", [
    {**FILES, "core.py": "y = 3\n"},
    {**FILES, "extra.py": ""},
    {rel: text for rel, text in FILES.items() if rel != "core.py"},
    {"__init__.py": "x = 1\n", "core2.py": "y = 2\n", "checkers/size.py": "z = 3\n"},
    {"__init__.py": "y = 2\n", "core.py": "x = 1\n", "checkers/size.py": "z = 3\n"},
], ids=["a changed byte", "an added file", "a removed file", "a renamed file", "two contents exchanged"])
def test_a_change_of_the_files_changes_the_token(files, tmp_path):
    from headrace import derived
    assert derived._token_of(_package(tmp_path / "a")) != derived._token_of(_package(tmp_path / "b", files))


def test_a_record_of_every_source_file_gives_the_token_without_reading_them(tmp_path):
    """The two roads give one token for the same files; and by RECORD a file edited inside an installed package is not
    seen (the cost README names)"""
    from headrace import derived
    plain, installed = _package(tmp_path / "a"), _package(tmp_path / "b")
    _recorded(tmp_path / "b", OTHER_ROWS + [_row(rel, text) for rel, text in reversed(FILES.items())])
    token = derived._token_of(installed)
    assert token == derived._token_of(plain)
    Path(installed, "core.py").write_bytes(b"y = 3\n")
    assert derived._token_of(installed) == token


def test_another_record_gives_another_token(tmp_path):
    from headrace import derived
    first, second = _package(tmp_path / "a"), _package(tmp_path / "b")
    _recorded(tmp_path / "a", [_row(rel, text) for rel, text in FILES.items()])
    _recorded(tmp_path / "b", [_row(rel, text + "#" * (rel == "core.py")) for rel, text in FILES.items()])
    assert derived._token_of(first) != derived._token_of(second)


ROWS = [_row(rel, text) for rel, text in FILES.items()]


@pytest.mark.parametrize("rows", [
    ["__editable__.headrace-0.1.3.pth,sha256=abc,40"] + OTHER_ROWS[:2],
    ROWS[:-1],
    ROWS + [_row("gone.py", "")],
    ROWS[:-1] + ["headrace/checkers/size.py,,"],
    [],
], ids=["an editable install", "a file it does not list", "a file that is gone", "a file without its hash", "empty"])
def test_a_record_that_does_not_list_the_source_files_leads_to_their_hashes(rows, tmp_path):
    from headrace import derived
    package = _package(tmp_path / "a")
    _recorded(tmp_path / "a", rows)
    token = derived._token_of(package)
    assert token == derived._token_of(_package(tmp_path / "b"))
    Path(package, "core.py").write_bytes(b"y = 3\n")
    assert derived._token_of(package) != token  # the files themselves were read


def test_two_installs_beside_one_package_lead_to_the_hashes(tmp_path):
    """Which of the two RECORDs is the running package's cannot be told"""
    from headrace import derived
    package = _package(tmp_path / "a")
    _recorded(tmp_path / "a", ROWS)
    shutil.copytree(tmp_path / "a" / "headrace-0.1.3.dist-info", tmp_path / "a" / "headrace-0.1.2.dist-info")
    token = derived._token_of(package)
    Path(package, "core.py").write_bytes(b"y = 3\n")
    assert derived._token_of(package) != token


def test_no_road_gives_no_token(tmp_path, monkeypatch):
    from headrace import derived
    package = _package(tmp_path / "a")
    _recorded(tmp_path / "a", ROWS)

    def refused(*args):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(derived, "_read", refused)
    assert derived._token_of(package) is None
    assert derived._token_of(str(tmp_path / "nowhere")) is None  # a package in an archive has no directory
    empty = tmp_path / "empty" / "headrace"
    empty.mkdir(parents=True)
    assert derived._token_of(str(empty)) is None
