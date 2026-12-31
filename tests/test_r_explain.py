"""explain_violation on the R findings (review round 1, F14 and F43): each explanation names the findings its type
carries, as the checks report them.

Each docstring names the mutant (an edit of tools/explain_tools.py) the test catches.
"""
from headrace.tools.explain_tools import ExplainViolationTool

EXPLAIN = ExplainViolationTool.VIOLATION_EXPLANATIONS


def _text(kind: str) -> str:
    entry = EXPLAIN[kind]
    return entry["description"] + "\n" + "\n".join(entry["common_fixes"])


def test_the_numbered_file_prefix_is_explained_under_naming():
    """The execution-order prefix of r.numbered_files is a naming finding at info (checkers.r_structure._numbered),
    so the naming explanation carries it and its fix, and the script_structure one does not. Mutant: the sentence
    left under script_structure (review F14)"""
    from headrace.checkers.r_structure import NUMBERED_MESSAGE
    assert "let an entry point or a pipeline order the steps" in NUMBERED_MESSAGE
    assert "r.numbered_files" in EXPLAIN["naming"]["description"]
    assert any("entry point or a pipeline order the steps" in fix for fix in EXPLAIN["naming"]["common_fixes"])
    assert "numbered" not in _text("script_structure") and "execution-order" not in _text("script_structure")


def test_the_script_structure_explanation_names_the_missing_entry_point():
    """An entry point of r.entry_points that does not exist is a script_structure finding (MISSING_ENTRY_MESSAGE),
    named in the description with its fix. Mutant: the requirement left out (review F14)"""
    from headrace.checkers.r_structure import MISSING_ENTRY_MESSAGE
    assert MISSING_ENTRY_MESSAGE == "entry point {path} does not exist"
    assert "an entry point of r.entry_points that does not exist" in EXPLAIN["script_structure"]["description"]
    assert any("r.entry_points" in fix and "create" in fix for fix in EXPLAIN["script_structure"]["common_fixes"])


def test_the_implicit_global_explanation_names_the_entry_file_order():
    """The order finding of an entry file (checkers.r_globals._entry_finding: "<entry> sources this file before
    <file>, which defines '<name>'"), a standalone Shiny application among the entry files, and the save()/load()
    order ("... before <file>, which writes <file>") are named in the description with its fix. Mutants: the case
    left out (review F43); the Shiny application or the written file left out (round 2 G18)"""
    import inspect
    from headrace.checkers import r_globals
    source = inspect.getsource(r_globals)
    assert "sources this file before {first}, which defines" in source
    assert "an entry file (r.entry_points, _targets.R, a standalone Shiny application) sources this file before the " \
           "file that defines or writes the name" in EXPLAIN["implicit_global"]["description"]
    assert "the Shiny application in" in source and "sources this file before {first}, which \"\n" in source
    assert "source the defining file earlier in the entry file, or use the name inside a function" \
        in EXPLAIN["implicit_global"]["common_fixes"]


def test_the_script_structure_explanation_names_the_data_read_of_targets_r():
    """The _targets.R data read at definition time is a script_structure finding (r_targets.TARGETS_READS_MESSAGE),
    named in the description with its fix. Mutant: the finding left out (round 2 G18)"""
    from headrace.checkers.r_targets import TARGETS_READS_MESSAGE
    assert TARGETS_READS_MESSAGE == "_targets.R reads data at definition time; make it a target"
    assert "an assignment in _targets.R that reads data when the file runs" in EXPLAIN["script_structure"]["description"]
    assert "read the data in a target (tar_target()) instead of at the top of _targets.R" \
        in EXPLAIN["script_structure"]["common_fixes"]
