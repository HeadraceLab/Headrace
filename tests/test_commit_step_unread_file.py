"""A CHANGED file whose new content the scan cannot read, at the commit-time dependency_cycle step (ledger row N-286; the
designer's F1 (a) of 2026-12-26): the scan holds no import of it, so a circle it closes was not found and the commit passed
with no word. "The `error` stands on the unread file, and where that one cannot take it, on another changed file that can";
a line and a record at exit 0 "when no changed file can take it". The other files are compared all the same."""
import json
import os

import pytest

from headrace.scanning import ProjectScanning

from cycle_commits import cycle_lines, git, git_env, run  # noqa: F401  (git_env: a fixture)
from cycle_projects import FAMILIES, path, project, source, write
from test_commit_step_not_run import _linked_and_committed, _mixed, needs_links
from unread_changed_files import (BASE_AGAIN, COMMIT, COMMIT_AGAIN, READ, ROADS, SINCE, THEIR, THIS, TRANSIENT,
                                  UNREAD, UNREAD_LATER, answer, closing, cycle_findings, entries, exempt, ignored, on,
                                  python, said, step_records, the_scan_refuses_the_mark)  # noqa: F401  (a fixture)

pytestmark = pytest.mark.usefixtures("the_scan_refuses_the_mark")
roads = pytest.mark.parametrize("road", ROADS)
ALPHA, BETA = path("python", "alpha"), path("python", "beta")


def _refused_on(outcome, road, file, files=None, reason=THIS, count=1):
    """One finding that names files, an error on file, and its line; exit 1"""
    code, out = outcome
    line, message = said(road, files or file, reason)
    assert out.count(message) == 1 and f"Skipped: {line}\n" in out, out
    assert cycle_lines(out) == [] and code == 1, out
    if road != "base":
        assert f"{file}: {count} error" in out, out


def _passes_with_the_line(outcome, road, files, reason=THIS):
    code, out = outcome
    line, message = said(road, files, reason)
    assert out.count(f"Skipped: {line}\n") == 1 and message not in out and code == 0, out


# ---------- U1: the file can take the finding, and its own check passes ----------

@roads
def test_an_unread_changed_file_is_refused(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """The measured input: alpha closes a circle with beta, and the scan cannot read alpha"""
    repo = python(tmp_path, {**closing("alpha"), **closing("beta", "alpha")},
                  {ALPHA: source("python", "alpha", ["beta"], extra=UNREAD)})
    _refused_on(on(road, monkeypatch, capsys, repo), road, ALPHA)


@roads
def test_its_readable_twin_that_closes_nothing_is_silent(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    repo = python(tmp_path, {"a.py": READ, "b.py": READ}, {"a.py": "X = 2\n"})
    code, out = on(road, monkeypatch, capsys, repo)
    assert "did not run" not in out and code == 0, out


@pytest.mark.parametrize("family", FAMILIES)
def test_it_is_an_error_in_every_family(tmp_path, git_env, monkeypatch, capsys, family):  # noqa: F811
    """Whatever the level of a cycle that is found: five families have a warning"""
    comment = "#" if family in ("python", "r") else "//"
    repo = project(tmp_path / "repo", family, {"alpha": [], "beta": []}, "dependency_cycles:\n  severity: warning\n")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    write(repo, {path(family, "alpha"): source(family, "alpha", ["beta"], extra=f"{comment} REFUSED\n")})
    code, found = answer(monkeypatch, capsys, repo)
    assert cycle_findings(found) == [(path(family, "alpha"), "error", said("base", path(family, "alpha"))[1])]
    assert code == 1


def test_json_and_sarif_hold_the_finding_the_line_and_the_record(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {"a.py": READ}, {"a.py": UNREAD})
    line, message = said("base", "a.py")
    code, found = answer(monkeypatch, capsys, repo)
    assert cycle_findings(found) == [("a.py", "error", message)] and code == 1
    record = {"cause": "step_not_run", "rule": "commit-time cycle step", "words": line, "consequence": "",
              "checks": ["dependency_cycle"], "file": "", "source": "", "covers": "", "at": None, "limit": None,
              "measure": None, "note": line, "files": ["a.py"]}
    for entry in (found, entries(found)["a.py"]):
        assert entry["skipped_checks"].count(line) == 1
        assert [each for each in entry["skips"] if each["cause"] == "step_not_run"] == [record]
    log = json.loads(run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "sarif")[1])["runs"][0]
    assert [item["message"]["text"].count(message) for item in log["results"]
            if item["ruleId"] == "dependency_cycle"] == [1]
    said_there = [item for item in log["invocations"][0]["toolExecutionNotifications"] if item["message"]["text"] == line]
    assert len(said_there) == 1 and said_there[0]["properties"]["cause"] == "step_not_run"


@roads
def test_the_other_files_are_compared_and_their_circle_is_found(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    repo = python(tmp_path, {**closing("alpha"), **closing("beta", "alpha"), "z.py": READ},
                  {**closing("alpha", "beta"), "z.py": UNREAD})
    code, out = on(road, monkeypatch, capsys, repo)
    assert len(cycle_lines(out)) == 1 and out.count(said(road, "z.py")[1]) == 1 and code == 1, out


def test_a_step_that_did_not_run_at_all_says_that_alone(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    from test_commit_step_not_run import _break_git, _revision_diff
    repo = python(tmp_path, {"a.py": READ}, {"a.py": UNREAD})
    _break_git(monkeypatch, _revision_diff)
    code, out = on("staged", monkeypatch, capsys, repo)
    assert "did not run: git failed" in out and COMMIT not in out and code == 1, out


# ---------- U2: its own check refuses it already ----------

@roads
def test_a_file_its_own_check_refuses_has_both_errors(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """His sentence has no exception: the second says that the circles through the file were not judged. No stand-in: a
    syntax error stays one"""
    repo = python(tmp_path, {"a.py": READ}, {"a.py": "def f(:\n"})
    code, out = on(road, monkeypatch, capsys, repo)
    assert out.count("did not run for a.py: the scan cannot read this content (SyntaxError: ") == 2, out  # and its line
    assert code == 1 and ("a.py: 2 errors" in out or road == "base"), out


# ---------- U3: it cannot take the finding, another changed file can ----------

CANNOT = {"exempt from this check": exempt("lib/**"), "exempt from every check": exempt("lib/**", checks=False),
          "left out by ignore_patterns": ignored("lib/**")}
cannot = pytest.mark.parametrize("rules", CANNOT.values(), ids=list(CANNOT))


@roads
@cannot
def test_another_changed_file_takes_it_and_names_the_unread_one(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                road, rules):
    """The first in path order of the changed files: aa.py did not change"""
    repo = python(tmp_path, {"aa.py": READ, "app/a.py": READ, "app/b.py": READ, "lib/two.py": READ},
                  {"app/a.py": "X = 2\n", "app/b.py": "X = 2\n", "lib/two.py": UNREAD}, rules)
    _refused_on(on(road, monkeypatch, capsys, repo), road, "app/a.py", "lib/two.py")
    if road == "base":
        found = answer(monkeypatch, capsys, repo)[1]
        assert [(file, level) for file, level, _ in cycle_findings(found)] == [("app/a.py", "error")]


def test_the_changed_files_are_those_of_the_comparison(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """app/a.py is staged and lib/two.py is not, so pre-commit without --staged checks lib/two.py alone; both differ from
    HEAD, and app/a.py takes the finding"""
    repo = python(tmp_path, {"app/a.py": READ, "lib/two.py": READ}, {"app/a.py": "X = 2\n"}, exempt("lib/**"))
    git(repo, "add", "-A")
    write(repo, {"lib/two.py": UNREAD})
    _refused_on(run(monkeypatch, capsys, repo, "pre-commit"), "tree", "app/a.py", "lib/two.py")


# ---------- U4: no changed file can take it ----------

@roads
@cannot
def test_alone_it_passes_with_the_line_and_the_record(tmp_path, git_env, monkeypatch, capsys, road, rules):  # noqa: F811
    """Never a scanned file that did not change: app/a.py could take it"""
    repo = python(tmp_path, {"app/a.py": READ, "lib/two.py": READ}, {"lib/two.py": UNREAD}, rules)
    _passes_with_the_line(on(road, monkeypatch, capsys, repo), road, "lib/two.py")
    if road == "base":
        found = answer(monkeypatch, capsys, repo)[1]
        assert cycle_findings(found) == [] and step_records(entries(found)["lib/two.py"]) == [("lib/two.py",)]


# ---------- U5: several ----------

def test_each_unread_file_has_its_own_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {"a.py": READ, "b.py": READ}, {"a.py": UNREAD, "b.py": UNREAD})
    code, found = answer(monkeypatch, capsys, repo)
    assert cycle_findings(found) == [(file, "error", said("base", file)[1]) for file in ("a.py", "b.py")] and code == 1
    assert {file: step_records(entry) for file, entry in entries(found).items()} == {"a.py": [("a.py",)],
                                                                                   "b.py": [("b.py",)]}


def test_several_on_one_other_file_are_one_finding_that_names_the_first(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                        capsys):
    names = [f"lib/m{number}.py" for number in range(7)]
    repo = python(tmp_path, {"app/a.py": READ, **{name: READ for name in names}},
                  {"app/a.py": "X = 2\n", **{name: UNREAD for name in names}}, exempt("lib/**"))
    line = SINCE + "lib/m0.py, lib/m1.py, lib/m2.py, and 4 more: " + THEIR
    code, found = answer(monkeypatch, capsys, repo)
    assert cycle_findings(found) == [("app/a.py", "error", line + "; mend the files and run the check again")]
    assert code == 1
    records = {file: step_records(entry) for file, entry in entries(found).items()}
    assert records == {"app/a.py": [tuple(names)], **{name: [(name,)] for name in names}}


# ---------- U6: the path checked ----------

def test_the_finding_stands_under_the_path_checked(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """lib/x.py can take it and is not under app: main drops a finding placed outside the path"""
    repo = python(tmp_path, {"app/a.py": READ, "app/b.py": READ, "lib/x.py": READ},
                  {"app/b.py": "X = 2\n", "lib/x.py": UNREAD})
    for target in ("app", "app/b.py"):
        code, found = answer(monkeypatch, capsys, repo, target)
        assert cycle_findings(found) == [("app/b.py", "error", said("base", "lib/x.py")[1])] and code == 1, target
        assert step_records(found) == [("lib/x.py",)]


# ---------- U7: both sides unread alike ----------

@roads
def test_a_file_unread_before_and_after_is_refused(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """The two entries are equal but for the bytes, so the two graphs are equal: it is asked before that"""
    repo = python(tmp_path, {"a.py": UNREAD}, {"a.py": UNREAD_LATER})
    _refused_on(on(road, monkeypatch, capsys, repo), road, "a.py")


@roads
def test_so_is_one_whose_side_is_read_from_an_extraction(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    repo = _mixed(tmp_path / "repo", ("javascript",), {"src/a.js": "// REFUSED\n", "tsconfig.json": "{}\n"},
                  {"src/a.js": "// REFUSED again\n", "tsconfig.json": '{"compilerOptions": {}}\n'})
    _refused_on(on(road, monkeypatch, capsys, repo), road, "src/a.js")


# ---------- U9: an unread file that nobody changed, an open row (N-293) ----------

@roads
def test_an_unread_file_that_did_not_change_is_not_said(tmp_path, git_env, monkeypatch, capsys, road):  # noqa: F811
    """A pin of what stays open, not of what is right: beta closes a circle through it, and that is not found"""
    repo = python(tmp_path, {ALPHA: source("python", "alpha", ["beta"], extra=UNREAD), **closing("beta")},
                  closing("beta", "alpha"))
    code, out = on(road, monkeypatch, capsys, repo)
    assert "did not run for" not in out and cycle_lines(out) == [] and code == 0, out


# ---------- U10: a changed link ----------

def _linked(tmp_path, rules):
    repo = write(tmp_path / "repo", {".headrace/rules.yaml": "language: python\n" + rules, "lib/one.py": READ,
                                     "lib/two.py": UNREAD})
    _linked_and_committed(repo, "app/x.py", "../lib/one.py", "../lib/two.py")
    return repo


@needs_links
@cannot
def test_a_changed_link_to_an_unread_file_takes_it_on_its_own_path(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                   rules):
    """The exemption of the target "does not say the judge may vanish with a pass" (the designer, 2026-12-24)"""
    repo = _linked(tmp_path, rules)
    for road in ROADS:
        _refused_on(on(road, monkeypatch, capsys, repo), road, "app/x.py")
    for target in (".", "app", "app/x.py"):
        code, found = answer(monkeypatch, capsys, repo, target)
        assert cycle_findings(found) == [("app/x.py", "error", said("base", "app/x.py")[1])] and code == 1, target
        assert step_records(found) == [("app/x.py",)], target


@needs_links
def test_so_does_a_link_to_a_file_that_is_exempt_from_nothing(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = _linked(tmp_path, "")
    for target in (".", "app/x.py"):
        code, found = answer(monkeypatch, capsys, repo, target)
        assert cycle_findings(found) == [("app/x.py", "error", said("base", "app/x.py")[1])] and code == 1, target
        assert step_records(found) == [("app/x.py",)], target


# ---------- L7: the way out ----------

def test_a_reading_that_can_pass_the_next_time_is_only_run_again(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {"a.py": READ}, {"a.py": TRANSIENT})
    line = "a.py: the scan cannot read this content (_Passing: refused by the test)"
    code, out = on("staged", monkeypatch, capsys, repo)
    assert COMMIT + line + COMMIT_AGAIN in out and "mend the file" not in out and code == 1, out
    code, found = answer(monkeypatch, capsys, repo)
    assert [message for _, _, message in cycle_findings(found)] == [SINCE + line + BASE_AGAIN]


@pytest.mark.parametrize("content", [UNREAD, TRANSIENT], ids=["lasting", "can pass"])
def test_the_suggestion_is_true_of_an_unread_file(tmp_path, git_env, monkeypatch, capsys, content):  # noqa: F811
    """ "a call of git can fail once" is not: git answered"""
    repo = python(tmp_path, {"a.py": READ}, {"a.py": content})
    found = answer(monkeypatch, capsys, repo)[1]
    suggestion = next(v["suggestion"] for v in found["violations"] if v["type"] == "dependency_cycle")
    assert "dependency_cycles.commits: false" in suggestion and "git" not in suggestion
    assert suggestion.startswith("run it again") is (content == TRANSIENT)


# ---------- L15: untracked files ----------

def test_an_untracked_file_counts_beside_another_change(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """pre-commit by hand compares the working tree; --staged and the hook never see the file"""
    repo = python(tmp_path, {"a.py": READ}, {"scratch.py": UNREAD})
    code, out = run(monkeypatch, capsys, repo, "pre-commit")
    assert "no files to check" in out and code == 0
    write(repo, {"a.py": "X = 2\n"})
    _refused_on(run(monkeypatch, capsys, repo, "pre-commit"), "tree", "scratch.py")
    code, found = answer(monkeypatch, capsys, repo)
    assert [file for file, _, _ in cycle_findings(found)] == ["scratch.py"] and code == 1
    git(repo, "add", "a.py")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert "did not run" not in out and code == 0, out


# ---------- what is asked, and of which files ----------

@pytest.mark.parametrize("switch", ["commits: false", "enabled: false"])
def test_with_the_step_off_nothing_is_asked(tmp_path, git_env, monkeypatch, capsys, switch):  # noqa: F811
    repo = python(tmp_path, {"a.py": READ}, {"a.py": UNREAD}, f"dependency_cycles:\n  {switch}\n")
    for road in ROADS:
        code, out = on(road, monkeypatch, capsys, repo)
        assert "did not run" not in out and code == 0, out


def test_nor_of_a_file_whose_family_has_it_off(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The project said that its commits are not judged for that family, so no judge is missing"""
    java = "package a;\n\npublic class A {{}}\n// {}\n"
    repo = _mixed(tmp_path / "repo", ("java", "python"), {"a/A.java": java.format("one"), "b.py": READ},
                  {"a/A.java": java.format("REFUSED"), "b.py": "X = 2\n"},
                  "languages:\n  jvm:\n    dependency_cycles:\n      commits: false\n")
    for road in ROADS:
        code, out = on(road, monkeypatch, capsys, repo)
        assert "did not run" not in out and code == 0, out


@needs_links
def test_a_link_that_leaves_the_project_is_not_unread(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """Nothing is read of it, by a rule of the project and not by a failure"""
    write(tmp_path, {"outside.py": UNREAD})
    repo = python(tmp_path, {"a.py": READ}, {})
    os.symlink(tmp_path / "outside.py", repo / "b.py")
    code, out = on("base", monkeypatch, capsys, repo)
    assert "did not run for" not in out and code == 0, out


def test_a_deleted_or_a_renamed_file(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """A file that is gone has no new content; one under a new name has, whatever its text"""
    repo = python(tmp_path, {"a.py": UNREAD, "b.py": READ}, {"b.py": "X = 2\n"})
    (repo / "a.py").unlink()
    code, out = on("staged", monkeypatch, capsys, repo)
    assert "did not run" not in out and code == 0, out
    write(repo, {"c.py": UNREAD})
    _refused_on(on("staged", monkeypatch, capsys, repo), "staged", "c.py")


def test_one_line_of_the_log_says_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    from headrace import cli_cycles
    repo = python(tmp_path, {"a.py": READ}, {"a.py": UNREAD})
    logged = []
    monkeypatch.setattr(cli_cycles, "write_log", lambda text, level="info": logged.append((text, level)))
    answer(monkeypatch, capsys, repo)
    assert logged == [(said("base", "a.py")[0], "warning")]


def test_with_a_baseline_in_use_the_finding_is_new(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    repo = python(tmp_path, {"a.py": READ}, {})
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "baseline")
    write(repo, {"a.py": UNREAD})
    found = answer(monkeypatch, capsys, repo)[1]
    assert [v["baseline"] for v in found["violations"] if v["type"] == "dependency_cycle"] == ["new"]


def test_the_scan_is_asked_for_no_entry_again(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The question reads the entries the comparison holds: two contents of git parsed at a staged commit, as without it"""
    repo = python(tmp_path, {"a.py": READ}, {"a.py": UNREAD})
    parsed, original = [], ProjectScanning.parsed
    monkeypatch.setattr(ProjectScanning, "parsed", lambda self, rel, data: parsed.append(rel) or original(self, rel, data))
    on("staged", monkeypatch, capsys, repo)
    assert parsed == ["a.py"]


def test_explain_violation_tells_of_an_unread_file():
    from headrace.core_findings_texts import EXPLANATIONS
    assert "a changed file the scan cannot read" in EXPLANATIONS["dependency_cycle"]["description"]
