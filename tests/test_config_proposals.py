"""config_proposals: the registry and the placement of the entries (stream init-paths; rulings L5, L11)."""
from headrace.config_proposals import REGISTRY, Proposal, placed


def test_the_registry_holds_three_proposals():
    """Generated code has no proposal (the designer's answer 4.3 of reply 10); the candidates of a template come after
    the two path proposals (stream init-candidates, the lead's ruling C2)"""
    assert [row[0] for row in REGISTRY] == ["test_files_size", "vendored_code", "template_candidates"]
    assert REGISTRY[2][1] == "exemptions"


def test_the_keys_take_the_order_of_the_table():
    item = Proposal("vendored_code", "exemptions", [{"pattern": "v/**", "reason": "vendored code"}], 1, 1, 0, 1, [], [])
    rules = placed({"layers": [], "naming": {}, "size": {}, "languages": {}}, [item])
    assert list(rules) == ["layers", "naming", "size", "exemptions", "languages"]
    assert rules["exemptions"][0] is not item.entries[0]


def test_a_note_of_unmeasured_shapes_beside_the_extra_s_note_leaves_the_language_wholly_unmeasured(monkeypatch):
    """Two states meet (class C; engine-matrix, second look N5): where no function of a language is measured here,
    a note of the shapes not measured (C#'s property accessors, Swift's computed properties) does not make the
    language "partly" measured. Whether none is measured is asked of core_analysis_mode.function_length_unmeasured_here,
    the one home of that fact, never read from a note's text: a file of accessors alone has no note of the extra
    (it has no function to measure), and still its language is wholly unmeasured where the extra is absent (the
    lead's ruling of 2026-12-02 evening). Mutant: any note but the extra's makes it partly"""
    from types import SimpleNamespace
    from headrace import core_analysis_mode
    from headrace.config_proposals import _counted
    notes = ["function length for C# (install the tree-sitter extra: python3 -m pip install 'headrace[tree-sitter]')",
             "function length for C# (property accessors are not measured)"]
    result = SimpleNamespace(violations=[], skipped_checks=notes)
    shapes_alone = SimpleNamespace(violations=[], skipped_checks=notes[1:])
    monkeypatch.setattr(core_analysis_mode, "function_length_unmeasured_here", lambda language, path, parser=None: None)
    assert _counted({"a.cs": shapes_alone}, ["a.cs"], True)[2:] == (["C#"], ("C#",))  # measured here: partly
    monkeypatch.setattr(core_analysis_mode, "function_length_unmeasured_here",
                        lambda language, path, parser=None: "not_installed")
    assert _counted({"a.cs": result}, ["a.cs"], True)[2:] == (["C#"], ())
    assert _counted({"a.cs": shapes_alone}, ["a.cs"], True)[2:] == (["C#"], ())
    assert _counted({"a.cs": result, "b.cs": shapes_alone}, ["a.cs", "b.cs"], True)[2:] == (["C#"], ())
