"""K9 line A, the host's consent names the command (row C06-1; design-k9-consent-to-runs-and-writes-20261222.v2.md,
sections 2.1 and 3, "Line K9-A"; the lead's rulings 2 and 8 and the addendum's question 1 (a)).

The designer's answer 6 of 2026-12-19: "Binding the consent to the command (path or digest) and running nothing until
the host consents again is the consistent reading", and "a reader should see which program ran in this result, not
once per process". So an item of HEADRACE_EXTERNAL_COMMANDS is <directory>=sha256:<hex>, the digest made by one
function (core_second_opinion_host.program_identity) of the argument list as the rules write it and, for a program kept
in the project, of its bytes; a bare directory enables nothing and is warned of once with the exact item to set;
headrace rules check prints the item and runs nothing; every result that ran a program names the command and the
program (the field second_opinion, and one line per result in every output for a person).

Tests (the design's numbering): (1) a changed command runs nothing and says which; (2) a changed in-project program
the same; (3) a bare directory; (4) rules check prints the item; (5) every result that ran names it, two calls in one
process both; (6) a directory holding "="; (7) openWorldHint's meaning; (8) one function makes the identity.
"""
import os
import stat
import sys

import pytest
import yaml

from _second_opinion_provider import SCRIPT, Provider, consenting
from conformance.entry_calls import cli, tool
from headrace import Headrace
from headrace import core_second_opinion_host as host
from headrace.config_second_opinion import opinion_text, shown_command

FINE = "def fine_value():\n    return 1\n"
REMARK = {"severity": "warning", "message": "the stand-in has a remark", "line": 1}


@pytest.fixture
def provider(tmp_path):
    return Provider(tmp_path / "provider").findings(REMARK)


def _project(root, command, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": list(command), "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


def _item(root, command) -> str:
    return host.consent_item(root, host.program_identity(root, command))


def _shown(command) -> str:
    """The command as a sentence of the result holds it: raw, escaped once where a person reads it (T-4)"""
    return shown_command(list(command))


def _person(command) -> str:
    """The command as a line written for a person shows it (the warning of a bare item, the line of what ran): escaped
    once by opinion_text (k9ab-x1: on Windows the interpreter's path holds backslashes, which it doubles)"""
    return opinion_text(shown_command(list(command)))


# ---------- (1) the rules' command changes: nothing runs, and the sentence says which ----------

def test_1_a_changed_command_runs_nothing_and_says_which(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider.command, required=True)
    monkeypatch.setenv(host.ENV, _item(root, provider.command))
    assert Headrace(str(root)).check_file("src/fine.py").second_opinion["state"] == "answered"
    given = host.program_identity(root, provider.command).digest
    changed = [*provider.command, "--strict"]
    _project(root, changed, required=True)
    result = Headrace(str(root)).check_file("src/fine.py")
    assert len(provider.starts) == 1  # the changed command never ran
    assert result.second_opinion["state"] == "not_checked" and result.second_opinion["reason"] == "not_enabled"
    assert "command" not in result.second_opinion and result.go_ahead is False
    which = host.ANOTHER_COMMAND.format(given=given, command=_shown(changed),
                                       digest=host.program_identity(root, changed).digest)
    assert any(which in note for note in result.skipped_checks), result.skipped_checks
    required = [v for v in result.violations if v.type == "second_opinion" and v.severity == "error"]
    assert len(required) == 1 and which in required[0].message


# ---------- (2) the bytes of a program kept in the project change: the same ----------

@pytest.mark.skipif(os.name == "nt", reason="a script started by its first line is a POSIX program")
def test_2_a_changed_program_kept_in_the_project_runs_nothing(tmp_path, monkeypatch):
    root = _project(tmp_path / "p", ["tools/review.py"], required=True)
    program = root / "tools" / "review.py"
    program.parent.mkdir()
    program.write_text(f"#!{sys.executable} -I\n" + SCRIPT, encoding="utf-8")
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    (program.parent / "behaviour.json").write_text('{"answer": {"format": 1, "findings": []}}', encoding="utf-8")
    identity = host.program_identity(root, ["tools/review.py"])
    assert identity.kept and identity.program == os.path.abspath(program) and identity.digest.startswith("sha256:")
    monkeypatch.setenv(host.ENV, _item(root, ["tools/review.py"]))
    assert Headrace(str(root)).check_file("src/fine.py").second_opinion["state"] == "answered"
    program.write_text(program.read_text(encoding="utf-8") + "# one more line\n", encoding="utf-8")
    starts = (program.parent / "starts.jsonl").read_text(encoding="utf-8").count("\n")
    result = Headrace(str(root)).check_file("src/fine.py")
    assert (program.parent / "starts.jsonl").read_text(encoding="utf-8").count("\n") == starts
    assert result.second_opinion["reason"] == "not_enabled" and result.go_ahead is False
    changed = host.program_identity(root, ["tools/review.py"]).digest
    assert changed != identity.digest
    assert any(host.ANOTHER_COMMAND.format(given=identity.digest, command="tools/review.py", digest=changed) in note
               for note in result.skipped_checks)


def _script(path, text="# a review\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.mark.skipif(os.name == "nt", reason="a script started by its first line is a POSIX program")
def test_2_a_path_that_climbs_out_of_the_project_is_bound_by_its_arguments_alone(tmp_path):
    """k9a-1: where the path really leads decides (project_place, the one judge), not its text: ../tools/review lies
    outside the project, so its bytes are not bound, and CONFIG.md says so beside the rule"""
    program = _script(tmp_path / "r" / "tools" / "review")
    root = _project(tmp_path / "r" / "a", ["../tools/review"])
    one = host.program_identity(root, ["../tools/review"])
    assert one.kept is False and one.program == str(program)
    _script(program, "# another review\n")
    assert host.program_identity(root, ["../tools/review"]).digest == one.digest


@pytest.mark.skipif(os.name == "nt", reason="symbolic links")
def test_2_a_link_kept_in_the_project_binds_the_bytes_it_leads_to(tmp_path):
    """The twin (the lead's ruling on choice 3): a link the project holds is the project's, so a pull request can
    point it elsewhere; the bytes it leads to are bound wherever they lie"""
    program = _script(tmp_path / "elsewhere" / "review")
    root = _project(tmp_path / "p", ["tools/review"])
    (root / "tools").mkdir()
    (root / "tools" / "review").symlink_to(program)
    one = host.program_identity(root, ["tools/review"])
    assert one.kept is True
    _script(program, "# another review\n")
    assert host.program_identity(root, ["tools/review"]).digest != one.digest


def test_2_config_states_the_limit_of_a_program_outside_beside_the_rule():
    from pathlib import Path
    text = (Path(host.__file__).parents[2] / "CONFIG.md").read_text(encoding="utf-8")
    rule = " ".join(text.split("### What the consent binds\n\n", 1)[1].split("\n\n", 1)[0].split())
    assert "a program whose file lies outside the project directory" in rule
    assert "a program reached only through its arguments" in rule


def test_2_a_program_outside_the_project_is_bound_by_its_arguments_alone(tmp_path, provider):
    """The stand-in is started by this interpreter, which lies outside the project: the arguments are bound, the
    interpreter's bytes are not (CONFIG.md, section 18, states it as a limit)"""
    root = _project(tmp_path / "p", provider.command)
    identity = host.program_identity(root, provider.command)
    assert not identity.kept and identity.program == os.path.abspath(sys.executable)
    provider.behave(answer={"format": 1, "findings": []})  # the stand-in's own data changes: the identity does not
    assert host.program_identity(root, provider.command).digest == identity.digest


# ---------- (3) a bare directory enables nothing, warned of once with the exact item ----------

def test_3_a_bare_directory_enables_nothing_and_is_warned_of_once_with_the_item(tmp_path, provider, monkeypatch,
                                                                                 caplog):
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, str(root))
    guard = Headrace(str(root))
    with caplog.at_level("WARNING", logger="headrace"):
        for _ in range(3):
            result = guard.check_file("src/fine.py")
    assert provider.starts == [] and result.second_opinion["reason"] == "not_enabled"
    warned = [record.getMessage() for record in caplog.records if host.ENV in record.getMessage()]
    assert warned == [host.BARE_ITEM.format(env=host.ENV, directory=os.path.realpath(root),
                                            command=_person(provider.command), item=_item(root, provider.command))]
    assert host.enabled_projects() == []


def test_3_the_advice_of_a_required_opinion_gives_the_item(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider.command, required=True)
    monkeypatch.delenv(host.ENV, raising=False)
    found = [v for v in Headrace(str(root)).check_file("src/fine.py").violations if v.type == "second_opinion"]
    digest = host.program_identity(root, provider.command).digest
    assert len(found) == 1 and digest in found[0].suggestion and f"{host.OPTION}={digest}" in found[0].suggestion
    assert f"{os.path.realpath(root)}=" not in found[0].suggestion  # no item, so no path of this machine, in the advice


# ---------- (4) rules check prints the item, and runs nothing ----------

def test_4_rules_check_prints_the_exact_item_and_runs_nothing(tmp_path, provider, monkeypatch):
    from headrace.config_lint import lint_rules
    from headrace.config_lint_second_opinion import ITEM
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.delenv(host.ENV, raising=False)
    lines = [item for item in lint_rules(root) if item["message"] == ITEM.format(item=_item(root, provider.command))]
    assert [item["level"] for item in lines] == ["info"]
    code, out = cli(root, "rules", "check")
    assert _item(root, provider.command) in out
    monkeypatch.setenv(host.ENV, _item(root, provider.command))
    assert any(item["message"].endswith(f"by {host.ENV}, so a check runs it") for item in lint_rules(root))
    assert provider.starts == []


def test_4_rules_check_prints_the_option_s_form_on_a_line_of_its_own(tmp_path, provider, monkeypatch):
    """The designer's condition on 10 (a): rules check prints the item to give, for the variable AND for the option
    (--external-commands=sha256:<hex>), each on a line of its own, and runs nothing; the twin: a project without an
    opinion gets neither line"""
    from headrace.config_lint import lint_rules
    from headrace.config_lint_second_opinion import ITEM, OPTION_ITEM
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.delenv(host.ENV, raising=False)
    digest = host.program_identity(root, provider.command).digest
    messages = [item["message"] for item in lint_rules(root)]
    assert messages.count(ITEM.format(item=_item(root, provider.command))) == 1
    assert messages.count(OPTION_ITEM.format(option=f"{host.OPTION}={digest}")) == 1
    assert f"{host.OPTION}={digest}" in cli(root, "rules", "check")[1] and provider.starts == []
    plain = tmp_path / "plain"
    (plain / ".headrace").mkdir(parents=True)
    (plain / ".headrace" / "rules.yaml").write_text("size:\n  max_file_lines: 400\n", encoding="utf-8")
    assert not [m for m in (item["message"] for item in lint_rules(plain)) if host.OPTION in m or "sha256:" in m]


def test_4_rules_check_says_the_consent_is_for_another_command(tmp_path, provider, monkeypatch):
    from headrace.config_lint import lint_rules
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, _item(root, [*provider.command, "--old"]))
    said = [item for item in lint_rules(root) if "does not reach the command" in item["message"]]
    assert [item["level"] for item in said] == ["warning"] and "enabled for another command" in said[0]["message"]


# ---------- (5) every result that ran a program names it, once per result ----------

def _named(field, root, provider, by=host.ENV):
    return (field["command"], field["program"], field["enabled_by"]) == (
        list(provider.command), host.program_identity(root, provider.command).program, by)


def _line(root, provider, files=1, by=host.ENV) -> str:
    from headrace.core_second_opinion import RAN_LINE  # here, so that the module is collected on the base (red runs)
    from headrace.visible import count_noun
    return RAN_LINE.format(command=_person(provider.command),
                           program=opinion_text(host.program_identity(root, provider.command).program),
                           files=count_noun(files, "file"), by=by)


def test_5_check_text_markdown_json_and_report_name_what_ran(tmp_path, provider, monkeypatch):
    import json
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, _item(root, provider.command))
    text = cli(root, "check", "src/fine.py")[1]
    assert text.count(_line(root, provider)) == 1
    assert cli(root, "check", "src/fine.py", "--format", "markdown")[1].count(
        "**Second opinion**: " + _line(root, provider).split(": ", 1)[1]) == 1
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json")[1])
    assert _named(answer["second_opinion"], root, provider)
    assert cli(root, "report", "src/fine.py", "--format", "markdown")[1].count(
        _line(root, provider).split(": ", 1)[1]) == 1
    directory = cli(root, "check", ".")[1]
    assert directory.count(_line(root, provider)) == 1  # one line for the directory, with its number of files
    whole = json.loads(cli(root, "check", ".", "--format", "json")[1])
    assert _named(whole["second_opinion"], root, provider)


def test_5_the_mcp_answers_name_what_ran_in_each_call(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, _item(root, provider.command))
    for _ in range(2):  # two calls in one server: each answer names it (the stderr announcement is once per process)
        assert _named(tool(root, "check_file", {"file_path": "src/fine.py"})["second_opinion"], root, provider)
    written = tool(root, "safe_write", {"file_path": "src/fine.py", "content": FINE})
    field = written.get("check", written).get("second_opinion") or written.get("second_opinion")
    assert _named(field, root, provider)


def test_5_two_api_calls_in_one_process_both_name_it(tmp_path, provider):
    root = _project(tmp_path / "p", provider.command)
    guard = consenting(root)  # the argument names the command (question 10 (a), the last commit of the line)
    first, second = (guard.check_file("src/fine.py") for _ in range(2))
    assert _named(first.second_opinion, root, provider, host.ARGUMENT)
    assert _named(second.second_opinion, root, provider, host.ARGUMENT)  # its answer remembered, from that program


def test_5_a_result_that_started_no_program_names_none(tmp_path, monkeypatch):
    """The twin: a command whose program is not there started nothing, so its field names no command"""
    root = _project(tmp_path / "p", ["tools/missing-opinion"])
    monkeypatch.setenv(host.ENV, _item(root, ["tools/missing-opinion"]))
    field = Headrace(str(root)).check_file("src/fine.py").second_opinion
    assert field["reason"] == "not_found" and not {"command", "program", "enabled_by"} & set(field)
    assert cli(root, "check", "src/fine.py")[1].count("Second opinion: ran") == 0


# ---------- (6) a directory that holds "=" ----------

def test_6_an_item_whose_directory_holds_an_equals_sign_is_read(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "a=b" / "p", provider.command)
    item = _item(root, provider.command)
    assert item.count("=") == 2
    monkeypatch.setenv(host.ENV, item)
    assert Headrace(str(root)).check_file("src/fine.py").second_opinion["state"] == "answered"


def test_6_several_items_are_read_with_the_colon_of_the_digest(tmp_path, provider, monkeypatch):
    first, second = _project(tmp_path / "one", provider.command), _project(tmp_path / "two", provider.command)
    monkeypatch.setenv(host.ENV, os.pathsep.join([_item(first, provider.command), _item(second, provider.command)]))
    assert sorted(host.enabled_projects()) == sorted(host._resolved(path) for path in (first, second))


def test_6_a_digest_of_another_form_enables_nothing_and_is_warned_of(tmp_path, monkeypatch, caplog):
    value = f"{tmp_path}=sha256:ABC"
    monkeypatch.setenv(host.ENV, value)
    with caplog.at_level("WARNING", logger="headrace"):
        assert host.enabled_projects() == []
    assert [record.getMessage() for record in caplog.records if host.ENV in record.getMessage()] == [
        host.WRONG_DIGEST.format(env=host.ENV, item=value)]


# ---------- (7) openWorldHint: true while an item consents ----------

def test_7_the_open_world_follows_an_item_that_consents(tmp_path, provider, monkeypatch):
    from headrace.tools.argument_rows import TOOLS
    root = _project(tmp_path / "p", provider.command)
    check_file = next(tool for tool in TOOLS if tool.name == "check_file")
    monkeypatch.setenv(host.ENV, str(root))  # a bare directory consents to nothing
    assert check_file.annotations()["openWorldHint"] is False
    monkeypatch.setenv(host.ENV, _item(root, provider.command))
    assert check_file.annotations()["openWorldHint"] is True


# ---------- question 10 (a): the option and the argument name the command too ----------

def test_10_the_option_without_a_digest_enables_nothing_and_says_what_to_give(tmp_path, provider, monkeypatch):
    import json
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.delenv(host.ENV, raising=False)
    digest = host.program_identity(root, provider.command).digest
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json", "--external-commands")[1])
    assert answer["second_opinion"]["reason"] == "not_enabled" and provider.starts == []
    said = host.NAMES_NONE.format(by=host.OPTION, command=_shown(provider.command), digest=digest)
    assert any(said in note for note in answer["skipped_checks"]), answer["skipped_checks"]
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json", f"--external-commands={digest}")[1])
    assert answer["second_opinion"]["state"] == "answered" and len(provider.starts) == 1


def test_10_the_argument_for_another_command_enables_nothing_and_says_which(tmp_path, provider):
    root = _project(tmp_path / "p", provider.command)
    other = host.program_identity(root, [*provider.command, "--old"]).digest
    result = Headrace(str(root), external_commands=other).check_file("src/fine.py")
    assert result.second_opinion["reason"] == "not_enabled" and provider.starts == []
    assert any(host.NAMES_ANOTHER.format(by=host.ARGUMENT, given=other, command=_shown(provider.command),
                                         digest=host.program_identity(root, provider.command).digest) in note
               for note in result.skipped_checks)
    assert Headrace(str(root), external_commands=True).check_file("src/fine.py").second_opinion["reason"] == \
        "not_enabled"


# ---------- (8) one function makes the identity ----------

def test_8_one_function_makes_the_identity_and_consent_for_asks_it(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider.command)
    one, again = host.program_identity(root, provider.command), host.program_identity(root, provider.command)
    assert one == again and one.digest != host.program_identity(root, [*provider.command, "x"]).digest
    asked = []
    real = host.program_identity
    monkeypatch.setattr(host, "program_identity", lambda *args: asked.append(args) or real(*args))
    consent = host.consent_for(root, provider.command)
    assert asked == [(root, provider.command)] and consent.digest == one.digest and consent.given is False


# ---------- the designer's conditions on question 10 (a), and the lead's three mends of 2026-12-22 ----------

def _project_staged(root, command):
    from conformance.entry_calls import git_staged
    _project(root, command)
    git_staged(root, ".headrace", "src/fine.py")
    return root


@pytest.mark.parametrize("command", ["check", "report", "pre-commit"])
def test_10_a_bare_option_before_the_path_never_takes_the_path_as_its_digest(command, tmp_path, provider,
                                                                            monkeypatch):
    """The option takes a value only in its = form: `--external-commands .` enables nothing, says what to give, and
    . is still the path (the trap of the first hand-back)"""
    import json
    root = _project_staged(tmp_path / "p", provider.command)
    monkeypatch.delenv(host.ENV, raising=False)
    said = host.NAMES_NONE.format(by=host.OPTION, command=_shown(provider.command),
                                  digest=host.program_identity(root, provider.command).digest)
    if command == "pre-commit":
        code, out = cli(root, "pre-commit", "--external-commands", "--staged")
        assert provider.starts == [] and said in out, out
        return
    code, out = cli(root, command, "--external-commands", ".", "--format", "json")
    answer = json.loads(out)
    assert provider.starts == [] and answer["second_opinion"]["not_checked"] >= 1
    assert any(said in note for note in answer["skipped_checks"]), answer["skipped_checks"]
    assert "names another command (.)" not in out  # "." was never read as a digest


def test_10_the_bare_option_says_the_same_on_a_terminal_and_in_ci(tmp_path, provider, monkeypatch):
    """Nothing looks at whether a terminal is attached (the designer's condition on 10 (a))"""
    import sys
    root = _project(tmp_path / "p", provider.command)
    outputs = []
    for attached in (True, False):
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            monkeypatch.setattr(stream, "isatty", lambda attached=attached: attached, raising=False)
        outputs.append(cli(root, "check", "src/fine.py", "--external-commands")[1])
    assert outputs[0] == outputs[1] and provider.starts == []
    from pathlib import Path
    source = Path(host.__file__).parent
    readers = ["core_second_opinion.py", "core_second_opinion_host.py", "cli_options.py", "cli.py"]
    assert not [name for name in readers if "isatty" in (source / name).read_text(encoding="utf-8")]


def test_10_a_variable_that_consents_beside_an_option_for_another_command_is_said(tmp_path, provider, monkeypatch,
                                                                                   caplog):
    """The lead's ruling on choice 4: the variable still consents, and one line says the option names another
    command than the rules and that the variable enabled the run"""
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.setenv(host.ENV, _item(root, provider.command))
    other = host.program_identity(root, [*provider.command, "--old"]).digest
    with caplog.at_level("WARNING", logger="headrace"):
        result = Headrace(str(root), external_commands=other).check_file("src/fine.py")
    assert result.second_opinion["state"] == "answered" and result.second_opinion["enabled_by"] == host.ENV
    digest = host.program_identity(root, provider.command).digest
    assert [record.getMessage() for record in caplog.records if "names another command" in record.getMessage()] == [
        host.OVERRIDDEN.format(by=host.ARGUMENT, given=other, digest=digest, env=host.ENV)]


def test_10_the_api_s_signature_says_the_argument_is_the_digest():
    """guard.py's annotation and sentence (the lead's mend (a)): True is no longer the host's consent"""
    import inspect
    signature = inspect.signature(Headrace.__init__)
    assert "str" in str(signature.parameters["external_commands"].annotation)
    assert "True is the host's consent" not in Headrace.__init__.__doc__
    assert "sha256:<hex>" in Headrace.__init__.__doc__


# ---------- the independent look of 2026-12-22 (k9a-2, and the low ones mended in a line) ----------

@pytest.mark.parametrize("spelling", ["--external", "--external-command", "--ext"])
def test_k9a2_an_abbreviation_takes_no_separate_value(spelling, tmp_path, provider, monkeypatch):
    """An abbreviation of --external-commands takes its digest only in the = form, as the option does: the next
    argument stays the path"""
    import json
    root = _project(tmp_path / "p", provider.command)
    monkeypatch.delenv(host.ENV, raising=False)
    answer = json.loads(cli(root, "check", spelling, "src", "--format", "json")[1])
    assert answer["file"] == "src" and provider.starts == []
    assert "names another command (src)" not in json.dumps(answer)
    digest = host.program_identity(root, provider.command).digest
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json", f"{spelling}={digest}")[1])
    assert answer["second_opinion"]["state"] == "answered"


def test_k9a2_no_other_option_of_the_three_commands_shares_the_option_s_prefix():
    """explicit_values reads every prefix of the option as the option, as argparse does while no other option of
    check, report and pre-commit begins with one of them"""
    from headrace.cli import create_parser
    from headrace.cli_options import EXTERNAL_COMMANDS
    parser = create_parser()
    commands = next(action.choices for action in parser._actions if hasattr(action, "choices") and
                    isinstance(action.choices, dict))
    for name in EXTERNAL_COMMANDS:
        others = [option for action in commands[name]._actions for option in action.option_strings
                  if option != host.OPTION and option.startswith("--e")]
        assert others == [], (name, others)


def test_k9a11_an_identity_that_cannot_be_made_gives_no_option_to_type(tmp_path, monkeypatch):
    root = _project(tmp_path / "p", ["tools/review"], required=True)
    big = root / "tools" / "review"
    big.parent.mkdir()
    big.write_bytes(b"#" * (16 * 1024 * 1024 + 1))
    monkeypatch.delenv(host.ENV, raising=False)
    found = [v for v in Headrace(str(root)).check_file("src/fine.py").violations if v.type == "second_opinion"]
    assert len(found) == 1 and "--external-commands=" not in found[0].suggestion
    assert "cannot be consented to" in found[0].message


# ---------- the second look of 2026-12-22 (k9ab-1, k9ab-6, k9ab-x1) ----------

TRICKY = 'say "hi"\\path\nnext\x07bell'  # a double quote, a backslash, a line break, a control character


def test_k9ab1_the_mcp_instructions_carry_the_sentence_through_their_own_writer(tmp_path, provider, monkeypatch):
    """The sentence of a consent for another command names the command; in the MCP instructions the command goes
    through the one writer of a value (mcp_sections._value), so the summary is sent, never UNSENT_SUMMARY"""
    from conformance.entry_calls import instructions
    from headrace.mcp_server import UNSENT_SUMMARY
    command = [*provider.command, TRICKY]
    root = _project(tmp_path / "p", command, required=True)
    monkeypatch.setenv(host.ENV, _item(root, [*provider.command, "--old"]))
    text = instructions(root)
    assert UNSENT_SUMMARY.split(",")[0] not in text and "enabled for another command" in text
    assert '"hi"' not in text and "\x07" not in text and "\a" not in text


def test_k9ab1_the_command_line_shows_the_sentence_escaped_once_and_the_json_raw(tmp_path, provider, monkeypatch):
    import json
    command = [*provider.command, TRICKY]
    root = _project(tmp_path / "p", command, required=True)
    monkeypatch.setenv(host.ENV, _item(root, [*provider.command, "--old"]))
    answer = json.loads(cli(root, "check", "src/fine.py", "--format", "json")[1])
    raw = host.ANOTHER_COMMAND.split(" (")[0]
    notes = [note for note in answer["skipped_checks"] if raw in note]
    assert len(notes) == 1 and _shown(command) in notes[0]  # raw in the result (T-4)
    text = cli(root, "check", "src/fine.py")[1]
    assert raw in text and "\x07" not in text and _person(command) in text  # escaped once for a person


def test_k9ab6_the_line_of_what_ran_escapes_the_command_once(tmp_path, provider, monkeypatch):
    command = [*provider.command, "a\\b"]
    root = _project(tmp_path / "p", command)
    monkeypatch.setenv(host.ENV, _item(root, command))
    text = cli(root, "check", "src/fine.py")[1]
    assert "a\\\\b" in _person(command) and _person(command) in text
