"""A commit that only deletes files is compared for new dependency cycles as every other commit is, by pre-commit, staged or not,
and by the hook (ledger row N-290): a file that is gone can lead an import to another file. Where the comparison has nothing to
say the answer is the one there was, "no files to check" and exit code 0."""
import pytest

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from git_that_fails import CUT, FAILS, PLACE, WORDS, git_that_fails, posix_only
from headrace import cli_cycles
from old_side_unread import CANNOT, COUNTED, put
from only_deletes import (CIRCLE, CLOSES, HIDES, INIT, MODULES, NO_RULES, NOTHING, modules, plain, refused, repository,
                          since_head, staged, through_the_hook)
from test_unmerged_files_named import _in_a, _named

pytestmark = pytest.mark.usefixtures("git_env")
ROADS = pytest.mark.parametrize("road", [staged, plain], ids=["staged", "plain"])


def _gone(repo, road, *files):
    """files deleted, staged for the staged form and only on the disk for the plain one"""
    if road is staged:
        git(repo, "rm", "-q", *files)  # a directory left empty goes with its last file
    else:
        put(repo, dict.fromkeys(files))


# ---------- what stays ----------

@pytest.mark.parametrize("settings", [INIT, NO_RULES])
def test_with_another_file_edited_the_circle_is_named(tmp_path, monkeypatch, capsys, settings):
    repo = modules(monkeypatch, capsys, tmp_path, settings)
    put(repo, {HIDES: None, "src/other.js": "export const o = 2;\n"})
    git(repo, "add", "-A")
    refused(staged(monkeypatch, capsys, repo), *CIRCLE)
    made, said = through_the_hook(repo)
    refused((1, said), *CIRCLE)
    assert not made


@ROADS
def test_nothing_changed(tmp_path, monkeypatch, capsys, road):
    assert road(monkeypatch, capsys, modules(monkeypatch, capsys, tmp_path)) == NOTHING


@ROADS
@pytest.mark.parametrize("settings", [INIT, NO_RULES])
def test_a_deletion_that_closes_nothing(tmp_path, monkeypatch, capsys, settings, road):
    repo = modules(monkeypatch, capsys, tmp_path, settings)
    _gone(repo, road, "src/other.js")
    assert road(monkeypatch, capsys, repo) == NOTHING


def test_a_deletion_that_closes_nothing_is_committed(tmp_path, monkeypatch, capsys):
    repo = modules(monkeypatch, capsys, tmp_path)
    _gone(repo, staged, "src/other.js")
    made, said = through_the_hook(repo)
    assert made and "no files to check" in said and "Thresholds" not in said, said


def test_a_deletion_that_is_staged_is_not_seen_by_the_plain_form(tmp_path, monkeypatch, capsys):
    """It looks at what is not staged, for a deletion as for an edit"""
    repo = modules(monkeypatch, capsys, tmp_path)
    git(repo, "rm", "-q", HIDES)
    assert plain(monkeypatch, capsys, repo) == NOTHING


@ROADS
@pytest.mark.parametrize("key", ["enabled", "commits"])
def test_a_project_that_switches_the_comparison_off(tmp_path, monkeypatch, capsys, key, road):
    repo = repository(tmp_path, MODULES, f"language: javascript\ndependency_cycles:\n  {key}: false\n")
    _gone(repo, road, HIDES)
    assert road(monkeypatch, capsys, repo) == NOTHING


@ROADS
@pytest.mark.parametrize("key", ["enabled", "commits"])
def test_switched_off_no_side_of_the_comparison_is_built(tmp_path, monkeypatch, capsys, key, road):
    """The answer is that of a comparison that found nothing; what tells the two apart is whether one was made"""
    made, compared = [], cli_cycles._comparison
    monkeypatch.setattr(cli_cycles, "_comparison", lambda *given: made.append(given) or compared(*given))
    for settings, times in (("", 1), (f"dependency_cycles:\n  {key}: false\n", 0)):
        repo = repository(tmp_path / str(times), MODULES, f"language: javascript\n{settings}")
        _gone(repo, road, HIDES)
        made.clear()
        assert road(monkeypatch, capsys, repo)[0] == times and len(made) == times, made


def test_a_move_that_is_not_staged_is_no_commit_that_only_deletes(tmp_path, monkeypatch, capsys):
    """git lists the old paths as deleted and the new ones as untracked: an old circle that moved would read as a new one"""
    repo = repository(tmp_path, {"app/a.js": "import './b';\n", "app/b.js": "import './a';\n"})
    (repo / "app").rename(repo / "core")
    assert plain(monkeypatch, capsys, repo) == NOTHING
    git(repo, "add", "-A")
    code, out = staged(monkeypatch, capsys, repo)
    assert code == 0 and "circular dependency" not in out, out


@pytest.mark.parametrize("road", [plain], ids=["OPEN, NOT RIGHT: row N-494"])
def test_the_plain_form_beside_a_file_that_git_does_not_track(tmp_path, monkeypatch, capsys, road):
    repo = modules(monkeypatch, capsys, tmp_path)
    _gone(repo, road, HIDES)
    put(repo, {"notes.txt": "n\n"})
    assert road(monkeypatch, capsys, repo) == NOTHING


def test_the_staged_form_beside_a_file_that_git_does_not_track(tmp_path, monkeypatch, capsys):
    repo = modules(monkeypatch, capsys, tmp_path)
    _gone(repo, staged, HIDES)
    put(repo, {"notes.txt": "n\n"})
    refused(staged(monkeypatch, capsys, repo), *CIRCLE)


def test_a_deletion_beside_an_unmerged_file(tmp_path, monkeypatch, capsys):
    repo = _in_a(tmp_path)
    git(repo, "rm", "-q", "src/d.js")
    _named(staged(monkeypatch, capsys, repo), "src/a.js")


def test_before_the_first_commit_there_is_nothing_to_compare_with(tmp_path, monkeypatch, capsys):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    put(root, MODULES)
    git(root, "add", "-A")
    put(root, {HIDES: None})
    assert plain(monkeypatch, capsys, root) == NOTHING


BROKEN = "language: [\n"


def test_a_rules_file_that_cannot_be_loaded_adds_no_refusal(tmp_path, monkeypatch, capsys):
    """That such a commit passes beside it is what the answer was; only the comparison is new for a commit that only deletes"""
    repo = repository(tmp_path, MODULES, BROKEN)
    _gone(repo, staged, "src/other.js")
    assert staged(monkeypatch, capsys, repo) == NOTHING


@pytest.mark.parametrize("road", [staged], ids=["OPEN, NOT RIGHT: row N-312"])
def test_the_rules_file_itself_is_deleted(tmp_path, monkeypatch, capsys, road):
    repo = repository(tmp_path, MODULES, "language: javascript\nforbidden_packages: [lodash]\n")
    _gone(repo, road, ".headrace/rules.yaml")
    assert road(monkeypatch, capsys, repo) == NOTHING


# C++: a header under src hides the one of the same name under lib. In both inputs src is gone from the disk with its only file,
# and the include directories of the old side are read from the disk of now, so the new cycle looks old
FILES_BEHIND_SRC = {"one/x.hpp": '#include "two/util.hpp"\n', "src/two/util.hpp": "struct V {};\n",
                    "lib/two/util.hpp": '#include "../../one/x.hpp"\n'}
LAYERS_BEHIND_SRC = {"one/x.hpp": '#include "two/util.hpp"\n', "one/w.hpp": "struct W {};\n",
                     "include/two/util.hpp": "#include <gtest/gtest.h>\n", "src/two/util.hpp": "struct V {};\n",
                     "lib/two/util.hpp": "struct T {};\n", "lib/two/z.hpp": '#include "w.hpp"\n'}
LAYERS = ("language: cpp\ndependency_cycles:\n  layers: true\nlayers:\n  - name: one\n    pattern: 'one/**'\n"
          "  - name: two\n    pattern: 'include/**, lib/**'\n  - name: three\n    pattern: 'src/**'\n")


@pytest.mark.parametrize("files, rules", [(FILES_BEHIND_SRC, "language: cpp\n"), (LAYERS_BEHIND_SRC, LAYERS)], ids=[
    "OPEN, NOT RIGHT: row N-491, a cycle of files", "OPEN, NOT RIGHT: row N-491, a cycle of layers"])
def test_the_include_directories_of_the_disk_of_now(tmp_path, monkeypatch, capsys, files, rules):
    repo = repository(tmp_path, files, rules)
    _gone(repo, staged, "src/two/util.hpp")
    code, out = since_head(monkeypatch, capsys, repo)
    assert code == 0 and "circular dependency" not in out, out
    assert staged(monkeypatch, capsys, repo) == NOTHING


# ---------- compared ----------

@pytest.mark.parametrize("settings", [INIT, NO_RULES])
def test_a_deletion_that_closes_a_circle_is_refused(tmp_path, monkeypatch, capsys, settings):
    repo = modules(monkeypatch, capsys, tmp_path, settings)
    git(repo, "rm", "-q", HIDES)
    refused(staged(monkeypatch, capsys, repo), *CIRCLE)
    made, said = through_the_hook(repo)
    refused((1, said), *CIRCLE)
    assert not made


def test_by_the_plain_form(tmp_path, monkeypatch, capsys):
    repo = modules(monkeypatch, capsys, tmp_path)
    _gone(repo, plain, HIDES)
    refused(plain(monkeypatch, capsys, repo), *CIRCLE)


def test_the_finding_is_that_of_a_commit_with_another_file(tmp_path, monkeypatch, capsys):
    """The same lines, whatever else the commit holds, but for those of the check of the other file"""
    def lines(out):
        return [line for line in out.splitlines() if line.strip() and "src/other.js" not in line
                and not line.startswith(("Skipped: ", "Analysis: "))]
    repo = modules(monkeypatch, capsys, tmp_path)
    git(repo, "rm", "-q", HIDES)
    alone = lines(staged(monkeypatch, capsys, repo)[1])
    put(repo, {"src/other.js": "export const o = 2;\n"})
    git(repo, "add", "-A")
    assert alone == lines(staged(monkeypatch, capsys, repo)[1]) and len(alone) > 3, alone


@ROADS
@pytest.mark.parametrize("below, where", [("", "src/m"), ("pkg", "pkg"), ("pkg", "")], ids=[
    "from a subdirectory", "a project below the top, from it", "a project below the top, from the top"])
def test_wherever_the_command_runs(tmp_path, monkeypatch, capsys, below, where, road):
    """The circle is named from the top of the repository, which is the root of the check"""
    prefix = f"{below}/" if below else ""
    repo = repository(tmp_path, MODULES, below=below)
    _gone(repo, road, prefix + HIDES)
    refused(road(monkeypatch, capsys, repo / where), *(prefix + each for each in CIRCLE))


def test_a_header_that_hid_another(tmp_path, monkeypatch, capsys):
    repo = repository(tmp_path, {**FILES_BEHIND_SRC, "src/keep.hpp": "struct K {};\n"}, "language: cpp\n")
    _gone(repo, staged, "src/two/util.hpp")
    circle = ("lib/two/util.hpp", "one/x.hpp", "lib/two/util.hpp")
    refused(staged(monkeypatch, capsys, repo), *circle)
    made, said = through_the_hook(repo)
    refused((1, said), *circle)
    assert not made


def test_a_python_package_that_hid_a_module_of_its_name(tmp_path, monkeypatch, capsys):
    """Python loads the package before the module"""
    repo = repository(tmp_path, {"a.py": "import m\n", "m.py": "import a\n", "m/__init__.py": "M = 1\n"}, "language: python\n")
    _gone(repo, staged, "m/__init__.py")
    refused(staged(monkeypatch, capsys, repo), "a.py", "m.py", "a.py")


def test_a_circle_beside_a_rules_file_that_cannot_be_loaded(tmp_path, monkeypatch, capsys):
    repo = repository(tmp_path, MODULES, BROKEN)
    _gone(repo, staged, HIDES)
    refused(staged(monkeypatch, capsys, repo), *CIRCLE)


def test_a_circle_at_the_level_warning_is_named_and_passes(tmp_path, monkeypatch, capsys):
    repo = repository(tmp_path, MODULES, "language: javascript\ndependency_cycles:\n  severity: warning\n")
    _gone(repo, staged, HIDES)
    code, out = staged(monkeypatch, capsys, repo)
    assert out.count(CLOSES + " -> ".join(CIRCLE)) == 1 and "check passed" not in out and code == 0, out
    assert out.endswith("\nno files to check\n"), out


def test_a_cycle_of_layers_that_is_counted_as_old_has_its_line(tmp_path, monkeypatch, capsys):
    """Behind an unread C++ header: the line of every commit, and exit code 0, as CONFIG.md, section 16, says"""
    files = {**LAYERS_BEHIND_SRC, "include/two/util.hpp": b"#include <gtest/gtest.h>\n\xff\n", "src/keep.hpp": "struct K {};\n"}
    repo = repository(tmp_path, files, LAYERS)
    _gone(repo, staged, "src/two/util.hpp")
    code, out = staged(monkeypatch, capsys, repo)
    assert out.count(CANNOT) == 1 and out.count(COUNTED) == 1 and "closes a circular" not in out, out
    assert code == 0 and "check passed" not in out and out.endswith("\nno files to check\n"), out


# ---------- a git that does not answer ----------

DELETED, UNTRACKED_FILES = " --diff-filter=D ", " ls-files -z --others "  # the two questions of a tree without files to check


@posix_only
@ROADS
def test_a_comparison_that_did_not_run_is_the_finding(tmp_path, monkeypatch, capsys, road):
    repo = modules(monkeypatch, capsys, tmp_path)
    _gone(repo, road, HIDES)
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACE: FAILS})
    code, out = road(monkeypatch, capsys, repo)
    said = f"the dependency cycle check of this commit did not run: git failed: {WORDS}; run the commit again"
    assert code == 1 and out.count(said) == 1 and "check passed" not in out and "no files to check" not in out, out


@posix_only
def test_a_comparison_that_did_not_run_where_no_file_takes_the_finding(tmp_path, monkeypatch, capsys):
    """A repository of documents: the line stands in the output, and the exit code stays 0, as for a commit that edits one"""
    repo = repository(tmp_path, {"README.md": "one\n", "NOTES.md": "n\n"}, "language: python\n")
    _gone(repo, staged, "NOTES.md")
    git_that_fails(monkeypatch, tmp_path / "bin", {PLACE: FAILS})
    code, out = staged(monkeypatch, capsys, repo)
    line = f"Skipped: the dependency cycle check of this commit did not run: git failed: {WORDS}\n"
    assert code == 0 and out.count(line) == 1 and "check passed" not in out and out.endswith("\nno files to check\n"), out


@posix_only
@pytest.mark.parametrize("road, question, action, reason", [
    (staged, DELETED, FAILS, f"git failed: {WORDS}"), (plain, DELETED, FAILS, f"git failed: {WORDS}"),
    (staged, DELETED, CUT, "git's list of the deleted files is cut short"),
    (plain, UNTRACKED_FILES, FAILS, f"git failed: {WORDS}"),
    (plain, UNTRACKED_FILES, CUT, "git's list of the untracked files is cut short")], ids=[
    "staged, 128", "plain, 128", "a cut answer", "the untracked files, 128", "the untracked files, a cut answer"])
def test_a_git_that_does_not_say_what_is_deleted(tmp_path, monkeypatch, capsys, road, question, action, reason):
    from headrace.cli_commands import run_pre_commit
    repo = modules(monkeypatch, capsys, tmp_path)
    _gone(repo, road, HIDES)
    if question == UNTRACKED_FILES:
        put(repo, {"notes.txt": "n\n"})
    git_that_fails(monkeypatch, tmp_path / "bin", {question: action})
    monkeypatch.chdir(repo)
    code = run_pre_commit(staged=road is staged)
    said = capsys.readouterr()
    lines = [line for line in said.err.splitlines() if "[headrace]" not in line]
    assert (code, said.out, lines) == (1, "", [f"error: cannot get the changed files: {reason}"])
