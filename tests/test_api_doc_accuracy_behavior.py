"""docs/API.md, continued: the behaviour behind the new statements, run against the code.

Split out of tests/test_api_doc_accuracy.py, which checks the wording and the documented signatures.
"""
import json
import os

import pytest

from headrace import (
    EnforcementLayer, EnforcementRule, Headrace, ConfigManager, ProjectScanner, enforcement,
)
from headrace import utils
from headrace.checker import DependencyChecker, DuplicationChecker, NamingChecker, TestCoverageChecker
from headrace.graph_json import find_cycles
from headrace.incremental import IncrementalScanner
from headrace.rule_ui import RuleUI
from headrace import team as team_module
from headrace.team import TeamCollaboration
from headrace.visualization import mermaid_id, mermaid_label


# ---------- The behavior behind the new statements ----------

def _project(root, files=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
    for rel, text in (files or {"src/services/user.py": "def get_user():\n    return 1\n"}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_check_bytes_takes_project_relative_paths_only(tmp_path):
    """H02, X01: given an absolute path inside the project, check_bytes returns a path violation (risk score 100, file is
    the path as given); an empty path, a path outside the project, and a path that normalizes to the project root also
    score 100; the same absolute path is checked as usual by check_file and check_new_code."""
    root = _project(tmp_path / "proj")
    guard = Headrace(str(root))
    absolute = str(root / "src" / "services" / "user.py")
    data = (root / "src" / "services" / "user.py").read_bytes()
    result = guard.check_bytes(absolute, data)
    assert [(v.type, v.severity) for v in result.violations] == [("path", "error")]
    assert result.risk_score == 100 and not result.go_ahead and result.file == absolute
    for bad in ("", "../x.py", "x/..", "."):
        assert guard.check_bytes(bad, b"x = 1\n").risk_score == 100
    for result in (guard.check_file(absolute), guard.check_new_code(absolute, data.decode())):
        assert result.file == "src/services/user.py"
        assert not [v for v in result.violations if v.type == "path"]


def test_config_path_and_rule_exports_resolve_against_cwd(tmp_path, monkeypatch):
    """H02: config_path and the file paths for importing and exporting rules resolve against the process's current
    directory, not the project root."""
    root = _project(tmp_path / "proj")
    (root / "custom.yaml").write_text("size:\n  max_file_lines: 7\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    # not read: no limit is written at the shared level (design A: each family's built-in applies)
    assert "max_file_lines" not in (Headrace(str(root), config_path="custom.yaml").config.get("size") or {})
    team = TeamCollaboration(str(root))
    assert team.create_rule("naming", "d", {"functions": "snake_case"}, author="a")
    assert team.export_rules("team-export.json") and RuleUI(str(root)).export_config("ui-export.json")
    assert (elsewhere / "team-export.json").is_file() and (elsewhere / "ui-export.json").is_file()
    assert not (root / "team-export.json").exists() and not (root / "ui-export.json").exists()
    (root / "enf.json").write_text(json.dumps({"enforcement": {"rules": [
        {"name": "only_rule", "description": "", "check_type": "pre-write", "threshold": 40}]}}), encoding="utf-8")
    assert [r.name for r in EnforcementLayer(str(root), config_path="enf.json").rules] != ["only_rule"]
    assert "max_file_lines" not in ConfigManager(root, config_path="custom.yaml").config["size"]  # not read
    (root / "imp.json").write_text(json.dumps({"rules": {"size": {"description": "y", "content": {"max_file_lines": 10}}}}),
                                   encoding="utf-8")
    assert team.import_rules("imp.json", author="b") is False and RuleUI(str(root)).import_config("imp.json") is False
    monkeypatch.chdir(root)
    assert Headrace(str(root), config_path="custom.yaml").config["size"]["max_file_lines"] == 7
    assert [r.name for r in EnforcementLayer(str(root), config_path="enf.json").rules] == ["only_rule"]
    assert team.import_rules("imp.json", author="b") is True


def test_path_only_parameters(tmp_path):
    """L38: the cache_dir of IncrementalScanner must be given a Path; a string does not work. (M26's detect_language
    takes a str as well since D3 of 2026-11-12: tests/test_api_project_path_forms.py.)"""
    root = _project(tmp_path / "proj")
    assert utils.detect_language(str(root), gitignore=None) == utils.detect_language(root, gitignore=None) == "python"
    with pytest.raises(TypeError):
        IncrementalScanner(root, cache_dir=str(tmp_path / "cache"), gitignore=None)


JS_CODE = "import { get } from '../services/user';\nexport function showPage() { return get(); }\n"
LAYERS = [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["services"]},
          {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": []}]


def test_checkers_follow_constructor_language():
    """H03: checkers handle code by the language they were created with, not by the extension: a python checker given JS
    code returns an error-level parse_error; with any other language value they return an empty list."""
    project_map = {"files": [{"path": "src/views/a.js"}, {"path": "src/services/user.js"}], "imports": {}}
    results = [
        NamingChecker({}, language="python").check(JS_CODE, "src/views/a.js"),
        DependencyChecker(LAYERS, language="python").check("src/views/a.js", JS_CODE, project_map),
        DuplicationChecker(language="python").check(JS_CODE, project_map, current_file="src/views/a.js"),
    ]
    for violations in results:
        assert [(v.type, v.severity) for v in violations] == [("parse_error", "error")]
    assert NamingChecker({}, language="python").check("# Title\nSome text\n", "docs/readme.md")[0].type == "parse_error"
    js = DependencyChecker(LAYERS, language="javascript").check("src/views/a.js", JS_CODE, project_map)
    assert [v.type for v in js] == ["dependency"]
    assert NamingChecker({}, language="other").check(JS_CODE, "src/views/a.js") == []
    assert DependencyChecker(LAYERS, language="other").check("src/views/a.js", JS_CODE, project_map) == []
    assert DuplicationChecker(language="other").check(JS_CODE, project_map, current_file="src/views/a.js") == []


def test_standalone_checkers_need_project_relative_paths(tmp_path):
    """X04: checkers used on their own use the project-relative path to determine the layer, whether it is a test file,
    and which file is the current one; absolute paths must be converted first."""
    root = _project(tmp_path / "tests" / "proj", {   # the project lives under a directory named tests
        "src/views/page.py": "from src.services.user import get_user\n\ndef helper():\n    return get_user()\n",
        "src/services/user.py": "def get_user():\n    return 1\n",
    })
    project_map = ProjectScanner(str(root), language="python", gitignore=None).scan()
    rel = "src/views/page.py"
    absolute = str(root / rel)
    code = (root / rel).read_text(encoding="utf-8")
    deps = DependencyChecker(LAYERS, language="python")
    assert deps.layer_of(rel) == "views" and deps.layer_of(absolute) == "unknown"
    assert [v.type for v in deps.check(rel, code, project_map)] == ["dependency"]
    assert deps.check(absolute, code, project_map) == []
    tests = TestCoverageChecker(root, language="python", gitignore=None)
    assert [v.type for v in tests.check(rel)] == ["test_presence"]
    assert tests.check(absolute) == [], "the tests component in the absolute path makes the file count as a test file"
    assert utils.to_project_relpath(root, absolute) == rel

    other = _project(tmp_path / "plain")
    other_map = ProjectScanner(str(other), language="python", gitignore=None).scan()
    own = str(other / "src" / "services" / "user.py")
    code = (other / "src" / "services" / "user.py").read_text(encoding="utf-8")
    dup = DuplicationChecker(language="python")
    assert dup.check(code, other_map, current_file="src/services/user.py") == []
    assert [v.type for v in dup.check(code, other_map, current_file=own)] == ["duplication"], "with an absolute path the file is reported as a duplicate of itself"


def test_scanning_methods_create_cache_others_do_not(tmp_path):
    """M14: construction, check_naming, generate_rules without its proposals and get_sync_status write no files; the
    cache directory is created only by the first check that uses the scan results, and by the proposals'
    measurement."""
    # services forbids presentation: the names give a layer that forbids another, so auto reads no import graph
    root = _project(tmp_path / "proj", {"src/services/user.py": "def get_user():\n    return 1\n",
                                        "src/views/page.py": "x = 1\n"})
    guard = Headrace(str(root))
    guard.check_naming("def f():\n    pass\n", "src/services/user.py")
    guard.generate_rules(proposals=False)
    guard.get_sync_status()
    assert not (root / ".headrace").exists()
    # a project whose directory names give no layer: names writes nothing, the import graph scans first (design A7)
    flat = _project(tmp_path / "flat", {"pkg/core.py": "x = 1\n"})
    Headrace(str(flat)).generate_rules(layers_from="names", proposals=False)
    assert not (flat / ".headrace").exists()
    Headrace(str(flat)).generate_rules(layers_from="graph")
    assert (flat / ".headrace" / "cache").is_dir()
    # names whose one layer forbids nothing: auto reads the import graph, so it scans (ruling 8 of the init design)
    lone = _project(tmp_path / "lone")
    Headrace(str(lone)).generate_rules()
    assert (lone / ".headrace" / "cache").is_dir()
    guard.check_new_code("src/services/user.py", "x = 1\n")
    assert (root / ".headrace" / "cache").is_dir()


def test_go_ahead_threshold_falls_back_to_rules_yaml(tmp_path):
    """M15: without enforcement.json, the pass threshold comes from the enforcement section of rules.yaml: the lowest
    threshold among the blocking pre-write rules."""
    root = _project(tmp_path / "proj")
    (root / ".headrace").mkdir()
    rule = "    - name: {n}\n      description: d\n      check_type: pre-write\n      threshold: {t}\n"
    (root / ".headrace" / "rules.yaml").write_text(
        "enforcement:\n  rules:\n" + rule.format(n="a", t=45) + rule.format(n="b", t=25), encoding="utf-8")
    assert Headrace(str(root)).go_ahead_threshold == 25
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": [
        {"name": "j", "description": "", "check_type": "pre-write", "threshold": 40}]}}), encoding="utf-8")
    assert Headrace(str(root)).go_ahead_threshold == 40


def test_generate_rules_gives_current_naming_and_size(tmp_path):
    """M16: only layers is inferred from directory names; naming and size are the current rules."""
    root = _project(tmp_path / "proj", {"app/views/page.py": "def showPage():\n    return 1\n"})
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("naming:\n  functions: PascalCase\nsize:\n  max_file_lines: 123\n",
                                                 encoding="utf-8")
    rules = Headrace(str(root)).generate_rules()
    # with range_percent, which generate_rules writes where nothing writes it (design D)
    assert rules["naming"] == {"functions": "PascalCase"} and rules["size"] == {"max_file_lines": 123,
                                                                               "range_percent": 10}
    assert [layer["pattern"] for layer in rules["layers"]] == ["app/views/**"]


def test_visualize_returns_fenced_mermaid(tmp_path):
    """X02: the diagrams from visualize and in the report are Markdown code blocks: the first line is ```mermaid and the
    last line is ```."""
    root = _project(tmp_path / "proj", {"pkg/__init__.py": "", "pkg/a.py": "from pkg import b\n",
                                        "pkg/b.py": "from pkg import a\n"})
    guard = Headrace(str(root))
    report = guard.get_dependency_report()
    charts = [guard.visualize(kind) for kind in ("dependencies", "cycles", "dep_graph")]
    charts += [report["visualization"], report["cycle_visualization"]]
    for chart in charts:
        lines = chart.splitlines()
        assert lines[0] == "```mermaid" and lines[-1] == "```"


def test_scan_incremental_ignores_force(tmp_path):
    """L27: force has no effect in scan_incremental; the result is project_map."""
    guard = Headrace(str(_project(tmp_path / "proj")))
    assert guard.scan_incremental(force=True) is guard.project_map


@pytest.mark.parametrize("path, message", [
    ("", "path is empty"),
    ("newdir/.", "path ends in /., which denotes a directory, not a file: newdir"),
    ("ok.py/.", "path ends in /., which denotes a directory, not a file: ok.py"),
    ("newdir/..", "path is a directory, not a file: ."),
    ("newdir/", "path ends in /, which denotes a directory, not a file: newdir"),
])
def test_check_new_code_path_errors(tmp_path, path, message):
    """L26: an empty path and paths ending in /, /. or /.. return an error-level path violation, which is also passed to
    the callback."""
    guard = Headrace(str(_project(tmp_path / "proj")))
    seen = []
    guard.set_violation_callback(seen.append)
    result = guard.check_new_code(path, "x = 1\n")
    assert [(v.type, v.severity, v.message) for v in result.violations] == [("path", "error", message)]
    assert seen == result.violations


def test_empty_parse_reason_uses_type_name(tmp_path, monkeypatch):
    """L29: for a parse failure with an empty reason, message uses the type name as the reason."""
    guard = Headrace(str(_project(tmp_path / "proj")))

    def no_message(*args, **kwargs):
        raise MemoryError()

    monkeypatch.setattr(utils, "parse_python_ast", no_message)
    messages = [v.message for v in guard.check_new_code("src/x.py", "x = 1\n").violations if v.type == "parse_error"]
    assert len(messages) == 1 and messages[0].endswith(": MemoryError")


def test_sync_export_and_status(tmp_path):
    """L30, X03: export itself does not write the sync marker, but with auto sync on, the scan inside it syncs; the sync
    status refers to the external graph.json."""
    root = _project(tmp_path / "proj")
    guard = Headrace(str(root))
    guard.sync("export")
    assert (root / ".headrace" / "graph.json").is_file()
    assert not (root / ".headrace" / ".sync_marker").exists()
    status = guard.get_sync_status()
    assert status["graph_json_exists"] is False and status["needs_sync"] is False
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "external-graph.json").write_text('{"nodes": [], "links": []}', encoding="utf-8")
    assert guard.get_sync_status()["graph_json_exists"] is True
    guard.enable_auto_sync()
    guard.sync("export")
    assert guard.get_sync_status()["sync_marker_exists"] is True


def test_find_cycles_goes_through_smallest_node():
    """M18: each component that contains a cycle gives the shortest cycle through its smallest node, which is not
    necessarily the shortest cycle in the component; components without a cycle give none."""
    assert find_cycles([("a", "b"), ("b", "c"), ("c", "d"), ("d", "a"), ("d", "c")]) == [["a", "b", "c", "d"]]
    assert find_cycles([("x", "y")]) == []
    assert find_cycles([("x", "x")]) == [["x"]]


def test_mermaid_helpers():
    """L32, L33: names that become identical after replacement get different ids, names that need no replacement are
    returned unchanged; labels carry square brackets."""
    assert mermaid_id("a/b.py") != mermaid_id("a-b.py")
    assert mermaid_id("a/b.py").startswith("a_b_py_") and mermaid_id("a-b.py").startswith("a_b_py_")
    hashed = mermaid_id("src/a.py")
    assert mermaid_id(hashed) == hashed, "\"different names get different ids\" does not hold: a name already in id form is returned unchanged"
    assert mermaid_label('a "b"') == '["a #quot;b#quot;"]'


def test_get_enforcement_keeps_a_single_instance(tmp_path, monkeypatch):
    """M19: after a call for another project, returning to the first project gives a new instance without the callbacks
    registered earlier."""
    monkeypatch.setattr(enforcement, "_global_enforcement", None)
    first, second = _project(tmp_path / "a"), _project(tmp_path / "b")
    layer = enforcement.get_enforcement(str(first))
    layer.register_callback("on_block", lambda data: None)
    assert enforcement.get_enforcement(str(first)) is layer
    enforcement.get_enforcement(str(second))
    again = enforcement.get_enforcement(str(first))
    assert again is not layer and again._callbacks["on_block"] == []


# 6 naming warnings (10 points each) plus the missing-test notice (5 points): risk score 65, no error-level violation
WARNINGS_65 = "".join(f"def Bad{i}():\n    pass\n\n" for i in range(6))
# 2 naming warnings plus the missing-test notice: risk score 25
WARNINGS_25 = "def BadA():\n    pass\n\ndef BadB():\n    pass\n"


def test_pass_threshold_comes_from_the_headrace_instance(tmp_path):
    """X05, M20 (document part): however lenient the rules from config_path or a modified rules list are, the pre-write
    check still blocks at the pass threshold of the Headrace instance."""
    root = _project(tmp_path / "strict")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": [
        {"name": "strict", "description": "", "check_type": "pre-write", "threshold": 10}]}}), encoding="utf-8")
    (root / "lenient.json").write_text(json.dumps({"enforcement": {"rules": [
        {"name": "lenient", "description": "", "check_type": "pre-write", "threshold": 90}]}}), encoding="utf-8")
    layer = EnforcementLayer(str(root), config_path=str(root / "lenient.json"))
    assert [rule.name for rule in layer.rules] == ["lenient"] and layer.guard.go_ahead_threshold == 10
    result = layer.check_before_write("src/a.py", WARNINGS_25)
    assert result.risk_score == 25 and not result.passed and result.action_taken == "blocked"

    layer = EnforcementLayer(str(_project(tmp_path / "default")))
    layer.rules = [EnforcementRule(name="relaxed", description="", check_type="pre-write", threshold=95)]
    blocked = []
    layer.register_callback("on_block", blocked.append)
    result = layer.check_before_write("src/a.py", WARNINGS_65)
    assert result.risk_score == 65 and not result.passed
    assert [event["rule"] for event in blocked] == ["go_ahead"]


def test_safe_write_rejections_and_failures(tmp_path, monkeypatch):
    """M22, L36, L34: a path that literally denotes a directory is rejected with directory_path; force cannot write
    outside the project either; the risk score of failed is that of the pre-write check, or 0 when none ran."""
    root = _project(tmp_path / "proj")
    layer = EnforcementLayer(str(root))
    events = []
    layer.register_callback("on_block", events.append)
    assert layer.safe_write("src/x.py/", "x = 1\n")["action"] == "rejected"
    assert events[-1] == {"file": "src/x.py", "rule": "directory_path"}
    outside = layer.safe_write("../outside.py", "x = 1\n", force=True)
    assert outside["action"] == "rejected" and events[-1]["rule"] == "path_confinement"
    assert not (tmp_path / "outside.py").exists()

    def cannot_write(*args, **kwargs):
        raise PermissionError(13, "simulated write failure")

    monkeypatch.setattr(enforcement, "safe_write_text", cannot_write)
    failed = layer.safe_write("src/new.py", WARNINGS_25)
    assert failed["action"] == "failed" and failed["risk_score"] == 25
    assert layer.safe_write("src/new.py", WARNINGS_25, force=True)["risk_score"] == 0
    assert layer.safe_write("src/other.py", "x = '\udc80'\n")["risk_score"] == 0


def test_check_after_write_without_post_write_rules(tmp_path):
    """X07: without post-write rules, check_after_write still checks the written file (the designer's answer 3 A):
    its action_taken is the recheck's status, never the empty string, and its message the recheck's own sentence."""
    layer = EnforcementLayer(str(_project(tmp_path / "proj")))
    layer.rules = [EnforcementRule(name="only_pre", description="", check_type="pre-write", threshold=60)]
    result = layer.check_after_write("src/services/user.py")
    assert result.action_taken in ("passed", "warned") and result.message.startswith("post-write recheck ")


def test_config_manager_sets_loaded_from_lazily(tmp_path):
    """M23: loaded_from, defaulted_sections and layers_from_file are set when config is first accessed."""
    root = _project(tmp_path / "proj")
    (root / ".headrace").mkdir()
    # a section of the wrong shape that tightens (a wrong layers section is a refusal: design K1, line A1)
    (root / ".headrace" / "rules.yaml").write_text("exemptions: foo\n", encoding="utf-8")
    manager = ConfigManager(root)
    assert manager.loaded_from is None and manager.defaulted_sections == set()
    manager.config
    assert manager.loaded_from is not None and manager.defaulted_sections == {"exemptions"}


def test_cached_result_trusts_entries_recorded_in_process(tmp_path):
    """M24: entries recorded in this process are returned without a signature (including durable=False entries)."""
    root = _project(tmp_path / "proj")
    inc = IncrementalScanner(root, cache_dir=tmp_path / "cache", gitignore=None)
    inc.update_cache("src/services/user.py", {"lines": 1}, save=False)
    assert inc.get_cached_result("src/services/user.py") == {"lines": 1}
    inc.update_cache("src/services/user.py", {"lines": 2}, save=False, durable=False)
    assert inc.get_cached_result("src/services/user.py") == {"lines": 2}


def test_import_rules_keeps_existing_rules(tmp_path):
    """M25: importing adds only new rules, leaves existing rules with the same name unchanged, and still returns True."""
    root = _project(tmp_path / "proj")
    team = TeamCollaboration(str(root))
    assert team.create_rule("naming", "d", {"functions": "snake_case"}, author="a")
    source = tmp_path / "import.json"
    source.write_text(json.dumps({"rules": {"naming": {"description": "x", "content": {"functions": "camelCase"}},
                                            "size": {"description": "y", "content": {"max_file_lines": 10}}}}),
                      encoding="utf-8")
    assert team.import_rules(str(source), author="b") is True
    reloaded = TeamCollaboration(str(root))
    assert reloaded.get_rule("naming")["content"] == {"functions": "snake_case"}
    assert reloaded.get_rule("size") is not None


def test_team_constructor_errors(tmp_path):
    """X09: a project path that does not exist raises FileNotFoundError; one that exists but is not a directory raises
    NotADirectoryError."""
    regular = tmp_path / "file.txt"
    regular.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        TeamCollaboration(str(regular))
    with pytest.raises(FileNotFoundError):
        TeamCollaboration(str(tmp_path / "missing"))


def test_team_write_restores_rules_file_or_turns_read_only(tmp_path, monkeypatch):
    """X10: when the history file cannot be written, the rules file is restored; when the restore also fails, the
    instance becomes read-only and load_error states that the two files are inconsistent."""
    root = _project(tmp_path / "proj")
    team = TeamCollaboration(str(root))
    assert team.create_rule("naming", "d", {"functions": "snake_case"}, author="a")
    rules_file = root / team_module.RULES_FILE
    before = rules_file.read_text(encoding="utf-8")
    real_write = team_module.safe_write_text

    def history_fails(root_dir, path, text, *args, **kwargs):
        if str(path) == team_module.HISTORY_FILE:
            raise PermissionError(13, "simulated write failure")
        return real_write(root_dir, path, text, *args, **kwargs)

    monkeypatch.setattr(team_module, "safe_write_text", history_fails)
    assert team.update_rule("naming", {"functions": "camelCase"}, author="b") is False
    assert rules_file.read_text(encoding="utf-8") == before and team.load_error is None
    monkeypatch.setattr(TeamCollaboration, "_restore_rules_file", lambda self, previous: "simulated restore failure")
    assert team.update_rule("naming", {"functions": "camelCase"}, author="b") is False
    assert "the two files are inconsistent" in team.load_error


def test_safe_write_text_without_overwrite_skips_the_temporary_file(tmp_path, monkeypatch):
    """X11: with overwrite=False the target is created directly (no temporary file, no replace) and None is returned if
    it exists; only overwrite=True goes through the atomic replace."""
    def no_replace(*args, **kwargs):
        raise OSError("os.replace must not be called")

    monkeypatch.setattr(os, "replace", no_replace)
    assert utils.safe_write_text(tmp_path, "a.py", "x = 1\n", overwrite=False) is not None
    assert utils.safe_write_text(tmp_path, "a.py", "x = 2\n", overwrite=False) is None
    assert (tmp_path / "a.py").read_text(encoding="utf-8") == "x = 1\n"
    with pytest.raises(OSError, match="must not be called"):
        utils.safe_write_text(tmp_path, "a.py", "x = 3\n")
