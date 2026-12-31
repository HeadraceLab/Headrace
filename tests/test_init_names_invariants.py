"""The invariant of the names proposal over the mixed projects of tests/init_invariants.py (guard 4; the review's H1
of stream init-names): a file's test-file finding changes only through a pattern of its own family's names, and no
file gains one, comparing the first check after `init --no-proposals` (main's file) with the one after `init`, in
the environment the suite runs in (both environments run it). Mutants: a candidate kept on a gain in another
family's file; the candidates' gains measured against no list"""
import json

import pytest
import yaml

from init_invariants_names import foreign_changes, names_files, names_grid
from proposal_projects import write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)
from test_init_proposals_trial import run


def _failing(monkeypatch, capsys, root) -> dict:
    _, out = run(monkeypatch, capsys, "check", str(root), "--format", "json")
    found = {item["file"] for item in json.loads(out)["violations"] if item["type"] == "test_presence"}
    return {rel: rel in found for rel in found}


@pytest.mark.parametrize("name", names_grid())
def test_a_finding_changes_only_through_its_own_familys_names(name, tmp_path, monkeypatch, capsys):
    files = names_files(name)
    for label in ("n", "w"):
        for rel, text in files.items():
            write(tmp_path / label, rel, text)
    assert run(monkeypatch, capsys, "init", str(tmp_path / "n"), "--no-proposals")[0] == 0
    assert run(monkeypatch, capsys, "init", str(tmp_path / "w"))[0] == 0
    rules = yaml.safe_load((tmp_path / "w" / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    patterns = (rules.get("test_presence") or {}).get("patterns") or []
    patterns = patterns.get("append", []) if isinstance(patterns, dict) else patterns  # the append form (append)
    before, after = _failing(monkeypatch, capsys, tmp_path / "n"), _failing(monkeypatch, capsys, tmp_path / "w")
    assert foreign_changes(list(files), before, after, patterns) == {}
    # a project whose gain nothing of another family disturbs gets the list
    if name.endswith("-1000"):
        assert patterns, name


def test_the_grid_mixes_the_families_both_ways():
    assert len(names_grid()) == 3 * 16
    assert "web/core.js" in names_files("names/python-0100") and "tests/menu.test.js" in names_files("names/python-0001")
