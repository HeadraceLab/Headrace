"""The directories above the importing file, in the layer check (register row C07-5, step 3; the designer, 2026-12-28:
"without a statement, a directory above the importing file is where Python itself starts"): the layouts of
tests/_python_above.py, and what this step must not move. tests/test_python_lookup_kept.py holds the exit status of the
layouts of tests/_python_layouts.py."""
import ast
import json
import re
import sys
from pathlib import Path

import pytest

import _python_statements as statements
from _python_above import ABOVE, ANSWERED, BY_CHOICE, DUE, due, layout_of, named
from _python_layouts import LAYOUTS, LOAD, RULES, Layout, _layers
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace

pytestmark = pytest.mark.usefixtures("git_env")
CHECK, STAGED = ("check", ".", "--plain"), ("pre-commit", "--staged", "--plain")


def staged(root, layout: Layout, rules: str = ""):
    """The layout as a git repository with every file staged; rules: added to its rules file"""
    repo = write(root, {**layout.files, RULES: layout.files[RULES] + rules})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    return repo


def findings(guard: Headrace, path: str) -> list:
    return [violation.message for violation in guard.check_file(path).violations if violation.type == "dependency"]


def test_every_status_of_the_table_is_another_than_main_s():
    assert [name for name, status in DUE.items() if status == (ABOVE.get(name) or statements.layout_of(name)).refused] == []


def _id(name: str) -> str:
    return f"{name} BY THE DESIGNER'S ANSWER {ANSWERED[name]}" if name in ANSWERED else name


@pytest.mark.parametrize("name", [pytest.param(name, id=_id(name)) for name in dict.fromkeys((*ABOVE, *ANSWERED))])
def test_the_exit_status_of_the_layouts_of_this_step(name, tmp_path, monkeypatch, capsys):
    repo = staged(tmp_path / "project", layout_of(name))
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in (CHECK, STAGED)] == [due(name)] * 2


# ---------- what does not move ----------

def test_m2_is_refused_in_main_s_words(tmp_path):
    """LETTER-B of 2026-12-28 on m2 and m3: main's answer on the two is not changed"""
    guard = Headrace(str(write(tmp_path / "project", LAYOUTS["m2-package-at-the-top"].files)))
    assert findings(guard, "backend/app/views/page.py") == [
        "dependency from the 'views' layer on the 'legacy' layer is forbidden (from app import config)"]


def test_m3_is_refused_in_main_s_words(tmp_path, monkeypatch, capsys):
    layout = LAYOUTS["m3-package-at-the-top-cycle"]
    repo = write(tmp_path / "project", {**layout.files, layout.changed: layout.before})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    write(repo, {layout.changed: layout.files[layout.changed]})
    git(repo, "add", "-A")
    circle = "app/__init__.py -> backend/app/views/page.py -> app/__init__.py"
    for command, words in ((STAGED, "this commit closes a circular dependency: "),
                           ((*CHECK, "--base", "HEAD"), "the changes since HEAD close a circular dependency: ")):
        code, out = run(monkeypatch, capsys, repo, *command)
        assert code == 1 and words + circle in out


def test_main_s_finding_goes_first_and_keeps_its_words(tmp_path):
    guard = Headrace(str(write(tmp_path / "project", ABOVE[named("n7")].files)))
    assert findings(guard, "app/views/page.py") == [
        "dependency from the 'views' layer on the 'low' layer is forbidden (from low import a)"]


@pytest.mark.parametrize("short", ["a3", "d6", "m5"])
def test_no_graph_draws_what_the_layer_check_follows_above(short, tmp_path):
    """The cycle check, the reports and the diagrams follow the directories above from the row's next step on"""
    guard = Headrace(str(write(tmp_path / "project", layout_of(named(short)).files)))
    scan = guard.scan_project()
    assert guard._checker.dep_checker.layer_edges(scan) == [] and guard._checker.file_import_edges(scan) == []


@pytest.mark.parametrize("short, status", [("a3", 0), ("a1", 1)])
def test_a_circle_of_layers_is_main_s(short, status, tmp_path, monkeypatch, capsys):
    """Two layers that import each other and forbid nothing, with dependency_cycles.layers; a1 is the control"""
    layout = layout_of(named(short))
    changed = "backend/app/repositories/repo.py"
    files = {**layout.files, changed: "from app.views.page import page\n\n\ndef load():\n    return page\n",
             RULES: layout.files[RULES].replace("[repositories]", "[]") + "dependency_cycles:\n  layers: true\n"}
    repo = write(tmp_path / "project", {**files, changed: LOAD})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "one")
    write(repo, {changed: files[changed]})
    git(repo, "add", "-A")
    assert run(monkeypatch, capsys, repo, *STAGED)[0] == status
    assert Headrace(str(repo))._checker.dep_checker.detect_cycles(Headrace(str(repo)).scan_project()) == (
        [["repositories", "views"]] if status else [])


@pytest.mark.parametrize("short", ["a3", "a1"])
def test_what_init_proposes(short, tmp_path, monkeypatch, capsys):
    """init on the tree without a rules file: the same layers for both; the check with them"""
    import yaml
    files = {path: text for path, text in layout_of(named(short)).files.items() if path != RULES}
    repo = write(tmp_path / "project", files)
    assert run(monkeypatch, capsys, repo, "init")[0] == 0
    assert yaml.safe_load((repo / RULES).read_text(encoding="utf-8"))["layers"] == [
        {"name": "presentation", "pattern": "backend/app/views/**", "forbidden_dependencies": ["repositories"]},
        {"name": "repositories", "pattern": "backend/app/repositories/**", "forbidden_dependencies": ["presentation"]}]
    assert run(monkeypatch, capsys, repo, *CHECK)[0] == due(named(short))


# ---------- "above", by itself ----------

def _places(*files):
    from headrace.python_places import PythonPlaces
    return PythonPlaces(set(files), sys.stdlib_module_names)


@pytest.mark.parametrize("importer, directories", [
    ("a/b/c/page.py", ["a/b/c", "a/b", "a", "", "src"]),
    ("page.py", ["", "src"]),
    ("src/page.py", ["src", ""]),
    ("src/app/views/page.py", ["src/app/views", "src/app", "src", ""]),
    ("lib/src/page.py", ["lib/src", "lib", "", "src"]),
], ids=["on-the-way-to-the-top", "at-the-top", "in-src", "below-src", "another-src"])
def test_above_is_the_own_directory_the_way_to_the_top_the_top_and_src(importer, directories):
    """The designer's definition: "the importing file's own directory and every directory on the way from it to the top; the
    top itself and its `src/` always count, wherever the importing file lies"; and none else"""
    places = _places(importer, "elsewhere/x.py", "a/b/beside/x.py")
    assert places.above(importer) == directories
    assert places.starts(importer) == directories


def test_a_directory_with_an_init_is_no_start():
    places = _places("a/b/c/page.py", "a/b/__init__.py")
    assert places.starts("a/b/c/page.py") == ["a/b/c", "a", "", "src"]
    assert _places("a/page.py", "a/__init__.py").starts("a/page.py") == ["", "src"]


@pytest.mark.parametrize("importer, starts", [("a/page.py", ["a", "", "src"]), ("src/page.py", ["src", ""])],
                         ids=lambda value: "BY THE DESIGNER'S ANSWER P7 (a)" if isinstance(value, list) else value)
def test_the_top_and_src_are_starts_whatever_they_hold(importer, starts):
    assert _places(importer, "__init__.py", "src/__init__.py").starts(importer) == starts


# ---------- the places that are written: each is judged, and the finding says which ----------

PAGE = "backend/app/views/page.py"
FORBIDDEN = "dependency from the 'views' layer on the '{}' layer is forbidden ({})"
WAY_OUT = '. If Python starts elsewhere, state import_roots; if {0} is an installed package, state installed_names: ["{0}"]'


def _guard(root, short: str, **more) -> Headrace:
    return Headrace(str(write(root, {**layout_of(named(short)).files, **more})))


@pytest.mark.parametrize("short, path, layer, written, place, name", [
    ("a3", PAGE, "repositories", "from app.repositories.repo import load",
     "backend/, Python loads backend/app/repositories/repo.py", "app"),
    ("d6", "backend/views/page.py", "repositories", "from repositories.repo import load",
     "backend/, Python loads backend/repositories/repo.py", "repositories"),
    ("n1", "one/page.py", "low", "from two.repo import load", "src/, Python loads src/two/repo.py", "two"),
    ("m5", PAGE, "repositories", "from app import repositories",
     "backend/, Python takes the directory backend/app/repositories/", "app"),
    ("n3", PAGE, "repositories", "from app import repositories",
     "backend/, Python takes the directory backend/app/repositories/", "app"),
    ("n15", "app/views/page.py", "low", "import redis", "app/, Python takes the directory app/redis/", "redis"),
    ("n17", "app/views/page.py", "low", "from low import a", "app/, Python looks for app/low/a.py, which is not written", "low"),
])
def test_the_finding_names_the_place_and_the_way_out(short, path, layer, written, place, name, tmp_path):
    ways = WAY_OUT.format(name) + (" together with import_roots" if short in ("n3", "n17") else "")
    assert findings(_guard(tmp_path / "project", short), path) == [
        FORBIDDEN.format(layer, written) + "; started in " + place + ways]


@pytest.mark.parametrize("short, path, layer, written, place, name, both", [
    ("d3", PAGE, "repositories", "from app.repositories.new import load", "backend/, Python looks for backend/app/repositories/new.py",
     "app", False),
    ("d3c", PAGE, "repositories", "from app.repositories.new import load", "backend/, Python looks for backend/app/repositories/new.py",
     "app", True),
    ("n11", PAGE, "repositories", "from app.repositories import new", "backend/, Python looks for backend/app/repositories/new.py",
     "app", False),
    ("n6", "services/web/src/web/page.py", "core", "from core.repo import load", "services/, Python looks for services/core/repo.py",
     "core", False),
    ("n14", "one/page.py", "low", "from two.new import load", "src/, Python looks for src/two/new.py", "two", False),
    ("x6b", "app/redis/views/page.py", "repositories", "from redis.asyncio import Redis", "app/, Python looks for app/redis/asyncio.py",
     "redis", False),
])
def test_the_finding_of_a_module_that_is_not_written(short, path, layer, written, place, name, both, tmp_path):
    """The path is that of the module as the import writes it; that of the imported name where the module is a directory"""
    assert findings(_guard(tmp_path / "project", short), path) == [
        FORBIDDEN.format(layer, written) + "; started in " + place + ", which is not written" + WAY_OUT.format(name)
        + (" together with import_roots" if both else "")]


def test_an_import_of_another_source_tree_is_read_as_the_file_once_the_roots_are_stated(tmp_path):
    """n6, which CONFIG.md names: with nothing stated the finding rests on a path at which nothing is written; with the two
    roots stated it names no such path"""
    rules = layout_of(named("n6")).files[RULES]
    for roots, tail in (((), True), (("services/web/src", "services/core/src"), False)):
        guard = _guard(tmp_path / f"p{len(roots)}", "n6", **{RULES: statements.rules_text(rules, roots)})
        found = findings(guard, "services/web/src/web/page.py")
        assert len(found) == 1 and ("looks for services/core/repo.py, which is not written" in found[0]) is tail


def test_a_directory_without_the_name_is_judged_by_its_own_form(tmp_path):
    """n11 with a layer that holds the package's own file alone: the last step of the rule for a module that is not written"""
    rules = _layers(("views", "backend/app/views/**", ["low"]), ("low", "backend/app/repositories/__init__.py", []))
    assert findings(_guard(tmp_path / "project", "n11", **{RULES: rules}), PAGE) == [
        FORBIDDEN.format("low", "from app.repositories import new")
        + "; started in backend/, Python takes the directory backend/app/repositories/" + WAY_OUT.format("app")]


def test_the_tail_of_the_top_and_of_a_place_with_stated_roots():
    from headrace.checkers.dependency_context import LOADS
    from headrace.checkers.layer_pair import started
    assert started("", LOADS, "two/repo.py", "two", False) == (
        "; started in the project's top, Python loads two/repo.py" + WAY_OUT.format("two"))
    assert started("", LOADS, "two/repo.py", "two", False, "no stated root accounts for two") == (
        "; started in the project's top, Python loads two/repo.py (no stated root accounts for two)" + WAY_OUT.format("two"))


@pytest.mark.parametrize("short, page", [("d4", PAGE), ("d4c", PAGE)])
def test_two_files_above_are_each_judged(short, page, tmp_path):
    """The designer: "two files above the importing file each judged"; with both forbidden, main's finding goes first"""
    rules = _layers(("views", "backend/app/views/**", ["repositories", "twin"]),
                    ("repositories", "backend/app/repositories/**", []), ("twin", "app/repositories/**", []))
    found = findings(_guard(tmp_path / "project", short, **{RULES: rules}), page)
    written = "from app.repositories.repo import load"
    assert [message.partition("; started in ")[0] for message in found] == [
        FORBIDDEN.format("twin", written), FORBIDDEN.format("repositories", written)]
    assert "; started in " not in found[0] and "Python loads backend/app/repositories/repo.py" in found[1]


@pytest.mark.parametrize("forbidden, found", [(["low"], ["src/two/repo.py"]), (["ok"], []), (["ok", "low"], ["src/two/repo.py"])])
def test_the_places_of_one_import_lie_in_layers_of_their_own(forbidden, found, tmp_path):
    """n1: the top holds two/repo.py too, whose layer main gives the import"""
    rules = layout_of(named("n1")).files[RULES].replace("[low]", f"[{', '.join(forbidden)}]")
    said = findings(_guard(tmp_path / "project", "n1", **{RULES: rules}), "one/page.py")
    assert len(said) == len(forbidden)
    assert [path for path in found if any(f"Python loads {path}" in message for message in said)] == found


def test_the_importing_file_is_never_judged_as_its_own_import(tmp_path):
    """app/redis.py says `from redis import Redis`: app/ is a start and holds app/redis.py, the importing file itself; the
    top holds a redis.py too, so that main follows neither"""
    files = {"redis.py": LOAD, "app/redis.py": "from redis import Redis\n\nX = Redis\n",
             RULES: _layers(("app", "app/**", ["app"]))}
    assert findings(Headrace(str(write(tmp_path / "project", files))), "app/redis.py") == []


# ---------- where roots are stated and none decides ----------

@pytest.mark.parametrize("root, why", [(".", "no stated root accounts for app"), ("lib", "no stated root holds this file")])
def test_a_stated_root_that_does_not_decide_leaves_the_finding(root, why, tmp_path):
    """The promise to the designer of 2026-12-29: such a name gets the finding too where roots are stated"""
    files = layout_of(named("a3")).files
    guard = _guard(tmp_path / "project", "a3", **{"lib/x.py": LOAD, RULES: statements.rules_text(files[RULES], (root,))})
    assert findings(guard, PAGE) == [
        FORBIDDEN.format("repositories", "from app.repositories.repo import load")
        + f"; started in backend/, Python loads backend/app/repositories/repo.py ({why})" + WAY_OUT.format("app")]


# ---------- refused by the designer's choice, and the way out that the message prints ----------

_WAY = re.compile(r'if (\w+) is an installed package, state installed_names: \["(\w+)"\]( together with import_roots)?$')


def _printed_way_out(out: str) -> tuple:
    """(the name, whether a root is to be stated too) of the way out in an output of pre-commit"""
    line = next(line for line in out.splitlines() if "is an installed package" in line)
    said = _WAY.search(line.partition(" [rule: ")[0])
    assert said is not None and said[1] == said[2], line
    return said[1], said[3] is not None


@pytest.mark.parametrize("name", [pytest.param(name, id=f"{name} REFUSED BY THE DESIGNER'S CHOICE") for name in BY_CHOICE])
def test_the_printed_way_out_of_an_installed_name_leads_to_a_pass(name, tmp_path, monkeypatch, capsys):
    repo = staged(tmp_path / "project", LAYOUTS[name])
    code, out = run(monkeypatch, capsys, repo, *STAGED)
    assert code == 1
    installed, with_roots = _printed_way_out(out)
    assert not with_roots
    write(repo, {RULES: statements.rules_text(LAYOUTS[name].files[RULES], (), (installed,))})
    git(repo, "add", "-A")
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in (CHECK, STAGED)] == [0, 0]


@pytest.mark.parametrize("roots", [(), ("lib",)], ids=["nothing-stated", "a-root-that-does-not-hold-the-file"])
def test_the_way_out_names_both_lists_where_the_name_alone_has_no_effect(roots, tmp_path, monkeypatch, capsys):
    """n16: app/redis/ holds an __init__.py, so the project's package goes before the installed name until a root is stated
    that does not hold it directly"""
    files = {**layout_of(named("n16")).files, "lib/x.py": LOAD}
    repo = staged(tmp_path / "project", Layout({**files, RULES: statements.rules_text(files[RULES], roots)}, 0, 0))
    code, out = run(monkeypatch, capsys, repo, *STAGED)
    assert code == 1 and _printed_way_out(out) == ("redis", True)
    for stated, status in ((roots, 1), ((*roots, "."), 0)):
        write(repo, {RULES: statements.rules_text(files[RULES], stated, ("redis",))})
        git(repo, "add", "-A")
        assert [run(monkeypatch, capsys, repo, *command)[0] for command in (CHECK, STAGED)] == [status] * 2


# ---------- the roads of one file, and the baseline ----------

@pytest.mark.parametrize("tool", ["check_new_code", "pre_flight_check", "safe_write", "check_file"])
def test_each_road_refuses_and_nothing_is_written(tool, tmp_path):
    from old_side_unread import offer, passes
    files = dict(layout_of(named("a3")).files)
    text = files.pop(PAGE)
    root = write(tmp_path / "project", files if tool != "check_file" else {**files, PAGE: text})
    if tool == "check_file":
        found = Headrace(str(root)).check_file(PAGE)
        assert not found.go_ahead and len(findings(Headrace(str(root)), PAGE)) == 1
        return
    found = offer(root, tool, PAGE, text)
    assert not passes(tool, found) and "Python loads backend/app/repositories/repo.py" in json.dumps(found)
    assert not (root / PAGE).exists()


def test_a_known_finding_stays_known_when_main_finds_it_too(tmp_path, monkeypatch, capsys):
    """a3's finding is taken into the baseline; then the two __init__.py are added, and main follows the import: the same
    finding, not a new one. The same where the right root is stated"""
    layout = LAYOUTS[named("a3")]
    repo = staged(tmp_path / "project", layout)
    assert run(monkeypatch, capsys, repo, *CHECK)[0] == 1
    assert run(monkeypatch, capsys, repo, "baseline", ".")[0] == 0
    subjects = [entry["subject"] for entry in json.loads((repo / ".headrace/baseline.json").read_text(encoding="utf-8"))["findings"]
                if entry["type"] == "dependency"]
    assert subjects == [FORBIDDEN.format("repositories", "from app.repositories.repo import load")]
    assert run(monkeypatch, capsys, repo, *CHECK)[0] == 0
    inits = {"backend/app/__init__.py": "", "backend/app/views/__init__.py": ""}
    write(repo, inits)
    code, out = run(monkeypatch, capsys, repo, *CHECK)
    assert code == 0 and "on the 'repositories' layer is forbidden" in out and "; started in " not in out
    for path in inits:
        (repo / path).unlink()
    write(repo, {RULES: statements.rules_text(layout.files[RULES], ("backend",))})
    code, out = run(monkeypatch, capsys, repo, *CHECK)
    assert code == 0 and "on the 'repositories' layer is forbidden" in out and "; started in " not in out


# ---------- check_dependency ----------

def _asked(root, short: str, target: str, **more) -> dict:
    from conformance.entry_calls import tool
    layout = layout_of(named(short))
    source = next(path for path in layout.files if path.endswith("page.py"))
    return tool(write(root, {**layout.files, **more}), "check_dependency", {"source": source, "target": target})


@pytest.mark.parametrize("short, target, place", [
    ("a3", "app.repositories.repo", "Python loads backend/app/repositories/repo.py"),
    ("a3", "app.repositories.repo.load", "Python loads backend/app/repositories/repo.py"),
    ("a3", "app.repositories", "Python takes the directory backend/app/repositories/"),
    ("a4", "app.repositories", "Python takes the directory backend/app/repositories/"),
    ("d4", "app.repositories.repo", "Python loads backend/app/repositories/repo.py"),
    ("d6", "repositories.repo", "Python loads backend/repositories/repo.py"),
    ("d3", "app.repositories.new", "Python looks for backend/app/repositories/new.py, which is not written"),
])
def test_check_dependency_answers_as_the_check_does(short, target, place, tmp_path):
    answer = _asked(tmp_path / "project", short, target)
    assert (answer["is_forbidden"], answer["target_layer"]) == (True, "repositories")
    assert answer["recommendation"].startswith(
        f"the layer rules forbid this dependency; decouple through an interface; started in backend/, {place}. If Python starts")


def test_check_dependency_gives_the_layer_of_an_allowed_target_above(tmp_path):
    """a3 without the forbidden pair: the target is in a layer, where main said that the target is in no layer"""
    answer = _asked(tmp_path / "project", "a3", "app.repositories.repo",
                    **{RULES: layout_of(named("a3")).files[RULES].replace("[repositories]", "[]")})
    assert (answer["is_forbidden"], answer["target_layer"], answer["recommendation"]) == (
        False, "repositories", "the dependency follows the layer rules")


def test_the_layers_of_an_import_are_main_s_first_then_those_above(tmp_path):
    guard = _guard(tmp_path / "project", "d4", **{RULES: _layers(
        ("views", "backend/app/views/**", []), ("repositories", "backend/app/repositories/**", []), ("twin", "app/repositories/**", []))})
    checker, scan = guard._checker.dep_checker, guard.scan_project()
    assert checker.layers_of_import(PAGE, "app.repositories.repo", scan) == ["twin", "repositories"]
    assert checker.layer_of_import(PAGE, "app.repositories.repo", scan) == "twin"
    assert checker.layers_of_import(PAGE, "requests", scan) == ["unknown"]


def test_check_dependency_of_main_s_own_finding_has_no_tail(tmp_path):
    answer = _asked(tmp_path / "project", "a1", "app.repositories.repo")
    assert answer["recommendation"] == "the layer rules forbid this dependency; decouple through an interface"


def test_every_caller_hands_the_readings_of_the_target_to_its_tail():
    """layer_pair.tail_of_target cannot make them itself (its docstring says why): each call in the package gives them, as
    target_choices(...), for its argument choices"""
    package, handed = Path(__file__).resolve().parent.parent / "src" / "headrace", []
    for path in sorted(package.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and "tail_of_target" in (getattr(node.func, "id", ""), getattr(node.func, "attr", "")):
                given = node.args[2] if len(node.args) > 2 else next((each.value for each in node.keywords if each.arg == "choices"), None)
                handed.append((path.name, getattr(getattr(given, "func", None), "id", None)))
    assert handed == [("check_tools.py", "target_choices")]
