"""The level of new dependency cycles against its default in effect in the MCP instructions' deviations (ruling Q9
joined with ruling Q1): the default of dependency_cycles.severity is per language family (error for python, js, go,
cpp and r; warning for csharp, swift, jvm, rust and php), so the shared level is named where the cycles sentence is
left out only when it differs from the default of a family that reads it: a family whose own rules set no level,
among the families of the files the checks read (as the cycles sentence states them)."""
from headrace import Headrace

from test_mcp_deviations import PYTHON, _write, short_path  # noqa: F401  (a fixture)
from test_mcp_deviations_optional import _lines_without, _paths

CSHARP = {"p.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n", "A.cs": "public class A { }\n"}
SEVERITY = "dependency_cycles.severity"


def _named(root, doc: dict, sources: dict) -> bool:
    guard = Headrace(str(_write(root, doc, sources)))
    return SEVERITY in _paths(guard, _lines_without(guard, "New dependency cycles"))


def test_the_level_written_at_the_family_s_default_is_not_named(tmp_path, short_path):  # noqa: F811  (the fixture)
    assert not _named(tmp_path / "py", {"dependency_cycles": {"severity": "error"}}, PYTHON)
    assert not _named(tmp_path / "cs", {"dependency_cycles": {"severity": "warning"}}, CSHARP)


def test_the_level_away_from_the_family_s_default_is_named(tmp_path, short_path):  # noqa: F811  (the fixture)
    assert _named(tmp_path / "py", {"dependency_cycles": {"severity": "warning"}}, PYTHON)
    assert _named(tmp_path / "cs", {"dependency_cycles": {"severity": "error"}}, CSHARP)


def test_the_level_is_named_where_it_differs_from_any_family_s_default(tmp_path, short_path):  # noqa: F811  (the fixture)
    assert _named(tmp_path / "e", {"dependency_cycles": {"severity": "error"}}, {**PYTHON, **CSHARP})
    assert _named(tmp_path / "w", {"dependency_cycles": {"severity": "warning"}}, {**PYTHON, **CSHARP})


def test_a_family_that_sets_its_own_level_does_not_read_the_shared_one(tmp_path, short_path):  # noqa: F811  (the fixture)
    doc = {"dependency_cycles": {"severity": "error"},
           "languages": {"csharp": {"dependency_cycles": {"severity": "warning"}}}}
    assert not _named(tmp_path / "p", doc, {**PYTHON, **CSHARP})
