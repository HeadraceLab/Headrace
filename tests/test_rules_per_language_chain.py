"""What is no level of the chain of rules (design 0.3, section 2.1; ruling V7): team rules take part in no check (no
module that checks code reads them, directly or through what it imports; the day one does, this test fails and the
chain gets its level), and the enforcement settings are not values of the chain: no family key can change them."""
import ast
from pathlib import Path

import yaml

import headrace
from headrace import Headrace

PACKAGE = Path(headrace.__file__).parent
TEAM_MODULES = {"headrace.team", "headrace.team_records"}


def _module_name(path: Path) -> str:
    parts = path.relative_to(PACKAGE.parent).with_suffix("").parts
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imports(path: Path) -> set:
    """The headrace modules a module imports anywhere in its body (functions included)"""
    name = _module_name(path)
    package = name if path.name == "__init__.py" else name.rsplit(".", 1)[0]
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                anchor = package.split(".")[:len(package.split(".")) - node.level + 1]
                base = ".".join(anchor + ([node.module] if node.module else []))
            found.add(base)
            found.update(f"{base}.{alias.name}" for alias in node.names)
    return {item for item in found if item.startswith("headrace")}


def _closure(start: set, graph: dict) -> set:
    seen, todo = set(), list(start)
    while todo:
        name = todo.pop()
        if name in seen or name not in graph:
            continue
        seen.add(name)
        todo.extend(graph[name])
    return seen


def test_no_module_that_checks_code_reads_the_team_rules():
    paths = {_module_name(path): path for path in PACKAGE.rglob("*.py")}
    graph = {name: _imports(path) for name, path in paths.items()}
    checking = {name for name in graph if name.startswith(("headrace.checkers", "headrace.core", "headrace.config"))
                or name in ("headrace.guard", "headrace.guard_checks", "headrace.scanning", "headrace.scanner")}
    reached = _closure(checking, graph)
    assert len(reached) > 100 and not reached & TEAM_MODULES
    # The file is named elsewhere only by sync's .gitignore template, which keeps it under version control
    named = [name for name in reached if "team_rules.json" in paths[name].read_text(encoding="utf-8")]
    assert named == ["headrace.sync"] and "!team_rules.json" in paths["headrace.sync"].read_text(encoding="utf-8")


def test_no_family_key_changes_the_enforcement_settings(tmp_path):
    """RR9: family rules that hold enforcement keys, ignore_patterns among them, change nothing of what the gate
    does or of the settings it is read from: such a key refuses the rules file that holds it, whatever its value (the
    designer's letter 3 (b) of 2026-12-23), so the gate is the built-in one's, and every file fails it"""
    (tmp_path / "svc").mkdir()
    (tmp_path / "svc" / "a.go").write_text("package svc\n\nfunc F() int {\n\treturn 1\n}\n", encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\n" * 30, encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    rules = tmp_path / ".headrace" / "rules.yaml"
    shared = {"size": {"max_file_lines": 3, "severity": "error"}, "enforcement": {"enabled": True}}
    family = {"enforcement": {"enabled": False, "rules": [], "ignore_patterns": ["**"]}}
    states = []
    for written in (shared, {**shared, "languages": {"python": family, "go": family}}):
        rules.write_text(yaml.safe_dump(written), encoding="utf-8")
        guard = Headrace(str(tmp_path), language="python,go")
        manager = guard._config_manager
        states.append((guard.go_ahead_threshold, manager.get_enforcement_config(), manager.get_ignore_patterns(),
                       guard.config.get("enforcement"), guard.left_out("a.py"), guard.left_out("svc/a.go"),
                       guard.check_file("a.py").go_ahead, guard.check_file("svc/a.go").go_ahead,
                       guard.rules_for_language("python").get("enforcement"),
                       guard.rules_for("a.py").rules.get("enforcement")))
    # the threshold, the enforcement settings, the files left out and the verdicts; the rules (index 3 and 8 on) are
    # the built-in defaults' in the second state, where the file cannot be loaded
    assert states[0][:3] + states[0][4:8] == states[1][:3] + states[1][4:8]
    assert states[1][4:8] == (False, False, False, False)  # nothing left out, both files fail the gate
    refused = [v.message for v in guard.check_file("a.py").violations if v.type == "rules_file"]
    assert guard._config_manager.loaded_from is None and len(refused) == 1 and any(
        f"(languages.{family}.enforcement at line " in refused[0] for family in ("go", "python")), refused
