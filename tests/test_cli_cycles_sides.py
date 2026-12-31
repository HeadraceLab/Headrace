"""The sides the commit-time dependency_cycle check compares (design-cycle-followups.md 1.2 and 1.3; the review of
28c1b8b0): an extraction holds the revision's real content (an export-ignore file too); a scanned file git neither
tracks nor lists as untracked (a submodule's, one .git/info/exclude ignores) is unchanged on both sides; the files a
JS/TS alias configuration extends force an extraction; a .gitignore the scan reads and an untracked build file
change the base side's resolution; and the parts of the placement, the baseline marks and the message that the
first tests left open."""
import sys
import pytest
import json

from cycle_commits import committed, counts, cycle_lines, entry_points, git, git_env, json_cycles, run  # noqa: F401
from cycle_projects import path, project, source, write


def _cycle_files(out):
    return [v["file"] for v in json_cycles(out)]


# ---------- H1: the extraction keeps export-ignore files ----------

def test_an_export_ignore_file_in_a_group_stays_in_the_base_when_a_build_file_changes(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """C#: the project file changes (an extraction of the base); alpha and beta formed the group already"""
    repo = committed(tmp_path / "cs", "csharp", {"alpha": ["beta"], "beta": ["alpha"]},
                     files={".gitattributes": "src/App/Alpha.cs export-ignore\n"})
    write(repo, {"src/App/App.csproj": '<Project Sdk="Microsoft.NET.Sdk">\n</Project>\n\n'})
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_an_export_ignore_python_file_stays_in_the_base_when_the_gitignore_changes(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "py", "python", {"alpha": ["beta"], "beta": ["alpha"]},
                     files={".gitattributes": "app/alpha.py export-ignore\n", ".gitignore": "*.log\n"})
    write(repo, {".gitignore": "*.log\n*.tmp\n"})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    assert cycle_lines(out) == [] and code == 0


# ---------- H2: files git does not list are unchanged on both sides ----------

def test_a_cycle_in_a_submodule_is_no_finding_of_check_base(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    sub = write(tmp_path / "sub", {"lib/__init__.py": "", "lib/p.py": "from . import q\n",
                                   "lib/q.py": "from . import p\n"})
    git(sub, "init", "-q")
    git(sub, "add", "-A")
    git(sub, "commit", "-q", "-m", "sub")
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "vend")
    git(repo, "commit", "-q", "-m", "submodule")
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})  # an edge moves: the sides are searched
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_a_cycle_in_files_git_info_exclude_ignores_is_no_finding(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": []})
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "exclude").write_text("scratch/\n", encoding="utf-8")
    write(repo, {"scratch/__init__.py": "", "scratch/p.py": "from . import q\n", "scratch/q.py": "from . import p\n",
                 path("python", "alpha"): source("python", "alpha", ["beta"])})  # an edge moves: the sides are searched
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


# ---------- M1: a file a JS/TS configuration extends ----------

_A_TS = "import { b } from '@lib/b';\nexport const a = b;\n"
_B_TS = "import { a } from './a';\nexport const b = 1;\nexport const c = a;\n"


def _aliased(tmp_path, base_paths):
    files = {"tsconfig.json": '{"extends": "./configs/shared.json"}\n', "src/a.ts": _A_TS, "src/b.ts": _B_TS,
             "configs/shared.json": json.dumps({"compilerOptions": base_paths}) + "\n"}
    return committed(tmp_path / "repo", "js", {}, files=files)


def test_a_changed_extended_configuration_that_makes_an_import_resolve_closes_a_cycle(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = _aliased(tmp_path, {})
    write(repo, {"configs/shared.json": json.dumps({"compilerOptions": {"baseUrl": "..", "paths": {
        "@lib/*": ["src/*"]}}}) + "\n"})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert _cycle_files(out) == ["src/a.ts"] and code == 1
    git(repo, "add", "-A")
    assert len(cycle_lines(run(monkeypatch, capsys, repo, "pre-commit", "--staged")[1])) == 1


# ---------- the base side's resolution: a .gitignore the scan reads, an untracked build file ----------

def test_a_gitignore_change_that_brings_a_file_into_the_scan_closes_a_cycle(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """app/beta.py is tracked (added with --force) and ignored by the base's .gitignore, which the scan reads"""
    repo = committed(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"]},
                     files={".gitignore": "app/beta.py\n"})
    git(repo, "add", "--force", "app/beta.py")
    git(repo, "commit", "-q", "-m", "beta")
    write(repo, {".gitignore": "*.log\n"})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert len(json_cycles(out)) == 1


def test_an_untracked_alias_configuration_that_makes_an_import_resolve_closes_a_cycle(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "js", {}, files={"src/a.ts": _A_TS, "src/b.ts": _B_TS})
    write(repo, {"tsconfig.json": '{"compilerOptions": {"baseUrl": ".", "paths": {"@lib/*": ["src/*"]}}}\n'})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert len(json_cycles(out)) == 1


# ---------- placement ----------

def test_a_group_whose_one_changed_file_is_exempt_gets_none(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """beta, unchanged, could take the finding: a group whose changed files all cannot take it gets none (1.2)"""
    rules = "exemptions:\n  - pattern: app/alpha.py\n    reason: test\n    checks: [dependency_cycle]\n"
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, rules)
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_an_untracked_file_counts_as_changed_for_the_placement(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """app/aaa.py (untracked, new) and app/beta.py (changed) close the cycle together: aaa sorts first"""
    repo = committed(tmp_path / "repo", "python", {"beta": []})
    write(repo, {"app/aaa.py": source("python", "aaa", ["beta"]),
                 path("python", "beta"): source("python", "beta", ["aaa"])})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert _cycle_files(out) == ["app/aaa.py"]


def test_a_renamed_file_s_old_edges_are_not_new(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """beta (importing gamma) renamed to bravo, gamma gains the import of bravo: the new edge is gamma's"""
    repo = committed(tmp_path / "repo", "python", {"beta": ["gamma"], "gamma": []})
    git(repo, "mv", "app/beta.py", "app/bravo.py")
    write(repo, {path("python", "gamma"): source("python", "gamma", ["bravo"])})
    git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert _cycle_files(out) == ["app/gamma.py"]


def test_a_deleted_base_file_the_scan_would_not_list_is_not_in_the_base(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """app/node_modules/ is a directory the scan skips: its beta and alpha did not form a group for the scan; beta
    moved to app/beta.py (git pairs the rename), and the group is new"""
    body = "".join(f"CONSTANT_{i} = {i}\n" for i in range(30))  # enough unchanged lines for git to pair the move
    beta = "from .. import alpha\n\n" + body
    repo = committed(tmp_path / "repo", "python", {}, files={
        "app/__init__.py": "", "app/node_modules/__init__.py": "", "app/node_modules/beta.py": beta,
        "app/alpha.py": "from .node_modules import beta\n\nVALUE = 2\n"})
    git(repo, "mv", "app/node_modules/beta.py", "app/beta.py")
    write(repo, {"app/beta.py": "from . import alpha\n\n" + body, "app/alpha.py": "from . import beta\n\nVALUE = 2\n"})
    git(repo, "add", "-A")
    status = git(repo, "diff", "--cached", "--name-status", "-M", "HEAD").splitlines()
    assert any(line.startswith("R") for line in status)
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert len(json_cycles(out)) == 1


def test_the_layer_finding_goes_to_the_changed_file_of_the_layer(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    layers = ("layers:\n  - name: low\n    pattern: app/a*.py\n  - name: high\n    pattern: app/beta.py\n"
              "dependency_cycles:\n  layers: true\n")
    repo = committed(tmp_path / "repo", "python", {"aaa": [], "alpha": [], "beta": ["alpha"]}, layers)
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    layer = [v for v in json_cycles(out) if "between layers" in v["message"]]
    assert [v["file"] for v in layer] == ["app/alpha.py"]


# ---------- the baseline, the message, the first commit, a file target ----------

def test_with_a_baseline_the_counts_and_a_finding_on_an_unchanged_file_are_new(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    from test_cli_cycles import _A_PROJECT, _B_ALONE, _B_REFERENCING, _ONE, _TWO
    files = {"A/A.csproj": _A_PROJECT, "A/One.cs": _ONE, "B/B.csproj": _B_ALONE, "B/Two.cs": _TWO}
    repo = committed(tmp_path / "repo", "csharp", {}, files=files)
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "baseline")
    write(repo, {"B/B.csproj": _B_REFERENCING})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD", "--format", "json")
    assert [v.get("baseline") for v in json_cycles(out)] == ["new"]
    repo2 = committed(tmp_path / "repo2", "python", {"alpha": [], "beta": ["alpha"]},
                      files={"app/alpha.py": source("python", "alpha", [], extra="def badName():\n    return 1\n")})
    run(monkeypatch, capsys, repo2, "baseline")
    git(repo2, "add", "-A")
    git(repo2, "commit", "-q", "-m", "baseline")
    write(repo2, {"app/alpha.py": source("python", "alpha", ["beta"], extra="def badName():\n    return 1\n")})
    code, out = run(monkeypatch, capsys, repo2, "check", "app/alpha.py", "--base", "HEAD", "--format", "json")
    counts_of = json.loads(out)["baseline"]
    assert counts_of["new"] == 1 and counts_of["known"] >= 1


def test_a_revision_with_braces_is_named_as_it_is(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    write(repo, {"app/other.py": "X = 1\n"})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "second")
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD@{1}")
    assert "the changes since HEAD@{1} close a circular dependency: app/alpha.py" in cycle_lines(out)[0]


def test_the_first_commit_note_only_where_the_section_is_on(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The section is off for Python and on for JS/TS (a JS/TS file is in the working tree, not staged): the staged
    Python files get no note"""
    repo = project(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"]},
                   "languages:\n  python:\n    dependency_cycles:\n      enabled: false\n")
    write(repo, {"web/main.js": "export const a = 1;\n"})
    git(repo, "init", "-q")
    git(repo, "add", "app", ".headrace")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert "no commit to compare with" not in out


def test_an_unchanged_file_target_that_takes_a_finding_is_not_called_not_checked(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    from test_cli_cycles import _A_PROJECT, _B_ALONE, _B_REFERENCING, _ONE, _TWO
    files = {"A/A.csproj": _A_PROJECT, "A/One.cs": _ONE, "B/B.csproj": _B_ALONE, "B/Two.cs": _TWO}
    repo = committed(tmp_path / "repo", "csharp", {}, files=files)
    write(repo, {"B/B.csproj": _B_REFERENCING})
    code, out = run(monkeypatch, capsys, repo, "check", "A/One.cs", "--base", "HEAD", "--format", "json")
    data = json.loads(out)
    assert _cycle_files(out) == ["A/One.cs"] and "not checked" not in data["summary"]
    code, out = run(monkeypatch, capsys, repo, "check", "B/Two.cs", "--base", "HEAD")
    assert "not checked" in out  # a file target with no finding keeps the words of an unchanged file


def test_a_file_whose_only_new_finding_is_the_cycle_counts_as_one_with_new_findings(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The joined result's baseline counts hold the finding: beside a deleted file with entries, the update hint
    names the file whose only new finding is the cycle"""
    rules = "test_presence:\n  enabled: false\n"
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, rules,
                     files={"app/old.py": "def badName():\n    return 1\n"})
    assert run(monkeypatch, capsys, repo, "baseline")[0] == 0
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "baseline")
    (repo / "app" / "old.py").unlink()
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    assert "1 file without entries has new findings" in out, out


# ---------- the second review: links out of the revision, the reverse alias case, the switch and git ----------

def _linked(repo, target):
    """alpha imports x, a tracked symbolic link to target, which imports alpha: an existing cycle; then a build file
    (.gitignore) is added and gamma edited, so the base side is read from an extraction"""
    if sys.platform == "win32":
        pytest.skip("symbolic links")
    import os
    write(repo, {"app/alpha.py": "from . import x\n"})
    os.symlink(target, repo / "app" / "x.py")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "link")
    write(repo, {".gitignore": "*.tmp\n", "app/gamma.py": "X = 2\n"})


def test_a_link_that_leaves_the_repository_keeps_its_group_in_the_extracted_base(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    write(tmp_path / "outside", {"x.py": "from . import alpha\n"})
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "gamma": []})
    _linked(repo, "../../outside/x.py")
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    assert cycle_lines(out) == [] and code == 0, out


def test_a_link_into_a_submodule_keeps_its_group_in_the_extracted_base(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    sub = committed(tmp_path / "sub", "python", {"alpha": [], "beta": ["alpha"]})
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "gamma": []})
    git(repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "vend")
    git(repo, "commit", "-q", "-m", "submodule")
    _linked(repo, "../vend/app/beta.py")
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    assert cycle_lines(out) == [] and code == 0, out


def test_an_extended_file_that_loses_its_alias_while_a_relative_import_keeps_the_cycle_gives_none(
        tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """The base's tsconfig.json extends configs/shared.cfg (no tsconfig*.json name), whose alias closes the cycle;
    the tree drops the alias and keeps the cycle by a relative import. The tree declares no alias, so only the alias
    reader's named files force the extraction of the base"""
    paths = {"compilerOptions": {"baseUrl": "..", "paths": {"@lib/*": ["src/*"]}}}
    repo = committed(tmp_path / "repo", "js", {}, files={
        "tsconfig.json": json.dumps({"extends": "./configs/shared.cfg"}) + "\n",
        "configs/shared.cfg": json.dumps(paths) + "\n", "src/a.ts": _A_TS, "src/b.ts": _B_TS})
    write(repo, {"configs/shared.cfg": json.dumps({"compilerOptions": {}}) + "\n",
                 "src/a.ts": "import { b } from './b';\nexport const a = b;\n"})
    assert counts(entry_points(monkeypatch, capsys, repo)) == {"staged": 0, "tree": 0, "base": 0}


def test_with_the_section_off_everywhere_the_check_asks_git_nothing(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811  (the fixture)
    """No git call, so a git that fails cannot print a warning for a check the rules switch off"""
    import headrace.cli_cycles as cycles

    def refused(*args, **kwargs):
        raise AssertionError("the commit-time cycle check asked git with the section off")
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]},
                     "dependency_cycles:\n  enabled: false\n")
    write(repo, {path("python", "alpha"): source("python", "alpha", ["beta"])})
    monkeypatch.setattr(cycles, "_repository", refused)
    monkeypatch.setattr(cycles, "head_commit", refused)
    code, out = run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")
    assert code == 0
    git(repo, "add", "-A")
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 0 and cycle_lines(out) == []
