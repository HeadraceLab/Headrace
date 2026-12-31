"""forbidden_packages: an item that holds a comma or a wildcard (* ? [) names no package, as any other invalid item;
dropping it would forbid less than was written, so it is a refusal of the rules file (design K1, line A1), whose
reason names every such item, and headrace rules check reports it as an error."""
import logging
import sys
from pathlib import Path

import pytest

from headrace.cli import main
from headrace.config import ConfigManager

LAYER = "layers:\n  - name: views\n    pattern: 'src/views/**'\n    forbidden_packages: {value}\n"


def _rules(root: Path, text: str) -> Path:
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def _refusals(caplog):
    return [m for m in _warnings(caplog) if m.startswith("rules file cannot be loaded, a mistake in it would loosen")]


@pytest.mark.parametrize("bad", ["a,b", "x*", "y?", "z[ab]", "@scope/*", "lodash/[fp]"])
def test_an_item_with_a_comma_or_a_wildcard_is_a_refusal(tmp_path, caplog, bad):
    """It names no package: a refusal of the rules file (design K1, line A1), which names the item"""
    _rules(tmp_path, LAYER.format(value=f"[sqlalchemy, '{bad}']"))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        manager = ConfigManager(tmp_path)
        manager.config
    assert manager.loaded_from is None and len(_refusals(caplog)) == 1, _warnings(caplog)
    import yaml  # the value as YAML writes it
    written = yaml.safe_dump(["sqlalchemy", bad], default_flow_style=True).strip()
    assert (f"(layers[1].forbidden_packages at line 4 is {written}, which holds what names no package: "
            f"'{bad}'; a right value is ") in _refusals(caplog)[0], _refusals(caplog)


def test_the_refusal_names_every_item_that_names_no_package_in_order(tmp_path, caplog):
    _rules(tmp_path, LAYER.format(value="['a,b', sqlalchemy, 'x*', 3, '', requests]"))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).config
    assert len(_refusals(caplog)) == 1 and "which holds what names no package: 'a,b', 'x*', 3, ''; " in \
        _refusals(caplog)[0], _warnings(caplog)


@pytest.mark.parametrize("value, dropped", [("[requests, 'lib*']", "'lib*'"), ("'requests, lib?'", "'lib?'")])
def test_top_level_items_with_a_wildcard_are_a_refusal(tmp_path, caplog, value, dropped):
    _rules(tmp_path, f"forbidden_packages: {value}\n")
    with caplog.at_level(logging.WARNING, logger="headrace"):
        ConfigManager(tmp_path).config
    assert len(_refusals(caplog)) == 1 and "(forbidden_packages at line 1 is " in _refusals(caplog)[0] and \
        f"which holds what names no package: {dropped}; " in _refusals(caplog)[0], _warnings(caplog)


def test_rules_check_reports_the_refusal_as_an_error(tmp_path, monkeypatch, capsys):
    (tmp_path / "src" / "views").mkdir(parents=True)
    (tmp_path / "src" / "views" / "page.py").write_text("x = 1\n", encoding="utf-8")
    _rules(tmp_path, LAYER.format(value="['a,b', sqlalchemy]"))
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(tmp_path)])
    assert main() == 1
    errors = [line for line in capsys.readouterr().out.splitlines() if line.startswith("error: ")]
    assert len(errors) == 1 and "would loosen the gate" in errors[0] and "names no package: 'a,b'" in errors[0], errors
