"""scripts/perf_record.py (G-26): the performance record of a fixed set of repositories at pinned commits.

The figures are not tested, the record's form is: a made-up run on a tiny stand-in project appends one table row and
one JSON line to a document, the row is the JSON line written as a row, and the clone is only read. A clone that is
missing, at another commit, or changed is named with what to do, and nothing is measured. The committed
docs/PERFORMANCE.md holds well-formed records of the script's repositories."""
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCUMENT = ROOT / "docs" / "PERFORMANCE.md"
SPEC = importlib.util.spec_from_file_location("perf_record", ROOT / "scripts" / "perf_record.py")
perf_record = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(perf_record)

RECORD_KEYS = {"date", "headrace", "python", "tree_sitter", "machine", "runs", "note", "repositories", "load"}
MACHINE_KEYS = {"system", "machine", "cpu", "cores", "memory_gb"}


def _git(*args, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                          capture_output=True, text=True, check=True).stdout.strip()


def _stand_in(tmp_path: Path) -> tuple:
    """A clone of a tiny project under clones/tiny, and the repository list that names it at its commit"""
    clone = tmp_path / "clones" / "tiny"
    (clone / "pkg").mkdir(parents=True)
    (clone / "pkg" / "a.py").write_text("def add(x, y):\n    return x + y\n", encoding="utf-8")
    (clone / "pkg" / "b.py").write_text("from pkg.a import add\n\n\ndef twice(x):\n    return add(x, x)\n",
                                        encoding="utf-8")
    _git("init", "-q", cwd=clone)
    _git("add", ".", cwd=clone)
    _git("commit", "-q", "-m", "tiny", cwd=clone)
    head = _git("rev-parse", "HEAD", cwd=clone)
    return clone, (("tiny", "Python", head, "https://example.invalid/tiny", "pkg/a.py"),)


def _frame(tmp_path: Path, repositories) -> Path:
    document = tmp_path / "PERFORMANCE.md"
    document.write_text(f"# Records\n\n{perf_record.table_header(repositories)}\n{perf_record.TABLE_END}\n\n"
                        f"```jsonl\n{perf_record.JSON_END}\n", encoding="utf-8")
    return document


def _records(text: str, repositories) -> tuple:
    """The table rows and the JSON lines of a document"""
    header = perf_record.table_header(repositories)
    assert text.count(header) == 1 and text.count(perf_record.TABLE_END) == 1 and text.count(perf_record.JSON_END) == 1
    rows = text.split(header + "\n", 1)[1].split(perf_record.TABLE_END, 1)[0].splitlines()
    lines = text.split("```jsonl\n", 1)[1].split(perf_record.JSON_END, 1)[0].splitlines()
    return rows, [json.loads(line) for line in lines]


def _check_record(record: dict, row: str, repositories) -> None:
    assert set(record) == RECORD_KEYS and set(record["machine"]) == MACHINE_KEYS
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", record["date"])
    assert sorted(record["repositories"]) == sorted(name for name, *_ in repositories)  # the JSON keys are sorted
    for name, _, commit, *_ in repositories:
        figures = record["repositories"][name]
        assert figures["commit"] == commit and figures["files"] > 0
        assert figures["peak_mb"] == max(figures[figure]["peak_mb"] for figure in perf_record.FIGURES)
        for figure in perf_record.FIGURES:
            assert figures[figure]["seconds"] > 0 and figures[figure]["peak_mb"] > 0, (name, figure)
    assert row == perf_record.table_row(dict(record, order=[(name,) for name, *_ in repositories]))
    assert row.count("|") == perf_record.table_header(repositories).splitlines()[0].count("|")


def test_a_run_on_a_stand_in_project_appends_one_record_each_time(tmp_path, capsys):
    clone, repositories = _stand_in(tmp_path)
    document = _frame(tmp_path, repositories)
    argv = [str(clone.parent), "--runs", "1", "--python", sys.executable, "--work", str(tmp_path / "work"),
            "--output", str(document), "--note", "a test run"]
    assert perf_record.main(argv, repositories=repositories) == 0
    assert perf_record.main([*argv[:-1], "a second test run"], repositories=repositories) == 0
    rows, records = _records(document.read_text(encoding="utf-8"), repositories)
    assert len(rows) == len(records) == 2
    assert [record["note"] for record in records] == ["a test run", "a second test run"]
    for row, record in zip(rows, records):
        _check_record(record, row, repositories)
        assert record["runs"] == 1 and record["repositories"]["tiny"]["files"] == 2
    assert f"recorded in {document}" in capsys.readouterr().out


def test_the_clone_is_only_read(tmp_path):
    clone, repositories = _stand_in(tmp_path)
    before = sorted(p.relative_to(clone).as_posix() for p in clone.rglob("*"))
    argv = [str(clone.parent), "--runs", "1", "--work", str(tmp_path / "work"),
            "--output", str(_frame(tmp_path, repositories))]
    assert perf_record.main(argv, repositories=repositories) == 0
    assert sorted(p.relative_to(clone).as_posix() for p in clone.rglob("*")) == before
    assert _git("status", "--porcelain", "--ignored", cwd=clone) == ""


def test_missing_clones_are_named_with_the_commands_that_make_them(tmp_path, capsys):
    document = _frame(tmp_path, perf_record.REPOSITORIES)
    before = document.read_text(encoding="utf-8")
    assert perf_record.main([str(tmp_path / "nowhere"), "--output", str(document)]) == 2
    err = capsys.readouterr().err.splitlines()
    assert err[0] == "perf_record: 5 of 5 repositories cannot be measured:"
    for line, (name, _, commit, url, _) in zip(err[1:], perf_record.REPOSITORIES):
        assert line.startswith(f"  {name}: no clone at ") and f"git -C {name} remote add origin {url}" in line
        assert f"fetch --depth 1 origin {commit}" in line
    assert document.read_text(encoding="utf-8") == before


def test_a_clone_at_another_commit_with_changes_or_without_its_file_is_named(tmp_path, capsys):
    clone, repositories = _stand_in(tmp_path)
    name, language, commit, url, single = repositories[0]
    other = (("tiny", language, "0" * 40, url, single),)
    assert perf_record.missing_clones(clone.parent, other) == [
        f"tiny: {clone} is at {commit}, not at the pinned commit {'0' * 40}; in {clone}: git fetch --depth 1 origin "
        f"{'0' * 40} && git checkout FETCH_HEAD"]
    assert perf_record.missing_clones(clone.parent, ((name, language, commit, url, "pkg/c.py"),)) == [
        f"tiny: {clone} has no pkg/c.py, the file of the single-file check"]
    (clone / "pkg" / "a.py").write_text("changed = 1\n", encoding="utf-8")
    assert perf_record.missing_clones(clone.parent, repositories) == [
        f"tiny: {clone} has changes to tracked files; the record needs the pinned commit as is"]
    assert perf_record.main([str(clone.parent)], repositories=repositories) == 2


def test_a_document_without_the_table_of_these_repositories_is_refused(tmp_path):
    clone, repositories = _stand_in(tmp_path)
    document = _frame(tmp_path, perf_record.REPOSITORIES)
    with pytest.raises(SystemExit, match="no table for these repositories"):
        perf_record.append_record(document, {}, repositories)


def test_the_committed_document_holds_well_formed_records_of_the_script_s_repositories():
    rows, records = _records(DOCUMENT.read_text(encoding="utf-8"), perf_record.REPOSITORIES)
    assert len(rows) == len(records) >= 1
    for row, record in zip(rows, records):
        _check_record(record, row, perf_record.REPOSITORIES)


def test_each_committed_record_is_the_line_its_writer_writes():
    """A JSON line of the committed document is append_record's own line (json.dumps with sorted keys), character
    for character: a key that is renamed sorts elsewhere, and a replacement of the name in the document does not
    move it (the rename of 2026-12-09 left the key that is the tool's name after `load`). Mutant: the record with
    that key where it stood before"""
    text = DOCUMENT.read_text(encoding="utf-8")
    lines = text.split("```jsonl\n", 1)[1].split(perf_record.JSON_END, 1)[0].splitlines()
    assert lines and [json.dumps(json.loads(line), sort_keys=True) for line in lines] == lines


def test_the_repositories_are_the_pins_of_the_document():
    text = DOCUMENT.read_text(encoding="utf-8")
    for name, language, commit, url, single in perf_record.REPOSITORIES:
        assert f"| [{url.removeprefix('https://github.com/')}]({url}) | {language} | `{commit[:8]}` | `{single}` (" \
            in text, name


def test_tree_names_the_headrace_checkout_measured(tmp_path, capsys):
    clone, repositories = _stand_in(tmp_path)
    document = _frame(tmp_path, repositories)
    with pytest.raises(SystemExit) as raised:
        perf_record.main([str(clone.parent), "--tree", str(tmp_path), "--output", str(document)],
                         repositories=repositories)
    assert raised.value.code == 2 and f"--tree: {tmp_path} holds no src/headrace" in capsys.readouterr().err
    argv = [str(clone.parent), "--runs", "1", "--tree", str(ROOT), "--work", str(tmp_path / "work"),
            "--output", str(document)]
    assert perf_record.main(argv, repositories=repositories) == 0
    commit = _git("rev-parse", "--short=8", "HEAD", cwd=ROOT)
    assert _records(document.read_text(encoding="utf-8"), repositories)[1][0]["headrace"] in (commit,
                                                                                         commit + "+changes")


def test_no_bytecode_is_written_into_the_checkout_measured(tmp_path):
    """Headrace runs from a copy of the package in the work directory: the tree-sitter worker it starts for a JavaScript
    file (with the tree-sitter extra) ignores PYTHONDONTWRITEBYTECODE, and its bytecode lands in the copy"""
    import shutil
    clone, repositories = _stand_in(tmp_path)
    (clone / "pkg" / "c.js").write_text("export function add(a, b) {\n  return a + b;\n}\n", encoding="utf-8")
    _git("add", ".", cwd=clone)
    _git("commit", "-q", "-m", "js", cwd=clone)
    repositories = ((*repositories[0][:2], _git("rev-parse", "HEAD", cwd=clone), *repositories[0][3:]),)
    tree = tmp_path / "tree"
    shutil.copytree(ROOT / "src" / "headrace", tree / "src" / "headrace", ignore=shutil.ignore_patterns("__pycache__"))
    argv = [str(clone.parent), "--runs", "1", "--tree", str(tree), "--work", str(tmp_path / "work"),
            "--output", str(_frame(tmp_path, repositories))]
    assert perf_record.main(argv, repositories=repositories) == 0
    assert sorted(p.relative_to(tree).as_posix() for p in tree.rglob("__pycache__")) == []


def test_a_directory_inside_another_checkout_is_no_clone(tmp_path):
    clone, repositories = _stand_in(tmp_path)
    (clone / "inner" / "tiny").mkdir(parents=True)
    problems = perf_record.missing_clones(clone / "inner", repositories)
    assert len(problems) == 1 and problems[0].startswith(f"tiny: no clone at {clone / 'inner' / 'tiny'}; ")


def test_the_temporary_work_directory_is_removed(tmp_path, monkeypatch):
    clone, repositories = _stand_in(tmp_path)
    work = tmp_path / "temporary"
    monkeypatch.setattr(perf_record.tempfile, "mkdtemp", lambda prefix: (work.mkdir(), str(work))[1])
    argv = [str(clone.parent), "--runs", "1", "--output", str(_frame(tmp_path, repositories))]
    assert perf_record.main(argv, repositories=repositories) == 0
    assert not work.exists()
