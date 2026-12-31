"""check_dependency with a side in no layer (claim op-35 of 2026-11-20): the answer said "the dependency follows the
layer rules" whenever the layer rules did not forbid the dependency, also when the source or the target belongs to no
layer and so no layer rule was looked at. It now says that no layer dependency rule applies and which side is in no
layer; a dependency between two layers keeps its answer.
"""
from pathlib import Path

from headrace import Headrace
from headrace.tools import get_all_tools

RULES = ("layers:\n  - name: app\n    pattern: 'app/**'\n    forbidden_dependencies: [data]\n"
         "  - name: core\n    pattern: 'core/**'\n  - name: data\n    pattern: 'data/**'\n")
FILES = {
    "pyproject.toml": "[project]\nname = 'flat'\n",
    ".headrace/rules.yaml": RULES,
    "app/main.py": "def run():\n    return 1\n",
    "core/engine.py": "def go():\n    return 1\n",
    "data/store.py": "def get():\n    return 1\n",
    "tools/gen.py": "def make():\n    return 1\n",
    "settings.py": "DEBUG = True\n",
}


def _guard(root: Path) -> Headrace:
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _ask(guard: Headrace, source: str, target: str) -> dict:
    tool = next(t for t in get_all_tools() if t.get_name() == "check_dependency")
    return tool.execute_tool(guard, {"source": source, "target": target})


def test_a_source_in_no_layer_says_no_layer_dependency_rule_applies(tmp_path):
    result = _ask(_guard(tmp_path), "tools/gen.py", "core/engine.py")
    assert result["source_layer"] == "unknown" and result["is_forbidden"] is False
    assert result["recommendation"] == "no layer dependency rule applies: the source is in no layer"


def test_a_target_in_no_layer_says_no_layer_dependency_rule_applies(tmp_path):
    result = _ask(_guard(tmp_path), "core/engine.py", "settings.py")
    assert result["target_layer"] == "unknown" and result["is_forbidden"] is False
    assert result["recommendation"] == "no layer dependency rule applies: the target is in no layer"


def test_both_sides_in_no_layer(tmp_path):
    result = _ask(_guard(tmp_path), "tools/gen.py", "settings.py")
    assert result["recommendation"] == ("no layer dependency rule applies: neither the source nor the target is in "
                                        "a layer")


def test_two_layers_keep_their_answers(tmp_path):
    guard = _guard(tmp_path)
    assert _ask(guard, "core/engine.py", "data/store.py")["recommendation"] == "the dependency follows the layer rules"
    assert _ask(guard, "app/main.py", "data/store.py")["recommendation"] == (
        "the layer rules forbid this dependency; decouple through an interface")


def test_the_readme_gives_the_answers():
    text = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("when the source or the target is in no layer and nothing forbids the dependency, the recommendation is "
            "`no layer dependency rule applies: the source is in no layer`, `no layer dependency rule applies: the "
            "target is in no layer`, or `no layer dependency rule applies: neither the source nor the target is in a "
            "layer`") in text


def test_the_changelog_says_what_the_code_does():
    """Low finding on fix/designer-b: the entry read "so that no layer rule was looked at". Planted change: the old
    wording back"""
    text = (Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in text.splitlines() if line.startswith("- `check_dependency` answered"))
    assert ("- `check_dependency` answered \"the dependency follows the layer rules\" also when the source or the "
            "target is in no layer, where no layer dependency rule applies.") in entry
    assert "was looked at" not in entry
