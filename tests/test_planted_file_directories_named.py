"""A directory that a file switches off is named with that file (design K5, line L1; the designer's answer 1 (a) of
2026-12-19 with its condition: "the line should name the file and the directory it switches off, in both the
single-file and the `check .` answers"; the lead's ruling of 2026-12-19 21:10).

The one decider of a directory's skip (source_walk.skip_reason) returns its reason, a result_notes.Cut of cause
"role": covers is the directory, source the file that decided (a marker inside it, a build file beside it), "" for a
directory skipped by its own name or by .gitignore, which is not named, as before."""
import pytest

from headrace.core_scope import skipped_directory, skipped_directory_reason
from headrace.result_notes import Cut
from headrace.source_walk import skip_reason


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


# (files, a file under the directory, the directory switched off, the file that switched it off, the rule)
BY_A_FILE = [
    ({"src/views/CMakeCache.txt": "", "src/views/page.py": ""}, "src/views/page.py", "src/views",
     "src/views/CMakeCache.txt", "cmake build tree"),
    ({"lib/r/packrat.lock": "", "lib/r/x.py": ""}, "lib/r/x.py", "lib/r", "lib/r/packrat.lock", "packrat library"),
    ({"tools/env1/pyvenv.cfg": "home = /usr/bin\n", "tools/env1/m.py": ""}, "tools/env1/m.py", "tools/env1",
     "tools/env1/pyvenv.cfg", "virtual environment"),
    ({"svc/go.mod": "module x\n", "svc/vendor/m.py": ""}, "svc/vendor/m.py", "svc/vendor", "svc/go.mod",
     "vendored dependencies"),
    ({"app/App.csproj": "<Project />\n", "app/bin/m.py": ""}, "app/bin/m.py", "app/bin", "app/App.csproj",
     "build output"),
    ({"mod/build.gradle": "", "mod/build/gen.py": ""}, "mod/build/gen.py", "mod/build", "mod/build.gradle",
     "build output"),
    ({"web/composer.json": "{}", "web/var/cache/c.py": ""}, "web/var/cache/c.py", "web/var/cache",
     "web/composer.json", "build output"),
    ({"pkg/_pkgdown.yml": "", "pkg/docs/site.py": ""}, "pkg/docs/site.py", "pkg/docs", "pkg/_pkgdown.yml",
     "r output"),
    ({"doc/report.Rmd": "", "doc/report_files/x.py": ""}, "doc/report_files/x.py", "doc/report_files",
     "doc/report.Rmd", "r output"),
]
# (files, a file under the directory, the directory skipped by its own name)
BY_ITS_NAME = [
    ({"web/node_modules/m.py": ""}, "web/node_modules/m.py", "web/node_modules"),
    ({"build/gen.py": ""}, "build/gen.py", "build"),
    ({"cmake-build-debug/m.py": ""}, "cmake-build-debug/m.py", "cmake-build-debug"),
]


@pytest.mark.parametrize("files,rel,directory,by,rule", BY_A_FILE)
def test_the_reason_names_the_directory_and_the_file_that_switched_it_off(tmp_path, files, rel, directory, by, rule):
    root = _tree(tmp_path / "proj", {"pyproject.toml": "", **files})
    reason = skipped_directory_reason(root, rel)
    assert isinstance(reason, Cut)
    assert (reason.cause, reason.covers, reason.source, reason.rule, reason.checks) == ("role", directory, by, rule, ())
    assert directory in reason.note() and by in reason.note()
    # the old answer is the directory's name, as before (its callers unchanged)
    assert skipped_directory(root, rel) == directory.rsplit("/", 1)[-1]


@pytest.mark.parametrize("files,rel,directory", BY_ITS_NAME)
def test_a_directory_skipped_by_its_name_has_no_file(tmp_path, files, rel, directory):
    root = _tree(tmp_path / "proj", {"pyproject.toml": "", **files})
    reason = skipped_directory_reason(root, rel)
    assert (reason.cause, reason.covers, reason.source) == ("role", directory, "")


def test_a_directory_entered_has_no_reason(tmp_path):
    root = _tree(tmp_path / "proj", {"pyproject.toml": "", "src/views/page.py": "", "pkg/build/m.py": ""})
    assert skipped_directory_reason(root, "src/views/page.py") is None
    assert skipped_directory_reason(root, "pkg/build/m.py") is None


def test_the_walk_decider_gives_the_path_under_the_directory_it_is_given(tmp_path):
    """skip_reason is the one decider: its verdict is the walk's, its reason names paths under rel_dir"""
    root = _tree(tmp_path / "proj", {"a/b/CMakeCache.txt": "", "a/node_modules/x.js": ""})
    found = skip_reason(str(root / "a"), "b", False, rel_dir="a", gitignore=None)
    assert (found.covers, found.source) == ("a/b", "a/b/CMakeCache.txt")
    named = skip_reason(str(root / "a"), "node_modules", False, rel_dir="a", gitignore=None)
    assert (named.covers, named.source) == ("a/node_modules", "")
    assert skip_reason(str(root), "a", True, rel_dir="", gitignore=None) is None



def test_the_file_named_does_not_depend_on_the_order_of_the_listing(tmp_path):
    root = _tree(tmp_path / "proj", {"pyproject.toml": "", "app/B.csproj": "", "app/A.csproj": "", "app/bin/m.py": ""})
    assert skipped_directory_reason(root, "app/bin/m.py").source == "app/A.csproj"

# ---------- the single-file answer (the designer's condition: "in both the single-file and the `check .` answers") ----------

BAD = "def BadFunctionName(:\n    return 0\n"  # a syntax error: checked, it fails
OLD_NOTE = "file under a directory the scan skips (views)"  # kept as it was (his rule 4: add, keep the old tag)
NEW_NOTE = ("src/views/CMakeCache.txt: marks src/views as a CMake build tree, a directory the scan does not enter; "
            "no file under it is checked")


def _summary(shown: str, rel: str) -> str:
    return f"⏭️ not checked, under a directory the scan skips ({shown}): {rel}"


@pytest.fixture
def planted(tmp_path):
    """The five-file project of question 1: an empty CMakeCache.txt anyone can commit switches src/views off"""
    return _tree(tmp_path / "proj", {"pyproject.toml": "", "src/views/CMakeCache.txt": "", "src/views/page.py": BAD,
                                     "src/repositories/repo.py": "def g():\n    return 2\n",
                                     "web/node_modules/m.py": BAD})


def test_the_single_file_result_names_the_file_and_the_directory(planted):
    from headrace import Headrace
    result = Headrace(str(planted)).check_file("src/views/page.py")
    assert result.skipped_checks == [OLD_NOTE, NEW_NOTE]
    assert result.summary == _summary("src/views, marked by src/views/CMakeCache.txt", "src/views/page.py")
    assert [(cut.cause, cut.covers, cut.source) for cut in result.skips] == [
        ("role", "src/views", "src/views/CMakeCache.txt")]
    # no verdict moves
    assert result.go_ahead is True and result.risk_score == 0 and result.violations == []


def test_the_cli_answers_for_one_file_name_both(planted, monkeypatch, capsys):
    import json
    import sys
    from headrace.cli import main
    monkeypatch.chdir(planted)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/views/page.py"])
    assert main() == 0
    lines = capsys.readouterr().out.splitlines()
    assert f"Skipped: {OLD_NOTE}" in lines and f"Skipped: {NEW_NOTE}" in lines
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/views/page.py", "--format", "json"])
    assert main() == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["skipped_checks"] == [OLD_NOTE, NEW_NOTE]
    assert answer["go_ahead"] is True


def test_new_code_and_the_preview_say_the_same(planted):
    from headrace import Headrace
    guard = Headrace(str(planted))
    new = guard.check_new_code("src/views/new.py", BAD)
    named = NEW_NOTE
    assert new.skipped_checks == [OLD_NOTE, named] and new.go_ahead is True
    assert guard.skipped_checks("src/views/new.py", BAD) == [OLD_NOTE, named]


def test_a_directory_skipped_by_its_own_name_is_not_named(planted):
    from headrace import Headrace
    result = Headrace(str(planted)).check_file("web/node_modules/m.py")
    assert result.skipped_checks == ["file under a directory the scan skips (node_modules)"]
    assert result.summary == _summary("node_modules", "web/node_modules/m.py")
    assert result.skips == []


# ---------- the whole project's answer: the walk's record of the directories a file switched off ----------

def test_the_walk_records_each_directory_a_file_switched_off(planted):
    from headrace.source_links import WalkedLinks
    from headrace.source_walk import walk_source_files
    walked = WalkedLinks()
    files = walk_source_files(str(planted), (".py",), gitignore=None, links=walked)
    assert "src/views/page.py" not in files and "src/repositories/repo.py" in files
    # web/node_modules is skipped by its own name: not recorded, as today
    assert [(reason.covers, reason.source) for reason in walked.switched_off] == [
        ("src/views", "src/views/CMakeCache.txt")]


def test_the_guard_gives_them_under_a_path_and_inside_the_scope(planted):
    from headrace import Headrace
    guard = Headrace(str(planted))
    assert [(reason.covers, reason.source) for reason in guard.directories_not_entered()] == [
        ("src/views", "src/views/CMakeCache.txt")]
    assert [reason.covers for reason in guard.directories_not_entered("src")] == ["src/views"]
    assert [reason.covers for reason in guard.directories_not_entered("src/views")] == ["src/views"]
    assert guard.directories_not_entered("src/repositories") == []
    (planted / ".headrace").mkdir(exist_ok=True)
    (planted / ".headrace" / "rules.yaml").write_text("scope: ['src/repositories/**']\n", encoding="utf-8")
    assert Headrace(str(planted)).directories_not_entered() == []


def test_the_scan_of_the_project_names_them_and_no_verdict_moves(planted):
    import subprocess
    import sys
    from headrace import Headrace
    assert NEW_NOTE in Headrace(str(planted)).project_map["warnings"]
    import os
    done = subprocess.run([sys.executable, "-m", "headrace.cli", "check", ".", "--format", "json"], cwd=planted,
                          capture_output=True, text=True, encoding="utf-8",
                          env=dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path)))
    assert done.returncode == 0, done.stderr
    assert NEW_NOTE in done.stderr
    import json
    assert json.loads(done.stdout)["go_ahead"] is True


def test_many_such_directories_are_named_then_counted(tmp_path):
    from headrace import Headrace
    files = {"pyproject.toml": "", "src/ok.py": "x = 1\n"}
    files.update({f"b{index}/CMakeCache.txt": "" for index in range(7)})
    guard = Headrace(str(_tree(tmp_path / "proj", files)))
    named = [line for line in guard.project_map["warnings"] if "the scan does not enter" in line]
    assert named == [f"b{index}/CMakeCache.txt: marks b{index} as a CMake build tree, a directory the scan does not "
                     "enter; no file under it is checked" for index in range(5)] + [
        "and 2 more directories the scan does not enter, each marked by a file in or beside it"]
    assert len(guard.directories_not_entered()) == 7  # the record itself is complete


def test_a_directory_not_entered_is_never_counted_among_the_files_not_checked(planted, monkeypatch, capsys):
    """The lead's ruling of 2026-12-19: counted on its own, never inside files_not_checked.total"""
    import json
    import sys
    from headrace.cli import main
    monkeypatch.chdir(planted)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    assert main() == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["files_checked"] == 1 and answer["files_not_checked"]["total"] == 0
    assert answer["go_ahead"] is True and not answer.get("links_not_entered")


# ---------- the project root a planted file chooses (row C13-3) ----------

ROOT_NOTE = ("note: sub/package.json makes sub the project root; the rules file .headrace/rules.yaml of the project "
             "above it is not used")


def _check(root, monkeypatch, capsys, *args):
    import sys
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args])
    code = main()
    return code, capsys.readouterr().err


def test_a_planted_marker_that_takes_the_rules_away_is_named(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj", {".headrace/rules.yaml": "layers: []\n", "sub/package.json": "{}",
                                     "sub/x.py": "x = 1\n"})
    code, err = _check(root, monkeypatch, capsys, "sub/x.py")
    assert code == 0 and ROOT_NOTE in err.splitlines()


def test_no_note_without_rules_above_or_with_rules_of_its_own(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj", {"pyproject.toml": "", "sub/package.json": "{}", "sub/x.py": "x = 1\n"})
    code, err = _check(root, monkeypatch, capsys, "sub/x.py")
    assert code == 0 and "makes sub the project root" not in err
    own = _tree(tmp_path / "own", {".headrace/rules.yaml": "layers: []\n", "sub/.headrace/rules.yaml": "layers: []\n",
                                   "sub/x.py": "x = 1\n"})
    code, err = _check(own, monkeypatch, capsys, "sub/x.py")
    assert code == 0 and "the project root" not in err


# ---------- the vendored role of a C++ file returns its reason (for line L2) ----------

@pytest.mark.parametrize("path,rule,source", [("third_party/lib/run.cpp", "vendored c++ directory", "third_party"),
                                              ("single_include/json.hpp", "c++ amalgamation", "single_include"),
                                              ("src/sqlite_amalgamated.c", "c++ amalgamation", "")])
def test_the_vendored_role_returns_its_reason(path, rule, source):
    from headrace.source_walk import cpp_vendored_reason, is_cpp_vendored_path
    reason = cpp_vendored_reason(path)
    assert (reason.cause, reason.rule, reason.source, reason.file, reason.covers) == ("role", rule, source, path, path)
    assert set(reason.checks) == {"naming", "duplication", "duplicate_content", "test_presence", "pattern"}
    assert is_cpp_vendored_path(path)
    assert cpp_vendored_reason("src/third_party/run.cpp") is None and not is_cpp_vendored_path("src/x.cpp")
