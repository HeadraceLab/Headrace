"""What the rule for an old side that the scan cannot read (ledger row N-439) leaves open, held as main answers it: five
language families, an unread file whose move git does not pair, a file unread on the NEW side, and five old sides that
are wrong although no file on them has a parse_error. Each test that holds an answer that is not right says so first."""
import os

import pytest

from cycle_commits import git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import path, source
from cycle_projects import project as family_project
from headrace.core_cycles import FAMILY_SEVERITY
from old_side_unread import (BASE, CANNOT, STAGED, CLOSES, COUNTED, cycles, fn, judged, no_word, offer, passes, project, put,
                             since)
from unread_changed_files import the_scan_refuses_the_mark  # noqa: F401  (a fixture)

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
A, B = fn("one", "b"), fn("two", "a")

# ---------- five families: C#, Swift, Java/Kotlin, Rust and PHP (ledger row N-476; R: test_old_side_unread_r.py) ----------

FIVE = ("csharp", "swift", "jvm", "rust", "php")
SET = {"the default": "", "error": "dependency_cycles:\n  severity: error\n"}


def _old_cycle(tmp_path, family, rules):
    """alpha and beta depend on each other in HEAD and on the disk, where the scan cannot read alpha"""
    root = family_project(tmp_path / "repo", family, {"alpha": ["beta"], "beta": ["alpha"]}, rules)
    put(root, {path(family, "alpha"): source(family, "alpha", ["beta"], extra="// REFUSED\n"), ".gitignore": ".headrace/cache/\n"})
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def _level(family, rules):
    return "error" if rules == "error" else FAMILY_SEVERITY[family]


@pytest.mark.usefixtures("the_scan_refuses_the_mark")
@pytest.mark.parametrize("rules", SET)
@pytest.mark.parametrize("family", FIVE)
def test_open_n476_a_repair_reads_as_closing_the_cycle(tmp_path, monkeypatch, capsys, family, rules):
    """OPEN, NOT RIGHT: N-476. The cycle is old; an unread file of these families also loses imports of others into it"""
    root = _old_cycle(tmp_path, family, SET[rules])
    put(root, {path(family, "alpha"): source(family, "alpha", ["beta"])})
    git(root, "add", "-A")
    code, found = since(monkeypatch, capsys, root)
    level = _level(family, rules)
    assert [(each["file"], each["severity"]) for each in cycles(found)] == [(path(family, "alpha"), level)], found
    assert CLOSES.search(cycles(found)[0]["message"]) and code == (1 if level == "error" else 0)
    assert CANNOT not in str(found)


@pytest.mark.usefixtures("the_scan_refuses_the_mark")
@pytest.mark.parametrize("rules", SET)
@pytest.mark.parametrize("family", FIVE)
def test_open_n476_so_it_does_before_a_write(tmp_path, family, rules):
    """OPEN, NOT RIGHT: N-476. The cycle is old, and at error the repair is refused"""
    root = _old_cycle(tmp_path, family, SET[rules])
    found = offer(root, "check_new_code", path(family, "alpha"), source(family, "alpha", ["beta"]))
    level = _level(family, rules)
    assert [each["severity"] for each in cycles(found)] == [level] and CLOSES.search(cycles(found)[0]["message"]), found
    assert passes("check_new_code", found) == (level != "error") and CANNOT not in str(found)


JAVA = "package {0};\n\nimport {1};\n\npublic class {2} {{}}\n"
JAVA_ALONE = "package {0};\n\npublic class {1} {{}}\n"
JAVA_LAYERS = """dependency_cycles:
  layers: true
  severity: error
layers:
  - name: one
    pattern: 'src/main/java/one/**'
  - name: two
    pattern: 'src/main/java/two/**'
"""


@pytest.mark.usefixtures("the_scan_refuses_the_mark")
def test_open_n476_an_unread_file_of_these_adds_nothing_to_the_layers(tmp_path, monkeypatch, capsys):
    """OPEN, NOT RIGHT: N-476. one/A.java imported two/B.java before too, so the cycle of the layers is old"""
    place = "src/main/java/"
    a = JAVA.format("one", "two.B", "A")
    head = {"settings.gradle": "rootProject.name = 'demo'\n", place + "one/A.java": a + "// REFUSED\n",
            place + "one/D.java": JAVA_ALONE.format("one", "D"), place + "two/B.java": JAVA_ALONE.format("two", "B"),
            place + "two/C.java": JAVA.format("two", "one.D", "C")}
    repo = project(tmp_path, head, change={place + "one/A.java": a}, language="java", rules=JAVA_LAYERS)
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1, found
    assert CLOSES.search(cycles(found)[0]["message"]) and "between layers" in cycles(found)[0]["message"]


# ---------- limit 4: a move that git does not pair ----------

def test_open_limit_4_an_unread_file_whose_move_is_not_paired_reads_as_new(tmp_path, monkeypatch, capsys):
    """OPEN, NOT RIGHT: limit 4 of N-439. The cycle is old under the file's old name; the new text is too unlike the old
    one for git to pair the two (the paired move: test_old_side_unread_commit.py)"""
    old = fn("one", "b", broken=True, more="".join(f"OLD_{number} = {number}\n" for number in range(40)))
    new = fn("one", "b", more="".join(f"new_name_{number * 7} = 'x'\n" for number in range(40)))
    repo = project(tmp_path, {"a.py": old, "b.py": B}, change={"a.py": None, "d.py": new, "b.py": fn("two", "d")})
    assert not any(line.startswith("R") for line in git(repo, "diff", "--cached", "--name-status", "-M", "HEAD").splitlines())
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and CLOSES.search(cycles(found)[0]["message"]) and code == 1, found
    assert CANNOT not in str(found)


# ---------- limit 5: a file unread on the new side ----------

@both
def test_open_n293_a_new_cycle_through_an_unread_file_that_did_not_change_has_no_word(tmp_path, monkeypatch, capsys, road):
    """OPEN, NOT RIGHT: N-293. u.py, unread before and after, imports a.py; the import of u.py that a.py gains is new"""
    repo = project(tmp_path, {"u.py": fn("three", "a", broken=True), "a.py": fn("one")}, change={"a.py": fn("one", "u")})
    code, out = judged(monkeypatch, capsys, repo, road)
    assert no_word(out) and code == 0, out


@both
def test_a_changed_file_that_is_unread_on_the_new_side_has_the_finding_it_had(tmp_path, monkeypatch, capsys, road):
    """The step did not run for it (the designer's F1 (a) of 2026-12-26), and nothing is said of its old content"""
    repo = project(tmp_path, {"a.py": fn("one", "b", broken=True), "b.py": B},
                   change={"a.py": fn("one", "b", broken=True, more="# a comment\n")})
    code, out = judged(monkeypatch, capsys, repo, road)
    assert "did not run for a.py: the scan cannot read this content" in out and code == 1, out
    assert CANNOT not in out and not CLOSES.search(out), out


# ---------- limit 6: an old side that is wrong although no file on it has a parse_error ----------

def test_open_n455_a_repaired_package_json_reads_as_closing_an_old_cycle(tmp_path, monkeypatch, capsys):
    """OPEN, NOT RIGHT: N-455. The packages imported each other by name before; the old manifest could not be read. Due:
    no word that the change closed the cycle"""
    whole = ('{\n  "name": "toy",\n  "private": true,\n  "version": "1.1.0",\n  "workspaces": ["packages/*"]\n}\n')
    marked = whole.replace('  "version": "1.1.0",\n', '<<<<<<< HEAD\n  "version": "1.0.1",\n=======\n  "version": "1.1.0",\n'
                                                      '>>>>>>> other\n')
    files = {"package.json": marked}
    for name, other in (("a", "b"), ("b", "a")):
        files[f"packages/{name}/package.json"] = f'{{"name": "@toy/{name}", "main": "index.js"}}\n'
        files[f"packages/{name}/index.js"] = f"import {{ {other} }} from '@toy/{other}';\nexport const {name} = 1;\n"
    repo = project(tmp_path, files, change={"package.json": whole}, language="javascript")
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1, found
    assert all(f"packages/{name}/index.js" in cycles(found)[0]["message"] for name in "ab")


LITERAL = {"src/a.js": "export const one = 1;\nexport const words = `some words;\nimport './b.js';\n",
           "src/b.js": "import './a.js';\nexport const two = 2;\n"}
CLOSED = LITERAL["src/a.js"].replace("some words;", "some words`;")


def test_open_n456_a_literal_that_is_closed_reads_as_closing_an_old_cycle(tmp_path, monkeypatch, capsys):
    """OPEN, NOT RIGHT: N-456. The import below the literal was there before, and the scan had lost it. Due: no word that
    the change closed the cycle"""
    repo = project(tmp_path, LITERAL, change={"src/a.js": CLOSED}, language="javascript")
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1, found
    assert all(name in cycles(found)[0]["message"] for name in LITERAL)


def test_open_n456_so_it_does_before_a_write(tmp_path):
    """OPEN, NOT RIGHT: N-456. Due: the repair is written"""
    found = offer(project(tmp_path, LITERAL, language="javascript"), "check_new_code", "src/a.js", CLOSED)
    assert not passes("check_new_code", found) and len(cycles(found)) == 1, found


@pytest.fixture
def a_link(tmp_path):
    """a.py a symbolic link to lib/impl.py, which imports b; b.py imports a; the change makes a.py a file with that text"""
    repo = project(tmp_path, {"lib/impl.py": A, "b.py": B})
    try:
        os.symlink("lib/impl.py", repo / "a.py")
    except OSError:
        pytest.skip("no symbolic link can be made here")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "the link")
    (repo / "a.py").unlink()
    put(repo, {"a.py": A})
    git(repo, "add", "-A")
    return repo


@both
def test_open_n457_a_link_that_becomes_a_file_reads_as_closing_an_old_cycle(a_link, monkeypatch, capsys, road):
    """OPEN, NOT RIGHT: N-457. The scan of HEAD holds the cycle; the old side of the comparison holds no a.py. Due: exit 0"""
    code, out = judged(monkeypatch, capsys, a_link, road)
    assert CLOSES.search(out) and "a.py" in out and "b.py" in out and code == 1, out


def test_open_n458_the_two_commands_disagree_on_it(a_link, monkeypatch, capsys):
    """OPEN, NOT RIGHT: N-458. With a changed .gitignore as well, pre-commit --staged refuses and check --base passes; the
    exit 0 of check . --base HEAD is the RIGHT answer, and it is due of both"""
    put(a_link, {".gitignore": ".headrace/cache/\n*.log\n"})
    git(a_link, "add", "-A")
    code, out = judged(monkeypatch, capsys, a_link, STAGED)
    assert "a.py" in out and "b.py" in out and code == 1, out
    code, out = judged(monkeypatch, capsys, a_link, BASE)
    assert no_word(out) and code == 0, out


OURS, THEIRS = "import { two } from './b.js';\n", "import { three } from './c.js';\n"
BODY = "export const one = 1;\n"
CONFLICT = {"src/a.js": f"<<<<<<< HEAD\n{OURS}=======\n{THEIRS}>>>>>>> other\n{BODY}",
            "src/b.js": "import { one } from './a.js';\nexport const two = 2;\n",
            "src/c.js": "import { one } from './a.js';\nexport const three = 3;\n"}


@both
def test_a_resolved_conflict_that_closes_a_new_cycle_at_a_commit(tmp_path, monkeypatch, capsys, road):
    """Ledger row N-459: both sides of the conflict count as old, so a cycle that no whole commit held would pass with no word. At
    pre-commit it has a line; at check --base it is refused as undetermined (the designer's letter of 2026-12-28, section 3). The
    whole of it: tests/test_conflict_in_the_base.py; before a write: tests/test_old_side_conflict_write.py"""
    whole = {**CONFLICT, "src/a.js": OURS + BODY}
    repo = project(tmp_path, whole, CONFLICT, change={"src/a.js": THEIRS + BODY}, language="javascript")
    code, out = judged(monkeypatch, capsys, repo, road)
    [told] = [line for line in out.splitlines() if CANNOT in line]
    assert not CLOSES.search(out) and "src/a.js, src/c.js" in told and "what src/a.js held before " in told, out
    assert told.endswith(COUNTED) is (road == STAGED) and code == int(road == BASE), out


# ---------- a neighbour in the graph of the layers: what a Python package gives (ledger row N-490) ----------

PACKAGE_LAYERS = """dependency_cycles:
  layers: true
layers:
  - name: one
    pattern: 'one/**'
  - name: two
    pattern: 'pkg/m*.py'
"""


def _package(tmp_path, old, new, more):
    """one/x.py is "from pkg import mx", and there is no pkg/mx.py: where pkg/__init__.py gives mx, the import has the layer
    of that file (none), else that of the path pkg/mx.py (two). pkg/m1.py, of the layer two, uses the layer one"""
    head = {"one/__init__.py": "", "one/e.py": fn("five"), "one/x.py": "from pkg import mx\n", "one/y.py": fn("nine"),
            "pkg/m1.py": "from one import e\n", "pkg/__init__.py": old}
    return project(tmp_path, head, change={"pkg/__init__.py": new, **more}, rules=PACKAGE_LAYERS)


GIVES, GIVES_NOT, USES_TWO = "mx = 1\n", "other = 1\n", {"one/y.py": "from pkg import m1\n"}


@both
def test_open_n490_a_package_that_stops_giving_a_name_closes_a_cycle_of_layers_with_no_word(tmp_path, monkeypatch, capsys, road):
    """OPEN, NOT RIGHT: N-490. The names that pkg/__init__.py gives are read from its content of now for the old side too,
    so the new dependency one -> two looks old. Every old file can be read. Due: the cycle is found"""
    code, out = judged(monkeypatch, capsys, _package(tmp_path, GIVES, GIVES_NOT, {}), road)
    assert no_word(out) and code == 0, out


@both
@pytest.mark.parametrize("old", [GIVES_NOT, "def p(:\n    return 1\n"], ids=["read", "unread"])
def test_open_n490_one_that_comes_to_give_it_makes_an_old_cycle_of_layers_look_new(tmp_path, monkeypatch, capsys, old, road):
    """OPEN, NOT RIGHT: N-490. one -> two was there before, through one/x.py. Due: no word where pkg/__init__.py was read, and
    that it cannot be determined where it was not"""
    code, out = judged(monkeypatch, capsys, _package(tmp_path, old, GIVES, USES_TWO), road)
    assert CLOSES.search(out) and "one" in out and "two" in out and code == 1 and CANNOT not in out, out


def test_the_cycle_of_layers_is_old_where_the_package_keeps_its_names(tmp_path, monkeypatch, capsys):
    """The control of the test above"""
    code, out = judged(monkeypatch, capsys, _package(tmp_path, GIVES_NOT, GIVES_NOT + "# a comment\n", USES_TWO), STAGED)
    assert no_word(out) and code == 0, out


# ---------- a neighbour in the graph of the layers: the C++ files that the index reads from the disk of now (ledger row N-491) ----------

CPP_LAYERS = """dependency_cycles:
  layers: true
layers:
  - name: one
    pattern: 'one/**'
  - name: two
    pattern: 'two/**'
"""
CMAKE_LISTS = "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"
# name -> (language, rules, HEAD, the header that the commit adds beside an import elsewhere, that import)
OF_NOW = {
    "a scope": ("cpp", "scope: ['one/**', 'two/z.hpp']\n", {
        "CMakeLists.txt": CMAKE_LISTS, "one/x.hpp": '#include "util.hpp"\n', "one/w.hpp": "struct W {};\n", "one/k.hpp": "struct K {};\n",
        "two/z.hpp": '#include "w.hpp"\n'}, "two/util.hpp", {"one/k.hpp": '#include "w.hpp"\n'}),
    "the .h rule": ("[python, cpp]", "", {
        "one/CMakeLists.txt": CMAKE_LISTS, "one/x.cpp": '#include "util.h"\n', "one/w.hpp": "struct W {};\n", "one/k.hpp": "struct K {};\n",
        "one/__init__.py": "", "one/m.py": "X = 1\n", "two/__init__.py": "", "two/p.py": "from one import m\n"},
        "two/util.h", {"one/k.hpp": '#include "w.hpp"\n'}),
}


@pytest.mark.parametrize("case", OF_NOW)
def test_open_n491_a_header_that_the_scan_does_not_list_closes_a_cycle_of_layers_with_no_word(tmp_path, monkeypatch, capsys, case):
    """OPEN, NOT RIGHT: N-491. The index that gives an include its layer reads the headers outside a scope, and the list of
    those that the .h rule left out, from the disk of now for the old side too; so the dependency one -> two, which the header
    that the commit adds makes, looks old. No old file is unread. Due: the cycle is found"""
    language, rules, head, header, elsewhere = OF_NOW[case]
    repo = project(tmp_path, head, change={header: "struct U {};\n", **elsewhere}, language=language, rules=rules + CPP_LAYERS)
    code, out = judged(monkeypatch, capsys, repo, STAGED)
    assert no_word(out) and code == 0, out


@pytest.mark.parametrize("case", OF_NOW)
def test_the_cycle_of_layers_is_new_where_each_side_is_scanned_by_itself(tmp_path, case):
    """The control of the test above"""
    from headrace import Headrace
    language, rules, head, header, elsewhere = OF_NOW[case]
    held = []
    for number, files in enumerate((head, {**head, header: "struct U {};\n", **elsewhere})):
        guard = Headrace(str(project(tmp_path, files, language=language, rules=rules + CPP_LAYERS, name=f"side-{number}")))
        held.append(set(guard._checker.dep_checker.layer_edges(guard.project_map)))
    assert held == [{("two", "one")}, {("one", "two"), ("two", "one")}]
