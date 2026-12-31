"""The documents of the second opinion (the design's section 6, test 9 of its section 9; the designer's additions A2
and A5 and the notes of his reply's section 5): the promise rewritten in four places, CONFIG.md's section 18 with the
schema printed as the program holds it, the limits and Windows, the cost of a directory check, the data flow and the
environment, the checked-in hook configuration and the advice to a provider's author; GUIDE's table of environment
variables."""
import json
import re
from pathlib import Path

import pytest

import _changelog
from headrace import core_second_opinion_host as host
from headrace.core_second_opinion_answer import SCHEMA

ROOT = Path(__file__).resolve().parent.parent


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def _section_18() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return text[text.index("## 18. A second opinion"):]


# ---------- the four places of the design's section 6 ----------

@pytest.mark.parametrize("name, sentence", [
    ("docs/GUIDE.md", "every check of Headrace's built-in engine is deterministic static analysis on your machine"),
    ("docs/GUIDE.md", "gets the same findings and the same score from the built-in engine."),
    ("docs/GUIDE.md", "A file that passes today does not fail tomorrow because a model changed its mind."),
    ("docs/GUIDE.md", "A second opinion is outside this promise: it is a program the project's rules name, it runs only "
                  "when the host has enabled it, it may use the network or a model, and it may answer differently for "
                  "the same file. The text of every file it is asked about is sent to it, and it runs with the "
                  "environment Headrace itself runs in, except the variable that enables external commands. Its "
                  "findings carry its name (`source`), and the result says "
                  "whether the verdict depends on them (`second_opinion.decides`), so the verdict of the built-in "
                  "engine can always be told apart."),
    ("docs/GUIDE.md", "2. **No network access**: Headrace makes no network requests and calls no LLM; the analysis of its "
                  "built-in engine runs locally and deterministically. A second opinion, which is off unless the rules "
                  "name a program and the host enables it, is a program outside Headrace, and this sentence does not "
                  "cover it."),
    ("docs/COMPATIBILITY.md", "and `HEADRACE_*` environment settings give the same findings of the built-in engine and, "
                              "in a project without a second opinion, the same verdict. Where the rules name a second "
                              "opinion, its findings carry `source`, and `second_opinion.decides` says whether the "
                              "verdict depends on them."),
    ("docs/AGENTS.md", "because the verdict of its built-in engine is deterministic: the same content, in the same "
                       "project with the same rules, gets the same verdict every time. Where a project asks a second "
                       "opinion, the result names the findings that come from it."),
])
def test_the_promise_is_rewritten_as_section_6_words_it(name, sentence):
    assert sentence in _text(name)


@pytest.mark.parametrize("name, old", [
    ("docs/GUIDE.md", "every check is deterministic static analysis"),
    ("docs/GUIDE.md", "the analysis runs locally and deterministically."),
    ("docs/COMPATIBILITY.md", "environment settings give the same verdict."),
    ("docs/AGENTS.md", "because its verdict is deterministic"),
])
def test_the_old_words_are_gone(name, old):
    assert old not in _text(name)


# ---------- CONFIG.md, section 18 ----------

def test_config_md_prints_the_schema_the_program_validates_with():
    block = re.search(r"```json\n(.*?)```", _section_18(), re.S)
    assert block and json.loads(block.group(1)) == SCHEMA


@pytest.mark.parametrize("words", [
    # how the host enables (1.4, P1) and the stranger (1.5)
    "HEADRACE_EXTERNAL_COMMANDS", "--external-commands", "external_commands=",
    # A2: the data flow and the environment
    "The text of every file the second opinion is asked about is sent to it",
    "It runs with the environment Headrace itself runs in, except the variable that enables external commands",
    # A5: a checked-in hook configuration
    # (the designer withdrew it on 2026-12-22, answer 10 (a): a checked-in configuration that passes the bare option is
    # no longer the host's approval)
    "that passes `--external-commands` without a digest enables nothing",
    # the limits, and Windows (2.3 (a), the reply's note)
    *(f"`{variable}`" for variable in host.LIMIT_VARIABLES),
    "the time limit applies, with no memory reading",  # not "only": the output cap applies there too (windows-tree L3)
    # the cost of a directory check (1.3, R4) and the budget per call (A1, the designer's answer Q4)
    "A directory check grows by the provider's time per file",
    "The budget counts per call, not per process", "raise HEADRACE_SECOND_OPINION_BUDGET or narrow the call",
    "an MCP server that runs for days",
    # the advice to a provider's author (4.1, P2, R5)
    "judge the text sent, never the file on disk",
    "a provider that is not certain prints `warning`",
    "a tool that exits with 1 when it has findings needs a wrapper",
    # the baseline (D3.4, P4) and the remembered answer (D3.5)
    "The baseline never takes a finding of the kind as known",
    "300 seconds",
])
def test_config_md_s_section_18_says_it(words):
    assert words in " ".join(_section_18().split()), words


def test_config_md_names_the_twelve_reasons():
    from headrace.core_second_opinion_reasons import REASONS
    section = _section_18()
    assert all(f"`{word}`" in section for word in REASONS), [word for word in REASONS if f"`{word}`" not in section]


# ---------- GUIDE's table of environment variables ----------

def test_readme_s_table_of_environment_variables_has_the_five_rows():
    rows = [line for line in (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8").splitlines() if line.startswith("| `HEADRACE_")]
    named = [row.split("`")[1] for row in rows]
    assert [name for name in (host.ENV, *host.LIMIT_VARIABLES) if named.count(name) != 1] == []


def test_the_documents_name_no_other_product():
    """the examples use a script of the project's own (the design's section 7)"""
    section = _section_18()
    assert "tools/second-opinion" in section and "reviewer" in section


# ---------- docs/API.md's directory table holds the lead's answer RQ1 (the second review's medium finding) ----------

def test_api_md_s_directory_table_lists_the_entry_s_field():
    rows = {line.split("|")[1].strip(): line for line in (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
            .splitlines() if line.startswith("| `files` |") or line.startswith("| `second_opinion` | object |")}
    assert "carries none" not in rows["`second_opinion`"]
    assert "each entry of `files` carries, last, the field of its file" in rows["`second_opinion`"]
    assert "and `second_opinion` (the field of the file, as `CheckResult.second_opinion`) where the rules name a second " \
           "opinion" in rows["`files`"]


# ---------- the CHANGELOG says what a project without the section sees, and today's rulings (second review) ----------

def _unreleased(part: str) -> str:
    section = _changelog.section("internal 0.1.3")
    return " ".join(section.split(f"### {part}", 1)[1].split("\n### ", 1)[0].split())


def test_the_changelog_says_what_a_project_without_the_section_sees():
    added = _unreleased("Added")
    assert "sees none of it" not in added
    for words in ("A project whose rules name no opinion sees only", "the help of `check`, `report` and `pre-commit`",
                  "`headrace rules schema`", "`explain_violation`", "a file the command names",
                  "without `HEADRACE_EXTERNAL_COMMANDS`", "the project of the current directory",
                  "a bidirectional control"):
        assert words in added, words


def test_the_changelog_says_what_q4_and_q5_changed_and_added():
    assert "the module forms are no longer protected by guessing" in _unreleased("Changed")
    assert "counts per call" in _unreleased("Changed")
    assert "`second_opinion.protect` (the designer's answer Q5" in _unreleased("Added")


def test_the_changelog_s_changed_names_the_exemption_name():
    assert "`second_opinion` is a check name `exemptions[].checks` accepts" in _unreleased("Changed")


@pytest.mark.parametrize("words", [
    "It closes what the argument list names as a path inside the project: a file itself, a directory with everything "
    "below it, and a name not yet there", "the value after its first `=` does",
    "An element that names the project directory itself (`.`) closes the whole project",
    "a wrong value of `protect` closes every file until a person repairs it",
    "A name closes the thing by every name that reaches it", "The protection is for the agent's tools",
    "Nothing is guessed of what an interpreter loads", "names its directory in `protect`",
    "is silent only for what Headrace knows to be harmless", "Everything else gets one warning, never an error",
    "since a required opinion that an agent can replace decides nothing",
    "the project root is on the interpreter's module path, so a new file there",
    "an interpreter or a virtual environment inside the project is the program too",
    "a provider in a directory of its own, named in `protect`, and run in the interpreter's isolated mode",
    "best of all a provider outside the project or in a read-only checkout", "`second_opinion.protected`",
    "A session reads the rules once"])
def test_config_md_says_what_is_and_is_not_protected(words):
    """the lead's ruling on the third look (T-1, T-2, T-5) as the designer's answer Q5 left it (the floor, protect,
    rules check's line, the advice)"""
    assert words in " ".join(_section_18().split()), words
