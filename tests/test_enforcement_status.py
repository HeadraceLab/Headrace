"""The status of the enforcement layer (headrace.enforcement_status, an EnforcementLayer mixin): what enforcement_status,
enforcement_config and the Python API report."""
import json
from pathlib import Path

from headrace.enforcement import EnforcementLayer


def write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def layer_of(root: Path, enforcement=None) -> EnforcementLayer:
    write(root / "pyproject.toml", "")
    if enforcement is not None:
        write(root / ".headrace" / "enforcement.json", json.dumps(enforcement))
    return EnforcementLayer(str(root))


def test_the_status_names_the_rules_and_the_configuration_file(tmp_path):
    status = layer_of(tmp_path / "p").get_status()
    assert status["enabled"] is True and status["rules_count"] == 3 and status["config_path"] is None
    assert [r["name"] for r in status["rules"]] == ["pre_write_check", "post_write_verify", "critical_violations"]
