"""explain_violation covers what 0.1.1 adds to the size and dependency checks: container functions
(size.container_severity, and the limit on their own lines), the soft thresholds (size.warn_file_lines, size.warn_function_lines), and forbidden_packages
(per layer and top level); the numbered steps of the check pipeline in core.py run without repeats."""
import re
from pathlib import Path

from headrace.tools.explain_tools import ExplainViolationTool

ROOT = Path(__file__).resolve().parent.parent


def _explain(kind):
    result = ExplainViolationTool().execute_tool(None, {"violation_type": kind, "message": ""})
    return result["explanation"], result["fixes"]


def test_size_explains_container_functions():
    description, fixes = _explain("size")
    text = " ".join([description, *fixes])
    assert "container" in description and "nested functions" in description, description
    assert "size.container_severity" in text, text
    # the designer's answers of 2026-12-06 (the lead's ruling A): a container function is told the function's sentence
    assert any(fix.startswith("for a container function, look at whether the function does more than one thing")
               for fix in fixes), fixes
    assert not any("split" in fix for fix in fixes), fixes


def test_size_explains_that_a_container_is_limited_by_its_own_lines():
    description, fixes = _explain("size")
    assert "own lines" in description and "max_function_lines" in description, description
    assert "size.severity" in description, description
    assert any("container" in fix and "own lines" in fix for fix in fixes), fixes

def test_size_explains_the_soft_thresholds():
    description, fixes = _explain("size")
    for key in ("size.warn_file_lines", "size.warn_function_lines"):
        assert key in description, (key, description)
    assert "info" in description, description
    # the designer's answers of 2026-12-06: the fix line for the early signal is dropped (it told a person to split by a
    # number); the description still names the keys
    assert not any("size.warn_function_lines" in fix for fix in fixes), fixes
    # the file's line too (the lead's reading of "dropped from both"; this assertion goes with e353b8c5 if that is undone)
    assert not any("size.warn_file_lines" in fix for fix in fixes), fixes


def test_dependency_explains_forbidden_packages():
    description, fixes = _explain("dependency")
    assert "forbidden_packages" in description and "package" in description, description
    assert any("package" in fix and "layer" in fix for fix in fixes), fixes
    assert any("replace" in fix and "package" in fix for fix in fixes), fixes


def test_dependency_fix_covers_a_suggestion_that_lists_layers():
    # co-20: the suggestion of a forbidden package names a layer only when exactly one fits and otherwise lists them
    _, fixes = _explain("dependency")
    assert ("for a forbidden package, move the code that uses the package into the layer the suggestion names, or "
            "into one of the layers it lists") in fixes, fixes


def test_new_fixes_follow_the_wording_rules():
    for kind in ("size", "dependency"):
        description, fixes = _explain(kind)
        for text in [description, *fixes]:
            assert text == text.strip() and not text.endswith(".") and text[:1].islower(), text


def test_numbered_pipeline_steps_in_core_do_not_repeat():
    text = (ROOT / "src" / "headrace" / "core.py").read_text(encoding="utf-8")
    # A step's comment stands on its own line or at the end of the line of its check (W19 put steps 1-5 there)
    numbers = [int(n) for n in re.findall(r"# (\d+)\. Check", text)]
    assert sorted(numbers) == list(range(1, len(numbers) + 1)), numbers
