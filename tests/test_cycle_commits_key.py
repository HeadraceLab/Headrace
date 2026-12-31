"""The key dependency_cycles.commits (the designer's answer 22 of 2026-11-27, which keeps the lead's ruling 3 of
design-cycle-followups.md): whether a commit and the changes since a revision are checked for a new cycle between
files, true by default, per language family as its neighbours enabled and severity. With it false for a family,
pre-commit (staged and not), the installed hook and check --base give no finding for a group placed on that family's
files, as with enabled: false, and the step asks git nothing when no family checks commits; a check of code about to
be written keeps its finding. A project can so keep the check at write time and turn it off at commit time, where a
move git does not report as a rename reads as a new cycle."""
import json
from pathlib import Path

import pytest

from headrace import Headrace, mcp_server
from headrace.cli_commands import run_pre_commit
from headrace.config_keys import FAMILIES, IF_NOT_DEFAULT, LANGUAGE, SWITCH, direction, family_keys, row

from cycle_commits import committed, counts, cycle_lines, entry_points, git, git_env, run  # noqa: F401
from cycle_projects import BASES, path, project, source, write

ROOT = Path(__file__).resolve().parent.parent
OFF = "dependency_cycles:\n  commits: false\n"
NONE = {"staged": 0, "tree": 0, "base": 0}
ONE = {"staged": 1, "tree": 1, "base": 1}


def _family_off(family: str, value: str = "false") -> str:
    return f"languages:\n  {family}:\n    dependency_cycles:\n      commits: {value}\n"


def _close(repo: Path, family: str = "python") -> None:
    write(repo, {path(family, "alpha"): source(family, "alpha", ["beta"])})
    git(repo, "add", "-A")


@pytest.mark.parametrize("rules, expected", [("", 1), ("dependency_cycles:\n  commits: true\n", 1), (OFF, 0),
                                             (_family_off("python"), 0), (_family_off("go"), 1)])
def test_the_key_decides_the_commit_finding_at_every_entry_point(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                 rules, expected):
    """pre-commit --staged, pre-commit, check --base and the installed hook's check (run_pre_commit)"""
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, rules)
    _close(repo)
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == (ONE if expected else NONE), rules
    assert {name: code for name, (code, _) in outputs.items()} == dict.fromkeys(outputs, expected), rules
    monkeypatch.chdir(repo)
    assert run_pre_commit(staged=True) == expected
    assert len(cycle_lines(capsys.readouterr().out)) == expected


@pytest.mark.parametrize("rules", [OFF, _family_off("python")])
def test_the_key_off_leaves_the_check_of_code_about_to_be_written(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                  rules):
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, rules)
    result = Headrace(str(repo)).check_new_code(path("python", "alpha"), source("python", "alpha", ["beta"]))
    found = [(v.type, v.severity) for v in result.violations if v.type == "dependency_cycle"]
    assert found == [("dependency_cycle", "error")] and result.go_ahead is False
    _close(repo)
    assert counts(entry_points(monkeypatch, capsys, repo)) == NONE


def _two_families(root: Path, rules: str = "", family_files=None) -> Path:
    """A Python group and a Go group, each closed by one commit (beta imports alpha; the commit makes alpha import
    beta), with rules and the family files {family: text}"""
    files = {".headrace/rules.yaml": "language: [python, go]\n" + rules}
    files.update({f".headrace/rules.{family}.yaml": text for family, text in (family_files or {}).items()})
    for family in ("python", "go"):
        files.update(BASES[family][1])
        files.update({path(family, "alpha"): source(family, "alpha"),
                      path(family, "beta"): source(family, "beta", ["alpha"])})
    write(root, files)
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    for family in ("python", "go"):
        _close(root, family)
    return root


@pytest.mark.parametrize("off, kept", [("python", "go"), ("go", "python")])
@pytest.mark.parametrize("where", ["section", "file", "shared"])
def test_off_for_one_family_keeps_the_other_family_s_finding(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                             off, kept, where):
    """The family's rules as a languages entry, as a family file, or the shared rules off and the other family's
    rules on"""
    if where == "section":
        repo = _two_families(tmp_path / "repo", _family_off(off))
    elif where == "file":
        repo = _two_families(tmp_path / "repo", family_files={off: OFF})
    else:
        repo = _two_families(tmp_path / "repo", OFF + _family_off(kept, "true"))
    outputs = entry_points(monkeypatch, capsys, repo)
    assert counts(outputs) == ONE
    for name, (_, out) in outputs.items():
        line = cycle_lines(out)[0]
        assert path(kept, "alpha") in line and path(off, "alpha") not in line, (name, out)
    monkeypatch.chdir(repo)
    assert run_pre_commit(staged=True) == 1
    assert [path(kept, "alpha") in line for line in cycle_lines(capsys.readouterr().out)] == [True]


def test_both_families_check_commits_by_default(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    outputs = entry_points(monkeypatch, capsys, _two_families(tmp_path / "repo"))
    assert counts(outputs) == {"staged": 2, "tree": 2, "base": 2}


def test_with_commits_off_for_every_family_the_check_asks_git_nothing(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                      capsys):
    import headrace.cli_cycles as cycles

    def refused(*args, **kwargs):
        raise AssertionError("the commit-time cycle check asked git with commits off")
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, OFF)
    _close(repo)
    monkeypatch.setattr(cycles, "_repository", refused)
    monkeypatch.setattr(cycles, "head_commit", refused)
    assert run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")[0] == 0
    code, out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")
    assert code == 0 and cycle_lines(out) == []


@pytest.mark.parametrize("rules, noted", [("", True), (OFF, False), (_family_off("python"), False)])
def test_the_first_commit_note_only_where_commits_are_checked(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                              rules, noted):
    """A JS/TS file in the working tree, not staged, keeps the step running where Python's rules turn it off: the
    staged Python files get no note"""
    repo = project(tmp_path / "repo", "python", {"alpha": ["beta"], "beta": ["alpha"]}, rules)
    write(repo, {"web/main.js": "export const a = 1;\n"})
    git(repo, "init", "-q")
    git(repo, "add", "app", ".headrace")
    out = run(monkeypatch, capsys, repo, "pre-commit", "--staged")[1]
    assert ("dependency cycles (no commit to compare with)" in out) == noted


@pytest.mark.parametrize("rules, expected", [("", 2), (_family_off("python"), 0)])
def test_the_layer_finding_of_a_commit_follows_the_key(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                       rules, expected):
    """A JS/TS file keeps the step running: the layer group of the Python files gets no finding either"""
    layers = ("layers:\n  - name: low\n    pattern: app/alpha.py\n  - name: high\n    pattern: app/beta.py\n"
              "dependency_cycles:\n  layers: true\n" + rules)
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]}, layers,
                     {"web/main.js": "export const a = 1;\n"})
    result = Headrace(str(repo)).check_new_code(path("python", "alpha"), source("python", "alpha", ["beta"]))
    assert len([v for v in result.violations if v.type == "dependency_cycle"]) == 2  # the file and the layer cycle
    _close(repo)
    assert len(cycle_lines(run(monkeypatch, capsys, repo, "check", ".", "--base", "HEAD")[1])) == expected


def test_a_wrong_value_falls_back_to_the_default(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    from conformance.entry_calls import cli
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]},
                     "dependency_cycles:\n  commits: maybe\n" + _family_off("go", "3"))
    out = cli(repo, "rules", "check")[1]
    assert "rules.yaml: dependency_cycles.commits should be true or false" in out
    assert "languages.go.dependency_cycles.commits should be true or false" in out
    _close(repo)
    assert counts(entry_points(monkeypatch, capsys, repo)) == ONE


def test_the_key_is_one_row_of_the_table_per_family_as_its_neighbours():
    key = row("dependency_cycles.commits")
    assert (key.kind, key.default, key.scope, key.families, key.doc) == (
        "bool", True, LANGUAGE, FAMILIES, "16. Dependency cycles (`dependency_cycles`)")
    assert row("dependency_cycles.enabled").scope == row("dependency_cycles.severity").scope == LANGUAGE
    assert family_keys("dependency_cycles") == ("enabled", "severity", "commits")
    # a check off at commit time: a switch (a silence, not the gate), named when not at its default
    assert direction("dependency_cycles.commits") == SWITCH
    assert key.instructions == IF_NOT_DEFAULT


def test_the_instructions_name_the_key_when_it_is_off(tmp_path):
    files = {"pyproject.toml": "[project]\nname = 'p'\n", "app.py": "VALUE = 1\n"}
    for name, rules in (("on", ""), ("off", OFF)):
        write(tmp_path / name, dict(files, **{".headrace/rules.yaml": rules}))
    assert "dependency_cycles.commits" not in mcp_server.server_instructions(Headrace(str(tmp_path / "on")))
    assert "dependency_cycles.commits false" in mcp_server.server_instructions(Headrace(str(tmp_path / "off")))


@pytest.mark.parametrize("name", ["rules.schema.v1.json"] + [f"rules.{family}.schema.v1.json" for family in FAMILIES])
def test_every_schema_copy_holds_the_key_as_a_boolean(name):
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    commits = schema["properties"]["dependency_cycles"]["properties"]["commits"]
    assert commits["type"] == "boolean" and "16. Dependency cycles" in commits["description"]
    assert list(schema["properties"]["dependency_cycles"]["properties"])[:3] == ["enabled", "severity", "commits"]


def _section_16() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("## 16. Dependency cycles")
    end = text.find("\n## ", start + 5)  # the last section of the file
    return text[start:end if end != -1 else len(text)]


def test_config_md_states_the_key_and_its_reason():
    section = _section_16()
    assert "this section may hold `enabled`, `severity`, `commits`; read from the shared rules only: `layers`" in section
    row_line = next(line for line in section.splitlines() if line.startswith("| `commits` |"))
    assert row_line.startswith("| `commits` | Boolean | `true` |")
    for words in ("keep the check at write time and turn it off at commit time",
                  "a move git does not report as a rename"):
        assert words in section, words
    assert "a file whose family has `enabled: false` or `commits: false`" in section
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert "dependency_cycles:\n  enabled: true\n  severity: error" in text
    assert "  commits: true\n  layers: false\n```" in text
    assert "| `dependency_cycles` | `enabled`, `severity`, `commits` | `layers` |" in text


def test_the_other_documents_name_the_key():
    for name in ("docs/GUIDE.md", "docs/AGENTS.md", "docs/CHANGELOG.md"):
        assert "dependency_cycles.commits" in (ROOT / name).read_text(encoding="utf-8"), name
