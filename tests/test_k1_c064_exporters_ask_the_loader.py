"""Design K1, row C06-4 (and ledger row N-186), built by its own line after the joins (the lead's ruling of 2026-12-21:
the template tables move out of rule_ui below config, then the exporters ask ConfigManager; never late binding).

- The template tables and the functions that read nothing but them live in rule_templates_tables, which config's
  inference imports, so that no module config reaches imports rule_ui (whose exporters now import config). The public
  names stay where they were: RuleUI.TEMPLATES is the same list (the designer's rule 4).
- The exporters of the API (RuleUI.export_config, TeamCollaboration.export_rules) close what a guard's checker closes
  for the same project and path (the loader's record: core_rules_file.unloaded_of, read by closing_of), a rules file the
  loader refuses included, whose reason names the key, the value as written, the line and a right value (the lead's
  condition on line A1; the designer's words of 2026-12-22 on the exporters, "name the file, the line and a right
  value, as P1's condition asks").
- A closure says why to the caller, not to the log alone (the same words: "A closure with no reason is the other
  silence"): each exporter keeps the reason in export_refusal beside its answer False, None when it was not refused.
- The third half of the row: an export never overwrites the second opinion's own program."""
import ast
import pathlib
import re

import pytest

from headrace import Headrace
from headrace.core_second_opinion_exports import closed_in_project
from headrace.rule_ui import RuleUI
from headrace.team import TeamCollaboration

SRC = pathlib.Path(__file__).resolve().parent.parent / "src" / "headrace"

# A mistake the loader refuses (design K1, line A1): a name in forbidden_dependencies that names no layer
REFUSED = ("layers:\n  - name: views\n    pattern: 'views/**'\n    forbidden_dependencies: [repositorys]\n"
           "  - name: repositories\n    pattern: 'repositories/**'\n")
UNLOADABLE = pytest.mark.parametrize("rules", ["- a\n", "naming: [\n", REFUSED], ids=["shape", "parse", "refused"])
PROTECTED = "second_opinion:\n  command: [python3, tools/prog.json]\n  protect: ['exports/**']\n"


def _project(root, rules=None):
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "tools").mkdir()
    (root / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "tools" / "prog.json").write_text("{}\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


# ---------- the tables below config ----------

def _imports():
    """module -> the modules of the package it imports, at module level and inside functions alike (what the cycle check
    of the pre-commit gate sees), by their dotted names below headrace ("" is the package's own __init__). `from P
    import NAME` (relative, or from headrace) is an edge to the submodule P.NAME when NAME is one, else to P itself:
    a name bound in a package's __init__ runs that __init__ and everything it imports"""
    files = sorted(SRC.rglob("*.py"))
    def named(path):
        parts = list(path.relative_to(SRC).with_suffix("").parts)
        return parts[:-1] if path.name == "__init__.py" else parts
    modules = {".".join(named(path)) for path in files}
    found = {}
    for path in files:
        parts = list(path.relative_to(SRC).with_suffix("").parts)
        package = parts[:-1]  # the package a relative import starts from (a package's __init__ is its own)
        names = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    base = package[:len(package) - (node.level - 1)]
                    target = ".".join(base + ([node.module] if node.module else []))
                elif node.module == "headrace" or (node.module or "").startswith("headrace."):
                    target = node.module.removeprefix("headrace").removeprefix(".")
                else:
                    continue
                for alias in node.names:
                    sub = f"{target}.{alias.name}" if target else alias.name
                    names.add(sub if sub in modules else target)
            elif isinstance(node, ast.Import):
                names.update(alias.name.removeprefix("headrace").removeprefix(".") for alias in node.names
                             if alias.name == "headrace" or alias.name.startswith("headrace."))
        found[".".join(named(path))] = names
    return found


def _reached(start):
    graph = _imports()
    seen, pending = set(), [start]
    while pending:
        module = pending.pop()
        for name in graph.get(module, ()):
            if name in graph and name not in seen:
                seen.add(name)
                pending.append(name)
    return seen


def test_no_module_config_reaches_imports_rule_ui():
    """The template tables moved below config: config's inference reads them from rule_templates_tables, so the
    exporters' module may ask ConfigManager with no import cycle (config -> config_infer -> rule_ui -> the exporters)"""
    reached = _reached("config")
    assert "rule_ui" not in reached and "core_second_opinion_exports" not in reached
    assert "rule_templates_tables" in reached


def test_the_exporters_module_imports_the_loader():
    """The twin of the test above: the exporters' module imports config, where ConfigManager is (that its answer is the
    loader's is held by test_the_exporters_close_as_the_guard_closes)"""
    assert "config" in _imports()["core_second_opinion_exports"]


def test_the_public_names_of_the_tables_stay_where_they_were():
    from headrace import rule_templates_tables, rule_ui
    assert RuleUI.TEMPLATES is rule_templates_tables.TEMPLATES
    for name in ("RuleTemplate", "R_FRAMEWORK_TEMPLATES", "LAYOUT_FRAMEWORK_TEMPLATES", "template_family",
                 "registry_template_body"):
        assert getattr(rule_ui, name) is getattr(rule_templates_tables, name), name
    assert rule_ui.template_family("go_standard") == "go" and rule_ui.template_family("strict") is None


# ---------- the exporters close what the guard closes ----------

@UNLOADABLE
def test_the_exporters_close_as_the_guard_closes(tmp_path, rules):
    """Two roads, one answer: for a rules file that cannot be loaded, what closes an exporter's path is what closes it
    for the guard's checker (closing_of: the loader's record), file and reason alike"""
    root = _project(tmp_path / "p", rules)
    shown = str(root / "out.json")
    guard = Headrace(str(root))
    assert guard._checker.write_closed(shown, shown) is not None
    assert closed_in_project(root, root / "out.json") == guard._checker.write_closed(shown, shown)


@pytest.mark.parametrize("rel", ["exports/a.json", "elsewhere.json", "tools/prog.json"])
def test_the_exporters_close_as_the_guard_closes_with_a_rules_file_that_loads(tmp_path, rel):
    """The twin: with a rules file that loads, the guard and the exporters close the same paths (what protect and the
    floor name) and leave the same paths open"""
    root = _project(tmp_path / "p", PROTECTED)
    shown = str(root / rel)
    assert closed_in_project(root, root / rel) == Headrace(str(root))._checker.write_closed(shown, shown)


def test_a_refused_file_names_its_key_value_line_and_a_right_value(tmp_path):
    root = _project(tmp_path / "p", REFUSED)
    reason = closed_in_project(root, root / "out.json")
    assert reason is not None and "the rules file .headrace/rules.yaml cannot be loaded" in reason, reason
    assert "forbidden_dependencies" in reason and "repositorys" in reason, reason
    assert re.search(r"at line \d+", reason) and "a right value is" in reason, reason
    assert "every file of the project is closed" in reason, reason


# ---------- the closure says why to the caller ----------

@UNLOADABLE
def test_each_exporter_keeps_the_reason_of_its_refusal(tmp_path, rules):
    root = _project(tmp_path / "p", rules)
    ui, team = RuleUI(str(root)), TeamCollaboration(str(root))
    assert ui.export_refusal is None and team.export_refusal is None
    assert ui.export_config(str(root / "ui.json")) is False
    assert team.export_rules(str(root / "team.json")) is False
    assert ui.export_refusal == closed_in_project(root, root / "ui.json")
    assert team.export_refusal == closed_in_project(root, root / "team.json")
    assert "the rules file .headrace/rules.yaml cannot be loaded" in ui.export_refusal
    assert not (root / "ui.json").exists() and not (root / "team.json").exists()


def test_an_export_that_is_not_refused_keeps_no_reason(tmp_path):
    """The twin: an export the second opinion does not close writes and keeps None, also after a refused one"""
    root = _project(tmp_path / "p", PROTECTED)
    ui, team = RuleUI(str(root)), TeamCollaboration(str(root))
    assert ui.export_config(str(root / "exports" / "ui.json")) is False and ui.export_refusal is not None
    assert team.export_rules(str(root / "exports" / "team.json")) is False and team.export_refusal is not None
    assert ui.export_config(str(root / "ui.json")) is True and ui.export_refusal is None
    assert team.export_rules(str(root / "team.json")) is True and team.export_refusal is None
    assert (root / "ui.json").exists() and (root / "team.json").exists()


def test_a_team_export_refused_for_its_own_data_keeps_the_reason_in_load_error(tmp_path):
    """export_refusal says why the RULES closed the export; a team data file that cannot be read refuses every write
    too, and keeps its own reason in load_error, with export_refusal None (docs/API.md says so)"""
    root = _project(tmp_path / "p", PROTECTED)
    (root / ".headrace" / "team_rules.json").write_text("{not json", encoding="utf-8")
    team = TeamCollaboration(str(root))
    assert team.load_error is not None
    assert team.export_rules(str(root / "exports" / "team.json")) is False
    assert team.export_refusal is None and team.load_error is not None
    assert not (root / "exports" / "team.json").exists()


# ---------- the third half of the row: the opinion's own program ----------

def test_an_export_never_overwrites_the_opinions_own_program(tmp_path):
    """RuleUI.export_config, given the path of the program second_opinion.command names, writes nothing there (ledger
    row C06-4: "overwrites the opinion's own program with JSON"); its twin path is written. A control: this half was
    mended before the line (refused_export asks closed_reason, whose floor closes the program), held here by a test"""
    root = _project(tmp_path / "p", PROTECTED)
    ui = RuleUI(str(root))
    assert ui.export_config(str(root / "tools" / "prog.json")) is False
    assert (root / "tools" / "prog.json").read_text(encoding="utf-8") == "{}\n"
    assert ui.export_config(str(root / "tools" / "other.json")) is True
