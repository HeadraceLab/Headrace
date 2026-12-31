"""The commit-time dependency_cycle finding (design-cycle-followups.md, part 1, and the lead's rulings): pre-commit
(staged or not), the pre-commit hook and check --base compare the scan of a base revision (HEAD, or the revision of
--base) with the scan of what is committed or checked (the index, or the working tree), and give one finding for each
group of files depending on each other in the second that no group of the first contains, on one file of the group,
at the level of that file's family; a renamed file is one file under its new path."""
import json

import pytest

from headrace.cli_commands import run_pre_commit

from cycle_commits import committed, counts, cycle_lines, entry_points, git, git_env, json_cycles, run  # noqa: F401
from cycle_projects import FAMILIES, path, source, write

ERROR_FAMILIES = ("python", "js", "go", "cpp", "r")


def _close(repo, family="python", name="alpha", deps=("beta",), extra_line=False):
    write(repo, {path(family, name): source(family, name, deps, extra="LATER = 2\n" if extra_line else "")})


@pytest.mark.parametrize("family", FAMILIES)
def test_a_commit_that_closes_the_first_cycle_gets_one_finding_at_its_family_s_level(
        tmp_path, git_env, monkeypatch, capsys, family):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", family, {"alpha": [], "beta": ["alpha"]})
    _close(repo, family)
    git(repo, "add", "-A")
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == {"staged": 1, "tree": 1, "base": 1}
    error = family in ERROR_FAMILIES
    for name, (code, out) in outputs.items():
        assert code == (1 if error else 0), (name, out)
        line = cycle_lines(out)[0]
        if name == "base":
            assert line.startswith("❌" if error else "⚠️") and "[dependency_cycle]" in line, line
        else:
            assert f"{path(family, 'alpha')}: 1 {'error' if error else 'warning'}" in out, out
        words = "the changes since HEAD close a circular dependency: " if name == "base" else \
            "this commit closes a circular dependency: "
        assert words + path(family, "alpha") + " -> " + path(family, "beta") + " -> " + path(family, "alpha") in line


def test_the_finding_carries_the_line_of_the_import_and_the_sarif_result_names_it(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    (repo / "app" / "alpha.py").write_text("import os\n\nfrom . import beta\n", encoding="utf-8")
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    found = json_cycles(out)
    assert code == 1 and len(found) == 1 and found[0]["line"] == 3 and found[0]["file"] == "app/alpha.py"
    data = json.loads(out)
    entry = next(item for item in data["files"] if item["file"] == "app/alpha.py")
    assert entry["score_points"]["dependency_cycle"] == 30
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "sarif")
    sarif = json.loads(out)["runs"][0]
    results = [item for item in sarif["results"] if item["ruleId"] == "dependency_cycle"]
    assert len(results) == 1 and results[0]["level"] == "error"
    assert sarif["tool"]["driver"]["rules"][results[0]["ruleIndex"]]["id"] == "dependency_cycle"
    assert results[0]["ruleIndex"] == 12
    assert results[0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 3
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "markdown")
    assert "dependency_cycle" in out and "the changes since HEAD close a circular dependency" in out


def test_several_files_that_only_together_close_a_cycle_get_one_finding_on_the_first_with_a_new_edge(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": [], "gamma": []})
    write(repo, {path("python", "beta"): source("python", "beta", ["gamma"]),
                 path("python", "gamma"): source("python", "gamma", ["beta"])})
    git(repo, "add", "-A")
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == {"staged": 1, "tree": 1, "base": 1}
    assert "app/beta.py -> app/gamma.py -> app/beta.py" in cycle_lines(outputs["staged"][1])[0]


def test_a_commit_inside_an_existing_group_or_one_that_removes_edges_gets_none(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha", "gamma"], "gamma": ["beta"]})
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta", "gamma"]),
                 path("python", "gamma"): source("python", "gamma", [])})
    git(repo, "add", "-A")
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_a_group_that_grows_gets_a_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"], "gamma": ["alpha"]})
    _close(repo, "python", "alpha", ["beta", "gamma"])
    git(repo, "add", "-A")
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == {"staged": 1, "tree": 1, "base": 1}
    # the cycle through the new edge, with the group it belongs to
    assert "app/alpha.py -> app/gamma.py -> app/alpha.py (one cycle of a group of 3 files" in cycle_lines(
        outputs["base"][1])[0]


def test_a_base_that_already_has_the_cycle_gives_none(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The edges change (alpha imports gamma as well), the group stays the base's"""
    repo = committed(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"], "gamma": []})
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta", "gamma"])})
    git(repo, "add", "-A")
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_the_finding_is_placed_on_the_first_changed_file_with_a_new_edge(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """alpha (changed, no new edge) sorts before delta (changed, the new edge delta -> beta)"""
    repo = committed(tmp_path / "repo", "python",
                     {"alpha": ["beta"], "beta": ["alpha", "gamma"], "gamma": ["delta"], "delta": []})
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"], extra="MORE = 2\n"),
                 path("python", "delta"): source("python", "delta", ["beta"])})
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == {"staged": 1, "tree": 1, "base": 1}
    assert "(app/delta.py:1) the changes since HEAD close a circular dependency: app/delta.py -> " in cycle_lines(
        outputs["base"][1])[0]


@pytest.mark.parametrize("family", ["python", "go", "rust"])
def test_a_rename_or_a_directory_move_of_a_group_gets_none(tmp_path, git_env, monkeypatch, capsys, family):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", family, {"alpha": ["beta"], "beta": ["alpha"], "gamma": []})
    if family == "python":
        git(repo, "mv", "app", "core")
    elif family == "go":
        git(repo, "mv", "gamma/gamma.go", "gamma/renamed.go")
        git(repo, "mv", "alpha/alpha.go", "alpha/first.go")
    else:
        git(repo, "mv", "src/gamma.rs", "src/delta.rs")
        write(repo, {"src/lib.rs": "pub mod alpha;\npub mod beta;\npub mod delta;\n"})
        git(repo, "add", "-A")
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_a_deleted_file_of_a_group_gives_none(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha", "gamma"], "gamma": ["beta"]})
    git(repo, "rm", "-q", path("python", "gamma"))
    _close(repo, "python", "beta", ["alpha"])
    git(repo, "add", "-A")
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_the_staged_version_is_judged_as_staged_and_the_working_tree_as_it_is(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    _close(repo)
    git(repo, "add", "-A")
    write(repo, {path("python", "alpha"): source("python", "alpha", [], extra="LATER = 1\n")})  # the tree drops it
    staged, tree, base = (run(monkeypatch, capsys, repo, *argv) for argv in (
        ["pre-commit", "--staged"], ["pre-commit"], ["check", ".", "--base", "HEAD"]))
    assert [len(cycle_lines(out)) for _, out in (staged, tree, base)] == [1, 0, 0]
    git(repo, "reset", "-q")  # the reverse: the working tree closes it, the index (HEAD's content) does not
    _close(repo, extra_line=True)
    write(repo, {"app/other.py": "X = 1\n"})
    git(repo, "add", "app/other.py")
    staged, tree, base = (run(monkeypatch, capsys, repo, *argv) for argv in (
        ["pre-commit", "--staged"], ["pre-commit"], ["check", ".", "--base", "HEAD"]))
    assert [len(cycle_lines(out)) for _, out in (staged, tree, base)] == [0, 1, 1]


_ONE = "using B;\n\nnamespace A\n{\n    public class OneType { public TwoType Two; }\n}\n"
_TWO = "using A;\n\nnamespace B\n{\n    public class TwoType { public OneType One; }\n}\n"
_A_PROJECT = ('<Project Sdk="Microsoft.NET.Sdk">\n  <ItemGroup>\n    <ProjectReference Include="../B/B.csproj" />\n'
              '  </ItemGroup>\n</Project>\n')
_B_ALONE = '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n'
_B_REFERENCING = _A_PROJECT.replace("../B/B.csproj", "../A/A.csproj")


def _two_projects(tmp_path):
    files = {"A/A.csproj": _A_PROJECT, "A/One.cs": _ONE, "B/B.csproj": _B_ALONE, "B/Two.cs": _TWO}
    return committed(tmp_path / "repo", "csharp", {}, files=files)


def test_a_build_file_changed_alone_that_closes_a_cycle_gets_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = _two_projects(tmp_path)
    write(repo, {"B/B.csproj": _B_REFERENCING})
    git(repo, "add", "-A")
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == {"staged": 1, "tree": 1, "base": 1}
    assert "A/One.cs -> B/Two.cs -> A/One.cs" in cycle_lines(outputs["base"][1])[0]
    write(repo, {"B/B.csproj": _B_ALONE + "\n"})  # staged, then taken back in the working tree: the index's build file
    staged, base = (run(monkeypatch, capsys, repo, *argv) for argv in (["pre-commit", "--staged"],
                                                                       ["check", ".", "--base", "HEAD"]))
    assert [len(cycle_lines(out)) for _, out in (staged, base)] == [1, 0]


def test_a_build_file_on_the_base_side_only(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The base has the reference and the cycle, the tree drops the reference: no finding; then the base lacks it and
    only the working tree (not the index) adds it"""
    repo = _two_projects(tmp_path)
    write(repo, {"B/B.csproj": _B_REFERENCING})
    git(repo, "commit", "-q", "-am", "reference")
    write(repo, {"B/B.csproj": _B_ALONE})
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}
    git(repo, "commit", "-q", "-am", "no reference")
    write(repo, {"B/B.csproj": _B_REFERENCING, "B/Other.cs": "namespace B;\n\npublic class OtherType {}\n"})
    git(repo, "add", "B/Other.cs")
    staged, tree, base = (run(monkeypatch, capsys, repo, *argv) for argv in (
        ["pre-commit", "--staged"], ["pre-commit"], ["check", ".", "--base", "HEAD"]))
    assert [len(cycle_lines(out)) for _, out in (staged, tree, base)] == [0, 1, 1]


def test_the_first_commit_of_a_repository_gets_no_finding_and_a_note(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    from cycle_projects import project
    repo = project(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"]})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 0 and not cycle_lines(out)
    assert out.count("dependency cycles (no commit to compare with)") == 1


@pytest.mark.parametrize("level", ["error", "warning", "info"])
def test_the_level_follows_the_section_and_the_exit_code_the_level(tmp_path, git_env, monkeypatch, capsys, level):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]},
                     f"dependency_cycles:\n  severity: {level}\n")
    _close(repo)
    git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert [v["severity"] for v in json_cycles(out)] == [level] and code == (1 if level == "error" else 0)
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == (1 if level == "error" else 0)
    assert len(cycle_lines(out)) == (0 if level == "info" else 1)  # pre-commit shows errors and warnings


def test_the_switch_per_family_and_for_the_project(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The last case holds a JS/TS file, whose family keeps the step running: the Python group still gets none"""
    off = "languages:\n  python:\n    dependency_cycles:\n      enabled: false\n"
    for rules, expected, files in (("dependency_cycles:\n  enabled: false\n", 0, None), (off, 0, None),
                                   ("languages:\n  go:\n    dependency_cycles:\n      enabled: false\n", 1, None),
                                   (off + "\n", 0, {"web/main.js": "export const a = 1;\n"})):
        repo = committed(tmp_path / str(len(rules)), "python", {"alpha": [], "beta": ["alpha"]}, rules, files)
        _close(repo)
        git(repo, "add", "-A")
        assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": expected, "tree": expected,
                                                                   "base": expected}, rules


def test_an_exemption_moves_the_finding_to_another_changed_file_or_drops_it(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    one = "exemptions:\n  - pattern: app/beta.py\n    reason: test\n    checks: [dependency_cycle]\n"
    both = "exemptions:\n  - pattern: app/*.py\n    reason: test\n    checks: [dependency_cycle]\n"
    for rules, expected in ((one, "app/gamma.py -> app/beta.py -> app/gamma.py"), (both, None)):
        repo = committed(tmp_path / str(len(rules)), "python", {"beta": [], "gamma": []}, rules)
        write(repo, {path("python", "beta"): source("python", "beta", ["gamma"]),
                     path("python", "gamma"): source("python", "gamma", ["beta"])})
        git(repo, "add", "-A")
        outputs = entry_points(monkeypatch, capsys, repo)
        for name, (_, out) in outputs.items():
            lines = cycle_lines(out)
            assert ([expected] if expected else []) == [expected for line in lines if expected in line], (name, out)
            assert len(lines) == (1 if expected else 0), (name, out)


def test_the_layer_option_reports_a_new_cycle_between_layers(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    layers = ("layers:\n  - name: low\n    pattern: app/alpha.py\n  - name: high\n    pattern: app/beta.py\n"
              "dependency_cycles:\n  layers: true\n")
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, layers)
    _close(repo)
    git(repo, "add", "-A")
    _, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    lines = cycle_lines(out)
    assert len(lines) == 2 and any("circular dependency between layers: low -> high -> low" in line for line in lines)


def test_the_path_form_of_check_base_shows_a_finding_whose_file_lies_under_the_path(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]},
                     files={"other/__init__.py": "", "other/x.py": "X = 1\n"})
    _close(repo)
    write(repo, {"other/x.py": "X = 2\n"})
    assert len(cycle_lines(run(monkeypatch, capsys, repo, "check", "app", "--base", "HEAD")[1])) == 1
    assert len(cycle_lines(run(monkeypatch, capsys, repo, "check", "other", "--base", "HEAD")[1])) == 0
    assert len(cycle_lines(run(monkeypatch, capsys, repo, "check", "app/alpha.py", "--base", "HEAD")[1])) == 1
    assert len(cycle_lines(run(monkeypatch, capsys, repo, "check", "app/beta.py", "--base", "HEAD")[1])) == 0


def test_a_merge_whose_branches_close_a_cycle_together_is_seen_by_check_base(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    git(repo, "checkout", "-q", "-b", "side")
    _close(repo, "python", "beta", ["alpha"])
    git(repo, "commit", "-q", "-am", "side")
    git(repo, "checkout", "-q", "-")
    _close(repo, "python", "alpha", ["beta"])
    git(repo, "commit", "-q", "-am", "main")
    base = git(repo, "rev-parse", "HEAD").strip()
    git(repo, "merge", "-q", "--no-edit", "side")
    _, out = run(monkeypatch, capsys, repo, "check", ".", "--base", base)
    assert len(cycle_lines(out)) == 1


def test_the_installed_hook_s_check_blocks_the_commit(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    _close(repo)
    git(repo, "add", "-A")
    monkeypatch.chdir(repo)
    assert run_pre_commit(staged=True) == 1
    assert len(cycle_lines(capsys.readouterr().out)) == 1


def test_a_project_whose_commit_closes_no_cycle_sees_the_output_of_before(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The same commit in a project with the section on and in one with it off: every output equal"""
    outputs = []
    for name, rules in (("on", ""), ("off", "dependency_cycles:\n  enabled: false\n")):
        repo = committed(tmp_path / name, "python", {"alpha": ["beta"], "beta": ["alpha"], "gamma": []}, rules)
        write(repo, {path("python", "gamma"): source("python", "gamma", ["alpha"])})
        git(repo, "add", "-A")
        outputs.append(entry_points(monkeypatch, capsys, repo))
    assert outputs[0] == outputs[1]


def test_with_a_baseline_the_finding_is_new_and_the_known_findings_stay_known(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]},
                     files={"app/alpha.py": source("python", "alpha", [], extra="def badName():\n    return 1\n")})
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "baseline")
    write(repo, {"app/alpha.py": source("python", "alpha", ["beta"], extra="def badName():\n    return 1\n")})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    marks = {v["type"]: v.get("baseline") for v in json.loads(out)["violations"]}
    assert marks["dependency_cycle"] == "new" and marks["naming"] == "known" and code == 1
    entry = next(item for item in json.loads(out)["files"] if item["file"] == "app/alpha.py")
    assert entry["score_points"] == {"dependency_cycle": 30}  # the known naming finding is not counted
