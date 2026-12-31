"""With a scope, check still warns about a layer whose files in scope all belong to an earlier layer.

check leaves out a layer that lies outside scope (its pattern matches no file in scope but some file outside it).
A layer whose pattern does match files in scope, all of them taken by an earlier layer, is a mistake in the pattern or
the layer order whatever it matches outside scope, so check warns about it as it does without a scope; headrace rules
check reports the same layer ("every file its pattern matches belongs to an earlier layer").
"""
import logging
import sys
from pathlib import Path

from headrace import Headrace
from headrace.cli import main

LAYERS = """\
layers:
  - name: views
    pattern: "src/views/**"
  - name: admin
    pattern: "**/admin/**"
scope: ["src/views/**"]
"""


def _project(root: Path, rules: str = LAYERS) -> Path:
    for rel in ("pyproject.toml", "src/views/page.py", "src/views/admin/panel.py", "tools/admin/script.py"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("" if rel.endswith(".toml") else "def run():\n    return 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _layer_warnings(caplog):
    return [r.getMessage() for r in caplog.records
            if r.levelno >= logging.WARNING and "matches none of the scanned files" in r.getMessage()]


def test_check_warns_about_a_layer_whose_files_in_scope_belong_to_an_earlier_layer(tmp_path, caplog):
    _project(tmp_path)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(tmp_path)).check_file("src/views/page.py")
    warned = _layer_warnings(caplog)
    assert len(warned) == 1 and "'admin'" in warned[0], warned


def test_check_leaves_out_a_layer_that_matches_only_files_outside_scope(tmp_path, caplog):
    _project(tmp_path, LAYERS.replace('"**/admin/**"', '"tools/**"'))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        Headrace(str(tmp_path)).check_file("src/views/page.py")
    assert _layer_warnings(caplog) == []


def test_rules_check_reports_the_same_layer(tmp_path, monkeypatch, capsys):
    _project(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(tmp_path)])
    main()
    lines = capsys.readouterr().out.splitlines()
    assert "warning: layer 'admin': every file its pattern matches belongs to an earlier layer" in lines


def test_config_says_such_a_layer_is_still_warned_about():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    assert ("a layer whose `pattern` matches files in scope that all belong to an earlier layer is still warned "
            "about") in text
