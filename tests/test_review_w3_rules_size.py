"""Review round 2, W3-11 (generate_rules produces enforceable rules) and W3-14 (line and method counts)."""
from pathlib import Path


from headrace.checkers.dependency import DependencyChecker
from headrace.checkers.size import SizeChecker
from headrace.config import ConfigManager


def _tree(root: Path, dirs):
    for d in dirs:
        (root / d).mkdir(parents=True, exist_ok=True)
    return root


# ---------- W3-11 ----------

def test_generated_rules_are_consistent_and_enforceable(tmp_path):
    root = _tree(tmp_path, ["src/views", "src/services", "src/repositories", "src/models",
                            ".venv/lib/python3.12/site-packages/django/views", "build_tools/x",
                            "node_modules/pkg/models", ".hidden/services"])
    (root / ".venv" / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")
    layers = ConfigManager(root).generate_rules()["layers"]
    names = [layer["name"] for layer in layers]
    assert len(names) == len(set(names))
    assert {f for layer in layers for f in layer["forbidden_dependencies"]} <= set(names)
    patterns = " ".join(layer["pattern"] for layer in layers)
    assert ".venv" not in patterns and "node_modules" not in patterns and ".hidden" not in patterns
    assert all(p.strip().endswith("/**") for layer in layers for p in layer["pattern"].split(","))
    checker = DependencyChecker(layers)
    assert len(checker.check("src/services/s.py", "from src.views.page import show\n", {})) == 1
    assert len(checker.check("src/views/v.py", "from src.repositories.repo import get\n", {})) == 1
    assert checker.check("src/models/m.py", "from src.views.page import show\n", {}) == []


def test_same_layer_from_several_directories_is_merged(tmp_path):
    root = _tree(tmp_path, ["src/views", "app/controllers", "src/services"])
    layers = ConfigManager(root).generate_rules()["layers"]
    presentation = [layer for layer in layers if layer["name"] == "presentation"]
    assert len(presentation) == 1
    assert {p.strip() for p in presentation[0]["pattern"].split(",")} == {"src/views/**", "app/controllers/**"}
    checker = DependencyChecker(layers)
    assert checker._get_layer("app/controllers/c.py") == "presentation"
    assert len(checker.check("src/services/s.py", "from app.controllers.c import x\n", {})) == 1


def test_forbidden_dependencies_only_name_generated_layers(tmp_path):
    root = _tree(tmp_path, ["src/views", "src/models"])
    layers = {layer["name"]: layer for layer in ConfigManager(root).generate_rules()["layers"]}
    assert set(layers) == {"presentation", "models"}
    assert layers["presentation"]["forbidden_dependencies"] == []


def test_project_root_itself_is_not_a_layer(tmp_path):
    root = _tree(tmp_path / "models", ["src/views"])
    layers = ConfigManager(root).generate_rules()["layers"]
    assert [layer["pattern"] for layer in layers] == ["src/views/**"]


def test_generated_rules_are_deterministic(tmp_path):
    root = _tree(tmp_path, ["b/views", "a/views", "c/services", "a/dao"])
    first = ConfigManager(root).generate_rules()["layers"]
    assert first == ConfigManager(root).generate_rules()["layers"]
    presentation = next(layer for layer in first if layer["name"] == "presentation")
    assert presentation["pattern"] == "a/views/**, b/views/**"


# ---------- W3-14 ----------

def test_line_count_matches_wc():
    code = "".join(f"x{i} = {i}\n" for i in range(500))
    assert SizeChecker({"max_file_lines": 500}).check(code) == []
    over = SizeChecker({"max_file_lines": 499}).check(code)
    assert len(over) == 1 and "(500 lines)" in over[0].message
    assert SizeChecker({"max_file_lines": 0}).check("") == []


def test_class_method_count_is_direct_methods_only():
    closures = "class Service:\n" + "".join(
        f"    def m{i}(self):\n        def inner():\n            pass\n        return inner\n" for i in range(11))
    assert SizeChecker({}).check(closures) == []
    nested = ("class Outer:\n    def a(self):\n        pass\n    async def b(self):\n        pass\n"
              "    class Inner:\n" + "".join(f"        def i{i}(self):\n            pass\n" for i in range(5)))
    result = [v for v in SizeChecker({"max_class_methods": 2}).check(nested) if "class " in v.message]
    assert [v.message.split("'")[1] for v in result] == ["Inner"]
    assert "(5 methods)" in result[0].message
    over = SizeChecker({"max_class_methods": 1}).check("class A:\n    def x(self):\n        pass\n    def y(self):\n        pass\n")
    assert len(over) == 1 and "(2 methods)" in over[0].message and over[0].line == 1
