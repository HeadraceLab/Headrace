"""Which file a Python import loads where the rules file states roots and installed names (register row C07-5, step 2; the
designer, 2026-12-28, point 1 (a)): the exit status of every statement of tests/_python_statements.py, each beside its
control without the key; what the key must not move; and a second program of the rule."""
import random

import pytest

from _python_above import DUE
from _python_layouts import LAYOUTS, NAMES, NO_LAYERS, RULES, Layout, made_imports, main_s_table
from _python_lookup_stated import answer
from _python_statements import ANSWERED, M, OTHER, STATED_LIMITS, STATEMENTS, STUDY, TWELVE, _named, layout_of, rules_text
from conflict_texts import conflict
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace
from headrace.sync import ImportResolver
from test_python_lookup_beside import THREE_LEVELS_UP

pytestmark = pytest.mark.usefixtures("git_env")


def project(root, layout: Layout, roots=(), names=()):
    """The layout as a git repository with its change staged, its rules file stating the two lists; its two commands"""
    files = {**layout.files, RULES: rules_text(layout.files.get(RULES, NO_LAYERS), roots, names)}
    repo = write(root, files)
    git(repo, "init", "-q")
    commands = [("check", ".", "--plain"), ("pre-commit", "--staged", "--plain")]
    if layout.changed is not None:
        write(repo, {layout.changed: layout.before})
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "one")
        write(repo, {layout.changed: files[layout.changed]})
        commands = [("pre-commit", "--staged", "--plain"), ("check", ".", "--base", "HEAD", "--plain")]
    git(repo, "add", "-A")
    return repo, commands


def _id(key: str) -> str:
    if key == ANSWERED:
        return f"{key} BY THE DESIGNER'S ANSWER P1 (a)"
    return f"{key} STATED LIMIT" if key.partition("-")[0] in STATED_LIMITS else key


@pytest.mark.parametrize("key", [pytest.param(key, id=_id(key)) for key in STATEMENTS])
def test_the_exit_status_with_the_statement(key, tmp_path, monkeypatch, capsys):
    stated = STATEMENTS[key]
    repo, commands = project(tmp_path / "project", layout_of(stated.layout), stated.roots, stated.names)
    found = [run(monkeypatch, capsys, repo, *command) for command in commands]
    assert [code for code, _ in found] == [stated.due] * 2, found


@pytest.mark.parametrize("name", list(dict.fromkeys(stated.layout for stated in STATEMENTS.values())))
def test_the_control_without_the_key_is_the_status_due_above_else_main_s(name, tmp_path, monkeypatch, capsys):
    """tests/_python_above.py names the layouts whose status is another than main's where nothing is stated (step 3)"""
    repo, commands = project(tmp_path / "project", layout_of(name))
    main = {stated.main for stated in STATEMENTS.values() if stated.layout == name}
    due = {DUE.get(name, *main)}
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in commands] == [*due] * 2
    assert name not in DUE or due != main, "a row of tests/_python_above.py that changes nothing"
    if name in LAYOUTS:
        assert main_s_table()[name]["exit"] == [*main] * 2


def test_the_twelve_cases_and_which_of_them_turn():
    turns = {number for number, shorts in TWELVE.items() if any(
        STUDY[_named(short)].main != STUDY[_named(short)].due for short in shorts)}
    assert turns == {2, 3, 4, 5, 6, 9}
    assert {**M, **OTHER}[ANSWERED].due == 1


def test_a_refused_root_ends_the_run(tmp_path, monkeypatch, capsys):
    """a3 with the root src, which is not there (K5)"""
    repo, commands = project(tmp_path / "project", LAYOUTS[_named("a3")], ("src",))
    code, out = run(monkeypatch, capsys, repo, *commands[0])
    assert code == 1 and "import_roots[1]" in out and "which does not exist" in out


# ---------- the record of a from import: its names that are modules ----------

FROM_PACKAGE = Layout({"backend/app/one/a.py": "from app.two import b\n\n\ndef f():\n    return b\n",
                       "backend/app/two/b.py": "from app.one import a\n\n\ndef g():\n    return a\n", RULES: NO_LAYERS},
                      0, 1, "backend/app/two/b.py")


def test_a_cycle_through_the_modules_a_from_import_names(tmp_path, monkeypatch, capsys):
    for roots, status in (((), 0), (("backend",), 1)):
        repo, commands = project(tmp_path / f"project{status}", FROM_PACKAGE, roots)
        assert [run(monkeypatch, capsys, repo, *command)[0] for command in commands] == [status] * 2


# ---------- what the key does not move ----------

def test_a_forbidden_package_stays_forbidden_when_its_name_is_stated(tmp_path, monkeypatch, capsys):
    repo, commands = project(tmp_path / "project", LAYOUTS[_named("f1")], ("backend",), ("requests",))
    for command in commands:
        code, out = run(monkeypatch, capsys, repo, *command)
        assert code == 1 and "no file may import the package 'requests'" in out


OWN_REDIS = Layout({"app/redis/__init__.py": "", "app/redis/client.py": "from redis import Redis\n\nX = Redis\n",
                    RULES: "version: 1\nlayers: []\nforbidden_packages: [redis]\n"}, 0, 1)


@pytest.mark.parametrize("roots, names", [((), ()), ((".",), ("redis",))],
                         ids=["OPEN, NOT RIGHT: row N-492", "OPEN, NOT RIGHT: row N-492, with the name stated"])
def test_forbidden_packages_does_not_read_the_key(tmp_path, monkeypatch, capsys, roots, names):
    repo, commands = project(tmp_path / "project", OWN_REDIS, roots, names)
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in commands] == [0, 0]


def test_a_relative_import_is_read_as_without_the_key(tmp_path):
    for roots, names in (((), ()), (("x/a",), ("pkg", "f"))):
        files = {**THREE_LEVELS_UP, RULES: rules_text(NO_LAYERS, roots, names)}
        guard = Headrace(str(write(tmp_path / f"project{len(roots)}", files)))
        assert guard._checker.file_import_edges(guard.scan_project()) == [("x/a/b/page.py", "x/pkg/mod.py")]


# ---------- the key and the scan ----------

def _edges(guard):
    return guard._checker.file_import_edges(guard.scan_project())


def test_the_scan_results_carry_the_statement_only_where_there_is_one(tmp_path):
    root = write(tmp_path / "project", {**LAYOUTS[_named("a3")].files})
    assert "python_start" not in Headrace(str(root)).scan_project()
    write(root, {RULES: rules_text(NO_LAYERS, ("backend",), ("redis",))})
    assert Headrace(str(root)).scan_project()["python_start"] == {"import_roots": ["backend"], "installed_names": ["redis"]}


def test_a_changed_key_changes_the_answer_of_a_warm_cache(tmp_path):
    """Between two runs, and between two scans of one process: whether a stored scan entry depends on the key"""
    files, page = LAYOUTS[_named("a3")].files, "backend/app/views/page.py"
    root, edge = write(tmp_path / "project", files), [(page, "backend/app/repositories/repo.py")]
    first = Headrace(str(root))
    assert _edges(first) == []
    write(root, {RULES: rules_text(files[RULES], ("backend",))})
    second = Headrace(str(root))
    assert _edges(second) == edge and _edges(second) == edge
    write(root, {RULES: rules_text(files[RULES])})
    assert _edges(Headrace(str(root))) == [] and _edges(first) == []


def test_both_sides_of_a_commit_are_read_with_the_key_of_the_change(tmp_path, monkeypatch, capsys):
    """k2 committed whole, then the key and an edit in one commit: the cycle was there"""
    layout = LAYOUTS[_named("k2")]
    repo = write(tmp_path / "project", layout.files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "whole")
    write(repo, {RULES: rules_text(NO_LAYERS, ("backend",)),
                 layout.changed: layout.files[layout.changed] + "\n\ndef more():\n    return 1\n"})
    git(repo, "add", "-A")
    for command in (("pre-commit", "--staged", "--plain"), ("check", ".", "--base", "HEAD", "--plain")):
        code, out = run(monkeypatch, capsys, repo, *command)
        assert code == 0 and "circular" not in out


def test_the_base_that_is_scanned_from_an_extraction_is_read_with_the_key_too(tmp_path, monkeypatch, capsys):
    """A changed .gitignore makes the comparison scan the last commit as a root of its own"""
    layout = LAYOUTS[_named("k2")]
    repo = write(tmp_path / "project", {**layout.files, RULES: rules_text(NO_LAYERS, ("backend",)), ".gitignore": "*.log\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "whole")
    write(repo, {".gitignore": "*.log\n*.tmp\n", layout.changed: layout.files[layout.changed] + "\n\ndef more():\n    return 1\n",
                 "backend/app/three/c.py": "from app.one.a import f\n\nX = f\n"})
    git(repo, "add", "-A")
    for command in (("pre-commit", "--staged", "--plain"), ("check", ".", "--base", "HEAD", "--plain")):
        code, out = run(monkeypatch, capsys, repo, *command)
        assert code == 0 and "circular" not in out, (command, out)


# ---------- the old side that the scan cannot read: k2 with the key as k1, its control, without it ----------

A, B = "backend/app/one/a.py", "backend/app/two/b.py"


def _of_cycles(text: str) -> list:
    return [line.strip() for line in text.splitlines() if "cycle" in line or "circular" in line]


def _marked() -> str:
    return conflict("from app.two.b import g\n", "import os\n") + "\n\ndef f():\n    return 1\n"


@pytest.mark.parametrize("command", [("pre-commit", "--staged", "--plain"), ("check", ".", "--base", "HEAD", "--plain")],
                         ids=["pre-commit", "base"])
def test_a_file_of_the_last_commit_that_the_scan_cannot_read(tmp_path, monkeypatch, capsys, command):
    said = []
    for short, roots in (("k1", ()), ("k2", ("backend",))):
        files = {**LAYOUTS[_named(short)].files, RULES: rules_text(NO_LAYERS, roots)}
        repo = write(tmp_path / short, {**files, A: _marked()})
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "marked")
        write(repo, {A: files[A]})
        git(repo, "add", "-A")
        code, out = run(monkeypatch, capsys, repo, *command)
        said.append((code, _of_cycles(out)))
    assert said[0] == said[1] and said[0][1], said


def test_a_write_while_that_file_is_in_conflict(tmp_path):
    said = []
    for short, roots in (("k1", ()), ("k2", ("backend",))):
        files = {**LAYOUTS[_named(short)].files, RULES: rules_text(NO_LAYERS, roots)}
        root = write(tmp_path / short, {**files, A: _marked()})
        result = Headrace(str(root)).check_new_code(A, files[A])
        said.append((result.go_ahead, [violation.message for violation in result.violations if "circular" in violation.message],
                     _of_cycles("\n".join(result.skipped_checks))))
    assert said[0] == said[1] and (said[0][1] or said[0][2]), said


# ---------- a second program of the rule ----------

SEED = 20261229


def _statement(source: random.Random, files: list) -> dict:
    """Up to three roots and up to one part of a tree's own directories, and up to two names"""
    directories = sorted({"", *("/".join(path.split("/")[:depth]) for path in files for depth in range(1, path.count("/") + 1))})
    roots = list(dict.fromkeys(source.choice(directories) for _ in range(source.randint(0, 3))))
    if source.random() < 0.3:
        roots.append({"files": source.choice(directories), "roots": list(dict.fromkeys(
            source.choice(directories) for _ in range(source.randint(1, 2))))})
    return {"import_roots": roots, "installed_names": source.sample(NAMES, source.randint(0, 2))}


def test_on_made_trees_the_product_and_the_second_program_agree():
    from headrace.python_places import PythonPlaces
    source, differ, last, places, taken = random.Random(SEED), [], None, None, 0
    for files, importer, module in made_imports():
        if files is not last:
            last, held, stated = files, set(files), _statement(source, files)
            places = PythonPlaces(held, ImportResolver.stdlib_modules(), stated)
        due = answer(held, importer, module, stated["import_roots"], stated["installed_names"])
        file = places.file(importer, module)
        if file != due.file or (file is None and places.paths(importer, module) != due.paths):
            differ.append((files, stated, importer, module, file, places.paths(importer, module), due))
        taken += file != places.own(importer, module)
    assert differ == [], differ[0]
    assert taken > 2_000


def test_with_nothing_stated_the_answers_are_main_s_own():
    from headrace.python_places import PythonPlaces
    last, places = None, None
    for files, importer, module in made_imports():
        if files is not last:
            last, places = files, PythonPlaces(set(files), ImportResolver.stdlib_modules(), None)
        assert places.file(importer, module) == places.own(importer, module) == answer(set(files), importer, module).file
        assert places.paths(importer, module) == places.unwritten(module) == answer(set(files), importer, module).paths
