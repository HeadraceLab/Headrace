"""One file, one entry (item 2 of stream tail-5, from the second look at scope-empty): a file link is checked as the
file it leads to, so a directory that holds both the link and that file gives the file one entry in check <dir>,
report and check_project, and counts it once, whether the file is outside the scope, exempt, or checked."""
import json

import pytest

from conformance.entry_calls import cli, tool

TARGET = "def f():\n    return 1\n"
OTHER = "def g():\n    return 2\n"

# name -> (rules, the link and where it leads, the entries expected, the summary expected)
CASES = {
    "into the part the scope leaves out": (
        'scope: ["src/**"]\n', ("src/f.py", "../other/f.py"),
        [("other/f.py", "not_checked"), ("src/g.py", "low")],
        "1 checked file passes; 1 file not checked (outside the scope 1)"),
    "to an exempt file": (
        "exemptions:\n  - pattern: other/**\n    reason: kept\n", ("src/f.py", "../other/f.py"),
        [("other/f.py", "not_checked"), ("src/g.py", "low")],
        "1 checked file passes; 1 file not checked (exempt 1)"),
    "from the part the scope leaves out into the scope": (
        'scope: ["src/**"]\n', ("other/l.py", "../src/g.py"),
        [("other/f.py", "not_checked"), ("src/g.py", "low")],
        "1 checked file passes; 1 file not checked (outside the scope 1)"),
    "without rules": (
        None, ("src/f.py", "../other/f.py"),
        [("other/f.py", "low"), ("src/g.py", "low")], "all 2 files pass"),
}


def project(root, case):
    rules, (link, target), _, _ = CASES[case]
    for rel, text in (("other/f.py", TARGET), ("src/g.py", OTHER)):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    try:
        (root / link).symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available")
    (root / ".headrace").mkdir()
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def entries(answer):
    return [(entry["file"], entry["risk_level"]) for entry in answer["files"]]


@pytest.mark.parametrize("case", sorted(CASES))
def test_check_and_report_give_the_file_one_entry(tmp_path, case):
    root = project(tmp_path / "proj", case)
    _, _, expected, summary = CASES[case]
    answer = json.loads(cli(root, "check", ".", "--format", "json")[1])
    assert entries(answer) == expected and summary in answer["summary"], answer
    counts = [part for part in summary.split("; ") if "not checked" in part]
    text = cli(root, "check", ".")[1]
    assert all(f"\n{part}\n" in text for part in counts), text
    report = json.loads(cli(root, "report", "--format", "json")[1])
    assert entries(report) == expected and all(part in report["summary"]["verdict"] for part in counts), report


@pytest.mark.parametrize("case", sorted(CASES))
def test_check_project_gives_the_file_one_entry(tmp_path, case):
    root = project(tmp_path / "proj", case)
    _, _, expected, summary = CASES[case]
    answer = tool(root, "check_project", {"path": ".", "detail": "full"})
    assert entries(answer) == expected and summary in answer["summary"], answer


@pytest.mark.xfail(strict=True, reason="queue entry link-one-file-at-the-scan: the scan's listing still reads a link as a "
                                       "file of its own, so report's Files counts it and the duplication check names it "
                                       "(the designer's rule 3; the lead's ruling on tail-5 item 2)")
def test_check_and_report_count_the_same_files_and_no_finding_names_the_link(tmp_path):
    root = project(tmp_path / "proj", "without rules")
    answer = json.loads(cli(root, "check", ".", "--format", "json")[1])
    report = json.loads(cli(root, "report", "--format", "json")[1])
    assert answer["files_checked"] == report["total_files"], (answer["files_checked"], report["total_files"])
    assert not [v for v in answer["violations"] if v["type"] == "duplication" and "src/f.py" in v["message"]], answer


def test_progress_reaches_every_listed_path_when_a_link_is_dropped(tmp_path):
    """The reviewer's mutant r-2: the progress of check_project counts the listed paths, the link's included"""
    from headrace import Headrace
    from headrace.core_directory import joined_results
    from headrace.core_directory_listing import directory_listing
    root = project(tmp_path / "proj", "without rules")
    guard = Headrace(str(root))
    paths, _ = directory_listing(guard, root, root, outside_scope=True)
    seen = []
    checked, _, _ = joined_results(guard, root, root, paths, progress=lambda done, total: seen.append((done, total)))
    assert len(paths) == 3 and len(checked) == 2 and seen[-1] == (3, 3), (paths, seen)
