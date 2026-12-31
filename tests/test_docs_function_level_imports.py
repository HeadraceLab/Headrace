"""Function-level imports are dependencies, and GUIDE.md and CONFIG.md say so (ruling D7 of 2026-11-12).

No behaviour changes: a Python import inside a function body counts like a top-level import, for file-level and
layer-level cycles and for the layer check (verify-A V13). The two documents state it in one sentence, GUIDE.md
beside the `if TYPE_CHECKING:` rule and CONFIG.md beside the layer-level cycles; the behaviour test keeps the sentence
true.
"""
from pathlib import Path

from headrace import Headrace

ROOT = Path(__file__).resolve().parents[1]
SENTENCE = ("In Python, an import inside a function body counts like a top-level import, for file-level and "
            "layer-level cycles and for the layer check.")
RULES = """layers:
  - name: top
    pattern: "pkg/a.py"
    forbidden_dependencies: []
  - name: lazy
    pattern: "pkg/b.py"
    forbidden_dependencies: [top]
"""


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def test_readme_states_it_beside_the_type_checking_rule():
    text = _text("docs/GUIDE.md")
    rule = "imports placed under `if TYPE_CHECKING:` are not counted as dependencies in the scan results"
    assert rule in text and SENTENCE in text
    assert 0 < text.index(SENTENCE) - text.index(rule) < 200


def test_config_md_states_it_beside_the_layer_level_cycles():
    text = _text("CONFIG.md")
    cycles = ("Circular dependencies between layers (layer-level cycles) are computed from the imports in the scan "
              "results and appear in `suggest_refactoring`, `visualize_cycles`, and `dependency_report`. " + SENTENCE)
    assert cycles in text


def test_a_function_level_import_is_a_cycle_edge_and_a_layer_dependency(tmp_path):
    files = {
        "pyproject.toml": "",
        "pkg/__init__.py": "",
        "pkg/a.py": "from . import b\n\n\ndef use():\n    return b.helper()\n",
        "pkg/b.py": "def helper():\n    from . import a\n    return a\n",
        ".headrace/rules.yaml": RULES,
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    guard = Headrace(str(tmp_path))
    cycles = sorted(map(sorted, guard.get_dependency_report()["cycles"]))
    assert cycles == [["lazy", "top"], ["pkg/a.py", "pkg/b.py"]]  # the layer-level and the file-level cycle
    dependency = [v for v in guard.check_file("pkg/b.py").violations if v.type == "dependency"]
    assert [(v.severity, v.line) for v in dependency] == [("error", 2)]
