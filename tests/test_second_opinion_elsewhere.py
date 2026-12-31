"""A second opinion elsewhere (the design's D3.6 and the designer's addition A3): enforcement_status gains
second_opinion: {name, command, required, enabled, files} when the rules name a command, and the MCP instructions one
sentence, which with required: true goes directly after the gate and without it among the deviations below the checks
that are off. A project whose rules name no opinion sees neither (test 1 holds every output of such a project)."""
import pytest
import yaml

from _second_opinion_provider import consent
from _instructions_budget import budgeted_length
from _instructions_fitting import would_fit
from conformance.entry_calls import instructions, tool
from headrace import Headrace, mcp_deviations, mcp_server

COMMAND = ["tools/second-opinion", "--strict"]
FINE = "def fine_value():\n    return 1\n"
OPINION = "second_opinion 'reviewer'"
NOT_ENABLED = f"{OPINION}: external commands are not enabled for this project on this host"
# the files the opinion is asked for (M4 of the review of mcp-13; earlier G-3 of queue GS-1, the lead's ruling of 2026-12-02)
REQUIRED_BLOCKS = ", and it is required: no file the opinion is asked for passes, so safe_write blocks every write of such a file"
ASKED = f"{OPINION}: asked about each checked file"
REQUIRED_ASKED = ", and it is required: a file whose opinion is not given does not pass"
GATE_OFF = ", and it is required: no file the opinion is asked for passes, but enforcement is off: safe_write warns and writes"  # T-3


def _project(root, **rules):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text(FINE, encoding="utf-8")
    return root


def _opinion(**keys):
    return {"command": COMMAND, "name": "reviewer", **keys}


def _deviations_line(text):
    return next(line for line in text.splitlines() if line.startswith(mcp_deviations.HEAD))


# ---------- enforcement_status (D3.6) ----------

def test_enforcement_status_shows_the_opinion_the_rules_name(tmp_path):
    root = _project(tmp_path, second_opinion=_opinion(files=["src/**"]))
    assert tool(root, "enforcement_status", {})["second_opinion"] == {
        "name": "reviewer", "command": COMMAND, "required": False, "enabled": False, "files": ["src/**"],
        "protected": ["tools/second-opinion"]}


def test_enforcement_status_says_when_the_host_has_enabled_it(tmp_path, monkeypatch):
    root = _project(tmp_path, second_opinion=_opinion(required=True))
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", consent(root))
    assert tool(root, "enforcement_status", {})["second_opinion"] == {
        "name": "reviewer", "command": COMMAND, "required": True, "enabled": True, "files": None,
        "protected": ["tools/second-opinion"]}


def test_enforcement_status_shows_an_unusable_opinion_with_no_command(tmp_path):
    root = _project(tmp_path, second_opinion={"required": True})
    assert tool(root, "enforcement_status", {})["second_opinion"] == {
        "name": "second_opinion", "command": None, "required": True, "enabled": False, "files": None,
        "protected": []}


@pytest.mark.parametrize("rules", [{}, {"second_opinion": {"name": "reviewer", "files": ["src/**"]}}],
                         ids=["no section", "name and files alone"])
def test_enforcement_status_of_a_project_without_an_opinion_has_no_such_key(tmp_path, rules):
    root = _project(tmp_path, **rules)
    assert "second_opinion" not in tool(root, "enforcement_status", {})


def test_enforcement_status_starts_no_program(tmp_path, monkeypatch):
    marker = tmp_path / "started"
    script = tmp_path / "provider.py"
    script.write_text(f"open({str(marker)!r}, 'w').close()\n", encoding="utf-8")
    import sys
    root = _project(tmp_path / "p", second_opinion={"command": [sys.executable, str(script)], "name": "reviewer"})
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", consent(root))
    assert tool(root, "enforcement_status", {})["second_opinion"]["enabled"] is True
    assert instructions(root) and not marker.exists()


# ---------- the instructions' sentence and its place (D3.6, A3) ----------

def test_the_stranger_reads_that_the_rules_name_an_opinion_that_is_not_enabled(tmp_path):
    line = _deviations_line(instructions(_project(tmp_path, second_opinion=_opinion())))
    assert line == f"{mcp_deviations.HEAD}{NOT_ENABLED}."


def test_with_required_the_sentence_says_that_every_write_is_blocked(tmp_path):
    lines = instructions(_project(tmp_path, second_opinion=_opinion(required=True))).splitlines()
    assert f"{NOT_ENABLED}{REQUIRED_BLOCKS}." in lines and not any(line.startswith(mcp_deviations.HEAD) for line in lines)


def test_an_enabled_opinion_is_said_to_be_asked(tmp_path, monkeypatch):
    root = _project(tmp_path, second_opinion=_opinion(required=True))
    monkeypatch.setenv("HEADRACE_EXTERNAL_COMMANDS", consent(root))
    assert f"{ASKED}{REQUIRED_ASKED}." in instructions(root).splitlines()


def test_an_unusable_opinion_is_said_to_be_unusable(tmp_path):
    lines = instructions(_project(tmp_path, second_opinion={"required": True})).splitlines()
    assert (f"second_opinion 'second_opinion': second_opinion.command is not a list of arguments"
            f"{REQUIRED_BLOCKS}.") in lines


_SILENCES = {"duplication": {"enabled": False}, "test_presence": {"enabled": False}}
_LIMIT = {"size": {"max_nesting": 9}}


def test_a3_with_required_the_sentence_comes_directly_after_the_gate(tmp_path):
    """the second look (S-2): a line of the summary directly after the gate's sentence, before anything that can be
    cut; the deviations line keeps the others"""
    rules = {"enforcement": {"enabled": False}, **_SILENCES, **_LIMIT, "second_opinion": _opinion(required=True)}
    text = instructions(_project(tmp_path, **rules))
    lines = text.splitlines()
    gate = next(index for index, line in enumerate(lines) if line.startswith("A check passes when"))
    assert lines[gate + 1] == f"{NOT_ENABLED}{GATE_OFF}."
    items = _deviations_line(text)[len(mcp_deviations.HEAD):-1].split("; ")
    # the gate off is said by the opinion's sentence, so it is not named again (M2 of the review of mcp-13)
    assert items == ["duplication.enabled false", "test_presence.enabled false", "size.max_nesting 9"]


def test_a3_with_required_and_the_gate_at_its_default_the_sentence_comes_first(tmp_path):
    rules = {**_SILENCES, "second_opinion": _opinion(required=True)}
    text = instructions(_project(tmp_path, **rules))
    items = _deviations_line(text)[len(mcp_deviations.HEAD):-1].split("; ")
    assert items == ["duplication.enabled false", "test_presence.enabled false"]
    assert f"{NOT_ENABLED}{REQUIRED_BLOCKS}." in text.splitlines()


def test_a3_without_required_the_sentence_comes_below_the_checks_that_are_off(tmp_path):
    rules = {"enforcement": {"enabled": False}, **_SILENCES, **_LIMIT, "second_opinion": _opinion()}
    items = _deviations_line(instructions(_project(tmp_path, **rules)))[len(mcp_deviations.HEAD):-1].split("; ")
    assert items[0].startswith("enforcement.enabled false")
    assert items[1:] == ["duplication.enabled false", "test_presence.enabled false", NOT_ENABLED, "size.max_nesting 9"]


@pytest.mark.parametrize("required", [False], ids=["not required"])  # required: test_s2_*
def test_a3_the_place_holds_as_the_room_shrinks(tmp_path, monkeypatch, required):
    """The budget of the instructions swept down: the deviations that are named stand in the order of priority, the
    sentence of an opinion without required after every check that is off and before every limit; each is tried once
    in that order and named where the text with it fits (the designer's answer 2 of 2026-12-06), so one is only
    counted where its name does not fit beside what is sent"""
    rules = {"enforcement": {"enabled": False}, **_SILENCES, **_LIMIT, "second_opinion": _opinion(required=required)}
    guard = Headrace(str(_project(tmp_path, **rules)))
    sentence = NOT_ENABLED + (REQUIRED_BLOCKS if required else "")
    by_priority = ["enforcement.enabled false", "duplication.enabled false", "test_presence.enabled false", sentence,
                   "size.max_nesting 9"]
    full = mcp_server.server_instructions(guard)
    seen = set()
    for budget in range(len(full) + 300, len(full) - 400, -3):  # from room for every deviation to room for none
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
        text = mcp_server.server_instructions(guard)
        line = next((line for line in text.splitlines() if line.startswith(mcp_deviations.HEAD)), "")
        places = [line.find(words) for words in by_priority if words in line]
        assert places == sorted(places), (budget, line)
        assert not [name for name in would_fit(guard, False, text, budget) if name.startswith("deviation ")], text
        seen.add(len(places))
    assert {0, 5} < seen and len(seen) >= 4, seen


def test_a_project_without_an_opinion_reads_no_such_sentence(tmp_path):
    text = instructions(_project(tmp_path, second_opinion={"name": "reviewer", "files": ["src/**"]}))
    assert "second_opinion" not in text and "second opinion" not in text


# ---------- the second review: the sentence names the opinion by its name, and is not dropped ----------

@pytest.mark.parametrize("length", [2, 280])
def test_with_required_the_short_sentence_survives_a_long_path_and_many_deviations(tmp_path, monkeypatch, length):
    from headrace import mcp_sections
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * (length - 1))
    command = ["tools/second-opinion", "--strict", "--format", "json"]
    rules = {**_SILENCES, **_LIMIT, "unused_imports": {"enabled": True, "severity": "error"},
             "second_opinion": {"command": command, "name": "reviewer", "required": True}}
    root = _project(tmp_path, **rules)
    text = mcp_server.server_instructions(Headrace(str(root)))
    assert budgeted_length(text, root) <= mcp_server.INSTRUCTIONS_MAX_CHARS  # at the width (tests/_instructions_budget.py)
    assert f"second_opinion 'reviewer': external commands are not enabled for this project on this host" \
           f"{REQUIRED_BLOCKS}" in text, text
    assert "--format" not in text  # the argument list is enforcement_status's


def test_enforcement_status_keeps_the_whole_argument_list(tmp_path):
    command = ["tools/second-opinion", "--strict", "--format", "json"]
    root = _project(tmp_path, second_opinion={"command": command, "name": "reviewer"})
    assert tool(root, "enforcement_status", {})["second_opinion"]["command"] == command


# ---------- the second look (S-2): with required the sentence is written before anything that can be cut ----------

def _layers(count):
    names = [f"layer{n}" for n in range(count)]
    return [{"name": name, "pattern": f"src/{name}/**",
             "forbidden_dependencies": [other for other in names if other != name][:3]} for name in names]


@pytest.mark.parametrize("length", [2, 280])
@pytest.mark.parametrize("count", [2, 4, 8, 20])
def test_s2_with_required_the_sentence_is_always_in_the_instructions(tmp_path, monkeypatch, length, count):
    from headrace import mcp_sections
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * (length - 1))
    rules = {"layers": _layers(count), **_SILENCES, **_LIMIT, "unused_imports": {"enabled": True, "severity": "error"},
             "enforcement": {"enabled": False}, "second_opinion": _opinion(required=True)}
    root = _project(tmp_path, **rules)
    text = mcp_server.server_instructions(Headrace(str(root)))
    assert budgeted_length(text, root) <= mcp_server.INSTRUCTIONS_MAX_CHARS  # at the width (tests/_instructions_budget.py)
    assert f"{NOT_ENABLED}{GATE_OFF}." in text.splitlines(), text
    lines = text.splitlines()
    gate = next(index for index, line in enumerate(lines) if line.startswith("A check passes when"))
    assert lines[gate + 1] == f"{NOT_ENABLED}{GATE_OFF}."  # directly after the gate's sentence (A3)
