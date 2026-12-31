"""The commit-time dependency_cycle step that did not run at all, where the run has no result and the scan holds no source
file: a repository of documents, or one whose source files are gone from the disk (cell S14 of the line "a git that cannot
answer"). Standard error alone said it, exit 0, and a new circle of the index could pass so. "A stderr warning and exit 0 with
no text, JSON or SARIF record is that silent pass" (the designer, 2026-12-24): the line and its one record stand in the
answer, on one result made for the first changed file under the path that is there and is not a symbolic link (for pre-commit
the first of git's list, whatever it is), else for the path itself; the exit status stays 0."""
import json
from urllib.parse import quote

import pytest

from cycle_commits import cycle_lines, git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import write
from git_that_fails import DIFF, FAILS, WORDS, git_that_fails, hangs, posix_only, still_running
from test_commit_step_not_run import BASE_LINE, COMMIT_LINE
from unread_changed_files import answer, cycle_findings, entries, exempt, step_records

pytestmark = posix_only
SINCE, COMMIT = (f"{line}git failed: {WORDS}" for line in (BASE_LINE, COMMIT_LINE))
FORMATS = ("text", "markdown", "sarif")
PATH_COUNT = "1 path not checked (no file to name 1)"
FILE_COUNT = "1 file not checked (not among the files checked 1)"
PYTHON, TYPESCRIPT = "language: python\n", "language: typescript\n"


def _repo(root, files, rules=PYTHON):
    write(root, {".headrace/rules.yaml": rules, ".gitignore": ".headrace/cache/\n", **files})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def _documents(tmp_path):
    return _repo(tmp_path / "repo", {"README.md": "one\n", "docs/a.md": "a\n", "NOTES.md": "n\n"})


def _breaks(tmp_path, monkeypatch, action=FAILS):
    git_that_fails(monkeypatch, tmp_path / "bin", {DIFF: action})


def _pre_commit(monkeypatch, capsys, repo, *form, line=COMMIT):
    """The line stands once in the output of a commit that passes, before its closing line"""
    code, out = run(monkeypatch, capsys, repo, "pre-commit", *form)
    assert code == 0 and out.count(f"Skipped: {line}\n") == 1, out
    assert out.index(line) < out.index("file was checked"), out
    return out


def _check(monkeypatch, capsys, repo, target, file, line=SINCE):
    """check <target> --base HEAD: the line and one record in every format, on the one result of file; the text"""
    code, found = answer(monkeypatch, capsys, repo, target)
    assert code == 0 and cycle_findings(found) == [] and found["skipped_checks"].count(line) == 1, found
    assert step_records(found) == [()], found["skips"]
    if "files" in found:
        assert {name: step_records(entry) for name, entry in entries(found).items()} == {file: [()]}
        assert entries(found)[file]["risk_level"] == "not_checked"
    texts = {}
    for format_ in FORMATS:
        code, texts[format_] = run(monkeypatch, capsys, repo, "check", target, "--base", "HEAD", "--format", format_)
        assert code == 0 and (format_ == "sarif" or texts[format_].count(line) == 1), (format_, texts[format_])
    [log] = json.loads(texts["sarif"])["runs"]
    told = log["invocations"][0]["toolExecutionNotifications"]
    notes = [each["message"]["text"] for each in told]
    assert notes.count(line) == 1, notes
    if "files" in found:  # of a directory's answer, the log names the place of the one result
        places = [each["physicalLocation"]["artifactLocation"]["uri"] for one in told for each in one.get("locations", ())]
        assert places.count(quote(file)) == 1, places
    return texts["text"]


@pytest.mark.parametrize("form", [("--staged",), ()], ids=["staged", "tree"])
def test_a_commit_of_a_document_says_it(tmp_path, git_env, monkeypatch, capsys, form):  # noqa: F811
    repo = write(_documents(tmp_path), {"README.md": "two\n"})
    if form:
        git(repo, "add", "README.md")
    _breaks(tmp_path, monkeypatch)
    _pre_commit(monkeypatch, capsys, repo, *form)


@pytest.mark.parametrize("target, changed, file", [
    (".", "README.md", "README.md"), ("docs", "docs/a.md", "docs/a.md"), ("README.md", "README.md", "README.md"),
    ("README.md", "NOTES.md", "README.md")],
    ids=["the project", "a directory", "a changed file", "a file that did not change"])
def test_a_check_since_a_revision_says_it_in_every_format(tmp_path, git_env, monkeypatch, capsys, target,  # noqa: F811
                                                          changed, file):
    repo = write(_documents(tmp_path), {changed: "two\n"})
    _breaks(tmp_path, monkeypatch)
    text = _check(monkeypatch, capsys, repo, target, file)
    assert "path not checked" not in text, text


def test_the_first_changed_file_is_named(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = write(_documents(tmp_path), {"docs/a.md": "two\n", "README.md": "two\n", "NOTES.md": "two\n"})
    _breaks(tmp_path, monkeypatch)
    _check(monkeypatch, capsys, repo, ".", "NOTES.md")


def test_a_path_with_no_changed_file_is_counted_as_a_path(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Nothing under docs changed: the result is of docs itself, and no count calls it a file"""
    repo = write(_documents(tmp_path), {"README.md": "two\n"})
    _breaks(tmp_path, monkeypatch)
    text = _check(monkeypatch, capsys, repo, "docs", "docs")
    assert PATH_COUNT in text and "1 file not checked" not in text, text
    code, found = answer(monkeypatch, capsys, repo, "docs")
    assert found["files_not_checked"] == {"total": 1, "by_kind": {"no file to name": 1}}


def test_a_file_is_counted_as_a_file_whatever_its_name(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The summary of its result begins as the one of a path does"""
    repo = write(_documents(tmp_path), {"the path home.md": "new\n"})
    git(repo, "add", "the path home.md")
    _breaks(tmp_path, monkeypatch)
    text = _check(monkeypatch, capsys, repo, ".", "the path home.md")
    assert FILE_COUNT in text and "path not checked" not in text, text
    code, found = answer(monkeypatch, capsys, repo)
    assert found["files_not_checked"] == {"total": 1, "by_kind": {"not among the files checked": 1}}


def test_a_deleted_document_alone_leaves_the_path_that_was_asked(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The result is made for the first changed file that is there: none is"""
    repo = _documents(tmp_path)
    git(repo, "rm", "-q", "README.md")
    _breaks(tmp_path, monkeypatch)
    assert PATH_COUNT in _check(monkeypatch, capsys, repo, ".", ".")


@pytest.mark.parametrize("leads, counted, kinds", [
    ("NOTES.md", PATH_COUNT, {"no file to name": 1}),
    ("nowhere", "1 symbolic link and 1 path not checked (no file to name 1, symlink 1)",
     {"no file to name": 1, "symlink": 1})], ids=["to a document", "to nowhere"])
def test_a_changed_link_alone_leaves_the_path_that_was_asked(tmp_path, git_env, monkeypatch, capsys, leads,  # noqa: F811
                                                             counted, kinds):
    """The result is made for the first changed file that is no symbolic link: none is. A link that leads nowhere is counted
    beside it as every link that the scan did not enter"""
    repo = _documents(tmp_path)
    (repo / "guide.md").symlink_to(leads)
    git(repo, "add", "guide.md")
    _breaks(tmp_path, monkeypatch)
    text = _check(monkeypatch, capsys, repo, ".", ".")
    assert counted in text, text
    code, found = answer(monkeypatch, capsys, repo)
    assert found["files_not_checked"] == {"total": sum(kinds.values()), "by_kind": kinds} and found["base"]["files"] == 0


# ---------- a new circle in the index, and no source file on the disk ----------

def _circle(tmp_path, closes=True):
    """A package goes before a module of its name: with util/__init__.py deleted, x.py reaches util.py, which imports it
    (closes; else it imports nothing)"""
    repo = _repo(tmp_path / "repo", {"util/__init__.py": "", "util.py": "import x\n" if closes else "U = 1\n",
                                     "x.py": "import util\n", "README.md": "one\n"})
    write(repo, {"README.md": "two\n"})
    git(repo, "rm", "-q", "util/__init__.py")
    git(repo, "add", "README.md")
    for name in ("util.py", "x.py"):
        (repo / name).unlink()
    return repo


def _circle_of_a_build_file(tmp_path, closes=True):
    """The alias leads to another directory, whose file imports the importer (closes; else it imports nothing)"""
    second = 'import { a } from "../a";\nexport const b = a;\n' if closes else "export const b = 2;\n"
    alias = '{"compilerOptions": {"baseUrl": ".", "paths": {"@x/*": ["%s/*"]}}}\n'
    repo = _repo(tmp_path / "repo", {"a.ts": 'import { b } from "@x/b";\nexport const a = b;\n',
                                     "one/b.ts": "export const b = 1;\n",
                                     "two/b.ts": second,
                                     "tsconfig.json": alias % "one"}, TYPESCRIPT)
    write(repo, {"tsconfig.json": alias % "two"})
    git(repo, "add", "tsconfig.json")
    for name in ("a.ts", "one/b.ts", "two/b.ts"):
        (repo / name).unlink()
    return repo


@pytest.mark.parametrize("made", [_circle, _circle_of_a_build_file], ids=["a deletion", "a build file"])
def test_a_new_circle_of_the_index_never_passes_without_a_word(tmp_path, git_env, monkeypatch, capsys, made):  # noqa: F811
    repo = made(tmp_path)
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 1 and len(cycle_lines(out)) == 1, out  # the control: git answers
    _breaks(tmp_path, monkeypatch)
    _pre_commit(monkeypatch, capsys, repo, "--staged")


@pytest.mark.parametrize("made", [_circle, _circle_of_a_build_file], ids=["a deletion", "a build file"])
def test_the_same_change_without_a_circle_makes_no_result_where_git_answers(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                            capsys, made):
    repo = made(tmp_path, closes=False)
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 0 and "did not run" not in out and cycle_lines(out) == [], out
    code, found = answer(monkeypatch, capsys, repo)
    assert code == 0 and "did not run" not in str(found) and step_records(found) == [] and entries(found) == {}, found


def test_a_commit_that_takes_the_last_source_file_says_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _repo(tmp_path / "repo", {"a.py": "X = 1\n", "README.md": "one\n"})
    write(repo, {"README.md": "two\n"})
    git(repo, "rm", "-q", "a.py")
    git(repo, "add", "README.md")
    _breaks(tmp_path, monkeypatch)
    _pre_commit(monkeypatch, capsys, repo, "--staged")
    _check(monkeypatch, capsys, repo, ".", "README.md")


# ---------- what stays ----------

@pytest.mark.parametrize("rules, code", [("", 1), (exempt("**"), 0)], ids=["it can take the finding", "exempt"])
def test_a_staged_file_that_is_gone_from_the_disk_has_a_result(tmp_path, git_env, monkeypatch, capsys, rules,  # noqa: F811
                                                               code):
    repo = _repo(tmp_path / "repo", {"README.md": "one\n"}, PYTHON + rules)
    write(repo, {"a.py": "X = 1\n"})
    git(repo, "add", "a.py")
    (repo / "a.py").unlink()
    _breaks(tmp_path, monkeypatch)
    ended, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert ended == code and out.count(f"Skipped: {COMMIT}\n") == 1, out


def test_where_git_answers_no_result_is_made(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = write(_documents(tmp_path), {"README.md": "two\n"})
    for target in (".", "docs", "README.md"):
        code, found = answer(monkeypatch, capsys, repo, target)
        assert code == 0 and "did not run" not in str(found) and step_records(found) == [], found
        assert entries(found) == {} if "files" in found else True
    git(repo, "add", "README.md")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 0 and "did not run" not in out, out


def test_the_limit_of_time_is_said_there_too(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = write(_documents(tmp_path), {"README.md": "two\n"})
    monkeypatch.setenv("HEADRACE_GIT_TIMEOUT", "2")
    _breaks(tmp_path, monkeypatch, hangs(tmp_path / "pids"))
    limit = "git failed: it did not answer within 2 seconds"
    _pre_commit(monkeypatch, capsys, repo, line=COMMIT_LINE + limit)
    code, found = answer(monkeypatch, capsys, repo, ".")
    assert code == 0 and found["skipped_checks"].count(BASE_LINE + limit) == 1 and step_records(found) == [()]
    assert still_running(tmp_path / "pids") == []
