"""Design K1, line A2 (the second readers): a reader that decided a setting a second time, beside the loader, now asks
the loader's record (the designer's words of 2026-12-12: "a mistake in a gate setting never loosens the gate, and a
silence never reads as a pass").

- C06-4: the exporters of the API (RuleUI.export_config, TeamCollaboration.export_rules) ask the loader for the second
  opinion; a rules file that cannot be loaded closes every path, as the gate refuses then: one that cannot be read,
  parsed or is no mapping, and one the loader REFUSES. Built by its own line (the lead's ruling of 2026-12-21): the
  template tables moved below config (rule_templates_tables), so that the exporters' module asks ConfigManager with no
  import cycle; tests/test_k1_c064_exporters_ask_the_loader.py holds the rest of the row.
- 12-3: the enforcement layer's rules and enabled are a fact of its guard's configuration: after an MCP retry of a
  repaired enforcement.json, pre_flight_check and safe_write hold one threshold, and enabled false is read.
- 12-5: presence answers CANNOT_TELL, with the system's reason, for a look that fails with anything but "nothing is
  there" (EIO, ESTALE ...); a rules file that cannot be looked up is then "cannot be loaded", not "no rules file".
- C05b-18: baseline.file holding a NUL is not a path (the lead's ruling on k1a2-3: any other character a file system
  accepts is a path, as on main): the gate and rules check give its one reason.
- N-45: the schema is an aid that may take more than the loader, never less (the direction test lives in
  tests/test_config_schema_probes.py)."""
import errno
import json
import os

import pytest

from headrace import Headrace
from headrace.enforcement import get_enforcement

# Six naming warnings (60) and the missing-test notice (5): risk 65, over the default threshold 60
WARNINGS_65 = "".join(f"def Bad{i}():\n    pass\n\n" for i in range(6))
RULE_70 = {"enforcement": {"rules": [{"name": "seventy", "check_type": "pre-write", "threshold": 70,
                                      "blocking": True}]}}


def _project(root, rules=None, enforcement=None):
    (root / ".headrace").mkdir(parents=True)
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    if rules is not None:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(enforcement, encoding="utf-8")
    return root


# ---------- C06-4: the exporters ask the loader ----------

PROTECTED = "second_opinion:\n  command: [tool]\n  protect: ['exports/**']\n"
# A mistake the loader refuses (design K1, line A1): a name in forbidden_dependencies that names no layer
REFUSED = ("layers:\n  - name: views\n    pattern: 'views/**'\n    forbidden_dependencies: [repositorys]\n"
           "  - name: repositories\n    pattern: 'repositories/**'\n")


@pytest.mark.parametrize("rules", ["- a\n", "naming: [\n", REFUSED], ids=["shape", "parse", "refused"])
def test_an_exporter_is_refused_while_the_rules_file_cannot_be_loaded(tmp_path, rules):
    from headrace.core_second_opinion_exports import closed_in_project
    from headrace.rule_ui import RuleUI
    from headrace.team import TeamCollaboration
    root = _project(tmp_path / "p", rules=rules)
    reason = closed_in_project(root, root / "out.json")
    assert reason is not None and "the rules file .headrace/rules.yaml cannot be loaded" in reason, reason
    assert RuleUI(str(root)).export_config(str(root / "ui.json")) is False
    assert TeamCollaboration(str(root)).export_rules(str(root / "team.json")) is False
    assert not (root / "ui.json").exists() and not (root / "team.json").exists()


def test_the_exporters_take_the_loaders_second_opinion(tmp_path):
    from headrace.core_second_opinion_exports import closed_in_project
    root = _project(tmp_path / "p", rules=PROTECTED)
    assert closed_in_project(root, root / "exports" / "a.json") is not None
    assert closed_in_project(root, root / "elsewhere.json") is None
    bare = _project(tmp_path / "q", rules="naming:\n  functions: snake_case\n")
    assert closed_in_project(bare, bare / "out.json") is None
    none = _project(tmp_path / "r")
    assert closed_in_project(none, none / "out.json") is None


def test_the_exporters_read_no_rules_file_of_their_own():
    """The one reader: the module asks the loader's reading of a settings file, it loads no YAML itself"""
    import inspect
    from headrace import core_second_opinion_exports as module
    text = inspect.getsource(module)
    assert "load_yaml" not in text and "read_rules_file" not in text and "safe_load" not in text


# ---------- 12-3: the layer's rules are its guard's ----------

def _retried_guard(root):
    """The guard an MCP session's retry builds once the enforcement file that could not be loaded is repaired"""
    from headrace.mcp_retry import recorded, retried

    class Session:
        def __init__(self, guard):
            self.guard, self.extra_guard, self.nested_guards, self.pending_notes = guard, None, {}, []

        def build(self, path):
            return recorded(Headrace, path, None, None)

    first = recorded(Headrace, str(root), None, None)
    session = Session(first)
    return first, session, lambda: retried(session, session.guard)


@pytest.mark.parametrize("repaired, written", [(RULE_70, True), ({"enforcement": {"enabled": False}}, True)],
                         ids=["threshold", "enabled"])
def test_after_a_retry_pre_flight_and_safe_write_hold_one_setting(tmp_path, repaired, written):
    root = _project(tmp_path / "p", enforcement="[1]")
    first, session, retry = _retried_guard(root)
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(repaired), encoding="utf-8")
    fresh = retry()
    assert fresh is not first and session.pending_notes, session.pending_notes
    layer = get_enforcement(str(root), fresh)
    assert layer.go_ahead_threshold == fresh.go_ahead_threshold
    assert layer.enabled is repaired["enforcement"].get("enabled", True)
    outcome = layer.safe_write("src/new.py", WARNINGS_65)
    assert (outcome["action"] == "written") is written, outcome


def test_a_layer_given_another_guard_reads_that_guard_s_enforcement(tmp_path):
    """get_enforcement with a second guard of the same project: the layer's rules are the second guard's"""
    root = _project(tmp_path / "p")
    first = get_enforcement(str(root), Headrace(str(root)))
    assert "seventy" not in [rule.name for rule in first.rules]  # read under the first guard
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(RULE_70), encoding="utf-8")
    second = Headrace(str(root))
    layer = get_enforcement(str(root), second)
    assert second.go_ahead_threshold == 70
    assert [rule.name for rule in layer.rules] == ["seventy"] and layer.go_ahead_threshold == 70


def test_a_named_enforcement_file_and_an_assigned_list_still_rule_the_layer(tmp_path):
    """docs/API.md: config_path given explicitly decides the rules and enabled; rules may be assigned"""
    from headrace.enforcement import EnforcementLayer, EnforcementRule
    root = _project(tmp_path / "p")
    (root / "lenient.json").write_text(json.dumps({"enforcement": {"enabled": False, "rules": [
        {"name": "lenient", "check_type": "pre-write", "threshold": 90}]}}), encoding="utf-8")
    layer = EnforcementLayer(str(root), config_path=str(root / "lenient.json"), guard=Headrace(str(root)))
    assert [rule.name for rule in layer.rules] == ["lenient"] and layer.enabled is False
    layer.rules = [EnforcementRule(name="mine", description="", check_type="pre-write", threshold=20)]
    layer.enabled = True
    assert [rule.name for rule in layer.rules] == ["mine"] and layer.enabled is True
    layer.rules.append(EnforcementRule(name="more", description="", check_type="post-write", threshold=20))
    assert [rule.name for rule in layer.rules] == ["mine", "more"]


# ---------- 12-5: a look that fails is not "absent" ----------

def _failing(monkeypatch, target, code):
    """os.stat and os.lstat raise OSError(code) for target (a stand-in for a disk that fails)"""
    import headrace.safe_io as safe_io
    real_stat, real_lstat = os.stat, os.lstat

    def wrap(real):
        def call(path, *args, **kwargs):
            if os.fspath(path) == os.fspath(target):
                raise OSError(code, os.strerror(code), os.fspath(path))
            return real(path, *args, **kwargs)
        return call
    monkeypatch.setattr(safe_io.os, "stat", wrap(real_stat))
    monkeypatch.setattr(safe_io.os, "lstat", wrap(real_lstat))


@pytest.mark.parametrize("code", [errno.EIO, errno.ESTALE, getattr(errno, "ETIMEDOUT", errno.EIO)])
@pytest.mark.parametrize("follow", [False, True])
def test_a_look_that_fails_cannot_be_told(tmp_path, monkeypatch, code, follow):
    from headrace.unsearchable import CANNOT_TELL, presence
    target = tmp_path / "f.txt"
    target.write_text("x", encoding="utf-8")
    _failing(monkeypatch, target, code)
    told = presence(target, tmp_path, follow=follow)
    assert told.answer == CANNOT_TELL and os.strerror(code) in (told.reason or ""), told


@pytest.mark.parametrize("code", [errno.ENOENT, errno.ENOTDIR])
def test_a_look_that_finds_nothing_is_still_absent(tmp_path, monkeypatch, code):
    from headrace.unsearchable import ABSENT, presence
    target = tmp_path / "f.txt"
    _failing(monkeypatch, target, code)
    assert presence(target, tmp_path).answer == ABSENT


def test_a_listing_that_fails_cannot_be_told(tmp_path, monkeypatch):
    from headrace import unsearchable
    from headrace.unsearchable import CANNOT_TELL, listing
    directory = tmp_path / "d"
    directory.mkdir()
    real = os.scandir

    def scandir(path="."):
        if os.fspath(path) == os.fspath(directory):
            raise OSError(errno.EIO, os.strerror(errno.EIO), os.fspath(path))
        return real(path)
    monkeypatch.setattr(unsearchable.os, "scandir", scandir)
    told = listing(directory, tmp_path)
    assert told.answer == CANNOT_TELL and os.strerror(errno.EIO) in told.reason, told


@pytest.mark.parametrize("code", [errno.ENOENT, errno.ENOTDIR])
def test_a_listing_that_finds_nothing_is_still_absent(tmp_path, monkeypatch, code):
    from headrace import unsearchable
    from headrace.unsearchable import ABSENT, listing
    directory = tmp_path / "d"

    def scandir(path="."):
        raise OSError(code, os.strerror(code), os.fspath(path))
    monkeypatch.setattr(unsearchable.os, "scandir", scandir)
    assert listing(directory, tmp_path).answer == ABSENT


def test_a_rules_file_that_cannot_be_looked_up_cannot_be_loaded(tmp_path, monkeypatch):
    root = _project(tmp_path / "p", rules="naming:\n  functions: camelCase\n")
    _failing(monkeypatch, root / ".headrace" / "rules.yaml", errno.EIO)
    result = Headrace(str(root)).check_file("src/app.py")
    found = [v for v in result.violations if v.type == "rules_file"]
    assert found and result.go_ahead is False, [v.message for v in result.violations]


# ---------- C05b-18: one reason for a baseline path that is no path ----------

@pytest.mark.parametrize("value", ["a\\0b.json", "\\0"], ids=["nul", "only"])
def test_a_baseline_file_holding_a_nul_is_no_path(tmp_path, value):
    from headrace.baseline import NOT_A_PATH, baseline_path
    from headrace.cli_rules import lint_rules
    import yaml
    written = yaml.safe_load(f'f: "{value}"')["f"]
    assert baseline_path({"file": written}) == (None, NOT_A_PATH)
    root = _project(tmp_path / "p", rules=f'baseline:\n  file: "{value}"\n')
    result = Headrace(str(root)).check_file("src/app.py")
    gate = [note for note in result.skipped_checks if NOT_A_PATH in note]
    lint = [f["message"] for f in lint_rules(root) if f["level"] == "error" and NOT_A_PATH in f["message"]]
    assert gate and lint, (result.skipped_checks, lint_rules(root))
    everything = " ".join(result.skipped_checks + [f["message"] for f in lint_rules(root)])
    assert "does not exist" not in everything and "cannot be read" not in everything, everything


def test_a_configuration_reads_its_enforcement_settings_once(tmp_path):
    """The go-ahead threshold, the exempt files and the layer's rules are one read of a configuration
    (ConfigManager.enforcement_settings): a file changed after it gives none of them a second value"""
    from headrace.config import ConfigManager
    root = _project(tmp_path / "p", enforcement=json.dumps(RULE_70))
    manager = ConfigManager(root)
    assert manager.get_go_ahead_threshold() == 70
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(
        {"enforcement": {"ignore_patterns": ["x/**"], "rules": [{"name": "ten", "check_type": "pre-write",
                                                                 "threshold": 10}]}}), encoding="utf-8")
    assert manager.get_go_ahead_threshold() == 70 and manager.get_ignore_patterns() == []
    assert [rule["name"] for rule in manager.enforcement_settings()["rules"]] == ["seventy"]
