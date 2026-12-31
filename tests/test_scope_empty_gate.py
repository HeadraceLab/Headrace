"""A file outside the scope fails no gate in a directory's answer (the lead's ruling on H1 of the review of stream
scope-empty, 2026-11-30): its entry stays not checked with its reason and takes no part in the verdict, whatever the
enforcement rules say, a rule at threshold 0 included, in check <dir>, check --base, check_project and report. A
check of the file alone (check <file>, pre_flight_check, enforcement_check, safe_write) passes too (the designer's
answer Q6 B of 2026-11-30)."""
import json
import subprocess

import pytest

from conformance.entry_calls import tool
from test_scope_empty import run

CLEAN = "def clean():\n    return 1\n"
FAILING = "class bad_name:\n    pass\n" + "".join(f"x{i} = {i}\n" for i in range(600))
ZERO = {"enforcement": {"rules": [{"name": "zero", "threshold": 0, "check_type": "pre-write", "blocking": True}]}}


def _project(root, scope, files, zero):
    for rel, text in {"pyproject.toml": "", ".headrace/rules.yaml": f"scope: {scope}\ntest_presence:\n  enabled: false\n",
                      **files}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if zero:
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(ZERO), encoding="utf-8")
    return root


def _git(root, *argv):
    subprocess.run(["git", *argv], cwd=root, check=True, capture_output=True)


# (scope, files, target, the outcome without and with the rule at threshold 0: exit code of check, go_ahead)
CASES = {
    "all-out": ('["lib/**"]', {"src/m.py": CLEAN}, ".", (0, True), (0, True)),
    "dir-out": ('["src/**"]', {"src/m.py": CLEAN, "other/o.py": CLEAN}, "other", (0, True), (0, True)),
    # a checked clean file: at threshold 0 every checked file is blocked (the rule's meaning), the outside one is not
    "mixed-clean": ('["src/**"]', {"src/m.py": CLEAN, "other/o.py": CLEAN}, ".", (0, True), (1, False)),
    "mixed-failing": ('["src/**"]', {"src/m.py": FAILING, "other/o.py": CLEAN}, ".", (1, False), (1, False)),
}


@pytest.mark.parametrize("zero", [False, True], ids=["no-rule", "threshold-0"])
@pytest.mark.parametrize("case", sorted(CASES))
def test_a_file_outside_the_scope_takes_no_part_in_the_verdict(tmp_path, case, zero):
    scope, files, target, without, with_zero = CASES[case]
    root = _project(tmp_path / "p", scope, files, zero)
    code, out, _ = run(root, "check", target, "--format", "json")
    data = json.loads(out)
    assert (code, data["go_ahead"]) == (with_zero if zero else without), data["summary"]
    outside = [entry for entry in data["files"] if entry["skipped_checks"] == ["file outside scope"]]
    assert outside and all(entry["go_ahead"] and entry["risk_level"] == "not_checked" and "block_reason" not in entry
                           for entry in outside), outside
    assert "does not pass" not in json.dumps(outside)
    project = tool(root, "check_project", {"path": target, "detail": "full"})
    assert project["go_ahead"] == data["go_ahead"] and project["summary"] == data["summary"], project
    report_code, report, _ = run(root, "report", target, "--format", "json")
    assert json.loads(report)["summary"]["go_ahead"] == data["go_ahead"], report


@pytest.mark.parametrize("zero", [False, True], ids=["no-rule", "threshold-0"])
def test_the_all_out_verdict_stays_not_checked(tmp_path, zero):
    root = _project(tmp_path / "p", '["lib/**"]', {"src/m.py": CLEAN}, zero)
    code, out, _ = run(root, "check", ".")
    assert code == 0 and "Verdict: ⏭️ not checked: no file under . was checked, every file is outside the scope of " \
        "the rules file" in out and "do not pass" not in out, out


@pytest.mark.parametrize("zero", [False, True], ids=["no-rule", "threshold-0"])
def test_check_base_with_only_a_file_outside_the_scope_changed(tmp_path, zero):
    root = _project(tmp_path / "p", '["src/**"]', {"src/m.py": CLEAN, "other/o.py": CLEAN}, zero)
    _git(root, "init", "-q")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "one")
    (root / "other" / "o.py").write_text(CLEAN + "\n", encoding="utf-8")
    code, out, _ = run(root, "check", ".", "--base", "HEAD", "--format", "json")
    assert (code, json.loads(out)["go_ahead"]) == (0, True), out


# The file alone under the rule at threshold 0 passes as in its directory (the designer's answer Q6 B of 2026-11-30;
# before, it was refused, saying that the file was not checked): test_scope_outside_alone.py holds every entry point
def test_the_file_alone_answers_as_in_its_directory(tmp_path):
    root = _project(tmp_path / "p", '["src/**"]', {"src/m.py": CLEAN, "other/o.py": CLEAN}, True)
    code, out, _ = run(root, "check", "other/o.py", "--format", "json")
    single = json.loads(out)
    assert (code, single["go_ahead"], single["risk_level"]) == (0, True, "not_checked"), out
    preflight = tool(root, "pre_flight_check", {"file_path": "other/o.py", "code": CLEAN})
    assert preflight["go_ahead"] is True and preflight["risk_level"] == "not_checked", preflight
    enforced = tool(root, "enforcement_check", {"file_path": "other/o.py", "content": CLEAN})
    assert enforced["passed"] is True and enforced["action_taken"] == "not_checked", enforced
    written = tool(root, "safe_write", {"file_path": "other/n.py", "content": CLEAN})
    assert written.get("action") == "written" and (root / "other" / "n.py").exists(), written


def test_an_exempt_file_is_refused_at_threshold_0_alone_and_in_its_directory(tmp_path):
    """Only an entry outside the scope is outside the rules: an exempt file keeps main's answer under a rule at
    threshold 0 (the second look; a mutant that passes every not-checked entry fails here)"""
    root = _project(tmp_path / "p", '["src/**"]', {"src/m.py": CLEAN, "src/gen/g.py": CLEAN}, True)
    with open(root / ".headrace" / "rules.yaml", "a", encoding="utf-8") as rules:
        rules.write("exemptions:\n  - pattern: src/gen/**\n    reason: generated\n")
    code, out, _ = run(root, "check", "src/gen/g.py", "--format", "json")
    assert (code, json.loads(out)["go_ahead"]) == (1, False), out
    code, out, _ = run(root, "check", "src/gen", "--format", "json")
    data = json.loads(out)
    assert (code, data["go_ahead"]) == (1, False), out
    assert [entry["go_ahead"] for entry in data["files"]] == [False], data["files"]


# ---------- after the merge of main caf112c4: H1 beside main's threshold-0 sentences, and the second opinion ----------

def test_outside_files_pass_beside_a_refused_exempt_file_at_every_directory_output(tmp_path):
    """One project, a rule at threshold 0: the file outside the scope passes and carries neither the "(not checked)"
    refusal mark nor the level high; the exempt file beside it is refused with main's sentences"""
    from conformance.entry_calls import git_staged
    root = _project(tmp_path / "p", '["src/**"]', {"src/gen/g.py": CLEAN, "other/o.py": CLEAN}, True)
    with open(root / ".headrace" / "rules.yaml", "a", encoding="utf-8") as rules:
        rules.write("exemptions:\n  - pattern: src/gen/**\n    reason: generated\n")
    data = json.loads(run(root, "check", ".", "--format", "json")[1])
    entries = {entry["file"]: entry for entry in data["files"]}
    assert data["go_ahead"] is False and entries["src/gen/g.py"]["go_ahead"] is False, data
    assert entries["other/o.py"]["go_ahead"] is True and entries["other/o.py"]["risk_level"] == "not_checked"
    assert data["files_not_checked"] == {"total": 2, "by_kind": {"exempt": 1, "outside the scope": 1}}
    for form in ([], ["--format", "markdown"]):
        out = run(root, "check", ".", *form)[1]
        assert "src/gen/g.py (not checked)" in out and "other/o.py (not checked)" not in out, out
    report = json.loads(run(root, "report", "--format", "json")[1])["summary"]["verdict"]
    assert "src/gen/g.py (not checked)" in report and "other/o.py" not in report, report
    git_staged(root)
    code, out, _ = run(root, "pre-commit", "--staged")
    assert code == 1 and "⛔ src/gen/g.py does not pass (0/100, risk score reached threshold 0; the file was not " \
        "checked)" in out, out


def test_an_entry_outside_the_scope_carries_the_second_opinion_not_asked(tmp_path, monkeypatch):
    import yaml
    from _second_opinion_provider import Provider, consent
    from headrace import core_second_opinion_host as host
    provider = Provider(tmp_path / "provider")
    root = _project(tmp_path / "p", '["src/**"]', {"src/m.py": CLEAN, "other/o.py": CLEAN}, False)
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["second_opinion"] = {"command": provider.command, "name": "reviewer"}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    monkeypatch.setenv(host.ENV, consent(root))
    data = json.loads(run(root, "check", ".", "--format", "json")[1])
    entries = {entry["file"]: entry for entry in data["files"]}
    assert entries["other/o.py"]["second_opinion"]["state"] == "not_asked", entries["other/o.py"]
    assert data["second_opinion"]["answered"] == 1 and data["second_opinion"]["not_asked"] == 1, data["second_opinion"]
