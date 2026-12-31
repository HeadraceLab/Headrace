"""A budget reached is named in the result (H1 of the look of 2026-12-18 at line R-E; the designer's "a pattern
dropped, a budget reached or a file not used must be named in the result, never dropped in silence", and ruling 2 of
2026-12-12, "never by a log line alone"). The three bounds that leave a file not used are said through budgets.say_over_budget, which hands
the same words to line R-C's road (the collector in hand, result_notes.note_in_hand, which every result gives in
skipped_checks); the use trees of a Rust file are kept with its scan entry and said with every build of the results,
so that the notes are kept with them. These tests were strict expected failures until the join with line R-C (point 6
of the work order w69): each bound reached is named once, in its own words, in the JSON result of check and in the MCP
check_project result, and the verdict stays that of the project without the file."""
import json
import sys

import pytest

from headrace import Headrace, cli
from test_expansion_budgets import _swift_manifest

LONG_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
PNPM = "x: &s " + "a" * 1000 + "\npackages: [" + ", ".join(["*s"] * 1100) + "]\n"

CASES = {
    "swift": ({"Package.swift": _swift_manifest(120, 1000), "Sources/T0/a.swift": "func f() {}\n"},
              "Package.swift: its bound arrays, given to each target that names them, come to more than 1048576 "
              "characters, the size limit of the manifest; its targets are not used to resolve Swift imports"),
    "pnpm": ({"package.json": '{"name": "root", "private": true}\n', "pnpm-workspace.yaml": PNPM,
              "index.js": 'import x from "pkg";\nmodule.exports = x;\n'},
             "pnpm-workspace.yaml: its aliases, each replaced by what it names, give it more than 1048576 characters "
             "of content, the size limit of the file; its workspace packages are not used to resolve JS/TS imports"),
    "rust": ({"Cargo.toml": '[package]\nname = "a"\nversion = "0.1.0"\n',
              "src/lib.rs": f"pub fn f() {{}}\n\nuse {LONG_TREE};\n"},
             "src/lib.rs: the use tree at line 3 expands to more than 20000 characters, the limit of a statement; it "
             "records no import, as a statement longer than that limit does"),
}


@pytest.fixture
def project(tmp_path, monkeypatch, request):
    files, note = CASES[request.param]
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    monkeypatch.chdir(root)
    return root, note


@pytest.mark.parametrize("project", sorted(CASES), indirect=True)
def test_the_json_of_check_names_the_budget_reached_once_and_keeps_the_verdict(project, monkeypatch, capsys):
    root, note = project
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    code = cli.main()
    result = json.loads(capsys.readouterr().out)
    assert result["skipped_checks"].count(note) == 1, result["skipped_checks"]
    assert (code, result["go_ahead"]) == (0, True)


def _said_once(answer, note):
    """The note is said once in the answer apart from its record (skips: design K3), and its record once there"""
    said = {key: value for key, value in answer.items() if key != "skips"}
    assert json.dumps(said, default=str).count(json.dumps(note)[1:-1]) == 1, answer
    assert [record["note"] for record in answer["skips"]].count(note) == 1, answer


@pytest.mark.parametrize("project", sorted(CASES), indirect=True)
def test_the_mcp_check_project_names_the_budget_reached_and_keeps_the_verdict(project):
    from headrace.tools import get_all_tools
    root, note = project
    answer = {tool.get_name(): tool for tool in get_all_tools()}["check_project"].execute(Headrace(str(root)), {})
    _said_once(answer, note)
    assert answer["go_ahead"] is True


@pytest.mark.parametrize("project", sorted(CASES), indirect=True)
def test_the_bound_is_reached_and_said_today(project, monkeypatch, capsys):
    """What the expected failures stand on: each project reaches its bound, which is said by a warning today, in the
    words the result will carry"""
    root, note = project
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json"])
    code = cli.main()
    captured = capsys.readouterr()
    assert note in captured.err, captured.err
    assert code == 0


def test_a_use_tree_over_its_budget_is_named_again_from_a_warm_cache(tmp_path):
    """The use trees of a Rust file are a fact of its scan entry, kept with it in the cache on disk: a second process
    that reads the entry from the cache, and walks nothing, names the budget reached all the same"""
    import os
    import subprocess
    files, note = CASES["rust"]
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(sys.path))
    for run in range(2):
        ran = subprocess.run([sys.executable, "-m", "headrace.cli", "check", ".", "--format", "json"], cwd=root,
                             capture_output=True, text=True, timeout=60, env=environment)
        assert json.loads(ran.stdout)["skipped_checks"].count(note) == 1, (ran.stdout, ran.stderr)
        if run == 0:
            cache = root / ".headrace" / "cache" / "scan_cache.json"
            assert '"rust use trees"' in cache.read_text(encoding="utf-8")  # the record of the cut: the second run reads it



@pytest.mark.parametrize("road", ["check_new_code", "pre_flight_check"])
def test_a_use_tree_over_its_budget_in_code_in_hand_is_named_in_its_result(tmp_path, road):
    """Code given to a check (no scan entry of the project holds it) names a use tree over its budget in that check's
    result, a note in hand (the lead's word on point 6 of the work order w69)"""
    from headrace.tools import get_all_tools
    files, note = CASES["rust"]
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    (root / "Cargo.toml").write_text(files["Cargo.toml"], encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "other.rs").write_text("pub fn g() {}\n", encoding="utf-8")
    code = files["src/lib.rs"]
    tool = {tool.get_name(): tool for tool in get_all_tools()}[road]
    answer = tool.execute(Headrace(str(root)), {"file_path": "src/lib.rs", "code": code})
    _said_once(answer, note)
