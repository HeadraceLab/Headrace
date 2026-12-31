"""The per-file count in the JSON of `headrace check` and `headrace report` is `violations_count`.

In both documents the top-level `violations` is the list of the violations, and each entry of `files` gives the number
of the file's violations under `violations_count`, the name the MCP tools `pre_flight_check` and `check_naming` use
for a count. So `violations` has one type throughout the document: a list. The single-file JSON of `check` has no
`files` and no count. The GUIDE names the keys of the `files` entries.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import cli

ROOT = Path(__file__).resolve().parents[1]
# src/app.py: a naming warning and no test file (two violations); src/clean.py has a test file (none)
FILES = {
    "pyproject.toml": "",
    "src/app.py": "def badName():\n    return 1\n",
    "src/clean.py": "def fine():\n    return 1\n",
    "tests/test_clean.py": "def test_fine():\n    assert True\n",
}
# check's entry of a checked file gives the analysis mode (step 5b of the result design)
CHECK_KEYS = {"file", "risk_score", "go_ahead", "risk_level", "violations_count", "skipped_checks", "analysis_mode",
              "skips"}  # the records of the file's cuts (design K3)
# The same keys: one schema for the two commands (queue row AZL-20); report's entry of a file carries check's (step 4)
REPORT_KEYS = CHECK_KEYS


def _project(root: Path) -> Path:
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _json(monkeypatch, capsys, root: Path, *argv: str) -> dict:
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv, "--format", "json"])
    cli.main()
    return json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("command, keys", [("check", CHECK_KEYS), ("report", REPORT_KEYS)])
def test_each_files_entry_gives_the_count_as_violations_count(tmp_path, monkeypatch, capsys, command, keys):
    data = _json(monkeypatch, capsys, _project(tmp_path), command, ".")
    assert isinstance(data["violations"], list) and data["violations"]
    listed = {}
    for violation in data["violations"]:
        listed[violation["file"]] = listed.get(violation["file"], 0) + 1
    entries = {entry["file"]: entry for entry in data["files"]}
    assert {"src/app.py", "src/clean.py"} <= set(entries)
    for rel, entry in entries.items():
        # score_points and block_reason are present only when they say something (W2 and W1 of 2026-11-20)
        assert set(entry) - {"score_points", "block_reason"} == keys, rel
        # report's entries give them too since step 4 of the result design (check's entry of the file)
        assert ("score_points" in entry) == (entry["violations_count"] > 0), rel
        assert type(entry["violations_count"]) is int
        assert entry["violations_count"] == listed.get(rel, 0), rel
    assert entries["src/app.py"]["violations_count"] == 2
    assert entries["src/clean.py"]["violations_count"] == 0


def test_the_single_file_json_of_check_has_no_files_and_no_count(tmp_path, monkeypatch, capsys):
    data = _json(monkeypatch, capsys, _project(tmp_path), "check", "src/app.py")
    assert "files" not in data and "violations_count" not in data
    assert len(data["violations"]) == 2


def test_the_readme_names_the_keys_of_the_files_entries():
    readme = " ".join((ROOT / "docs/GUIDE.md").read_text(encoding="utf-8").split())
    assert ("With `--format json`, each entry of `files` gives `file`, `risk_score`, `go_ahead`, `risk_level`, "
            "`violations_count` (the number of the file's violations, which the top-level `violations` list holds), "
            "and `skipped_checks`, with `score_points` when the file's violations add points, `block_reason` when "
            "the file does not pass, and `analysis_mode` when a check ran for the file; the `files` entries of "
            "`report --format json` give the first five and `skipped_checks`, and, in a directory report, "
            "`score_points`, `block_reason` and `analysis_mode` as these do.") in readme
