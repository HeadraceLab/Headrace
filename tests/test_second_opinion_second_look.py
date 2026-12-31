"""The repairs of the second review of the second opinion (the rest of the branch) and of the second look at its
security core, as the lead ruled them on 2026-11-30 (split out of test_second_opinion_review_core.py). Every provider
here is the tests' own stand-in, bounded by itself."""
import json
import sys

import pytest
import yaml

from _second_opinion_provider import Provider, consent, consenting, end
from conformance.entry_calls import cli, tool
from headrace import Headrace, safe_write_file
from headrace import core_second_opinion_host as host

FINE = "def fine_value():\n    return 1\n"
GOOD = "def good_value():\n    return 2\n"


@pytest.fixture
def provider(tmp_path):
    made = Provider(tmp_path / "provider")
    yield made
    for start in made.starts:
        end(start.get("pid"))


def _project(root, command, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


# ---------- the second review: an opinion's warning decides when it lifts the risk over the pass line ----------

@pytest.mark.parametrize("bad, decides", [(5, True), (4, False)])
def test_r2_a_warning_of_the_opinion_decides_when_it_lifts_the_risk_over_the_pass_line(tmp_path, provider, bad,
                                                                                       decides):
    provider.findings({"severity": "warning", "message": "the refund path skips the audit log", "line": 1})
    root = _project(tmp_path / "p", provider.command)
    text = "".join(f"def Bad{chr(65 + n)}():\n    return {n}\n\n\n" for n in range(bad))
    (root / "src" / "fine.py").write_text(text, encoding="utf-8")
    result = consenting(root).check_file("src/fine.py")
    assert result.risk_score == bad * 10 + 5 + 10 and result.go_ahead is (not decides)
    assert result.second_opinion["decides"] is decides


# ---------- the second review: one rule of escapes for what a provider or a rules file shows a person ----------

def test_r3_the_message_and_the_suggestion_are_escaped_once_by_the_one_rule(tmp_path, provider, monkeypatch):
    provider.findings({"severity": "warning", "message": "a\x1b[2J ‮b", "line": 1,
                       "suggestion": "use ⁧this⁩"})
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, consent(root))
    out = cli(root, "check", "src/fine.py")[1]
    assert "a\\x1b[2J \\u202eb" in out and "use \\u2067this\\u2069" in out, out
    assert not any(char in out for char in "\x1b‮⁧⁩")


def test_r3_rules_check_shows_the_argument_list_with_its_bidirectional_controls_escaped(tmp_path):
    root = _project(tmp_path / "p", ["tools/review‮", "--x"])
    out = cli(root, "rules", "check")[1]
    assert "tools/review\\u202e" in out and "‮" not in out, out


def test_r3_the_announcement_shows_the_argument_list_escaped(tmp_path, provider, capsys):
    root = _project(tmp_path / "p", provider.command + ["arg‮"])
    capsys.readouterr()
    consenting(root).check_file("src/fine.py")
    err = capsys.readouterr().err
    assert "arg\\u202e" in err and "‮" not in err, err


def test_r3_names_of_the_project_follow_the_same_rule():
    from headrace.visible import visible
    assert visible("src/a‮b.py") == "src/a\\u202eb.py"
    assert visible("x\\y ⁦") == "x\\\\y \\u2066"  # with an escape in the text, a backslash is doubled


# ---------- the second review: the decides clause ends the summary, outside its parentheses ----------

def test_r4_the_decides_clause_ends_the_summary(tmp_path):
    root = _project(tmp_path / "p", ["tools/second-opinion"], required=True)
    result = Headrace(str(root)).check_file("src/fine.py")
    clause = "; the second opinion of 'reviewer' decides: without its findings this file passes"
    assert result.summary.endswith(clause) and result.summary.count(clause) == 1, result.summary
    assert "decides" not in result.summary[:result.summary.index(")")]
    assert result.block_reason.endswith(clause)


# ---------- the second review, decision 4 changed: only an entry without checks, or naming the opinion, silences it ----

def _exempted(root, checks):
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["exemptions"] = [{"pattern": "src/fine.py", "reason": "frozen", **({"checks": checks} if checks else {})}]
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    return Headrace(str(root)).check_file("src/fine.py")


def test_r8_an_entry_of_the_built_in_checks_alone_does_not_silence_a_required_opinion(tmp_path):
    from headrace.core_findings import BUILT_IN_EXEMPTIBLE
    result = _exempted(_project(tmp_path / "p", ["tools/second-opinion"], required=True), list(BUILT_IN_EXEMPTIBLE))
    assert result.second_opinion["state"] == "not_checked" and result.go_ahead is False
    assert all(v.type == "second_opinion" for v in result.violations)


@pytest.mark.parametrize("checks", [None, ["second_opinion"]], ids=["without checks", "naming the opinion"])
def test_r8_an_entry_without_checks_or_naming_the_opinion_silences_it(tmp_path, checks):
    result = _exempted(_project(tmp_path / "p", ["tools/second-opinion"], required=True), checks)
    assert result.second_opinion["state"] == "not_asked" and result.go_ahead is not False


def test_r8_without_an_opinion_the_built_in_checks_listed_still_exempt_the_file_wholly(tmp_path):
    from headrace.core_findings import BUILT_IN_EXEMPTIBLE
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump({"exemptions": [
        {"pattern": "src/fine.py", "reason": "frozen", "checks": list(BUILT_IN_EXEMPTIBLE)}]}), encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "fine.py").write_text("def BadName():\n    return 1\n", encoding="utf-8")
    result = Headrace(str(root)).check_file("src/fine.py")
    assert result.risk_level == "not_checked" and result.violations == []


# ---------- the second review: wording ----------

@pytest.mark.parametrize("shared", [False, True])
def test_r9_a_family_file_s_section_is_a_refusal(tmp_path, shared):
    """A second opinion is the shared rules' alone: written in a family file it is a refusal of that file, whatever it
    holds (the designer's letter 3 (b) of 2026-12-23), which names the section and claims no effect"""
    root = _project(tmp_path / "p", ["tools/second-opinion"]) if shared else tmp_path / "p"
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    (root / ".headrace" / "rules.python.yaml").write_text("second_opinion:\n  command: [x]\n", encoding="utf-8")
    out = cli(root, "rules", "check")[1]
    line = next(line for line in out.splitlines() if "rules.python.yaml (second_opinion at line 1 is " in line)
    assert "rules file cannot be loaded: " in line and "would loosen the gate" not in line, line


def test_r9_one_second_is_singular(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "1")
    provider.behave(kind="sleep", seconds=30)
    root = _project(tmp_path / "p", provider.command)
    result = consenting(root).check_file("src/fine.py")
    assert "second opinion of 'reviewer' (the command did not finish in 1 second)" in result.skipped_checks


# ---------- the second look (S-1, S-3, S-5), as the designer's answer Q5 left it: a named directory is closed whole,
# a named file and a name not yet there each themselves (the rows of the third look: test_second_opinion_floor.py) ----

def _judge(tmp_path, command, files):
    root = tmp_path / "p"
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return _project(root, command, required=True)


@pytest.mark.parametrize("command, files, written, where", [
    ([sys.executable, "-I", "tools"], {"tools/__main__.py": "VALUE = 1\n"}, "tools/__main__.py",
     "the directory tools holds"),
    ([sys.executable, "-I", "tools"], {"tools/__main__.py": "VALUE = 1\n"}, "tools/deep/new.py",
     "the directory tools holds"),
    ([sys.executable, "tools/later.py"], {}, "tools/LATER.py", "it is part of"),
    ([sys.executable, "tools/review.py"], {"tools/review.py": "VALUE = 1\n"}, "tools/review.py", "it is part of"),
])
def test_s1_what_the_list_names_is_refused_and_the_message_says_why(tmp_path, command, files, written, where):
    root = _judge(tmp_path, command, files)
    answer = safe_write_file(written, GOOD, str(root))
    assert answer["action"] == "rejected" and f"{where} the project's second opinion" in answer["message"], answer
    assert "a person changes it" in answer["message"]


def test_s1_at_the_project_root_only_the_named_entries_are_closed(tmp_path):
    root = _judge(tmp_path, [sys.executable, "review.py", "later.py"], {"review.py": "VALUE = 1\n"})
    for rel in ("review.py", "later.py", "LATER.py", "Review.py"):
        assert safe_write_file(rel, GOOD, str(root))["action"] == "rejected", rel
    assert safe_write_file("src/new.py", GOOD, str(root))["action"] != "rejected"
    assert safe_write_file("other.py", GOOD, str(root))["action"] != "rejected"


def test_s5_a_path_on_another_drive_is_not_inside_the_project(tmp_path):
    from types import SimpleNamespace
    from headrace import core_second_opinion_closed as closed
    other = "D" + ":" + "\\" + "review.py"  # a path on another drive (written apart: no machine path in the tree)
    opinion = SimpleNamespace(command=[other], settings={})
    assert closed.closed_reason(opinion, tmp_path, tmp_path / "src" / "a.py", "src/a.py") is None


# ---------- the second look (S-8): a provider's text is shown as text ----------

TRICKY = "a\\u202e b​ c\U000e0041 d⁪ e f\U0010fffe g "
SHOWN = "a\\\\u202e b\\u200b c\\U000e0041 d\\u206a e\\ue000 f\\U0010fffe g\\u2028"


@pytest.mark.parametrize("argv", [("check", "src/fine.py"), ("check", "src/fine.py", "--format", "markdown"),
                                  ("report", "src/fine.py"), ("report", "src/fine.py", "--format", "html")])
def test_s8_every_format_or_private_character_and_a_backslash_are_escaped_in_a_provider_s_text(tmp_path, provider,
                                                                                            monkeypatch, argv):
    provider.findings({"severity": "warning", "message": TRICKY + " ́️א", "line": 1,
                       "suggestion": TRICKY})
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, consent(root))
    out = cli(root, *argv)[1]
    assert SHOWN + " ́️א" in out, out  # combining marks, selectors and letters stay text
    if argv == ("check", "src/fine.py"):
        assert f"Suggestion: {SHOWN}" in out


def test_s8_the_argument_list_is_shown_by_the_same_rule(tmp_path):
    root = _project(tmp_path / "p", ["tools/review​", "a\\u202e"], required=True)
    out = cli(root, "rules", "check")[1]
    assert "tools/review\\u200b" in out and "a\\\\u202e" in out, out
    result = Headrace(str(root)).check_file("src/fine.py")
    advice = next(v.suggestion for v in result.violations if v.type == "second_opinion")
    assert "tools/review\u200b" in advice  # raw in the result (T-4); escaped where a person reads it
    out = cli(root, "check", "src/fine.py")[1]
    assert "tools/review\\u200b" in out and "\u200b" not in out


# ---------- T-3: with the gate off the required sentence says the write goes ahead, and is never cut apart ----------

def test_t3_with_the_gate_off_the_required_sentence_says_that_safe_write_warns_and_writes(tmp_path):
    from conformance.entry_calls import instructions
    root = _project(tmp_path / "p", ["tools/second-opinion"], required=True)
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["enforcement"] = {"enabled": False}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    line = next(line for line in instructions(root).splitlines() if line.startswith("second_opinion '"))
    assert "blocks every write" not in line and "enforcement is off: safe_write warns and writes" in line, line


# ---------- T-4: the argument list is escaped once where a person reads it, raw in JSON ----------

def test_t4_the_argument_list_in_a_suggestion_is_escaped_once_and_raw_in_json(tmp_path):
    root = _project(tmp_path / "p", ["tools\\review.exe"], required=True)
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json")[1])
    advice = next(v["suggestion"] for v in answer["violations"] if v["type"] == "second_opinion")
    assert "'tools\\review.exe'" in advice
    out = cli(root, "check", "src/fine.py")[1]
    assert "'tools\\\\review.exe'" in out and "'tools\\\\\\\\review.exe'" not in out, out


# ---------- the merge of main dbd94167: a rules file that cannot be loaded; init's measurement ----------

def test_a_rules_file_that_cannot_be_loaded_names_no_opinion_and_starts_nothing(tmp_path, provider, monkeypatch):
    """fix/rules-unloadable: while the rules file cannot be loaded there is no opinion to read; rules_file fails the
    file, the instructions' required sentence and the rules file's never meet"""
    from conformance.entry_calls import instructions
    root = _project(tmp_path / "p", provider.command, required=True)
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(text + "- not a mapping\n", encoding="utf-8")
    monkeypatch.setenv(host.ENV, consent(root, provider.command))
    result = consenting(root, provider.command).check_file("src/fine.py")
    assert [v.type for v in result.violations if v.type in ("rules_file", "second_opinion")] == ["rules_file"]
    assert getattr(result, "second_opinion", None) is None and provider.starts == []
    assert "second_opinion '" not in instructions(root) and provider.starts == []


@pytest.mark.parametrize("argv", [("init",), ("init", "--force")])
def test_init_s_measurement_asks_no_provider(tmp_path, provider, monkeypatch, argv):
    """feat/init-paths: init measures under rules in memory; init is no check (design 1.3) and starts no program"""
    root = _project(tmp_path / "p", provider.command, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    cli(root, *argv)
    tool(root, "generate_rules", {})
    assert provider.starts == []


def test_pre_commit_names_a_file_refused_by_the_opinion_and_one_refused_unchecked_by_a_threshold_0_rule(tmp_path):
    """the merge of main 709a5932: the restored line of every refused file, the '(not checked)' mark and the
    required opinion's lines, in one pre-commit"""
    from conformance.entry_calls import git_staged
    root = _project(tmp_path / "p", ["tools/second-opinion"], required=True)
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["exemptions"] = [{"pattern": "src/skip.py", "reason": "frozen"}]
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": [
        {"name": "strict", "check_type": "pre-write", "threshold": 0, "blocking": True}]}}), encoding="utf-8")
    (root / "src" / "skip.py").write_text(GOOD, encoding="utf-8")
    git_staged(root, "src/fine.py", "src/skip.py", ".headrace/rules.yaml", ".headrace/enforcement.json")
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1
    assert ("- [second_opinion: reviewer] the second opinion of 'reviewer' is required and was not given: external "
            "commands are not enabled for this project on this host") in out
    assert "⛔ src/fine.py does not pass (35/100, error-level violations exist): 1 error" in out
    assert ("⛔ src/skip.py does not pass (0/100, risk score reached threshold 0; the file was not checked)") in out
    assert "2 files do not pass (src/fine.py, src/skip.py (not checked))" in out
    assert "decides" not in out  # at threshold 0 the other findings fail the file alone
