"""The line of an entry of `import_roots` or `installed_names` (register row C07-5, step 2; the designer, 2026-12-28: "A line
for each entry that removes something, naming the entry, the first import and file and how many more there are, is the
visibility that makes the key honest"): its words, its record, every road that gives it, and that nothing else has one."""
import ast
import json
from pathlib import Path

import pytest

import headrace

from _python_above import BY_CHOICE, layout_of as layout_above, named
from _python_layouts import LAYOUTS, LOAD, NO_LAYERS, RULES, Layout, _layers, _uses
from _python_statements import NO_EFFECT, STATEMENTS, TAKEN, TWO_FILES, _named, layout_of, rules_text
from conformance.entry_calls import tool
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace
from test_python_statements import project

pytestmark = pytest.mark.usefixtures("git_env")

PAGE = "backend/app/views/page.py:1"
REPO = "`from app.repositories.repo import load`"
NEW = "`from app.repositories.new import load`"
ONLY = "; no other import"
READ = "`import_roots: {}` (rules file): {} ({}) is read as {} and not as {}"
# The line of every statement that has one, by its id: whole
LINES = {
    "d4-twin-none": READ.format("backend", REPO, PAGE, "backend/app/repositories/repo.py", "app/repositories/repo.py") + ONLY,
    "d5n-decoy-none": READ.format("backend", REPO, PAGE, "backend/app/repositories/repo.py",
                                  "backend/app/views/app/repositories/repo.py") + ONLY,
    "d10-twin-top-is-the-forbidden-one-none": READ.format("backend", REPO, PAGE, "backend/app/repositories/repo.py",
                                                          "app/repositories/repo.py") + ONLY,
    "d11-twin-top-is-the-forbidden-one-inits": f"`import_roots: backend` (rules file): {REPO} ({PAGE}) is read as "
    f"backend/app/repositories/repo.py and not looked for at app/repositories/repo.py{ONLY}",
    "x4-twin-not-written": f"`import_roots: backend` (rules file): {NEW} ({PAGE}) is looked for at "
    f"backend/app/repositories/new.py and not at app/repositories/new.py{ONLY}",
    "x4c-twin-written": f"`import_roots: backend` (rules file): {NEW} ({PAGE}) is read as backend/app/repositories/new.py and "
    f"not looked for at app/repositories/new.py{ONLY}",
    "m2-package-at-the-top": READ.format("backend", "`from app import config`", PAGE, "backend/app/config.py",
                                         "app/__init__.py") + ONLY,
    "m3-package-at-the-top-cycle": None,  # the changed file is not the page: see the test of a commit below
    "x7-cycle-twin": None,
    "z2b-masked-by-a-top-file": READ.format("services/core/src", "`from core.repo import load`",
                                            "services/web/src/web/page.py:1", "services/core/src/core/repo.py", "core/repo.py")
    + ONLY,
    "z5b-masked-file": READ.format("libs/shared/src", "`from core.repo import load`", "apps/web/src/web/page.py:1",
                                   "libs/shared/src/core/repo.py", "core/repo.py") + ONLY,
    "y1b-wrapper-package-app-none": "`installed_names: redis` (rules file): `import redis` (app/redis/client.py:1) is taken for "
    f"the installed package and not for app/redis/__init__.py{ONLY}",
    "y7-top-namesake-none": "`installed_names: redis` (rules file): `from redis.client import Redis` (app/views/page.py:1) is "
    f"taken for the installed package and not for redis/client.py{ONLY}",
    "y5-celery-inits": "`installed_names: celery` (rules file): `from celery import Celery` (proj/celery.py:1) is taken for the "
    "installed package and not for proj/celery.py; 1 more import likewise",
    "a1-control-inits@false-name": f"`installed_names: app` has no effect on {REPO} ({PAGE}): backend/app is a package of the "
    f"project directly under the stated root backend{ONLY}",
    "a1-control-inits@false-name-alone": f"`installed_names: app` has no effect on {REPO} ({PAGE}): backend/app/__init__.py is "
    f"a package of the project, and no stated root holds this file{ONLY}",
    "c2-not-written@false-name-alone": f"`installed_names: app` has no effect on {NEW} (app/views/page.py:1): app/__init__.py "
    f"is a package of the project, and no stated root holds this file{ONLY}",
    "c1-flat-none@false-name": f"`installed_names: app` (rules file): {REPO} (app/views/page.py:1) is taken for the installed "
    f"package and not for app/repositories/repo.py{ONLY}",
    "c1-type-checking@false-name": f"`installed_names: app` (rules file): {REPO} (app/views/page.py:4) is taken for the "
    f"installed package and not for app/repositories/repo.py{ONLY}",
    "a1-control-inits@both-false": f"`installed_names: app` (rules file): {REPO} ({PAGE}) is taken for the installed package "
    f"and not for backend/app/repositories/repo.py{ONLY}",
    "y7-top-namesake-none@name-alone": "`installed_names: redis` (rules file): `from redis.client import Redis` "
    f"(app/views/page.py:1) is taken for the installed package and not for redis/client.py{ONLY}",
    "y1b-wrapper-package-app-none@name-alone": "`installed_names: redis` has no effect on `import redis` "
    f"(app/redis/client.py:1): app/redis/__init__.py is a package of the project, and no stated root holds this file{ONLY}",
    "y5-celery-inits@name-alone": "`installed_names: celery` has no effect on `from celery import Celery` (proj/celery.py:1): "
    "proj/celery.py is a module of the project, and no stated root holds this file; 1 more import likewise",
    "d4-twin-none@top-first": f"`import_roots: ., backend` (rules file): {REPO} ({PAGE}) is read as app/repositories/repo.py, "
    f"by the root written first; backend/app/repositories/repo.py fits too{ONLY}",
    "d4-twin-none@backend-first": f"`import_roots: backend` (rules file): {REPO} ({PAGE}) is read as "
    "backend/app/repositories/repo.py, by the root written first, and not as app/repositories/repo.py, which fits too" + ONLY,
    "m6@name-under-no-root": "`installed_names: helper` has no effect on `from helper import h` (tools/run.py:1): "
    f"tools/helper.py is a module of the project, and no stated root holds this file{ONLY}",
}
LINES.update(dict.fromkeys(("d4-twin-none@part-in-a-part", "d4-twin-none@part-beside-roots"), LINES["d4-twin-none"]))
LINES["a3-script-beside@both-name-it"] = (  # the page, whose import a directory above answers, and the script
    f"`installed_names: app` (rules file): {REPO} ({PAGE}) is taken for the installed package and not for "
    "backend/app/repositories/repo.py; 1 more import likewise")
LINES["m3-package-at-the-top-cycle"] = LINES["m2-package-at-the-top"]
LINES["x7-cycle-twin"] = ("`import_roots: backend` (rules file): `from app.two.b import g` (backend/app/one/a.py:1) is read as "
                          "backend/app/two/b.py and not as app/two/b.py; 1 more import likewise")
# A place above the importing file goes, which is judged where nothing is stated (step 3 of the row)
_REDIS = "`installed_names: redis` (rules file): `{}` ({}) is taken for the installed package and not {}"
_CLIENT, _IMPORT = "from redis.client import Redis", "import redis"
for _names, _words in {
    ("e2-installed-name-flat-none-from", "e6-installed-name-flat-told", "e8-installed-name-told-by-relative"):
        (_CLIENT, "app/views/page.py:1", "for app/redis/client.py"),
    ("e4-installed-name-nested-none", "e7-installed-name-nested-told"):
        (_CLIENT, "backend/app/views/page.py:1", "for backend/app/redis/client.py"),
    ("e1-installed-name-flat-none",): (_IMPORT, "app/views/page.py:1", "for app/redis/"),
    ("e9-in-the-directory-itself",): (_CLIENT, "backend/app/redis/cache.py:1", "for backend/app/redis/client.py"),
    ("e10-inside-a-namesake-flat-none",): (_CLIENT, "app/redis/views/page.py:1", "for app/redis/client.py"),
    ("x6-namesake-import-redis",): (_IMPORT, "app/redis/views/page.py:1", "for app/redis/"),
    ("x6b-namesake-from-redis-asyncio",): ("from redis.asyncio import Redis", "app/redis/views/page.py:1",
                                           "looked for at app/redis/asyncio.py"),
}.items():
    LINES.update(dict.fromkeys(_names, _REDIS.format(*_words) + ONLY))
LINES.update({f"{key}@name-alone": LINES[key] for key in BY_CHOICE})
LINES["x9-wrappers-of-redis"] = _REDIS.format("from redis.exceptions import ConnectionError", "app/redis/client.py:1",
                                              "for app/redis/exceptions.py") + "; 1 more import likewise"
_ACME = ("`import_roots: services/b` (rules file): `from acme.store.repo import load` (services/a/acme/web/page.py:1) is read as "
         "services/b/acme/store/repo.py and not looked for at services/a/acme/store/repo.py" + ONLY)
LINES.update({
    "g2-mirror-inits": READ.format(".", "`from app.repositories import load`", "tests/app/views/test_page.py:1",
                                   "app/repositories/__init__.py", "tests/app/repositories/__init__.py") + ONLY,
    "m4-top-init-two-files": READ.format(".", "`from two.b import g`", "one/a.py:1", "two/b.py", "src/two/b.py") + ONLY,
    "d4c-twin-inits": LINES["d4-twin-none"], "x3-namespace-over-two-roots": _ACME, "x3b-the-same-inits-below-acme": _ACME,
    "y3-two-services-not-written@no-parts": "`import_roots: services/b` (rules file): `from app.config import load` "
    f"(services/a/app/views/page.py:1) is read as services/b/app/config.py and not looked for at services/a/app/config.py{ONLY}",
    "d4-twin-none@whole-as-a-part": READ.format(".", REPO, PAGE, "app/repositories/repo.py", "backend/app/repositories/repo.py") + ONLY,
    "a3-none@false-name-alone": f"`installed_names: app` (rules file): {REPO} ({PAGE}) is taken for the installed package and "
    f"not for backend/app/repositories/repo.py{ONLY}",
    "a4-top-init-only@false-name-alone": f"`installed_names: app` has no effect on {REPO} ({PAGE}): backend/app/__init__.py is "
    f"a package of the project, and no stated root holds this file{ONLY}",
    "a3-app-at-the-top@wrong-top": f"`import_roots: .` (rules file): {REPO} ({PAGE}) is looked for at app/repositories/repo.py "
    f"and not read as backend/app/repositories/repo.py{ONLY}",
})


def _stated(lines) -> list:
    return [str(line) for line in lines if str(line).startswith(("`import_roots", "`installed_names"))]


def _whole(guard) -> tuple:
    """(the lines, the records) of a check of the whole project, by the MCP tool check_project"""
    answer = tool(guard.project_path, "check_project", {"path": "."})
    return _stated(answer.get("skipped_checks") or []), [each for each in answer.get("skips") or [] if each["cause"] == "stated"]


def test_every_statement_that_owes_a_line_has_its_words_here():
    assert set(LINES) == {key for key, stated in STATEMENTS.items() if stated.entry}


@pytest.mark.parametrize("key", STATEMENTS)
def test_the_line_and_the_record_of_a_statement(key, tmp_path):
    stated = STATEMENTS[key]
    repo, _ = project(tmp_path / "project", layout_of(stated.layout), stated.roots, stated.names)
    lines, records = _whole(Headrace(str(repo)))
    due = [LINES[key]] if stated.entry else []
    assert lines == due
    assert [record["note"] for record in records] == due
    if due:
        [record] = records
        assert (record["rule"], record["checks"], record["file"], record["source"]) == (
            stated.entry.partition(":")[0], ["dependency", "dependency_cycle"], "", "")
        assert f"`{stated.entry}`" in due[0]
        assert {TAKEN: "(rules file)", NO_EFFECT: "has no effect", TWO_FILES: "fits too"}[stated.kind] in due[0]


# ---------- the roads ----------

ROADS = {"y5-celery-inits": "proj/tasks.py", "a1-control-inits@false-name": "backend/app/views/page.py",
         "m2-package-at-the-top": "backend/app/views/page.py"}
OF_ONE_FILE = {**{key: LINES[key] for key in ROADS},
               "y5-celery-inits": "`installed_names: celery` (rules file): `from celery import shared_task` (proj/tasks.py:1) is "
                                  f"taken for the installed package and not for proj/celery.py{ONLY}"}


@pytest.mark.parametrize("key", ROADS)
def test_every_road_gives_the_line(key, tmp_path, monkeypatch, capsys):
    stated, rel = STATEMENTS[key], ROADS[key]
    repo, _ = project(tmp_path / "project", layout_of(stated.layout), stated.roots, stated.names)
    code, whole, one = (repo / rel).read_text(encoding="utf-8"), LINES[key], OF_ONE_FILE[key]
    changed = layout_of(stated.layout).changed is not None  # then a commit changes one file alone
    for command, due in ((("check", "."), whole), (("check", ".", "--plain"), whole), (("check", rel), one),
                         (("pre-commit", "--staged"), one if changed else whole)):
        out = run(monkeypatch, capsys, repo, *command)[1]
        assert out.count(due) == 1 and out.count("(rules file): ") + out.count("has no effect on") == 1, (command, out)
    for command, due in ((("check", "."), whole), (("check", rel), one)):
        answer = json.loads(run(monkeypatch, capsys, repo, *command, "--format", "json")[1])
        assert _stated(answer["skipped_checks"]) == [due], command
        assert [each["note"] for each in answer["skips"] if each["cause"] == "stated"] == [due]
    for command, due in ((("report", "."), whole), (("report", rel), one)):
        answer = json.loads(run(monkeypatch, capsys, repo, *command, "--format", "json")[1])
        assert _stated(answer["skipped_checks"]) == [due], command
    assert due in json.dumps(json.loads(run(monkeypatch, capsys, repo, "check", rel, "--format", "sarif")[1]), ensure_ascii=False)
    guard = Headrace(str(repo))
    for result in (guard.check_file(rel), guard.check_new_code(rel, code)):
        assert _stated(result.skipped_checks) == [one]
        assert [record.line() for record in result.skips if record.cause == "stated"] == [one]
    assert _stated(guard.skipped_checks(rel, code)) == [one]
    for name, arguments in (("check_file", {"file_path": rel}), ("check_new_code", {"file_path": rel, "code": code}),
                            ("pre_flight_check", {"file_path": rel, "code": code}),
                            ("enforcement_check", {"file_path": rel, "content": code}),
                            ("safe_write", {"file_path": rel, "content": code})):
        answer = json.dumps(tool(guard.project_path, name, arguments), ensure_ascii=False)
        assert json.dumps(one, ensure_ascii=False)[1:-1] in answer, (name, answer)


@pytest.mark.parametrize("key, source, target, said", [
    ("y5-celery-inits", "proj/tasks.py", "celery",
     "`installed_names: celery` (rules file): `celery` (asked for proj/tasks.py) is taken for the installed package and not for "
     f"proj/celery.py{ONLY}"),
    ("d4-twin-none", "backend/app/views/page.py", "app.repositories.repo",
     "`import_roots: backend` (rules file): `app.repositories.repo` (asked for backend/app/views/page.py) is read as "
     f"backend/app/repositories/repo.py and not as app/repositories/repo.py{ONLY}"),
    ("a3-none", "backend/app/views/page.py", "app.repositories.repo", None)])
def test_check_dependency_gives_the_line_of_the_target_it_is_asked(key, source, target, said, tmp_path):
    stated = STATEMENTS[key]
    repo, _ = project(tmp_path / "project", layout_of(stated.layout), stated.roots, stated.names)
    answer = tool(repo, "check_dependency", {"source": source, "target": target})
    assert _stated(answer.get("skipped_checks") or []) == ([said] if said else [])


# ---------- several imports, several entries, a commit ----------

def _pages(count: int) -> dict:
    return {f"app/views/p{number}.py": _uses("app.repositories.repo") for number in range(count)}


MANY = Layout({**LAYOUTS[_named("c1")].files, "app/views/page.py": _uses("app.repositories.repo") + "\n\n" + "import app.config\n",
               "app/views/a.py": "import os\n" + _uses("app.repositories.repo"), "app/config.py": LOAD}, 1, 1)
FIRST = f"`installed_names: app` (rules file): {REPO} (app/views/a.py:2) is taken for the installed package and not for "\
        "app/repositories/repo.py; "


def test_the_first_import_by_path_and_line_and_the_number_of_the_others(tmp_path):
    repo, _ = project(tmp_path / "project", MANY, (".",), ("app",))
    from headrace.core_directory import directory_cuts
    guard = Headrace(str(repo))
    assert _whole(guard)[0] == [FIRST + "2 more imports likewise"]
    files = ["app/views/a.py", "app/views/page.py"]
    [record] = [each for each in directory_cuts(guard, [guard.check_file(file) for file in files]) if each.cause == "stated"]
    assert list(record.files) == files  # the record holds each file; an answer leaves the list out, as of every record


def test_two_entries_have_two_lines(tmp_path):
    files = {**MANY.files, "app/redis/__init__.py": "", "app/redis/client.py": "import redis\n"}
    repo, _ = project(tmp_path / "project", Layout(files, 1, 1), (".",), ("app", "redis"))
    assert [line.split("`")[1] for line in _whole(Headrace(str(repo)))[0]] == ["installed_names: redis", "installed_names: app"]  # app/redis/ first


def _judged(view: str, data: str, roots=(), names=()) -> str:
    """The rules: the files of view must not use those of data, with a statement"""
    return rules_text("layers:\n  - name: views\n    pattern: '%s'\n    forbidden_dependencies: [data]\n"
                      "  - name: data\n    pattern: '%s'\n" % (view, data), roots, names)


F = "def f():\n    return 1\n"
# a page that imports two names from one module: its files, its layers, its statement, its lines
NAMES_OF_ONE_MODULE = {
    "the finding of the second name": (
        {"app/__init__.py": "", "app/config.py": F, "app/repositories/__init__.py": "",
         "app/views/page.py": "from app import config\nfrom app import repositories\n\nX = (config, repositories)\n"},
        ("app/views/**", "app/repositories/**"), ("app",), ("app",),
        ["`installed_names: app` (rules file): `from app import config` (app/views/page.py:1) is taken for the installed package "
         "and not for app/config.py; 1 more import likewise"]),
    "an entry of the second name": (
        {"core/a.py": F, "lib/core/a.py": F, "lib/core/b.py": F, "src/core/b.py": F,
         "lib/views/page.py": "from core import a, b\n\nX = (a, b)\n"},
        ("lib/views/**", "src/core/**"), (".", "lib"), (),
        ["`import_roots: ., lib` (rules file): `from core import a` (lib/views/page.py:1) is read as core/a.py, by the root "
         "written first; lib/core/a.py fits too; no other import",
         "`import_roots: lib` (rules file): `from core import b` (lib/views/page.py:1) is read as lib/core/b.py and not as "
         "src/core/b.py; no other import"]),
    "one entry for both names": (
        {"core/a.py": F, "core/b.py": F, "backend/core/a.py": F, "backend/core/b.py": F,
         "backend/views/page.py": "from core import a, b\n\nX = (a, b)\n"},
        ("backend/views/**", "core/b.py"), ("backend",), (),
        ["`import_roots: backend` (rules file): `from core import a` (backend/views/page.py:1) is read as backend/core/a.py and "
         "not as core/a.py; 1 more import likewise"]),
    "an entry for each name": (
        {"core/a.py": F, "core/b.py": F, "backend/core/a.py": F, "shared/core/b.py": F,
         "backend/views/page.py": "from core import a, b\n\nX = (a, b)\n"},
        ("backend/views/**", "core/b.py"), ("backend", "shared"), (),
        ["`import_roots: backend` (rules file): `from core import a` (backend/views/page.py:1) is read as backend/core/a.py and "
         "not as core/a.py; no other import",
         "`import_roots: shared` (rules file): `from core import b` (backend/views/page.py:1) is read as shared/core/b.py and "
         "not as core/b.py; no other import"]),
}


@pytest.mark.parametrize("case", NAMES_OF_ONE_MODULE)
def test_each_name_of_a_from_import_counts_for_itself(tmp_path, monkeypatch, capsys, case):
    """An import is one importing file, one line and one name; without the statement each of these projects is refused"""
    files, layers, roots, names, due = NAMES_OF_ONE_MODULE[case]
    for place, (said, status) in enumerate((((), 1), ((roots, names), 0))):
        repo = write(tmp_path / f"p{place}", {**files, RULES: _judged(*layers, *said)})
        assert run(monkeypatch, capsys, repo, "check", ".")[0] == status
        assert _whole(Headrace(str(repo)))[0] == (due if said else [])


LAYER_ALONE = ("`import_roots: backend` (rules file): `from app.repositories import new` (backend/app/views/page.py:1) is looked for "
               "at backend/app/repositories/new.py and not at app/repositories/new.py; no other import")


def test_an_entry_that_takes_the_layer_of_a_name_not_written_has_its_line_on_every_road(tmp_path, monkeypatch, capsys):
    """The package that holds the name is the same file with and without the entry; the path of the name is not"""
    page = "backend/app/views/page.py"
    files = {**dict.fromkeys(("backend/app/__init__.py", "backend/app/views/__init__.py", "backend/app/repositories/__init__.py"), ""),
             "app/repositories/old.py": F, page: "X = 1\n"}
    code = "from app.repositories import new\n\nX = new\n"
    for place, stated in enumerate(((), ("backend",))):
        repo = write(tmp_path / f"p{place}", {**files, RULES: _judged("backend/app/views/**", "app/repositories/**", stated)})
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "one")
        written = Headrace(str(repo)).check_new_code(page, code)
        assert (written.go_ahead, _stated(written.skipped_checks)) == ((True, [LAYER_ALONE]) if stated else (False, []))
        write(repo, {page: code})
        git(repo, "add", "-A")
        for command in (("check", "."), ("check", page), ("check", ".", "--base", "HEAD"), ("pre-commit", "--staged")):
            status, out, *_ = run(monkeypatch, capsys, repo, *command)
            assert (status, LAYER_ALONE in out) == ((0, True) if stated else (1, False)), (command, out)


def test_the_line_of_a_name_whose_cycle_a_commit_closes(tmp_path, monkeypatch, capsys):
    files, _, roots, _, due = NAMES_OF_ONE_MODULE["an entry of the second name"]
    for place, (stated, status) in enumerate((((), 1), (roots, 0))):
        repo = write(tmp_path / f"p{place}", {**files, "lib/views/page.py": "X = 1\n", RULES: rules_text(NO_LAYERS, stated),
                                              "src/core/b.py": "from lib.views import page\n\nY = page\n"})
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "one")
        write(repo, {"lib/views/page.py": files["lib/views/page.py"]})
        git(repo, "add", "-A")
        for command in (("pre-commit", "--staged"), ("check", ".", "--base", "HEAD")):
            code, out, *_ = run(monkeypatch, capsys, repo, *command)
            assert code == status and (due[1] in out) is bool(stated), (command, out)


@pytest.mark.parametrize("command", [("pre-commit", "--staged"), ("check", ".", "--base", "HEAD")], ids=["pre-commit", "base"])
def test_at_a_commit_the_line_names_each_import_of_the_change(tmp_path, monkeypatch, capsys, command):
    """The changed files alone, and with more than the bound the rest as a number"""
    files = {**LAYOUTS[_named("c1")].files, RULES: rules_text(NO_LAYERS, (".",), ("app",))}
    repo = write(tmp_path / "project", files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    for count, tail in ((3, "2 more imports likewise: app/views/p1.py:1, app/views/p2.py:1"),
                        (9, "8 more imports likewise: app/views/p1.py:1, app/views/p2.py:1, and 6 more")):
        write(repo, _pages(count))
        git(repo, "add", "-A")
        out = run(monkeypatch, capsys, repo, *command)[1]
        [line] = [line for line in out.splitlines() if "installed_names: app" in line]
        assert line.endswith(f"{REPO} (app/views/p0.py:1) is taken for the installed package and not for "
                             f"app/repositories/repo.py; {tail}"), line


def test_one_changed_file_names_each_of_its_imports(tmp_path, monkeypatch, capsys):
    files = {**LAYOUTS[_named("c1")].files, "app/config.py": LOAD, RULES: rules_text(NO_LAYERS, (".",), ("app",))}
    repo = write(tmp_path / "project", files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    write(repo, {"app/views/page.py": "import app.config\n" + files["app/views/page.py"]})
    out = run(monkeypatch, capsys, repo, "check", "app/views/page.py", "--base", "HEAD")[1]
    assert "for app/config.py; 1 more import likewise: app/views/page.py:2" in out


CLOSED = "`installed_names: redis` (rules file): `from redis import f` (proj/a.py:1) is taken for the installed package and not for "\
         "proj/redis.py; no other import"
CLOSES = {"proj/redis.py": "from a import X\n\n\ndef f():\n    return X\n"}
OPEN = {"proj/redis.py": F, "proj/a.py": "from redis import f\n\nX = f\n"}
IN_LAYERS = ("layers:\n  - name: store\n    pattern: proj/redis.py\n  - name: page\n    pattern: proj/a.py\n"
             "dependency_cycles:\n  layers: true\n")


def test_a_package_that_imports_what_it_does_not_give_has_its_line(tmp_path, monkeypatch, capsys):
    """The __init__.py itself is main's own answer, and nothing of the package's name stands at the project's top or below src/:
    no path there is named (the check ended with an internal error)"""
    package = "backend/app/__init__.py"
    rules = _layers(("views", package, ["low"]), ("low", "backend/app/**", []), extra='import_roots: ["backend"]\n')
    root = write(tmp_path / "project", {"tool.py": LOAD, package: "from app import load\n", RULES: rules})
    status, out = run(monkeypatch, capsys, root, "check", ".", "--plain")
    assert status == 1 and "is forbidden (from app import load)" in out
    assert (f"`import_roots: backend` (rules file): `from app import load` ({package}:1) is looked for at backend/app/load.py "
            f"and not read as {package}{ONLY}") in out


def _cycle_project(place, rules: str, same_commit: bool = False, files=OPEN):
    """The project committed without the import that closes the cycle; the rules file there, or added by the change"""
    repo = write(place, {**files, **({} if same_commit else {RULES: rules})})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    return repo


@pytest.mark.parametrize("same_commit", [False, True], ids=["key-in-the-base", "key-in-the-commit"])
@pytest.mark.parametrize("rules", [NO_LAYERS, IN_LAYERS], ids=["files", "layers"])
def test_a_cycle_that_the_change_would_close_without_the_entry_names_it(tmp_path, monkeypatch, capsys, rules, same_commit):
    """The import that the entry took lies in a file that the change leaves alone (the lead's ruling of 2026-12-29 on the second
    look's M3): the verdict is what the stated entry makes it, and the line says so on each road that judges a cycle"""
    for place, stated in enumerate(((), (("redis",)))):
        repo = _cycle_project(tmp_path / f"p{place}", rules_text(rules, (".",) if stated else (), stated), same_commit)
        if not same_commit:
            written = Headrace(str(repo)).check_new_code("proj/redis.py", CLOSES["proj/redis.py"])
            assert (written.go_ahead, _stated(written.skipped_checks)) == ((True, [CLOSED]) if stated else (False, []))
        write(repo, {**CLOSES, RULES: rules_text(rules, (".",) if stated else (), stated)})
        git(repo, "add", "-A")
        for command in (("pre-commit", "--staged"), ("check", ".", "--base", "HEAD"), ("check", "proj/redis.py", "--base", "HEAD")):
            status, out, *_ = run(monkeypatch, capsys, repo, *command)
            assert (status, out.count(CLOSED)) == ((0, 1) if stated else (1, 0)), (command, out)
        answer = json.loads(run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")[1])
        assert [each["note"] for each in answer["skips"] if each["cause"] == "stated"] == ([CLOSED] if stated else [])


@pytest.mark.parametrize("change", [
    {"proj/redis.py": F + "\n\ndef more():\n    return 2\n"},
    {"proj/other.py": "from a import X\n\nY = X\n"}], ids=["no-import", "no-cycle"])
def test_a_change_that_would_close_no_cycle_names_no_import_of_another_file(tmp_path, monkeypatch, capsys, change):
    repo = _cycle_project(tmp_path / "project", rules_text(NO_LAYERS, (".",), ("redis",)))
    write(repo, change)
    git(repo, "add", "-A")
    for command in (("pre-commit", "--staged"), ("check", ".", "--base", "HEAD")):
        assert "installed_names" not in run(monkeypatch, capsys, repo, *command)[1], command


def test_a_cycle_that_was_there_without_the_entry_is_not_named(tmp_path, monkeypatch, capsys):
    """It is new neither with the entry nor without it"""
    repo = _cycle_project(tmp_path / "project", rules_text(NO_LAYERS, (".",), ("redis",)), files={**OPEN, **CLOSES})
    write(repo, {"proj/redis.py": CLOSES["proj/redis.py"] + "\n\ndef more():\n    return 2\n"})
    git(repo, "add", "-A")
    assert "installed_names" not in run(monkeypatch, capsys, repo, "pre-commit", "--staged")[1]


def test_a_cycle_of_the_layers_alone_names_the_entry_that_keeps_it_open(tmp_path, monkeypatch, capsys):
    """No file cycle: proj/a.py uses the store, and a second file of the store the page"""
    layers = IN_LAYERS.replace("proj/redis.py", "'proj/[rs]*.py'").replace("proj/a.py", "'proj/[ac]*.py'")
    closes = "from c import C\n\nY = C\n"
    for place, stated in enumerate(((), (("redis",)))):
        repo = _cycle_project(tmp_path / f"p{place}", rules_text(layers, (".",) if stated else (), stated),
                              files={**OPEN, "proj/c.py": "C = 1\n", "proj/s.py": "Y = 1\n"})
        written = Headrace(str(repo)).check_new_code("proj/s.py", closes)
        assert (written.go_ahead, _stated(written.skipped_checks)) == ((True, [CLOSED]) if stated else (False, []))
        write(repo, {"proj/s.py": closes})
        git(repo, "add", "-A")
        for command in (("pre-commit", "--staged"), ("check", ".", "--base", "HEAD")):
            status, out, *_ = run(monkeypatch, capsys, repo, *command)
            assert (status, CLOSED in out) == ((0, True) if stated else (1, False)), (command, out)


def test_a_cycle_that_another_import_of_the_file_closes_all_the_same_is_refused_and_not_named(tmp_path, monkeypatch, capsys):
    """The entry took one of two imports of the same file: it keeps no cycle open"""
    files = {**OPEN, "proj/a.py": "from redis import f\nfrom proj import redis\n\nX = (f, redis)\n"}
    repo = _cycle_project(tmp_path / "project", rules_text(NO_LAYERS, (".",), ("redis",)), files=files)
    write(repo, CLOSES)
    git(repo, "add", "-A")
    status, out, *_ = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert status == 1 and "circular dependency" in out and "installed_names" not in out, out


def test_the_module_of_such_cycles_is_handed_what_it_needs_and_imports_nothing_of_the_step():
    """core_cycles calls it: an import the other way closes the circular dependency that the product's own hook named"""
    package = Path(headrace.__file__).parent
    trees = {path.stem: ast.parse(path.read_text(encoding="utf-8")) for path in package.rglob("*.py")}
    imported = {name for node in ast.walk(trees["core_stated_cycles"]) if isinstance(node, (ast.Import, ast.ImportFrom))
                for name in [getattr(node, "module", None) or "", *(alias.name for alias in node.names)]}
    assert not {name for name in imported if name.rpartition(".")[2] in ("core_cycles", "cli_cycles")}
    calls = {(module, node.func.id): len(node.args) + len(node.keywords) for module, tree in trees.items() for node in ast.walk(tree)
             if isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("cuts_of_write", "cuts_of_commit")}
    assert calls == {("core_cycles", "cuts_of_write"): 4, ("cli_cycles", "cuts_of_commit"): 4}


def test_an_import_of_such_a_cycle_and_one_of_the_change_are_one_line(tmp_path, monkeypatch, capsys):
    repo = _cycle_project(tmp_path / "project", rules_text(NO_LAYERS, (".",), ("redis",)), files={**OPEN, "proj/b.py": "Y = 1\n"})
    write(repo, {**CLOSES, "proj/b.py": "from redis import f\n\nY = f\n"})
    git(repo, "add", "-A")
    for command in (("pre-commit", "--staged"), ("check", ".", "--base", "HEAD")):
        out = run(monkeypatch, capsys, repo, *command)[1]
        assert out.count("installed_names: redis") == 1 and "; 1 more import likewise: proj/b.py:1" in out, (command, out)


def test_a_commit_of_the_rules_file_alone_has_no_line_and_the_whole_check_has(tmp_path, monkeypatch, capsys):
    """The stated limit of CONFIG.md"""
    files = LAYOUTS[_named("c1")].files
    repo = write(tmp_path / "project", files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    write(repo, {RULES: rules_text(files[RULES], (".",), ("app",))})
    git(repo, "add", "-A")
    for command, there in ((("pre-commit", "--staged"), False), (("check", ".", "--base", "HEAD"), False), (("check", "."), True)):
        assert ("installed_names: app" in run(monkeypatch, capsys, repo, *command)[1]) is there, command


def test_a_name_with_a_control_character_stays_on_one_line(tmp_path):
    files = {**LAYOUTS[_named("c1")].files, "app/views/a\x07b.py": _uses("app.repositories.repo")}
    repo = write(tmp_path / "project", {**files, RULES: rules_text(files[RULES], (".",), ("app",))})
    [line] = _whole(Headrace(str(repo)))[0]
    assert "(app/views/a\\x07b.py:1)" in line and "\x07" not in line


def test_the_line_moves_no_status_no_level_and_no_score(tmp_path):
    found = []
    for names in ((), ("json",), ("redis",)):
        repo, _ = project(tmp_path / f"p{len(found)}", LAYOUTS[_named("y7")], (), names)
        result = Headrace(str(repo)).check_file("app/views/page.py")
        found.append((result.go_ahead, result.risk_level, result.risk_score))
    assert found[0] == found[1] and found[2][0] is True


# ---------- the exemptions ----------

EXEMPT = "exemptions:\n  - pattern: proj/celery.py\n    reason: kept as it is\n"


@pytest.mark.parametrize("checks", ["    checks: [dependency, dependency_cycle]\n", ""], ids=["both-checks", "every-check"])
def test_no_exemption_takes_the_line_out(tmp_path, checks):
    """The lead's word on point 3: a file exempt from every check stays not checked, and its line stands beside that note"""
    layout = LAYOUTS[_named("y5")]
    layout = layout._replace(files={**layout.files, RULES: layout.files[RULES] + EXEMPT + checks})
    repo, _ = project(tmp_path / "project", layout, (".",), ("celery",))
    guard = Headrace(str(repo))
    assert _whole(guard)[0] == [LINES["y5-celery-inits"]]
    alone = guard.check_file("proj/celery.py")
    assert _stated(alone.skipped_checks) == [LINES["y5-celery-inits"].replace("; 1 more import likewise", ONLY)]
    without, _ = project(tmp_path / "without", layout)
    before = Headrace(str(without)).check_file("proj/celery.py")
    assert (alone.go_ahead, alone.risk_level, alone.risk_score, alone.summary) == (
        before.go_ahead, before.risk_level, before.risk_score, before.summary)
    if not checks:
        assert alone.risk_level == "not_checked" and "file exempt: kept as it is" in alone.skipped_checks


# ---------- a place above the importing file that goes (step 3 of the row) ----------

@pytest.mark.parametrize("short, roots, names, line", [
    ("n3", (".",), (), "`import_roots: .` (rules file): `from app import repositories` (backend/app/views/page.py:1) is read as "
     f"app/__init__.py and not as backend/app/repositories/{ONLY}"),
    ("n16", (), ("redis",), "`installed_names: redis` has no effect on `from redis.client import Redis` (app/views/page.py:1): "
     f"app/redis/__init__.py is a package of the project, and no stated root holds this file{ONLY}"),
    ("n16", (".",), ("redis",), "`installed_names: redis` (rules file): `from redis.client import Redis` (app/views/page.py:1) is "
     f"taken for the installed package and not for app/redis/client.py{ONLY}"),
    ("n1", (".",), (), "`import_roots: .` (rules file): `from two.repo import load` (one/page.py:1) is read as two/repo.py and "
     f"not as src/two/repo.py{ONLY}"),
    ("n11", (".",), (), None),  # no root accounts for app: the finding stays
    ("x4", (".",), (), "`import_roots: .` (rules file): `from app.repositories.new import load` (backend/app/views/page.py:1) is "
     f"looked for at app/repositories/new.py and not at backend/app/repositories/new.py{ONLY}"),
    ("n9", ("backend",), (), "`import_roots: backend` (rules file): `from app.repositories.new import load` "
     f"(backend/app/views/page.py:1) is looked for at backend/app/repositories/new.py and not read as app/repositories/new.py{ONLY}"),
])
def test_the_line_names_the_place_above_that_goes(short, roots, names, line, tmp_path):
    repo, _ = project(tmp_path / "project", layout_above(named(short)), roots, names)
    assert _whole(Headrace(str(repo)))[0] == ([line] if line else [])


def test_check_dependency_names_the_place_above_that_goes(tmp_path):
    repo, _ = project(tmp_path / "project", LAYOUTS[_named("e2")], (), ("redis",))
    answer = tool(repo, "check_dependency", {"source": "app/views/page.py", "target": "redis.client"})
    assert _stated(answer.get("skipped_checks") or []) == [
        "`installed_names: redis` (rules file): `redis.client` (asked for app/views/page.py) is taken for the installed package "
        f"and not for app/redis/client.py{ONLY}"]
