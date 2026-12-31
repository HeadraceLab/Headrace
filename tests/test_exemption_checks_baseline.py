"""The baseline and exemptions that name their checks (W19, ruling D8 of 2026-11-20).

Where the entries of exempt files are dropped today, the entries of a partly exempt file are dropped for the exempted
checks only: headrace baseline --update and --force drop them on a line of their own (not as fixed) and keep the
file's other entries, and the gates do not count them as fixed.
"""
import json
import sys

import pytest

from headrace import cli

BAD = "def badName():\n    return 2\n"
BASELINE = ".headrace/baseline.json"
DROPPED = "removed {n} for the checks their exemptions name: {files}\n"
RULES = "exemptions:\n  - pattern: 'src/a.py'\n    reason: frozen\n    checks: [naming]\n"


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


@pytest.fixture
def project(tmp_path, monkeypatch, capsys):
    """src/a.py and src/b.py with a naming and a test_presence finding each in the baseline; then rules that exempt
    src/a.py from naming"""
    root = tmp_path / "p"
    for rel in ("src/a.py", "src/b.py"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(BAD.replace("bad", rel[4]), encoding="utf-8")
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    monkeypatch.chdir(root)
    assert _run(monkeypatch, capsys, "baseline")[1] == "created .headrace/baseline.json: 4 findings in 2 files\n"
    (root / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    return root


def _entries(root):
    return sorted((e["file"], e["type"]) for e in json.loads((root / BASELINE).read_text(encoding="utf-8"))["findings"])


def test_update_drops_the_entries_of_the_exempted_checks_only(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "baseline", "--update")
    assert code == 0 and out == (
        "updated .headrace/baseline.json: removed 0 fixed, lowered 0; 0 new and 0 worsened findings were not added "
        "(use --force to include them)\n" + DROPPED.format(n="1 entry of 1 file", files="src/a.py"))
    assert _entries(project) == [("src/a.py", "test_presence"), ("src/b.py", "naming"), ("src/b.py", "test_presence")]


def test_force_drops_them_too(project, monkeypatch, capsys):
    code, out = _run(monkeypatch, capsys, "baseline", "--force")
    assert code == 0 and out == ("replaced .headrace/baseline.json: 3 findings in 2 files\n"
                                 + DROPPED.format(n="1 entry of 1 file", files="src/a.py"))
    assert _entries(project) == [("src/a.py", "test_presence"), ("src/b.py", "naming"), ("src/b.py", "test_presence")]


def test_the_gates_do_not_count_them_as_fixed(project, monkeypatch, capsys):
    data = json.loads(_run(monkeypatch, capsys, "check", ".", "--format", "json")[1])
    assert {key: data["baseline"][key] for key in ("known", "fixed")} == {"known": 3, "fixed": 0}
    single = json.loads(_run(monkeypatch, capsys, "check", "src/a.py", "--format", "json")[1])
    assert single["baseline"]["fixed"] == 0
