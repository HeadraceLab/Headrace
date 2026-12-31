"""Rework B3-3 (review of batch 3, L1-3): the subject of a function finding names its enclosing class or function
where the language's records give one (Python's syntax tree), so a new long B.run cannot pass as the known A.run,
and a grown method cannot hide behind a shrunk one of the same name."""
import json
import sys

from headrace import cli
from headrace.guard import Headrace


def _method(cls, lines):
    return f"class {cls}:\n    def run(self):\n" + "".join(f"        x{i} = {i}\n" for i in range(lines - 2)) \
        + "        return 0\n\n\n"


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    return cli.main(), capsys.readouterr().out


def _baseline(tmp_path, monkeypatch, capsys, text):
    (tmp_path / "mod.py").write_text(text, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert _run(monkeypatch, capsys, "baseline")[0] == 0
    return json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]


def test_the_baseline_names_the_class_of_a_method(tmp_path, monkeypatch, capsys):
    entries = _baseline(tmp_path, monkeypatch, capsys, _method("A", 100) + _method("B", 10))
    assert [e["subject"] for e in entries if e["type"] == "size"] == ["function 'A.run'"]


def test_a_new_long_method_of_another_class_is_new(tmp_path, monkeypatch, capsys):
    _baseline(tmp_path, monkeypatch, capsys, _method("A", 100) + _method("B", 10))
    (tmp_path / "mod.py").write_text(_method("A", 10) + _method("B", 95), encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("mod.py")
    size = [v for v in result.violations if v.type == "size"]
    assert [v.baseline for v in size] == ["new"] and result.baseline["fixed"] == 1
    assert result.risk_score == 10  # the new warning; the known test_presence finding counts nothing


def test_a_grown_method_cannot_hide_behind_a_shrunk_one(tmp_path, monkeypatch, capsys):
    _baseline(tmp_path, monkeypatch, capsys, _method("A", 100) + _method("B", 80))
    (tmp_path / "mod.py").write_text(_method("B", 100) + _method("A", 80), encoding="utf-8")
    result = Headrace(str(tmp_path)).check_file("mod.py")
    marks = [(v.line, v.baseline, getattr(v, "was", None)) for v in result.violations if v.type == "size"]
    assert marks == [(2, "worsened", 80), (105, "known", None)]  # B.run grew from 80 to 100; A.run shrank


def test_a_top_level_function_keeps_its_bare_name(tmp_path, monkeypatch, capsys):
    text = "def long_one():\n" + "".join(f"    x{i} = {i}\n" for i in range(80))  # past the range of Python's function limit (design A)
    entries = _baseline(tmp_path, monkeypatch, capsys, text)
    assert "function 'long_one'" in [e["subject"] for e in entries]
