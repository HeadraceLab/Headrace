"""The MCP instructions' sentence of new dependency cycles (the lead's rulings on the review of the finding, items 2 and
3): a piece of the fitting's one order (headrace.mcp_fitting, 2026-12-06: after the weights and the families' sentence),
added at the end of the switches line in its long form where the text with it still fits, else in its short form;
and it is true when the rules of a language family set the section to other values than the shared rules."""
import pytest

from headrace import Headrace, mcp_sections
from headrace.mcp_sections import cycle_sentence
from headrace.mcp_server import server_instructions
from _instructions_fitting import sent
from test_mcp_instructions_weights import PATH_120, project


def _form(root, roots, monkeypatch) -> str:
    """The form of the sentence the instructions of the project send, "long", "short" or "" (left out), after holding
    what every text of the fitting holds (sent: within the budget, the pointer exactly where something is left out,
    a form never left out where it fits beside what is sent, no list shorter than main sent it)"""
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: PATH_120)  # the width the budget counts (AZ13-5)
    guard, text = sent(root, roots)
    long, short = (" " + _sentence(root, short=short) for short in (False, True))
    assert text.count("New dependency cycles (") <= 1, text
    return "long" if long in text else "short" if short in text else ""


CELLS = (0, 1, 2, 3, 4, 6, 8, 9, 12)  # the layer counts of the cells (the edge of the budget lies among them)


@pytest.mark.parametrize("roots", [False, True], ids=["env", "roots"])
@pytest.mark.parametrize("extras", [False, True], ids=["plain", "exemptions-overrides"])
@pytest.mark.parametrize("layers", CELLS)
def test_the_sentence_is_given_once_in_the_longest_form_that_fits(tmp_path, monkeypatch, layers, extras, roots):
    """The designer's answer 2 of 2026-12-06: the pointer's room first, then each thing once, where it fits. The
    sentence is in the text once or not at all; its long form where that fits, else the short one; left out only
    where neither fits beside what is sent, and then the pointer says so"""
    _form(project(tmp_path / "p", layers, extras), roots, monkeypatch)


def test_the_edge_of_the_budget(tmp_path, monkeypatch):
    """Both sides of the edge occur among the cells of the test above: one where the sentence fits and one where it is
    left out (the plain projects too since the path counts at 80, which leaves no room for it in the projects with
    exemptions and overrides on the roots path)"""
    roots_of = {(layers, extras): project(tmp_path / f"p{layers}-{extras}", layers, extras)
                for layers in CELLS for extras in (False, True)}
    seen = {bool(_form(root, roots, monkeypatch)) for root in roots_of.values() for roots in (False, True)}
    assert seen == {True, False}


_ON = "New dependency cycles (dependency_cycles.enabled): on, at level {level} (dependency_cycles.severity){more}."
_OTHER = ", other values per language (headrace rules check --families)"


def _sentence(root, short=False):
    from headrace.mcp_sections import checked_families, cycle_families
    guard = Headrace(str(root))
    return cycle_sentence(guard.config, cycle_families(guard, checked_families(guard)), short)


@pytest.mark.parametrize("family_rules,expected", [
    # the project's only family (Python) turns it off: the sentence says off
    ("languages:\n  python:\n    dependency_cycles: {enabled: false}\n",
     "New dependency cycles (dependency_cycles.enabled): off."),
    # a family the project does not have changes nothing
    ("dependency_cycles: {enabled: false}\nlanguages:\n  go:\n    dependency_cycles: {enabled: true}\n",
     "New dependency cycles (dependency_cycles.enabled): off."),
    ("languages:\n  python:\n    dependency_cycles: {severity: warning}\n", _ON.format(level="warning", more="")),
    ("dependency_cycles: {layers: true}\n",
     _ON.format(level="error", more=", between layers too (dependency_cycles.layers)")),
    ("", _ON.format(level="error", more="")),
])
def test_the_sentence_states_the_values_of_the_project_s_families(tmp_path, family_rules, expected):
    root = project(tmp_path / "p", 1)
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + family_rules, encoding="utf-8")
    assert _sentence(root) == expected


def test_a_family_file_that_sets_another_level_is_seen(tmp_path):
    root = project(tmp_path / "p", 1)
    (root / ".headrace" / "rules.python.yaml").write_text("dependency_cycles:\n  severity: info\n", encoding="utf-8")
    assert _sentence(root) == _ON.format(level="info", more="")


def test_families_that_differ_get_the_shared_values_and_the_pointer(tmp_path):
    root = project(tmp_path / "p", 1)
    (root / "svc").mkdir()
    (root / "svc" / "go.mod").write_text("module x\n", encoding="utf-8")
    (root / "svc" / "main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
    rules = root / ".headrace" / "rules.yaml"
    rules.write_text(rules.read_text(encoding="utf-8") + "languages:\n  python:\n    dependency_cycles: {enabled: false}\n",
                     encoding="utf-8")
    assert _sentence(root) == _ON.format(level="error", more=_OTHER)


@pytest.mark.parametrize("family_rules, expected", [
    ("dependency_cycles:\n  enabled: false\n", _ON.format(level="error", more=_OTHER)),
    ("dependency_cycles:\n  severity: warning\n", _ON.format(level="error", more=_OTHER)),
])
def test_the_js_files_of_a_python_project_count(tmp_path, family_rules, expected):
    """The families are those of the files the project's checks read (the lead's ruling F6): check reads the JS files
    of a Python project with the js family's rules, though js is no language of the project"""
    root = project(tmp_path / "p", 1)
    (root / "web").mkdir()
    (root / "web" / "a.js").write_text("export const a = 1;\n", encoding="utf-8")
    (root / ".headrace" / "rules.js.yaml").write_text(family_rules, encoding="utf-8")
    assert Headrace(str(root)).languages == ("python",)
    assert _sentence(root) == expected and expected in server_instructions(Headrace(str(root)))


# ---------- the documents name the entry points that make the finding, from the table of entry points (finding 9) ----

def _doc_name(entry: str) -> str:
    """The name the documents give an entry point of the table: the MCP tool's name, or the API call written as
    Headrace.check_new_code()"""
    from headrace.core_result_fields import BY_NAME
    how = BY_NAME[("file", entry)].how
    return how.removeprefix("the MCP tool ") if how.startswith("the MCP tool ") else how.split("(")[0] + "()"


@pytest.fixture(scope="module")
def makers(tmp_path_factory):
    """The file entry points of the table whose answer to a write that closes a cycle carries the finding"""
    import json
    import shutil
    from conformance.result_calls import ONE_FILE
    from cycle_projects import project as cycle_project, source
    base = cycle_project(tmp_path_factory.mktemp("entry") / "base", "python", {"alpha": [], "beta": ["alpha"]})
    found = set()
    for number, (entry, call) in enumerate(sorted(ONE_FILE.items())):
        root = base.parent / str(number)
        shutil.copytree(base, root)
        answer = call(root, "app/alpha.py", source("python", "alpha", ["beta"]))
        if "dependency_cycle" in (answer if isinstance(answer, str) else json.dumps(answer)):
            found.add(entry)
    return found


def test_the_entry_points_that_make_it_are_those_that_check_code_against_a_path(makers):
    assert makers == {"api.auto_check", "api.check_before_write", "api.check_bytes", "api.check_new_code",
                      "api.safe_write", "api.safe_write_file", "mcp.check_new_code",
                      "mcp.enforcement_check", "mcp.pre_flight_check", "mcp.safe_write"}


def test_config_md_and_the_changelog_name_every_entry_point_that_makes_it(makers):
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    config = (root / "CONFIG.md").read_text(encoding="utf-8").split("## 16. Dependency cycles", 1)[1]
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in changelog.splitlines() if "records a `dependency_cycle` violation" in line)
    for name in {_doc_name(entry_point) for entry_point in makers}:
        assert f"`{name}`" in config.split("\n- ", 1)[0], name
        assert f"`{name}`" in entry, name
