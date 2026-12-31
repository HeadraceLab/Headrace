"""One gate of cuts for every result of a file (finding k3road-2): a file exempt from every check a cut leaves short
names neither the cut's record nor its line (CONFIG.md, "A check that ran on less, recorded in the result"), whether
its result is made by its own check, made again for a directory's answer (core_directory.shown_result) or made for its
notes alone (Headrace.skipped_checks). The gate is decided in one place,
core_scope._exempt_cuts_dropped, whatever made the result."""
import json
import sys

import pytest

_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
CARGO = '[package]\nname = "a"\nversion = "0.1.0"\n'
EXEMPT = ("exemptions:\n  - pattern: src/other.rs\n    reason: x\n    checks: [dependency, dependency_cycle]\n")
FILES = {"Cargo.toml": CARGO, "src/lib.rs": f"pub fn f() {{}}\n\nuse {_TREE};\n", "src/other.rs": "pub fn g() {}\n",
         ".headrace/rules.yaml": EXEMPT}
LINE = "src/lib.rs: the use tree at line 3"


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _cut_lines(notes):
    return [note for note in notes if note.startswith(LINE)]


@pytest.fixture
def exempt(tmp_path):
    return _tree(tmp_path / "p", FILES)


def test_the_file_s_own_answer_names_neither(exempt, monkeypatch, capsys):
    code, out = _cli(exempt, monkeypatch, capsys, "check", "src/other.rs", "--format", "json")
    answer = json.loads(out)
    assert _cut_lines(answer["skipped_checks"]) == [] and answer["skips"] == []


def test_the_file_s_entry_in_a_directory_s_answer_names_neither(exempt, monkeypatch, capsys):
    code, out = _cli(exempt, monkeypatch, capsys, "check", ".", "--format", "json")
    entries = {entry["file"]: entry for entry in json.loads(out)["files"]}
    assert _cut_lines(entries["src/other.rs"]["skipped_checks"]) == [], entries["src/other.rs"]["skipped_checks"]
    assert entries["src/other.rs"]["skips"] == []
    # the file the cut is not exempt for still names it, line and record
    assert len(_cut_lines(entries["src/lib.rs"]["skipped_checks"])) == 1 and len(entries["src/lib.rs"]["skips"]) == 1


def test_check_project_s_entry_names_neither(exempt):
    from headrace import Headrace
    answer = _tool("check_project").execute_tool(Headrace(str(exempt), language="rust"), {"detail": "full"})
    entries = {entry["file"]: entry for entry in answer["files"]}
    assert _cut_lines(entries["src/other.rs"]["skipped_checks"]) == [] and entries["src/other.rs"]["skips"] == []
    assert entries["src/other.rs"]["skips_at_top_count"] == 0  # the gate's work, apart from the placement (answer 9 (c))


def test_the_notes_worked_out_before_a_write_name_neither(exempt):
    from headrace import Headrace
    guard = Headrace(str(exempt), language="rust")
    guard.project_map  # the scan read, so that its kept cuts are in hand
    assert _cut_lines(guard.skipped_checks("src/other.rs", "pub fn h() {}\n")) == []
    assert len(_cut_lines(guard.skipped_checks("src/lib.rs", FILES["src/lib.rs"]))) == 1


def test_safe_write_of_the_exempt_file_names_neither(exempt):
    from headrace import Headrace
    answer = _tool("safe_write").execute_tool(Headrace(str(exempt), language="rust"),
                                              {"file_path": "src/other.rs", "content": "pub fn h() {}\n"})
    assert answer["action"] == "written", answer
    assert _cut_lines(answer["skipped_checks"]) == [] and answer["skips"] == []
    assert _cut_lines(answer["check"]["skipped_checks"]) == [] and answer["check"]["skips"] == []


@pytest.mark.parametrize("name, named", [("src/other.rs", False), ("src/lib.rs", True)])
def test_the_commit_time_cycle_step_asks_the_same_gate(exempt, monkeypatch, name, named):
    """The cut of the edges the commit-time cycle step compared (pre-commit, check --base: cli_cycles.note_cut_edges)
    is added to a file's result only through the gate: a file exempt from every check it leaves short names neither
    its record nor its line (finding k3prod-3)"""
    from headrace import Headrace
    from headrace.cli_cycles import note_cut_edges
    from headrace.result_notes import Cut
    from headrace.visible import visible
    guard = Headrace(str(exempt), language="rust")
    result = guard.check_file(name)
    monkeypatch.setattr(guard._checker, "cycle_step_runs", lambda families: True)  # the step ran for the file
    cut = Cut(cause="budget", rule="rust glob search", words="1 file (src/a.rs)", checks=("dependency_cycle",))
    note_cut_edges(guard, result, [cut])
    assert (cut in result.skips) is named and (visible(cut.note()) in result.skipped_checks) is named


@pytest.mark.parametrize("name", ["src/other.rs", "src/lib.rs"])
def test_the_record_of_the_commit_step_that_did_not_run_passes_the_gate(exempt, monkeypatch, name):
    """It is no cut of what a check read: the only judge of new cycles at a commit is missing, and an exemption speaks of
    cycles that are found (the designer's F1 (a) of 2026-12-26). Another step that did not run stays a cut of its check"""
    from headrace import Headrace
    from headrace.cli_cycles import note_cut_edges
    from headrace.core_cycles import not_run_record
    guard = Headrace(str(exempt), language="rust")
    result = guard.check_file(name)
    monkeypatch.setattr(guard._checker, "cycle_step_runs", lambda families: True)
    step = not_run_record("the dependency cycle check of this commit did not run: git failed")
    other = step._replace(rule="another step")
    note_cut_edges(guard, result, [step, other])
    assert step in result.skips and result.skipped_checks.count(step.note()) == 1
    assert (other in result.skips) is (name == "src/lib.rs")
