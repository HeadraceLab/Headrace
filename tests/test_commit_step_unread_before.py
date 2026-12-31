"""A changed file whose content on the BASE side the scan cannot read, for example a commit that repairs it (cell U8 of the
line "a git that cannot answer"). The base side then has no import of the file, so a circle that went through it before
looks new. In Python, JavaScript/TypeScript, Go, C++ and R the answer is that it cannot be determined, an error with the way
out (ledger row N-439; test_old_side_unread_commit.py holds the rule). In the five other families the finding says "closes a
circular dependency" at the level of a circle that was found, true or not: pins of an answer that is OPEN, not of one that
is right (N-476; CONFIG.md, section 16, says so)."""
import pytest

from cycle_commits import cycle_lines, git, git_env  # noqa: F401  (git_env: a fixture)
from cycle_projects import FAMILIES, path, project, source, write
from headrace.core_cycles import DEFAULT_SEVERITY, FAMILY_SEVERITY
from old_side_unread import CANNOT, is_undetermined, refused
from test_commit_step_not_run import _mixed
from unread_changed_files import (READ, ROADS, UNREAD, answer, closing, cycle_findings, exempt, on, python,
                                  the_scan_refuses_the_mark)  # noqa: F401  (a fixture)

pytestmark = pytest.mark.usefixtures("the_scan_refuses_the_mark")
roads = pytest.mark.parametrize("road", ROADS)
ALPHA, BETA = path("python", "alpha"), path("python", "beta")


CLOSES = "the changes since HEAD close a circular dependency"
FIVE = ("csharp", "swift", "jvm", "rust", "php")


def _cannot_be_determined(outcome, unread, *files):
    """The one finding with the true sentence, and no word that the step did not run"""
    refused(outcome, unread, *files)
    assert "did not run" not in outcome[1], outcome[1]


def _mended(tmp_path, rules=""):
    """alpha and beta depend on each other in HEAD, where the scan cannot read alpha; the change mends alpha"""
    return python(tmp_path, {ALPHA: source("python", "alpha", ["beta"], extra=UNREAD), **closing("beta", "alpha")},
                  closing("alpha", "beta"), rules)


@roads
def test_a_commit_that_mends_a_file_of_an_old_circle_cannot_be_determined(tmp_path, git_env,  # noqa: F811
                                                                          monkeypatch, capsys, road):
    _cannot_be_determined(on(road, monkeypatch, capsys, _mended(tmp_path)), ALPHA, ALPHA, BETA)


def test_so_does_one_that_deletes_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """alpha -> beta -> gamma -> alpha in HEAD, gamma unread there; the commit deletes gamma and makes beta use alpha"""
    gamma = path("python", "gamma")
    repo = python(tmp_path, {**closing("alpha", "beta"), **closing("beta", "gamma"),
                             gamma: source("python", "gamma", ["alpha"], extra=UNREAD)}, closing("beta", "alpha"))
    (repo / gamma).unlink()
    _cannot_be_determined(on("staged", monkeypatch, capsys, repo), gamma, ALPHA, BETA)


@pytest.mark.parametrize("family", FAMILIES)
def test_it_is_an_error_and_in_five_families_has_their_level(tmp_path, git_env, monkeypatch, capsys, family):  # noqa: F811
    """OPEN, NOT RIGHT in the five: N-476. The circle is old there too, and the words are untrue"""
    comment = "#" if family in ("python", "r") else "//"
    repo = project(tmp_path / "repo", family, {"alpha": ["beta"], "beta": ["alpha"]})
    alpha = path(family, "alpha")
    write(repo, {alpha: source(family, "alpha", ["beta"], extra=f"{comment} REFUSED\n")})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    write(repo, {alpha: source(family, "alpha", ["beta"])})
    code, found = answer(monkeypatch, capsys, repo)
    said = cycle_findings(found)
    level = FAMILY_SEVERITY.get(family, DEFAULT_SEVERITY) if family in FIVE else "error"
    assert [(file, each) for file, each, _ in said] == [(alpha, level)] and code == (1 if level == "error" else 0), said
    if family in FIVE:
        assert said[0][2].startswith(CLOSES) and CANNOT not in said[0][2]
    else:
        is_undetermined(said[0][2], alpha, alpha, path(family, "beta"))


@roads
def test_without_a_new_group_there_is_no_word(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """The new side was read whole"""
    repo = python(tmp_path, {ALPHA: UNREAD, **closing("beta")}, closing("alpha", "beta"))
    code, out = on(road, monkeypatch, capsys, repo)
    assert "did not run" not in out and cycle_lines(out) == [] and code == 0, out


def test_a_new_circle_beside_such_a_file_is_found_as_ever(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {**closing("alpha"), **closing("beta", "alpha"), "z.py": UNREAD},
                  {**closing("alpha", "beta"), "z.py": READ})
    code, out = on("staged", monkeypatch, capsys, repo)
    assert len(cycle_lines(out)) == 1 and "did not run" not in out and code == 1, out


def test_it_is_placed_as_the_finding_of_the_group(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """alpha cannot take it, beta changed too and can; with beta exempt as well there is a line and its record"""
    repo = _mended(tmp_path, exempt(ALPHA))
    write(repo, {BETA: source("python", "beta", ["alpha"], extra="X = 1\n")})
    code, found = answer(monkeypatch, capsys, repo)
    assert [each[:2] for each in cycle_findings(found)] == [(BETA, "error")] and code == 1
    is_undetermined(cycle_findings(found)[0][2], ALPHA, ALPHA, BETA)
    write(repo, {".headrace/rules.yaml": "language: python\n" + exempt(ALPHA, BETA)})
    code, found = answer(monkeypatch, capsys, repo)
    assert cycle_findings(found) == [] and code == 0
    said = {record["note"] for record in found["skips"] if CANNOT in record["note"]}
    assert len(said) == 1, found["skips"]
    is_undetermined(said.pop(), ALPHA, ALPHA, BETA, way_out="")


def test_a_renamed_file_is_read_under_its_old_name(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    text = source("python", "gamma", ["beta"], extra="".join(f"LINE_{n} = {n}\n" for n in range(30)))
    repo = python(tmp_path, {ALPHA: text + UNREAD, **closing("beta", "alpha")}, {})
    (repo / ALPHA).unlink()
    gamma = path("python", "gamma")
    write(repo, {gamma: text, **closing("beta", "gamma")})
    code, out = on("staged", monkeypatch, capsys, repo)
    assert git(repo, "diff", "--cached", "--name-status", "-M", "HEAD").count("R") == 1
    _cannot_be_determined((code, out), ALPHA, gamma, BETA)


@roads
def test_so_is_a_base_read_from_an_extraction(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    one, two = "import './b.js';\n", "import './a.js';\n"
    repo = _mixed(tmp_path / "repo", ("javascript",), {"src/a.js": one + "// REFUSED\n", "src/b.js": two,
                                                       "tsconfig.json": "{}\n"},
                  {"src/a.js": one, "tsconfig.json": '{"compilerOptions": {}}\n'})
    _cannot_be_determined(on(road, monkeypatch, capsys, repo), "src/a.js", "src/a.js", "src/b.js")


LAYERS = """dependency_cycles:
  layers: true
layers:
  - name: one
    pattern: 'one/**'
  - name: two
    pattern: 'two/**'
"""


def test_a_circle_of_layers_has_the_same_answer(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """one/a.py uses two/b.py, and two/c.py uses one/d.py: a circle of the layers and none of the files"""
    files = {"one/__init__.py": "", "two/__init__.py": "", "one/d.py": READ, "two/b.py": READ,
             "two/c.py": "from one import d\n"}
    repo = python(tmp_path, {**files, "one/a.py": "from two import b\n" + UNREAD}, {"one/a.py": "from two import b\n"},
                  LAYERS)
    code, found = answer(monkeypatch, capsys, repo)
    said = cycle_findings(found)
    assert [(file, level) for file, level, _ in said] == [("one/a.py", "error")] and code == 1, said
    is_undetermined(said[0][2], "one/a.py", "one", "two")


def test_unread_on_both_sides_is_the_finding_of_the_new_side_alone(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {ALPHA: source("python", "alpha", ["beta"], extra=UNREAD), **closing("beta", "alpha")},
                  {ALPHA: source("python", "alpha", ["beta"], extra=UNREAD + "X = 1\n")})
    found = answer(monkeypatch, capsys, repo)[1]
    assert len(cycle_findings(found)) == 1 and "cannot read this content" in cycle_findings(found)[0][2]
