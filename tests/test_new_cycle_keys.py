"""The keys of the dependency_cycle finding (design section 3 and 4): dependency_cycles.enabled, .severity and .layers,
set in the shared rules and per language family (the languages section and a family file), the exemption by its
name, and the layer option; and the entry points that check code against a path, each of which makes the finding
(safe_write writes nothing), while a check of a file on disk never makes it and does not pay for the search."""
import json

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer, safe_write_file

from conformance.entry_calls import tool
from cycle_projects import FAMILIES, path, project, source


def _closing(tmp_path, family="python", rules=""):
    """(the root, the path written, the code that closes a cycle) of a project where beta imports alpha"""
    root = project(tmp_path, family, {"alpha": [], "beta": ["alpha"]}, rules)
    return root, path(family, "alpha"), source(family, "alpha", ["beta"])


def _cycles(result):
    return [v for v in result.violations if v.type == "dependency_cycle"]


def test_switched_off_the_check_makes_no_finding_and_says_nothing(tmp_path):
    root, rel, code = _closing(tmp_path, rules="dependency_cycles:\n  enabled: false\n")
    result = Headrace(str(root)).check_new_code(rel, code)
    assert not _cycles(result)
    assert not [note for note in result.skipped_checks if "cycle" in note]


@pytest.mark.parametrize("level", ["error", "warning", "info"])
def test_the_severity_sets_the_level_and_the_verdict_follows(tmp_path, level):
    root, rel, code = _closing(tmp_path, rules=f"dependency_cycles:\n  severity: {level}\n")
    result = Headrace(str(root)).check_new_code(rel, code)
    assert [v.severity for v in _cycles(result)] == [level]
    assert result.go_ahead == (level != "error")
    assert result.score_points.get("dependency_cycle") == {"error": 30, "warning": 10, "info": 5}[level]


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("source_of_rules", ["section", "file"])
def test_a_family_s_severity_applies_to_its_files_only(tmp_path, family, source_of_rules):
    other = "go" if family != "go" else "python"
    if source_of_rules == "section":
        rules = f"languages:\n  {family}:\n    dependency_cycles:\n      severity: info\n"
        root, rel, code = _closing(tmp_path / "a", family, rules)
        root2, rel2, code2 = _closing(tmp_path / "b", other, rules)
    else:
        root, rel, code = _closing(tmp_path / "a", family)
        root2, rel2, code2 = _closing(tmp_path / "b", other)
        for base in (root, root2):
            (base / ".headrace" / f"rules.{family}.yaml").write_text("dependency_cycles:\n  severity: info\n",
                                                                     encoding="utf-8")
    assert [v.severity for v in _cycles(Headrace(str(root)).check_new_code(rel, code))] == ["info"]
    assert [v.severity for v in _cycles(Headrace(str(root2)).check_new_code(rel2, code2))] == ["error"]


def test_a_wrong_value_is_a_refusal(tmp_path):
    """A wrong level or a wrong layers switch could check less than written: a refusal (design K1, line A1), where each
    fell back to its default with a warning; the built-in defaults apply, so the new cycle is still an error"""
    from conformance.entry_calls import cli
    root, rel, code = _closing(tmp_path, rules="dependency_cycles:\n  severity: loud\n  layers: maybe\n")
    guard = Headrace(str(root))
    assert guard._config_manager.loaded_from is None
    assert [v.severity for v in _cycles(guard.check_new_code(rel, code))] == ["error"]
    out = cli(root, "rules", "check")[1]
    refused = "error: rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml "
    assert refused + "(dependency_cycles.severity at line 3 is 'loud'; a right value is error, warning or info)" in out
    assert refused + "(dependency_cycles.layers at line 4 is 'maybe'; a right value is true or false)" in out, out


def test_an_exemption_naming_it_leaves_it_out_with_the_note_of_its_neighbours(tmp_path):
    rules = "exemptions:\n  - pattern: 'app/alpha.py'\n    reason: accepted cycle\n    checks: [dependency_cycle]\n"
    root, rel, code = _closing(tmp_path, rules=rules)
    result = Headrace(str(root)).check_new_code(rel, code)
    assert not _cycles(result)
    assert "dependency_cycle (file exempt from this check: accepted cycle)" in result.skipped_checks


_LAYERS = ("layers:\n  - name: low\n    pattern: 'app/alpha.py'\n    forbidden_dependencies: []\n"
           "  - name: high\n    pattern: 'app/beta.py'\n    forbidden_dependencies: []\n")


def test_the_layer_option_is_off_by_default_and_reports_a_new_cycle_between_layers(tmp_path):
    root, rel, code = _closing(tmp_path / "off", rules=_LAYERS)
    assert [v.message for v in _cycles(Headrace(str(root)).check_new_code(rel, code))] == [
        "this change closes a circular dependency: app/alpha.py -> app/beta.py -> app/alpha.py"]
    root, rel, code = _closing(tmp_path / "on", rules=_LAYERS + "dependency_cycles:\n  layers: true\n")
    assert [v.message for v in _cycles(Headrace(str(root)).check_new_code(rel, code))] == [
        "this change closes a circular dependency: app/alpha.py -> app/beta.py -> app/alpha.py",
        "this change closes a circular dependency between layers: low -> high -> low"]


def test_a_layer_cycle_the_project_has_is_no_finding(tmp_path):
    rules = _LAYERS + "dependency_cycles:\n  layers: true\n"
    root = project(tmp_path, "python", {"alpha": ["beta"], "beta": ["alpha"]}, rules)
    code = source("python", "alpha", ["beta"], extra="OTHER = 1\n")
    assert not _cycles(Headrace(str(root)).check_new_code("app/alpha.py", code))


# ---------- the checks of files on disk do not pay for the search ----------

def test_a_check_of_a_file_on_disk_does_not_build_the_scan_after_the_write(tmp_path, monkeypatch):
    from headrace import scan_cache
    from headrace.scan_cache import _ScanCache
    root = project(tmp_path, "python", {"alpha": ["beta"], "beta": ["alpha"]})
    guard = Headrace(str(root))
    guard.project_map

    def refused(*args, **kwargs):
        raise AssertionError("the scan after the write was built, or the file parsed again")
    monkeypatch.setattr(_ScanCache, "_map_of", refused)
    with monkeypatch.context() as patched:  # the file's own content is known by its hash: not even parsed again
        patched.setattr(scan_cache, "parse_data", refused)
        for rel in ("app/alpha.py", "app/beta.py"):
            assert not _cycles(guard.check_file(rel))
            assert not _cycles(guard.check_bytes(rel, (root / rel).read_bytes()))
            assert not _cycles(guard.check_new_code(rel, (root / rel).read_text(encoding="utf-8")))
    # an edit that gives the file the scan's record but for its measures (lines here) is no new graph either
    assert not _cycles(guard.check_new_code("app/alpha.py", source("python", "alpha", ["beta"], "\n\n# more\n")))
    with pytest.raises(AssertionError):
        guard.check_new_code("app/alpha.py", source("python", "alpha", []))


def test_a_file_the_scan_would_not_read_closes_no_cycle(tmp_path):
    """A Go file in a directory whose name starts with _ inside a module: the go tool and the scan leave it out (the
    same file under gen/ closes the cycle)"""
    for directory, made in (("_gen", 0), ("gen", 1)):
        root = project(tmp_path / directory, "go", {})
        beta = f'package beta\n\nimport (\n\t"example.com/m/{directory}"\n)\n\nvar Value = 1\n'
        (root / "beta").mkdir()
        (root / "beta" / "beta.go").write_text(beta, encoding="utf-8")
        code = 'package alpha\n\nimport (\n\t"example.com/m/beta"\n)\n\nvar Value = 1\n'
        assert len(_cycles(Headrace(str(root)).check_new_code(f"{directory}/alpha.go", code))) == made


# ---------- the entry points that check code against a path ----------

def test_the_python_api_entry_points_make_the_finding_and_safe_write_writes_nothing(tmp_path):
    root, rel, code = _closing(tmp_path)
    guard = Headrace(str(root))
    assert _cycles(guard.check_new_code(rel, code)) and _cycles(guard.auto_check(rel, code))
    layer = EnforcementLayer(str(root))
    before = layer.check_before_write(rel, code)
    assert not before.passed and "dependency_cycle" in json.dumps(before.violations)
    assert layer.safe_write(rel, code)["action"] == "blocked" and not (root / rel).read_text(encoding="utf-8").count("beta")
    assert safe_write_file(rel, code, str(root))["action"] == "blocked"
    assert "beta" not in (root / rel).read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["check_new_code", "pre_flight_check", "enforcement_check", "safe_write"])
def test_the_mcp_tools_that_check_code_against_a_path_make_the_finding(tmp_path, name):
    root, rel, code = _closing(tmp_path)
    arguments = {"file_path": rel, ("content" if name in ("safe_write", "enforcement_check") else "code"): code}
    answer = tool(root, name, arguments)
    assert "dependency_cycle" in json.dumps(answer)
    assert "beta" not in (root / rel).read_text(encoding="utf-8")


def test_the_row_states_the_default_of_every_family_in_a_cell_of_its_own():
    """Design section 3: the default severity is written per family, so that a family's default is one cell; the
    values are the designer's (reply 5, Q1: tests/test_cycle_default_per_family.py)"""
    from headrace.core_findings import BY_NAME
    from headrace.languages import FAMILY_NAMES
    cells = BY_NAME["dependency_cycle"].severity_by_family
    assert [family for family, _, _ in cells] == list(FAMILY_NAMES)
    assert {severity for _, severity, _ in cells} == {"error", "warning"}
