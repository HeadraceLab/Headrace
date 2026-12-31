"""The usage example (examples/example_usage.py), which the README points to: run on a small project, it prints its
five numbered steps and the summaries of its two checks of new code, and main calls one function per step
(self-compliance design E-rest, the example section). The example is loaded by path, as it is no package module."""
import importlib.util
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "example_usage.py"
STEPS = ("_scan", "_check_new_code", "_suggest", "_check_file")


@pytest.fixture
def example(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("example_usage_under_test", EXAMPLE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    monkeypatch.setattr(module, "PROJECT_ROOT", tmp_path)
    return module


def test_the_example_prints_its_steps_and_the_two_check_summaries(example, capsys):
    """Planted change: the step that checks well-written code left out"""
    example.main()
    lines = capsys.readouterr().out.splitlines()
    headings = ["=== Headrace example ===", "1. Scan the project structure", "2. Check new code (naming conventions)",
                "3. Check new code (follows the conventions)", "4. Suggested refactoring targets",
                "5. Architecture analysis"]
    assert [line for line in lines if line in headings] == headings
    assert "   Files: 1" in lines and "   Functions: 1" in lines and "   Classes: 0" in lines
    assert "   - [warning] function name 'getUserData' does not follow the naming convention" in lines
    summaries = [line for line in lines if line.startswith("   Result: ")]
    assert summaries[:2] == ["   Result: ✅ low risk (15/100): 0 errors, 1 warning, 1 info",
                             "   Result: ✅ low risk (5/100): 0 errors, 0 warnings, 1 info"]
    assert summaries[2] == "   Result: ❌ file does not exist: src/headrace/guard.py"


def test_main_calls_one_function_per_step_in_order(example, monkeypatch):
    """Planted change: two steps called in the other order"""
    calls = []
    for name in STEPS:
        monkeypatch.setattr(example, name, lambda guard, name=name: calls.append((name, type(guard).__name__)))
    example.main()
    assert calls == [(name, "Headrace") for name in STEPS]
