"""The shared table of the output syntaxes (tests/conformance/output_syntaxes.py; design K12, section 2, "The guard",
and the lead's ruling, point 11): every output has a syntax, every module that calls an escaper of the table is named
for it, and the fixture project carries its sentinels."""
from pathlib import Path

import yaml

from conformance.output_syntaxes import (BY_SYNTAX, CALLERS, ESCAPERS, LEADING, OTHER_OUTPUTS, SENTINELS, SYNTAXES,
                                         callers_today, derived_outputs, entry_syntax, escapers_called, outputs,
                                         unnamed_callers, write_fixture)

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


def test_every_entry_point_has_a_syntax_from_its_name():
    from headrace.core_result_fields import ENTRY_POINTS
    derived = derived_outputs()
    assert [(output.scope, output.name) for output in derived] == [(entry.scope, entry.name) for entry in ENTRY_POINTS]
    assert [output.name for output in derived if output.syntaxes[0] is None] == []


def test_a_name_that_gives_no_syntax_gives_none():
    assert entry_syntax("cli.check.json") == "json" and entry_syntax("mcp.check_file") == "json"
    assert entry_syntax("cli.report.html") == "html" and entry_syntax("cli.pre-commit.worktree") == "terminal"
    assert entry_syntax("cli.check.yaml") is None and entry_syntax("grpc.check") is None


def test_every_output_names_syntaxes_of_the_table_and_no_name_twice():
    names = [(output.scope, output.name) for output in outputs()]
    assert len(names) == len(set(names))
    assert {syntax for output in outputs() for syntax in output.syntaxes} <= set(BY_SYNTAX)
    assert {"cli.init", "mcp.generate_rules", "api.generate_rules"} <= {output.name for output in OTHER_OUTPUTS}


def test_the_escapers_of_the_table_exist_today():
    import importlib
    for module, name in ESCAPERS:
        if module == "html":
            continue
        holder = importlib.import_module(module)
        assert callable(getattr(holder, name, None)), (module, name)
    assert set(CALLERS) <= set(ESCAPERS)
    assert len(SYNTAXES) == len(BY_SYNTAX)


def test_every_module_that_calls_an_escaper_is_named_for_it():
    """the guard of point 11: a module of src/headrace that reaches an escaper of the table by an import is named in
    CALLERS, with its role (a writer, or the line of K12 that takes the call away)"""
    assert unnamed_callers(callers_today(PACKAGE)) == []


def test_the_guard_names_a_caller_the_table_does_not_hold():
    """the twin of the guard: a module that imports an escaper, in each form, is found, and reported when unnamed"""
    forms = [  # (the source, the module it is in, the escaper it reaches)
        ("from .visible import visible as shown\n", "headrace.new_writer", ("headrace.visible", "visible")),
        ("from .path_globs import literal_glob\n", "headrace.checkers.new_writer",
         ("headrace.checkers.path_globs", "literal_glob")),
        ("from ..visible import visible\n", "headrace.checkers.new_writer", ("headrace.visible", "visible")),
        ("import html\nx = html.escape('a')\n", "headrace.new_writer", ("html", "escape")),
        ("from headrace import visualization\nvisualization.mermaid_label('a')\n", "headrace.new_writer",
         ("headrace.visualization", "mermaid_label")),
    ]
    for source, here, escaper in forms:
        assert escapers_called(source, here) == {escaper}, source
        assert unnamed_callers({escaper: {here.split(".", 1)[1]}}) == [(*escaper, here.split(".", 1)[1])]
    assert escapers_called("from .visible import count_noun\nimport html\n", "headrace.new_writer") == set()
    assert escapers_called("def visible(x):\n    return x\n", "headrace.visible") == set()


def test_the_fixture_carries_each_sentinel_in_a_name_or_says_it_cannot(tmp_path):
    fixture = write_fixture(tmp_path / "p")
    assert set(fixture.directories) | set(fixture.skipped) == {key for key, _ in SENTINELS}
    assert "url" in fixture.skipped  # a / cannot stand in a name
    for key, text in SENTINELS:
        if key in fixture.directories:
            name = fixture.directories[key].split("/", 1)[1]
            assert name.startswith(text) if key in LEADING else text in name
            assert (fixture.root / fixture.files[key]).is_file()
    read = yaml.safe_load((fixture.root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert read == fixture.rules
    assert {entry["reason"] for entry in read["exemptions"]} == {f"reason {text}" for _, text in SENTINELS}
