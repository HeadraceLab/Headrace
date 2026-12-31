"""thresholds.overrides in the results lists at most the first 20 patterns of size.overrides, and overrides_count
gives their number when there are more (follow-up tail T6, wishlist F6: a thousand entries made every result large);
the text line keeps its count; results of a project with 20 or fewer entries are as before.

The baseline's snapshot of the size limits leaves overrides_count out, as it leaves source out (ruling W-1 of the
follow-up tails): it holds every entry of size.overrides with its limits, so a baseline of a project with more than
20 entries is read as taken under the same limits, and a changed limit of an entry beyond the 20th still shows."""
import json
import sys

import pytest

from headrace import Headrace
from headrace.baseline import OTHER_LIMITS, render, snapshot_thresholds
from headrace.cli import main

from _size_limits import CLASS, FILE, FUNCTION, limit


def _project(tmp_path, count):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    entries = "".join(f"    - pattern: \"gen{i}/**\"\n      max_file_lines: 900\n" for i in range(count))
    (root / ".headrace" / "rules.yaml").write_text("size:\n  overrides:\n" + entries, encoding="utf-8")
    return root


def test_more_than_twenty_overrides_are_listed_with_their_count(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, 25)
    thresholds = Headrace(str(root)).thresholds
    assert thresholds["overrides"] == [f"gen{i}/**" for i in range(20)] and thresholds["overrides_count"] == 25
    result = Headrace(str(root)).check_file("src/app.py")
    assert result.thresholds["overrides"] == [f"gen{i}/**" for i in range(20)]
    assert result.thresholds["overrides_count"] == 25
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "src/app.py"])
    main()
    assert "25 size overrides" in capsys.readouterr().out


@pytest.mark.parametrize("count", [1, 20])
def test_twenty_or_fewer_overrides_are_listed_as_before(tmp_path, count):
    thresholds = Headrace(str(_project(tmp_path, count))).thresholds
    assert thresholds["overrides"] == [f"gen{i}/**" for i in range(count)] and "overrides_count" not in thresholds


# ---------- the baseline's snapshot under more than 20 overrides (ruling W-1) ----------

LIMITS = {"max_file_lines": limit("python", FILE), "max_function_lines": limit("python", FUNCTION),
          "max_class_methods": limit("python", CLASS), "warn_file_lines": None, "warn_function_lines": None,
          "range_percent": 10}  # Python's built-in limits (design A)


def _entries(count):
    """The entries of size.overrides as a baseline's snapshot holds them: each pattern with its limits"""
    return [{"pattern": f"gen{i}/**", "max_file_lines": 900} for i in range(count)]


def _with_files(root, count):
    """The project with a file under every override and one known finding (a function of 62 lines)"""
    for i in range(count):
        (root / f"gen{i}").mkdir()
        (root / f"gen{i}" / "x.py").write_text("x = 1\n", encoding="utf-8")
    body = "".join(f"    x_{i} = {i}\n" for i in range(60))
    (root / "src" / "big.py").write_text("def big():\n" + body + "    return x_0\n", encoding="utf-8")
    return root


def _cli(root, monkeypatch, capsys, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = main()
    return code, capsys.readouterr().out


def _rules_check(root, monkeypatch, capsys):
    """What rules check says about the size limits of the baseline"""
    out = _cli(root, monkeypatch, capsys, "rules", "check", "--format", "json")[1]
    return [item for item in json.loads(out) if item["message"] == OTHER_LIMITS]


def _stored(root):
    return json.loads((root / ".headrace" / "baseline.json").read_text(encoding="utf-8"))


def test_a_baseline_taken_with_25_overrides_gives_no_size_limits_warning(tmp_path, monkeypatch, capsys):
    root = _with_files(_project(tmp_path, 25), 25)
    assert _cli(root, monkeypatch, capsys, "baseline")[0] == 0
    stored = _stored(root)
    assert any(entry["file"] == "src/big.py" for entry in stored["findings"])
    assert stored["thresholds"] == {**LIMITS, "overrides": _entries(25)}  # no overrides_count, no source
    assert _rules_check(root, monkeypatch, capsys) == []


def test_a_snapshot_stored_without_the_count_compares_equal_to_todays(tmp_path, monkeypatch, capsys):
    """A baseline file whose snapshot holds the limits and the 25 entries and no overrides_count (as every baseline
    was written before the results listed at most 20 patterns) is one taken under today's limits"""
    root = _with_files(_project(tmp_path, 25), 25)
    stored = {**LIMITS, "overrides": _entries(25)}
    (root / ".headrace" / "baseline.json").write_text(render([], stored, "2026-11-13T00:00:00Z"), encoding="utf-8")
    assert _rules_check(root, monkeypatch, capsys) == []
    guard = Headrace(str(root))
    assert snapshot_thresholds(guard.thresholds, guard.size_checker.override_settings()) == stored
    assert _cli(root, monkeypatch, capsys, "baseline", "--update")[0] == 0
    assert _stored(root)["thresholds"] == stored and _rules_check(root, monkeypatch, capsys) == []


def test_a_changed_limit_of_the_23rd_override_still_gives_the_warning(tmp_path, monkeypatch, capsys):
    """The 23rd entry is not among the 20 patterns the results list; the snapshot holds it with its limits"""
    root = _with_files(_project(tmp_path, 25), 25)
    assert _cli(root, monkeypatch, capsys, "baseline")[0] == 0
    assert _rules_check(root, monkeypatch, capsys) == []
    rules = root / ".headrace" / "rules.yaml"
    before = rules.read_text(encoding="utf-8")
    entry = '    - pattern: "gen22/**"\n      max_file_lines: {limit}\n'
    assert before.count(entry.format(limit=900)) == 1
    rules.write_text(before.replace(entry.format(limit=900), entry.format(limit=800)), encoding="utf-8")
    assert _rules_check(root, monkeypatch, capsys) == [{"level": "warning", "message": OTHER_LIMITS,
                                                       "file": ".headrace/baseline.json"}]
