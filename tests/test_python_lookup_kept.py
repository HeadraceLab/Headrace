"""Main's answers to a Python import stay (register row C07-5; the designer, 2026-12-28: "Where main follows an import
today, its answer stays"). What a file's absolute import loads was decided in several places; it is one now
(headrace.python_places), and this file is the guard of every step that adds to it.

- the layouts of tests/_python_layouts.py: the file of each reading of each absolute import, and the edges between files,
  are those of the table tests/python_lookup_on_main.json, which the product at the commit 2a3a383b4 wrote;
- trees made from one fixed seed, and the repository's own Python files: the product and a second program of main's rule
  (tests/_python_lookup_of_main.py) agree;
- the exit status of each layout, through the command line, is the one the same table holds, but for the layouts that
  tests/_python_above.py names: there the layer check judges the directories above the importing file beside main's own
  answer (step 3), and the status due is that file's. An id that says OPEN, NOT RIGHT is a status that is not the right
  one: it is held as it is, and the row named is where it is to change. REFUSED BY THE DESIGNER'S CHOICE is a layout that
  passes once the project states the installed name.

For whoever adds the files above the importing file to the cycle check (step 4 of the row's plan): begin with m2-package-at-the-top and
m3-package-at-the-top-cycle. `from app import config` has two readings, app.config and app; main follows app to
app/__init__.py and refuses both layouts. The prototype on which the designer's point 2 was measured took
backend/app/config.py for the first reading in place of main's file, and passed both with no word: what is added must stand
beside main's own answer, never in its place. m1i-written-elsewhere-import is the layout that tells the prototype's two
modes apart (a path derived above where the module is written elsewhere: a finding in one, a pass in the other); m1 does not."""
from pathlib import Path

import pytest

from _python_above import due
from _python_layouts import LAYOUTS, absolute_imports, made_imports, main_s_table
from _python_lookup_of_main import file_of_import
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace
from headrace.sync import ImportResolver

ROOT = Path(__file__).resolve().parent.parent
TABLE = main_s_table()


def _python_files(name: str) -> list:
    return [path for path in LAYOUTS[name].files if path.endswith(".py")]


def _answer(resolver: ImportResolver, importer: str, module: str):
    """The project file the product gives an import; None where it gives the import back"""
    target = resolver.resolve(importer, module)
    return target if target in resolver.files else None


# ---------- the layouts: each import, each edge ----------

def test_the_table_holds_every_import_of_every_layout():
    written = {name: {importer: {module: list(readings) for module, readings in
                                 _imports(LAYOUTS[name].files[importer]).items()}
                      for importer in _python_files(name)} for name in LAYOUTS}
    held = {name: {importer: {module: list(readings) for module, readings in modules.items()}
                   for importer, modules in row["imports"].items()} for name, row in TABLE.items()}
    assert held == written
    assert sum(len(modules) for row in TABLE.values() for modules in row["imports"].values()) > 100


def _imports(text: str) -> dict:
    """{module as written: its readings, each once} of the absolute imports of a text"""
    found: dict = {}
    for module, readings in absolute_imports(text):
        found.setdefault(module, {}).update(dict.fromkeys(readings))
    return found


@pytest.mark.parametrize("name", LAYOUTS)
def test_each_import_is_followed_to_the_file_main_gives(name):
    resolver = ImportResolver(_python_files(name))
    for importer, modules in TABLE[name]["imports"].items():
        for readings in modules.values():
            for reading, target in readings.items():
                assert _answer(resolver, importer, reading) == target, (importer, reading)


@pytest.mark.parametrize("name", LAYOUTS)
def test_every_edge_main_draws_between_files_is_drawn(name, tmp_path):
    guard = Headrace(str(write(tmp_path / "project", LAYOUTS[name].files)))
    edges = sorted(map(list, guard._checker.file_import_edges(guard.scan_project())))
    assert [edge for edge in TABLE[name]["edges"] if edge not in edges] == []
    # In this step no edge is new. A later step that adds edges takes this line away, never the one above
    assert edges == TABLE[name]["edges"]


# ---------- trees that no layout has, and the repository itself: a second program of the rule ----------

def test_on_made_trees_the_product_and_the_second_program_agree():
    differ, followed, asked, last, resolver = [], 0, 0, None, None
    for files, importer, module in made_imports():
        if files is not last:
            last, resolver, held = files, ImportResolver(files), set(files)
        asked += 1
        answer = _answer(resolver, importer, module)
        followed += answer is not None
        if answer != file_of_import(held, importer, module):
            differ.append((files, importer, module, answer))
    assert differ == []
    assert asked > 40_000 and asked // 5 < followed < asked  # both kinds of answer are there


def test_on_the_repository_s_own_files_the_product_and_the_second_program_agree():
    paths = [path for directory in ("src", "tests", "scripts") for path in sorted((ROOT / directory).rglob("*.py"))]
    paths += sorted((ROOT / "examples").glob("*.py"))
    files = {path.relative_to(ROOT).as_posix(): path for path in paths}
    resolver, held, differ, asked, followed = ImportResolver(files), set(files), [], 0, 0
    for importer, path in files.items():
        for reading in {each for readings in _imports(path.read_text(encoding="utf-8")).values() for each in readings}:
            answer = _answer(resolver, importer, reading)
            asked, followed = asked + 1, followed + (answer is not None)
            if answer != file_of_import(held, importer, reading):
                differ.append((importer, reading, answer))
    assert differ == []
    assert asked > 20_000 and followed > 2_000


# ---------- the exit status of each layout ----------

ROW_OF_WRONG_EDGES = ("y1b", "y5", "y7")
ANSWERED = ("m1", "m1i")  # the designer's answer P6 (c) of 2026-12-29; z2 has its line, and m4 its finding (P7 (a)), in steps 5 and 4


def _said(name: str) -> str:
    """What the id of a layout's status says where the status is not the right one, or is the designer's answer"""
    short, layout = name.partition("-")[0], LAYOUTS[name]
    if short in ANSWERED:
        return "REFUSED BY THE DESIGNER'S ANSWER P6 (c)"
    if due(name) == layout.right:
        return ""
    if due(name) != layout.refused:
        return "REFUSED BY THE DESIGNER'S CHOICE"
    if short == "z6":
        return "STATED LIMIT: a module not written, in another tree"
    if short == "z3":
        return "OPEN, NOT RIGHT: row N-493"
    if short in ("d10", "d11"):
        return "OPEN, NOT RIGHT: main follows the file at the top"
    return "OPEN, NOT RIGHT: row " + ("N-492" if short in ROW_OF_WRONG_EDGES else "C07-5")


def test_the_layouts_say_the_status_of_the_table():
    assert {name: [layout.refused] * 2 for name, layout in LAYOUTS.items()} == {name: row["exit"] for name, row in TABLE.items()}


def test_the_layouts_whose_status_is_not_right_are_counted():
    """Of the 38 layouts of the study that main passes wrongly, those that the directories above do not mend; z3 is one"""
    said = [_said(name) for name in LAYOUTS]
    assert {text: said.count(text) for text in set(said) if text} == {
        "OPEN, NOT RIGHT: row C07-5": 16, "REFUSED BY THE DESIGNER'S CHOICE": 8, "OPEN, NOT RIGHT: row N-492": 3,
        "OPEN, NOT RIGHT: row N-493": 1, "OPEN, NOT RIGHT: main follows the file at the top": 2,
        "STATED LIMIT: a module not written, in another tree": 1, "REFUSED BY THE DESIGNER'S ANSWER P6 (c)": 2}


@pytest.mark.parametrize("name", [pytest.param(name, id=f"{name} {_said(name)}".strip()) for name in LAYOUTS])
def test_the_exit_status_is_main_s_or_the_one_due_above(name, tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    layout = LAYOUTS[name]
    repo = write(tmp_path / "project", layout.files)
    git(repo, "init", "-q")
    commands = [("check", ".", "--plain"), ("pre-commit", "--staged", "--plain")]
    if layout.changed is not None:
        write(repo, {layout.changed: layout.before})
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "one")
        write(repo, {layout.changed: layout.files[layout.changed]})
        commands = [("pre-commit", "--staged", "--plain"), ("check", ".", "--base", "HEAD", "--plain")]
    git(repo, "add", "-A")
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in commands] == [due(name)] * 2
