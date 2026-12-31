"""The reach of the shared rules lives in config_reach (moved out of config_infer_families so that RuleUI's fallback
reads it without an import cycle); config_infer_families re-exports every name, so its callers keep working."""
import headrace.config_infer_families as families
import headrace.config_reach as reach

NAMES = ("tree_families", "reach_language", "scanning_reach", "reach_by_files", "_reach_without_the_key", "_fresh_index")


def test_config_infer_families_re_exports_the_reach():
    assert [getattr(families, name) is getattr(reach, name) for name in NAMES] == [True] * len(NAMES)


def test_config_reach_imports_no_rule_ui():
    """The point of the move: the module RuleUI reads the reach from does not import rule_ui (the cycle)"""
    import inspect
    imports = [line for line in inspect.getsource(reach).splitlines() if line.strip().startswith(("from ", "import "))]
    assert imports and not [line for line in imports if "rule_ui" in line]
