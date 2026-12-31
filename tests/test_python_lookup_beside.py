"""Two answers of main to a Python import that the guard of its answers does not ask (tests/test_python_lookup_kept.py;
register row C07-5): a relative import three levels up, and a finding by the path of a module that is not written, below
src/. Measured on main, at the commit 1508e9a72."""
from _python_layouts import LOAD, Layout, _uses, _views, RULES
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace
from headrace.sync import ImportResolver

THREE_LEVELS_UP = {"x/a/b/page.py": _uses("...pkg.mod", "f"), "x/pkg/mod.py": "def f():\n    return 1\n",
                   "pkg/mod.py": "def f():\n    return 2\n"}
NOT_WRITTEN_BELOW_SRC = Layout(
    {"src/app/views/page.py": _uses("app.repositories.new"), "src/app/repositories/repo.py": LOAD,
     RULES: _views("src/app/views/**", "src/app/repositories/**")}, 1, 1)


def test_a_relative_import_three_levels_up_is_followed(tmp_path):
    assert ImportResolver(THREE_LEVELS_UP).resolve("x/a/b/page.py", "...pkg.mod") == "x/pkg/mod.py"
    guard = Headrace(str(write(tmp_path / "project", THREE_LEVELS_UP)))
    assert guard._checker.file_import_edges(guard.scan_project()) == [("x/a/b/page.py", "x/pkg/mod.py")]


def test_a_module_that_is_not_written_below_src_is_judged_by_its_path(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = write(tmp_path / "project", NOT_WRITTEN_BELOW_SRC.files)
    assert ImportResolver(NOT_WRITTEN_BELOW_SRC.files).python_places.own("src/app/views/page.py", "app.repositories.new") is None
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    commands = [("check", ".", "--plain"), ("pre-commit", "--staged", "--plain")]
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in commands] == [NOT_WRITTEN_BELOW_SRC.refused] * 2
