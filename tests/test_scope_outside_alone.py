"""A file outside the scope passes when checked alone, as it does in its directory (the designer's answer Q6 B of
2026-11-30): at `check <file>`, `pre-commit`, `pre_flight_check`, `check_file`, `enforcement_check`, `safe_write`
and its recheck, and the Python API no rule of the enforcement layer acts on it, a blocking rule at threshold 0
included; its result says "not checked" with its reason, as before. An exempt file stays as it was: refused alone
and in its directory under such a rule. No file inside the scope passes because of it, however its path is spelled."""
import json
import os
import sys

import pytest

import _changelog
from conformance.entry_calls import git_staged, inside, quiet, tool
from test_scope_empty import run

CLEAN = "def clean():\n    return 1\n"
RULES = ('scope: ["src/**"]\ntest_presence:\n  enabled: false\n'
         "exemptions:\n  - pattern: src/gen/**\n    reason: generated\n")
ZERO = [{"name": "zero", "threshold": 0, "check_type": "pre-write", "blocking": True},
        {"name": "post0", "threshold": 0, "check_type": "post-write", "blocking": False}]
WARN = [{"name": "warn0", "threshold": 0, "check_type": "pre-write", "blocking": False}]
OUTSIDE_SUMMARY = "⏭️ not checked, outside the scope of the rules file: {}"


def _project(root, rules=RULES, enforcement=ZERO, files=None):
    files = files if files is not None else {"src/m.py": CLEAN, "other/o.py": CLEAN, "src/gen/g.py": CLEAN}
    for rel, text in {"pyproject.toml": "", ".headrace/rules.yaml": rules, **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if enforcement is not None:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": enforcement}}),
                                                           encoding="utf-8")
    return root


def _answers(root, rel, new):
    """every single-file entry point's answer for rel (and a write of new), the write undone after"""
    from headrace import Headrace
    from headrace.enforcement import EnforcementLayer
    out = {"check": run(root, "check", rel, "--format", "json")[:2], "text": run(root, "check", rel)[:2],
           "pre_flight_check": tool(root, "pre_flight_check", {"file_path": rel, "code": CLEAN}),
           "check_file": tool(root, "check_file", {"file_path": rel}),
           "enforcement_check": tool(root, "enforcement_check", {"file_path": rel, "content": CLEAN}),
           "safe_write": tool(root, "safe_write", {"file_path": new, "content": CLEAN})}
    out["written"] = (root / new).exists()
    if out["written"]:
        (root / new).unlink()
    with inside(root):
        guard, layer = quiet(Headrace, str(root)), quiet(EnforcementLayer, str(root))
        result = quiet(guard.check_file, rel)
        out["api.check_file"] = (result.go_ahead, result.risk_level, result.summary, result.block_reason)
        result = quiet(guard.check_new_code, new, CLEAN)
        out["api.check_new_code"] = (result.go_ahead, result.risk_level, result.summary, result.block_reason)
        before, after = quiet(layer.check_before_write, rel, CLEAN), quiet(layer.check_after_write, rel)
        out["api.before"] = (before.passed, before.action_taken, before.message)
        out["api.after"] = (after.passed, after.action_taken, after.message)
    return out


def test_a_file_outside_the_scope_passes_alone_under_a_rule_at_threshold_0(tmp_path):
    root = _project(tmp_path / "p")
    out = _answers(root, "other/o.py", "other/n.py")
    code, text = out["check"]
    single = json.loads(text)
    assert (code, single["go_ahead"], single["risk_level"]) == (0, True, "not_checked"), text
    assert "block_reason" not in single and single["summary"] == OUTSIDE_SUMMARY.format("other/o.py"), text
    assert single["skipped_checks"] == ["file outside scope"], text
    assert out["text"][0] == 0 and "Reason:" not in out["text"][1] and "not checked" in out["text"][1], out["text"]
    for name in ("pre_flight_check", "check_file"):
        assert out[name]["go_ahead"] is True and "block_reason" not in out[name], out[name]
        assert out[name]["risk_level"] == "not_checked", out[name]
    enforced = out["enforcement_check"]
    assert (enforced["passed"], enforced["action_taken"]) == (True, "not_checked"), enforced
    assert enforced["message"] == OUTSIDE_SUMMARY.format("other/o.py"), enforced
    written = out["safe_write"]
    assert out["written"] and written["action"] == "written", written
    assert written["check"]["action_taken"] == "not_checked", written
    assert written["post_check"] == "post-write recheck: " + OUTSIDE_SUMMARY.format("other/n.py"), written
    assert out["api.check_file"] == (True, "not_checked", OUTSIDE_SUMMARY.format("other/o.py"), None)
    assert out["api.check_new_code"] == (True, "not_checked", OUTSIDE_SUMMARY.format("other/n.py"), None)
    assert out["api.before"] == (True, "not_checked", OUTSIDE_SUMMARY.format("other/o.py"))
    assert out["api.after"] == (True, "not_checked", "post-write recheck: " + OUTSIDE_SUMMARY.format("other/o.py"))


@pytest.mark.parametrize("rules", [ZERO, WARN], ids=["blocking-and-post-write", "warning"])
def test_no_rule_of_the_enforcement_layer_acts_on_it(tmp_path, rules):
    """the outside file's answers under the rules are the answers without any rule"""
    with_rules = _answers(_project(tmp_path / "with", enforcement=rules), "other/o.py", "other/n.py")
    without = _answers(_project(tmp_path / "without", enforcement=None), "other/o.py", "other/n.py")
    assert json.dumps(with_rules, sort_keys=True) == json.dumps(without, sort_keys=True)


def test_pre_commit_passes_a_staged_file_outside_the_scope(tmp_path):
    root = _project(tmp_path / "p")
    git_staged(root, "other/o.py")
    code, out, _ = run(root, "pre-commit", "--staged")
    assert code == 0 and "does not pass" not in out, out


# ---------- the exempt file beside it: as on main (2281bc47), alone and in its directory ----------

EXEMPT_REFUSED = "code quality below standard: risk 0/100 reaches the threshold 0 of rule zero; the file was not checked"


def test_an_exempt_file_beside_it_is_refused_alone_and_in_its_directory(tmp_path):
    root = _project(tmp_path / "p")
    out = _answers(root, "src/gen/g.py", "src/gen/n.py")
    code, text = out["check"]
    assert (code, json.loads(text)["go_ahead"], json.loads(text)["block_reason"]) == (
        1, False, "risk score reached threshold 0"), text
    assert "Reason: risk score reached threshold 0; the file was not checked" in out["text"][1], out["text"]
    assert out["pre_flight_check"]["go_ahead"] is False and out["check_file"]["go_ahead"] is False
    assert (out["enforcement_check"]["action_taken"], out["enforcement_check"]["message"]) == ("blocked",
                                                                                              EXEMPT_REFUSED)
    assert out["safe_write"]["action"] == "blocked" and not out["written"], out["safe_write"]
    assert out["api.before"] == (False, "blocked", EXEMPT_REFUSED)
    assert out["api.after"] == (True, "warned", "post-write recheck warning: risk 0/100 reaches the threshold 0 of "
                                                "rule post0; the file was not checked")
    directory = json.loads(run(root, "check", "src/gen", "--format", "json")[1])
    assert [entry["go_ahead"] for entry in directory["files"]] == [False] and directory["go_ahead"] is False
    whole = {entry["file"]: entry["go_ahead"] for entry in json.loads(run(root, "check", ".", "--format",
                                                                          "json")[1])["files"]}
    assert (whole["other/o.py"], whole["src/gen/g.py"]) == (True, False), whole
    git_staged(root, "src/gen/g.py")
    code, out_text, _ = run(root, "pre-commit", "--staged")
    assert code == 1 and "⛔ src/gen/g.py does not pass (0/100, risk score reached threshold 0; the file was not " \
        "checked)" in out_text, out_text


# ---------- no file inside the scope passes because of it ----------

def _refused(root, rel):
    """whether pre_flight_check, check_new_code and the enforcement layer's pre-write check refuse a write of CLEAN
    to rel, and check_file refuses rel when it exists (all alike)"""
    from headrace import Headrace
    from headrace.enforcement import EnforcementLayer
    preflight = tool(root, "pre_flight_check", {"file_path": rel, "code": CLEAN})
    with inside(root):
        guard = quiet(Headrace, str(root))
        new = quiet(guard.check_new_code, rel, CLEAN)
        on_disk = quiet(guard.check_file, rel) if os.path.lexists(root / rel) else None
        before = quiet(quiet(EnforcementLayer, str(root)).check_before_write, rel, CLEAN)
    refused = [preflight["go_ahead"] is False, new.go_ahead is False, before.action_taken == "blocked"] + (
        [] if on_disk is None else [on_disk.go_ahead is False])
    assert len(set(refused)) == 1, (rel, refused)  # every entry point answers alike
    return refused[0]


SCOPES = {
    "overlapping": ('["src/**", "src/app/**"]', ["src/app/x.py", "src/app/new.py", "src/m.py"], []),
    "bang": ('["src/**", "!src/gen/**"]', ["src/m.py", "src/app/x.py"], ["src/gen/g.py", "src/gen/new.py"]),
    "bang-only": ('["!other/**"]', ["src/m.py", "src/app/x.py", "lib/keep.py"], ["other/o.py"]),
    # a target outside the scope with a file inside by another entry
    "another-entry": ('["src/app/**", "lib/keep.py"]', ["lib/keep.py", "src/app/x.py"], ["lib/other.py", "src/m.py"]),
}


@pytest.mark.parametrize("case", sorted(SCOPES))
def test_a_file_inside_the_scope_stays_refused_alone(tmp_path, case):
    scope, inside_paths, outside_paths = SCOPES[case]
    files = {"src/m.py": CLEAN, "src/app/x.py": CLEAN, "src/gen/g.py": CLEAN, "lib/keep.py": CLEAN,
             "lib/other.py": CLEAN, "other/o.py": CLEAN}
    root = _project(tmp_path / "p", f"scope: {scope}\ntest_presence:\n  enabled: false\n", files=files)
    assert [rel for rel in inside_paths if not _refused(root, rel)] == []
    assert [rel for rel in outside_paths if _refused(root, rel)] == []


def _case_insensitive(root) -> bool:
    return os.path.exists(root / "SRC")


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_no_spelling_or_link_takes_a_file_inside_the_scope_outside(tmp_path):
    files = {"src/app/x.py": CLEAN, "other/o.py": CLEAN}
    root = _project(tmp_path / "p", 'scope: ["src/app/**"]\ntest_presence:\n  enabled: false\n', files=files)
    os.symlink("../src/app/x.py", root / "other" / "l.py")
    os.symlink("../src/app", root / "other" / "appdir")
    os.symlink("../../other/o.py", root / "src" / "app" / "lo.py")
    spellings = ["src/app/x.py", "./src/app/x.py", "src//app/x.py", "src/./app/x.py", "other/../src/app/x.py",
                 str(root / "src" / "app" / "x.py"), "src\\app\\x.py", "other/l.py", "other/appdir/x.py",
                 "other/appdir/new.py", "src/app/new.py"]
    if _case_insensitive(root):
        spellings += ["SRC/app/x.py", "src/APP/x.py", "SRC/app/new.py", "src/APP/new.py"]
    assert [rel for rel in spellings if not _refused(root, rel)] == []
    # a link inside the scope to a file outside it names that file, which is outside: as in its directory
    assert not _refused(root, "src/app/lo.py") and not _refused(root, "other/o.py")


def test_a_windows_spelling_of_a_directory_inside_the_scope_stays_refused(tmp_path, monkeypatch):
    """Windows drops a trailing dot or space of a name and the suffix ::$DATA: src/app./n.py is src/app/n.py there,
    so it is not taken outside the scope by its spelling (built for Windows; held here by the platform switch)"""
    from headrace import core_skips
    root = _project(tmp_path / "p", 'scope: ["src/app/**", "lib/keep.py"]\ntest_presence:\n  enabled: false\n',
                    files={"src/app/x.py": CLEAN, "other/o.py": CLEAN})
    monkeypatch.setattr(core_skips, "_WINDOWS", True)
    assert [rel for rel in ("src/app./n.py", "src/app /n.py", "src/app../n.py", "lib/keep.py.", "lib/keep.py::$DATA")
            if not _refused(root, rel)] == []
    assert not _refused(root, "other/n.py") and not _refused(root, "other./n.py")
    from headrace.enforcement import EnforcementLayer
    with inside(root):
        before = quiet(quiet(EnforcementLayer, str(root)).check_before_write, "src/app./n.py", CLEAN)
    assert before.message.startswith("code quality below standard: risk 0/100 reaches the threshold 0 of rule zero")
    monkeypatch.setattr(core_skips, "_WINDOWS", False)
    if os.name != "nt":
        assert not _refused(root, "src/app./n.py")  # elsewhere a directory of its own, outside the scope


def test_it_is_announced_under_changed_and_config_md_says_it():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    changed = _changelog.subsection("internal 0.1.3", "Changed")
    assert "**A file outside the scope passes when it is checked alone, as it does in its directory** (announced; " \
        "the designer's answer Q6 B of 2026-11-30)" in changed
    config = " ".join((root / "CONFIG.md").read_text(encoding="utf-8").split())
    assert "No enforcement rule acts on a file outside the scope, a rule at threshold 0 included, whether it is " \
        "checked alone or in the answer of a directory" in config
    assert "nothing blocks unless an enforcement rule's `threshold` is 0, which acts on every write), and " \
        "`skipped_checks` holds \"file outside scope\"" not in config


# ---------- the lead's ruling for the meeting with three-files (L5 of the review) ----------

def _outside_result(violations, notes=("file outside scope",)):
    from headrace.core import CheckResult
    return CheckResult(file="web/a.js", violations=list(violations), risk_score=100 if violations else 0,
                       go_ahead=not violations, summary="⏭️ not checked, outside the scope of the rules file: web/a.js",
                       skipped_checks=list(notes), block_reason="a finding" if violations else None)


def test_a_finding_beside_the_outside_note_is_never_passed():
    """A file outside the scope stays outside the rules while a family's rules file cannot be loaded (the scope is
    the shared file's statement, and that file loaded); but a result that carries a finding beside the note (the
    family file's, once three-files gives it) is not passed by the outside rule: outside_the_rules leaves it as it
    is and the enforcement layer judges it. Built by hand: no path reaches it at this head"""
    from headrace.checkers.base import Violation
    from headrace.core_not_checked import outside_the_rules, passed_outside_the_rules
    finding = Violation(type="rules_file", severity="error", message="rules.js.yaml cannot be loaded", file="web/a.js")
    held = outside_the_rules(_outside_result([finding]))
    assert (held.go_ahead, held.block_reason, passed_outside_the_rules(held)) == (False, "a finding", False)
    clean = outside_the_rules(_outside_result([]))
    assert (clean.go_ahead, passed_outside_the_rules(clean)) == (True, True)
    two = _outside_result([], notes=("file outside scope", "layer dependencies (no layers configured)"))
    two.go_ahead, two.block_reason = False, "risk score reached threshold 0"
    assert outside_the_rules(two).go_ahead is False and passed_outside_the_rules(two) is False


def test_while_the_shared_rules_file_cannot_be_loaded_there_is_no_scope_and_nothing_passes(tmp_path):
    root = _project(tmp_path / "p")
    (root / ".headrace" / "rules.yaml").write_text("scope: [\n", encoding="utf-8")
    code, out, _ = run(root, "check", "other/o.py", "--format", "json")
    answer = json.loads(out)
    assert code == 1 and answer["go_ahead"] is False and "file outside scope" not in answer["skipped_checks"], out


def test_check_bytes_takes_the_path_as_given_and_says_so(tmp_path):
    """N1 of the review: check_bytes gets no file, so it judges the path as spelled (its contract); docs/API.md says it"""
    from pathlib import Path
    from headrace import Headrace
    root = _project(tmp_path / "p")
    with inside(root):
        guard = quiet(Headrace, str(root))
        spelled = quiet(guard.check_bytes, "SRC/m.py", CLEAN.encode())
        exact = quiet(guard.check_bytes, "src/m.py", CLEAN.encode())
    assert spelled.skipped_checks == ["file outside scope"] and spelled.go_ahead is True
    assert exact.go_ahead is False  # src/m.py is in the scope: the rule at threshold 0 refuses it
    api = " ".join((Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8").split())
    assert "It takes the path as given and resolves nothing, no symbolic link and no spelling in another case or " \
        "Unicode form" in api
