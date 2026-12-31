"""CONFIG.md's layer section has a short example: a module and the modules split out of it are one layer when the
layer lists both patterns, and imports inside one layer are no violation (ruling V7 of the follow-up round of
2026-11-13). The example is run as written."""
import re
from pathlib import Path

import pytest
import yaml

from headrace import Headrace

ROOT = Path(__file__).resolve().parents[1]
HEADING = "### A module and the modules split out of it"


def _section() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    layers = text[text.index("## 2. Layers (`layers`)"):text.index("## 3. Naming (`naming`)")]
    assert HEADING in layers
    start = layers.index(HEADING)
    end = layers.find("\n### ", start + 1)
    return layers[start:end if end > 0 else None]


def _example_rules() -> str:
    match = re.search(r"```yaml\n(.*?)```", _section(), re.S)
    assert match, "the section holds a yaml example"
    return match.group(1)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(_example_rules(), encoding="utf-8")
    files = {
        "src/billing.py": "from src.billing_tax import tax\nfrom src.billing_invoices import invoice\n\n\n"
                          "def bill():\n    return tax() + invoice()\n",
        "src/billing_tax.py": "from src.billing_invoices import invoice\n\n\ndef tax():\n    return invoice()\n",
        "src/billing_invoices.py": "def invoice():\n    return 1\n",
        "src/views/page.py": "def show():\n    return 1\n",
    }
    for rel, code in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(code, encoding="utf-8")
    return root


def test_the_example_puts_the_module_and_its_parts_in_one_layer(project):
    rules = yaml.safe_load(_example_rules())
    layer = rules["layers"][0]
    assert isinstance(layer["pattern"], list) and len(layer["pattern"]) == 2
    assert layer["name"] not in layer["forbidden_dependencies"]


@pytest.mark.parametrize("rel", ["src/billing.py", "src/billing_tax.py"])
def test_imports_inside_the_layer_are_no_violation(project, rel):
    result = Headrace(str(project)).check_file(rel)
    assert [v for v in result.violations if v.type == "dependency"] == [], result.violations
    assert "layer dependencies (the file matches no layer)" not in result.skipped_checks


def test_an_import_of_a_forbidden_layer_is_still_one(project):
    code = "from src.views.page import show\n\n\ndef bill():\n    return show()\n"
    result = Headrace(str(project)).check_new_code("src/billing_extra.py", code)
    assert [v.type for v in result.violations if v.type == "dependency"] == ["dependency"]


def test_the_section_says_so():
    text = " ".join(_section().split())
    assert "are one layer when the layer lists the patterns of both" in text
    assert "An import between two files of one layer is no layer violation" in text
