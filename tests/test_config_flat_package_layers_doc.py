"""CONFIG.md's layer section has a how-to for layering a flat package: a layer for tests, layers given as file lists,
specific layers before the general one, a catch-all last, and one module with its own layer before its neighbours'
(ruling B10 of the wishes of 2026-11-20). The example is run as written, and each statement of the how-to about
what is and is not a violation is checked."""
import re
from pathlib import Path

import pytest
import yaml

from headrace import Headrace

ROOT = Path(__file__).resolve().parents[1]
HEADING = "### Layering a flat package"
PREVIOUS = "### A module and the modules split out of it"

# The invented package of the how-to: eight modules side by side in one directory, each importing what the statements
# of the how-to say it may import
MODULES = {
    "shop/__init__.py": "",
    "shop/util.py": "def money(value):\n    return round(value, 2)\n",
    "shop/models.py": "from shop.util import money\n\n\ndef order(total):\n    return {'total': money(total)}\n",
    "shop/db.py": "from shop.models import order\n\n\ndef save(total):\n    return order(total)\n",
    "shop/pricing.py": "from shop.util import money\n\n\ndef price(value):\n    return money(value)\n",
    "shop/payments.py": "from shop.db import save\nfrom shop.pricing import price\n\n\n"
                        "def pay(value):\n    return save(price(value))\n",
    "shop/orders.py": "from shop.payments import pay\n\n\ndef place(value):\n    return pay(value)\n",
    "shop/cli.py": "from shop.orders import place\nfrom shop.db import save\nfrom shop.util import money\n\n\n"
                   "def main():\n    return place(money(1)), save(1)\n",
    "tests/test_orders.py": "from shop.cli import main\nfrom shop.db import save\nfrom shop.orders import place\n\n\n"
                            "def test_place():\n    assert place(1) == save(1) and main()\n",
}


def _layers_text() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text[text.index("## 2. Layers (`layers`)"):text.index("## 3. Naming (`naming`)")]


def _section() -> str:
    layers = _layers_text()
    assert HEADING in layers
    start = layers.index(HEADING)
    end = layers.find("\n### ", start + 1)
    return layers[start:end if end > 0 else None]


def _example_rules() -> str:
    match = re.search(r"```yaml\n(.*?)```", _section(), re.S)
    assert match, "the section holds a yaml example"
    return match.group(1)


def _write_project(root: Path, rules_text: str) -> Path:
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(rules_text, encoding="utf-8")
    for rel, code in MODULES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(code, encoding="utf-8")
    return root


@pytest.fixture
def project(tmp_path):
    return _write_project(tmp_path / "proj", _example_rules())


def _dependency_messages(result) -> list:
    return [v.message for v in result.violations if v.type == "dependency"]


def test_the_how_to_follows_the_split_module_section():
    layers = _layers_text()
    assert layers.index(PREVIOUS) < layers.index(HEADING) < layers.index("### Glob syntax")


def test_the_example_has_the_parts_the_how_to_names():
    layers = yaml.safe_load(_example_rules())["layers"]
    names = [layer["name"] for layer in layers]
    assert names == ["tests", "cli", "payments", "logic", "storage", "base"]
    assert layers[0]["pattern"] == "tests/**" and layers[0]["forbidden_dependencies"] == []
    for layer in layers[1:-1]:  # the specific layers are file lists
        assert isinstance(layer["pattern"], list) and all("*" not in p for p in layer["pattern"]), layer
    assert layers[-1]["pattern"] == "shop/**", "the catch-all of the package comes last"
    logic = layers[names.index("logic")]
    assert "shop/payments.py" in logic["pattern"] and "storage" in logic["forbidden_dependencies"]
    assert "storage" not in layers[names.index("payments")]["forbidden_dependencies"]
    modules = sorted(rel for rel in MODULES if rel.startswith("shop/"))
    assert len(modules) == 8
    for rel in modules:  # every module of the invented package is named in the how-to
        assert f"`{rel}`" in _section(), rel


@pytest.mark.parametrize("rel", ["shop/payments.py", "shop/cli.py", "tests/test_orders.py", "shop/orders.py",
                                 "shop/db.py", "shop/models.py", "shop/pricing.py"])
def test_the_example_package_has_no_layer_violation(project, rel):
    """payments may import the database, the entry point and the tests every module, and the rest import downwards"""
    result = Headrace(str(project)).check_file(rel)
    assert _dependency_messages(result) == []
    assert not [note for note in result.skipped_checks if note.startswith("layer dependencies")], result.skipped_checks


@pytest.mark.parametrize("rel", ["shop/orders.py", "shop/pricing.py"])
def test_an_import_of_the_database_from_a_neighbour_of_payments_is_reported(project, rel):
    code = "from shop.db import save\n\n\ndef keep(value):\n    return save(value)\n"
    result = Headrace(str(project)).check_new_code(rel, code)
    assert _dependency_messages(result) == [
        "dependency from the 'logic' layer on the 'storage' layer is forbidden (from shop.db import save)"]


def test_an_import_of_the_logic_from_the_database_is_reported(project):
    code = "from shop.orders import place\n\n\ndef save(value):\n    return place(value)\n"
    result = Headrace(str(project)).check_new_code("shop/db.py", code)
    assert _dependency_messages(result) == [
        "dependency from the 'storage' layer on the 'logic' layer is forbidden (from shop.orders import place)"]


@pytest.mark.parametrize("rel", ["shop/models.py", "shop/util.py", "shop/__init__.py"])
def test_the_rest_of_the_package_is_the_catch_all_and_imports_no_other_layer(project, rel):
    code = "from shop.pricing import price\n\n\ndef cost(value):\n    return price(value)\n"
    result = Headrace(str(project)).check_new_code(rel, code)
    assert _dependency_messages(result) == [
        "dependency from the 'base' layer on the 'logic' layer is forbidden (from shop.pricing import price)"]


def test_a_new_module_lands_in_the_catch_all(project):
    code = "from shop.db import save\n\n\ndef refund(value):\n    return save(-value)\n"
    result = Headrace(str(project)).check_new_code("shop/refunds.py", code)
    assert _dependency_messages(result) == [
        "dependency from the 'base' layer on the 'storage' layer is forbidden (from shop.db import save)"]


def test_the_first_match_gives_payments_its_own_layer(tmp_path):
    """With the layer of payments placed after logic, the first match puts payments in logic, and its import of the
    database is reported: the order of the example is what lets payments import it"""
    rules = yaml.safe_load(_example_rules())
    layers = rules["layers"]
    payments = layers.pop([layer["name"] for layer in layers].index("payments"))
    layers.insert([layer["name"] for layer in layers].index("logic") + 1, payments)
    project = _write_project(tmp_path / "proj", yaml.safe_dump(rules))
    result = Headrace(str(project)).check_file("shop/payments.py")
    assert _dependency_messages(result) == [
        "dependency from the 'logic' layer on the 'storage' layer is forbidden (from shop.db import save)"]


def test_the_section_says_so():
    text = " ".join(_section().split())
    for statement in (
            "A file belongs to the first layer whose pattern matches it, so the layers that name single modules come "
            "before the general one, and the catch-all `shop/**` comes last",
            "`shop/payments.py` is in the list of `logic` as well, but its own layer `payments` comes first: it may "
            "import `shop/db.py`, while an import of `shop/db.py` from `shop/orders.py` or `shop/pricing.py` is "
            "reported",
            "The tests and `shop/cli.py` may import every module of the package",
            "an import of `shop/orders.py` from `shop/db.py` is reported",
            "`shop/__init__.py`, `shop/models.py` and `shop/util.py` belong to the catch-all `base`, which may import "
            "no other layer of the package",
            "A new module that no list names, such as `shop/refunds.py`, lands in the catch-all `base` by the same "
            "first-match rule: its imports are judged by the rules of `base`, so its import of `shop/db.py` is "
            "reported, until the module is added to the list of its layer",
            "The repository's own rules file, `.headrace/rules.yaml`, layers Headrace's package in this way and is a full "
            "example"):
        assert statement in text, statement
