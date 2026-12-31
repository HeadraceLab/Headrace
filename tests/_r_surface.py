"""Helpers shared by tests/test_r_surface.py and tests/test_r_surface_templates.py: writing the files of a
project and the rules generate_rules writes for a template."""
from pathlib import Path

from headrace.cli_commands import lint_rules


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _findings(root: Path):
    return [(f["level"], f["message"]) for f in lint_rules(root)]


def _generated(root: Path, template=None):
    from headrace.config import ConfigManager
    return ConfigManager(root, language="r").generate_rules(template=template)
