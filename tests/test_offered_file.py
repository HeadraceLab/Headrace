"""A file that is offered to a check is, for the length of that check, the file at its path: it counts as a file of the project,
whether or not it is on the disk yet, and the names it gives are those of the text that is offered, whatever text the disk holds
there (register row N-556). An import that names no written file is looked for only below a
directory in which its first name stands; the first file of a package is what makes the name stand, so a check that did not
count it let a forbidden import through with no word, and `check .` and the commit refused the file once it was written. Both
sides are held: the tools refuse what the commit refuses, and let through what the commit lets through."""
import json

import pytest

from _offered_file import OFFERS, PYTHON, SCRIPTS
from _python_layouts import LOAD, RULES
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace
from old_side_unread import offer, passes

pytestmark = pytest.mark.usefixtures("git_env")
TOOLS = ("check_new_code", "pre_flight_check", "safe_write", "enforcement_check")
COMMANDS = (("check", ".", "--plain"), ("pre-commit", "--staged", "--plain"))
FIRST = ("python-flat-first", "python-below-first", "typescript-bare-first")


def _project(root, name, extra=""):
    case = OFFERS[name]
    return write(root, {**case.files, RULES: case.rules + extra})


def _findings(answer):
    """The messages of the findings of imports in the answer of a tool (safe_write gives them below check)"""
    found = answer.get("violations") or (answer.get("check") or {}).get("violations") or []
    return [each["message"] for each in found if each["type"] == "dependency"]


def _answers_as_due(case, tool, answer):
    assert passes(tool, answer) is not bool(case.words), answer
    found = _findings(answer)
    assert (any(case.words in message for message in found) if case.words else found == []), answer


@pytest.mark.parametrize("name", OFFERS)
def test_the_tools_say_what_the_commands_say_of_the_written_file(name, tmp_path, monkeypatch, capsys):
    case = OFFERS[name]
    for tool in TOOLS:
        root = _project(tmp_path / tool, name)
        _answers_as_due(case, tool, offer(root, tool, case.path, case.text))
        if tool == "safe_write" and case.words and case.path not in case.files:
            assert not (root / case.path).exists()
    repo = write(_project(tmp_path / "written", name), {case.path: case.text})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in COMMANDS] == [int(bool(case.words))] * 2


@pytest.mark.parametrize("name", FIRST)
def test_with_the_check_of_cycles_switched_off(name, tmp_path):
    case = OFFERS[name]
    root = _project(tmp_path / "project", name, "dependency_cycles:\n  enabled: false\n")
    _answers_as_due(case, "check_new_code", offer(root, "check_new_code", case.path, case.text))


@pytest.mark.parametrize("name", FIRST)
def test_the_python_interface(name, tmp_path):
    case = OFFERS[name]
    found = Headrace(str(_project(tmp_path / "project", name))).check_new_code(case.path, case.text)
    assert not found.go_ahead and any(case.words in violation.message for violation in found.violations)


def test_a_path_in_another_spelling(tmp_path):
    case = OFFERS["python-flat-first"]
    root = _project(tmp_path / "project", "python-flat-first")
    for path in ("./app/api/page.py", "app/api/../api/page.py", str(root / "app" / "api" / "page.py")):
        _answers_as_due(case, "check_new_code", offer(root, "check_new_code", path, case.text))


def test_a_file_that_was_offered_does_not_count_for_the_next_one(tmp_path):
    """One session: app/api/page.py is offered and not written; the first name app does not stand for lib/api/page.py, which is
    offered next, and it does again when the first file comes back"""
    guard = Headrace(str(write(tmp_path / "project", {"tool.py": LOAD, RULES: OFFERS["python-flat-first"].rules.replace(
        'pattern: "app/api/**"', 'pattern: "app/api/**, lib/api/**"')})))
    text = OFFERS["python-flat-first"].text
    assert [guard.check_new_code(path, text).go_ahead for path in ("app/api/page.py", "lib/api/page.py", "app/api/page.py")] == [
        False, True, False]


CHECKED = {"files": [{"path": "tool.py"}]}


def _checker():
    from headrace.checkers.dependency import DependencyChecker
    return DependencyChecker([{"name": "views", "pattern": "*/api/**", "forbidden_dependencies": ["low"]},
                              {"name": "low", "pattern": "*/repositories/**", "forbidden_dependencies": []}])


@pytest.mark.parametrize("path", ["app/api/page.py", "./app/api/page.py", "app/x/../api/page.py"])
def test_the_checker_itself_counts_the_file_at_its_path_in_every_spelling(path):
    found = _checker().check(path, OFFERS["python-flat-first"].text, CHECKED)
    assert [each.type for each in found] == ["dependency"], found


def test_two_new_files_asked_about_in_one_operation_do_not_count_for_each_other():
    from headrace.checkers.package_names import check_operation
    checker, asked = _checker(), ("app/api/page.py", "lib/api/page.py", "app/api/page.py")
    with check_operation():
        assert [checker.layer_of_import(path, "app.repositories.new", CHECKED) for path in asked] == ["low", "unknown", "low"]


INIT = "app/__init__.py"


@pytest.mark.parametrize("left", ["gen.py", "nothing.py"], ids=["a-file-is-left-out", "none-is"])
def test_the_text_goes_along_where_a_commit_leaves_files_out(left, tmp_path):
    """The layers are judged without the files that git does not hold (_as_git_holds); the names of the offered file are those
    of its text there too, and the text of one check does not reach the next one"""
    from headrace.checkers.dependency import DependencyChecker
    checker = DependencyChecker([{"name": "own", "pattern": INIT, "forbidden_dependencies": ["rest"]},
                                 {"name": "rest", "pattern": "app/**", "forbidden_dependencies": []}])
    checker.project_root, asked = write(tmp_path / "project", {INIT: ""}), []  # the text on the disk gives no name
    checker.on_no_side = lambda paths: asked.append(1) or frozenset(paths) & {left}
    scanned = {"files": [{"path": path} for path in ("tool.py", "gen.py", "app/orders.py", INIT)]}
    forgets = "from app import load\n"
    answers = [checker.check(INIT, text, scanned) == [] for text in (LOAD + "\n\n" + forgets, forgets) * 2]
    assert (answers, len(asked)) == ([True, False] * 2, 1)


# ---------- one session: nothing of an offer is left after the call ----------

DEFINES, DOES_NOT = OFFERS["python-init-defines"].text, OFFERS["python-init-defines-another-name"].text


def _session(tmp_path, name="python-init-defines", more=None):
    root = write(_project(tmp_path / "project", name), more or {})
    return root, Headrace(str(root))


def _ask(guard, tool, **arguments):
    from headrace.tools import get_all_tools
    return next(each for each in get_all_tools() if each.get_name() == tool).execute_tool(guard, arguments)


def _load_of_app(guard):
    found = _ask(guard, "check_dependency", source=INIT, target="app.load")
    return found["target_layer"], found["is_forbidden"], found["recommendation"]


@pytest.mark.parametrize("stands", [None, "", LOAD], ids=["not-written", "empty", "defines-it"])
@pytest.mark.parametrize("text", [DEFINES, DOES_NOT], ids=["defines", "does-not"])
def test_check_dependency_answers_as_if_nothing_had_been_offered(stands, text, tmp_path):
    root, guard = _session(tmp_path, more=None if stands is None else {INIT: stands})
    before = _load_of_app(Headrace(str(root)))
    assert before[1] is (stands != LOAD)  # the file on the disk decides, and one that is not written gives no name
    guard.check_new_code(INIT, text)
    assert _load_of_app(guard) == before


@pytest.mark.parametrize("stands", [None, "", LOAD], ids=["not-written", "empty", "defines-it"])
def test_each_offer_of_a_path_is_judged_by_its_own_text(stands, tmp_path):
    _, guard = _session(tmp_path, more=None if stands is None else {INIT: stands})
    forgets = "from app import load\n"
    assert [guard.check_new_code(INIT, text).go_ahead for text in (DEFINES, forgets, DEFINES, DOES_NOT, forgets)] == [
        True, False, True, False, False]


def test_an_offer_does_not_change_the_answer_for_another_file(tmp_path):
    """app/main.py imports from the package whose __init__.py was offered and not written"""
    from _offered_file import _rules
    root = write(tmp_path / "project", {"tool.py": LOAD, INIT: "", RULES: _rules("app/main.py", "app/load*")})
    guard, text = Headrace(str(root)), "from app import load\n"
    assert not guard.check_new_code("app/main.py", text).go_ahead
    guard.check_new_code(INIT, LOAD)
    assert not guard.check_new_code("app/main.py", text).go_ahead


def test_after_the_write_the_disk_is_read(tmp_path):
    root, guard = _session(tmp_path)
    assert _ask(guard, "safe_write", file_path=INIT, content=DEFINES)["action"] == "written"
    assert guard.check_file(INIT).go_ahead and _load_of_app(guard)[1] is False
    (root / INIT).write_text("from app import load\n", encoding="utf-8")
    assert not guard.check_file(INIT).go_ahead and _load_of_app(guard)[1] is True


def test_a_check_that_ends_with_an_error_leaves_nothing(tmp_path, monkeypatch):
    from headrace.checkers.dependency import DependencyChecker
    root, guard = _session(tmp_path)
    before, ended = _load_of_app(Headrace(str(root))), []

    def fails(*arguments, **named):
        ended.append(True)
        raise RuntimeError("the check ends here")
    with monkeypatch.context() as patch:
        patch.setattr(DependencyChecker, "_package_violations", fails)
        try:
            guard.check_new_code(INIT, DEFINES)
        except RuntimeError:
            pass
    assert ended and _load_of_app(guard) == before
    assert not guard.check_new_code(INIT, "from app import load\n").go_ahead


# ---------- check_dependency: the source that is asked about ----------

@pytest.mark.parametrize("path, target, base", [
    ("app/api/page.py", "app.repositories.new", ""), ("backend/app/api/page.py", "app.repositories.new", "backend/"),
    ("app/api/page.ts", "app/repositories/new", "")], ids=["flat", "below", "typescript"])
@pytest.mark.parametrize("second", [False, True], ids=["first", "second"])
def test_check_dependency_of_a_source_that_is_not_written(path, target, base, second, tmp_path):
    name = "typescript-bare-first" if path.endswith(".ts") else "python-below-first" if base else "python-flat-first"
    root = _project(tmp_path / "project", name)
    if second:
        write(root, {path.replace("page", "other"): "" if path.endswith(".ts") else LOAD})
    from conformance.entry_calls import tool
    found = tool(root, "check_dependency", {"source": path, "target": target})
    assert (found["source_layer"], found["target_layer"], found["is_forbidden"]) == ("views", "low", True), json.dumps(found)


def test_the_groups_of_the_table_hold_what_their_names_say():
    assert all(case.path not in case.files for name, case in {**PYTHON, **SCRIPTS}.items() if "on-the-disk" not in name)
