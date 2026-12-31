"""Plain mode never changes a JSON or SARIF output (the designer's Q2 c): they hold project data and are contracts, so
the replacement of the symbols is for the text a person reads only. Every JSON and SARIF output of the command line
(each `--format` choice json or sarif of the parser, and the JSON report written to a file) is run with and without
`--plain` and HEADRACE_PLAIN=1 on a project whose file names, rule messages and exemption reasons hold each symbol of the
table: the bytes are the same, and the project's symbols are in the output, so the comparison means something.

The JSON of the command line is ASCII only (utils.json_output), which is what keeps the plain mode off it. Mutant:
json_output with ensure_ascii=False."""
import json

import pytest
import yaml

from conformance.entry_calls import cli
from headrace.cli import create_parser
from headrace.cli_plain import PLAIN_ENV
from headrace.plain_symbols import SYMBOLS

SYMBOL_TEXT = " ".join(symbol for symbol, _ in SYMBOLS)
NAMES = [f"src/{symbol} case{index}.py" for index, (symbol, _) in enumerate(SYMBOLS)]
RULES = {
    "size": {"max_file_lines": 5},
    "forbidden_patterns": {"custom": [{"id": "no-eval", "regex": r"\beval\(", "message": f"{SYMBOL_TEXT} no eval",
                                       "severity": "error"}]},
    "exemptions": [{"pattern": f"src/{SYMBOLS[0][0]} never/**", "reason": f"{SYMBOL_TEXT} kept"}],
}
# How each structured output is called: (command, format) -> the arguments after the command
CALLS = {("check", "json"): ("check", ".", "--format", "json"), ("check", "sarif"): ("check", ".", "--format", "sarif"),
         ("report", "json"): ("report", ".", "--format", "json"),
         ("rules", "json"): ("rules", "check", ".", "--format", "json"),
         ("graph", "json"): ("graph", "validate", "✅ none.json", "--format", "json"),
         ("trend", "json"): ("trend", ".", "--format", "json")}


def _structured_formats():
    """(command, format) of every --format choice json or sarif of the program's commands"""
    commands = next(action for action in create_parser()._actions if action.choices and "check" in action.choices)
    return sorted((name, choice) for name, parser in commands.choices.items() for action in parser._actions
                  if "--format" in action.option_strings for choice in action.choices or ()
                  if choice in ("json", "sarif"))


def test_every_structured_output_of_the_command_line_is_called():
    assert _structured_formats() == sorted(CALLS)


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("plain") / f"{SYMBOLS[1][0]} project"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(RULES, allow_unicode=True), encoding="utf-8")
    for index, rel in enumerate(NAMES):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        body = "".join(f"VALUE_{n} = {n}\n" for n in range(index + 6))  # over the limit; the last one the largest
        (root / rel).write_text(f"{body}RESULT = eval('1')\n", encoding="utf-8")
    cli(root, "check", ".")  # a full scan: the trend's first snapshot
    return root


def _three_ways(monkeypatch, root, argv):
    """The output of argv as it is, with --plain, and with HEADRACE_PLAIN=1"""
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    outputs = [cli(root, *argv)[1], cli(root, *argv, "--plain")[1]]
    monkeypatch.setenv(PLAIN_ENV, "1")
    outputs.append(cli(root, *argv)[1])
    monkeypatch.delenv(PLAIN_ENV)
    return outputs


def _holds_symbols(text: str) -> bool:
    """Whether the parsed output holds a symbol of the table (as the project gave it)"""
    return any(symbol in json.dumps(json.loads(text), ensure_ascii=False) for symbol, _ in SYMBOLS)


@pytest.mark.parametrize("call", sorted(CALLS), ids=["-".join(call) for call in sorted(CALLS)])
def test_plain_mode_does_not_change_a_json_or_sarif_output(call, project, monkeypatch):
    normal, with_option, with_variable = _three_ways(monkeypatch, project, CALLS[call])
    assert normal == with_option == with_variable
    assert _holds_symbols(normal), normal[:400]


def test_plain_mode_does_not_change_the_json_report_written_to_a_file(project, monkeypatch):
    monkeypatch.delenv(PLAIN_ENV, raising=False)
    cli(project, "report", ".", "--format", "json", "-o", "normal.json")
    cli(project, "report", ".", "--format", "json", "-o", "plain.json", "--plain")
    monkeypatch.setenv(PLAIN_ENV, "1")
    cli(project, "report", ".", "--format", "json", "-o", "variable.json")
    normal = (project / "normal.json").read_bytes()
    assert normal == (project / "plain.json").read_bytes() == (project / "variable.json").read_bytes()
    assert _holds_symbols(normal.decode("utf-8"))


def test_the_text_output_of_the_same_project_does_change(project, monkeypatch):
    """The project's own symbols are replaced in the text for a person (README, "Command line")"""
    normal, with_option, _ = _three_ways(monkeypatch, project, ("check", "."))
    assert SYMBOLS[0][0] in normal and with_option.isascii() and normal != with_option
