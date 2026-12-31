"""The lead's answers of 2026-12-01 12:40 to the so-answers report's "for the lead": (b) a `protect` in a section
that names no command (and not required: true) closes nothing, and rules check says so in one warning, CONFIG.md in
one sentence; a wrong one gets that line and the usual wrong-value line; (c) CONFIG.md names the interpreters, the
programs Headrace knows run what they are given, in one sentence, and says that a program outside the set given nothing
of the project is taken as established safe; (d) docs/API.md says that `DataSync` is the lower class and
`SyncManager.export` the API's writer that asks what a second opinion closes.

No provider runs here: rules check never runs a program, and safe_write judges the location before any check."""
import re
from pathlib import Path

import pytest

from conformance.entry_calls import cli
from headrace.config_second_opinion import PROTECT_ALONE
from headrace.core_second_opinion_closed import INTERPRETERS
from test_second_opinion_protect import GOOD, PY, WRONG, _lines, _project

ROOT = Path(__file__).resolve().parent.parent
LINE = "second_opinion.protect is set and no command is named, so it closes nothing"


def _section_18() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    return " ".join(text[text.index("## 18. A second opinion"):].split())


# ---------- (b) a protect without a command ----------

def test_the_line_of_a_protect_without_a_command_says_it_closes_nothing(tmp_path):
    root = _project(tmp_path, {"protect": ["tools/**"]}, ["tools/review.py"])
    assert PROTECT_ALONE.startswith(LINE)
    assert [line for line in _lines(root) if "second_opinion" in line] == [PROTECT_ALONE]
    assert _lines(root, "warning") == [PROTECT_ALONE]
    from headrace import safe_write_file
    assert safe_write_file("tools/review.py", GOOD, str(root))["action"] == "written"


@pytest.mark.parametrize("wrong", [5, {}, [{"!docs/**": "notes"}]])  # [] is valid (the designer's reply 12)
def test_a_wrong_protect_without_a_command_gets_that_line_and_the_wrong_value_line(tmp_path, wrong):
    root = _project(tmp_path, {"protect": wrong}, ["tools/review.py"])
    lines = _lines(root)
    assert PROTECT_ALONE in lines, lines
    assert [line for line in _lines(root, "error") if "second_opinion.protect should be a non-empty" in line], lines
    from headrace import safe_write_file
    assert safe_write_file("tools/review.py", GOOD, str(root))["action"] == "written"


def test_a_protect_with_required_and_no_command_is_no_line_of_its_own(tmp_path):
    root = _project(tmp_path, {"required": True, "protect": ["tools/**"]}, ["tools/review.py"])
    assert PROTECT_ALONE not in _lines(root)


def test_config_md_says_a_protect_without_a_command_closes_nothing():
    assert ("A `protect` in a section that names no `command`, and not `required: true`, closes nothing, and "
            "`headrace rules check` says so in a warning.") in _section_18()


def test_rules_check_prints_the_line(tmp_path):
    root = _project(tmp_path, {"protect": ["tools/**"]}, ["tools/review.py"])
    code, out = cli(root, "rules", "check")[:2]
    assert LINE in " ".join(str(out).split()) and code == 0, (code, out)


# ---------- (c) the interpreters, named by kind (the lead's ruling after 1559e2ae) ----------

def _interpreter_sentence() -> str:
    match = re.search(r"The interpreters are .*?is never taken as safe\.", _section_18())
    assert match, "no sentence says what the interpreters are"
    return match.group(0)


def test_config_md_names_the_interpreters_by_kind_and_the_set_is_the_program_s_own():
    sentence = _interpreter_sentence()
    assert ("the interpreters of the languages Headrace checks and the usual scripting interpreters: programs that run "
            "code given to them as an argument") in sentence
    assert "the exact set, with the places each program loads code from, is the program's own" in sentence


def test_config_md_s_sentence_names_no_member_of_the_set():
    words = set(re.findall(r"[a-z0-9_.-]+", _interpreter_sentence().lower()))
    stems = {re.sub(r"(\.exe)?[\d.]*$", "", word) for word in words}
    assert stems & set(INTERPRETERS) == set(), sorted(stems & set(INTERPRETERS))
    assert "INTERPRETERS" not in _section_18() and "core_second_opinion_closed" not in _section_18()


def test_config_md_says_a_program_outside_naming_nothing_gets_an_info_line_never_silence():
    """the lead's ruling on the second look's M2 (it replaces (c)'s "taken as established safe")"""
    section = _section_18()
    assert "established safe" not in section and "is silent on it" not in section
    assert ("the exact set, with the places each program loads code from, is the program's own, and a program "
            "outside it is never taken as safe") in _interpreter_sentence()  # the third look's M1
    assert ("A program outside the project to which the argument list gives nothing of the project gets one info "
            "line, with or without `required`: whether it loads code of the project cannot be told") in section
    assert "silent only for what Headrace knows to be harmless: when its program is one Headrace knows" in section  # M1


def test_the_changelog_says_the_info_line():
    text = " ".join((ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8").split())
    assert ("one info line when a program outside the project is given nothing of it (never silence, with or without "
            "`required`)") in text


# ---------- a wrong protect beside an opinion: rules check says what it does (the lead, after 1559e2ae) ----------

REFUSED = ", and safe_write refuses every write in the project until a person repairs it"


@pytest.mark.parametrize("section", [{"command": [PY, "tools/review.py"]}, {"required": True},
                                     {"command": "not a list"}, {"required": "yes"}])
@pytest.mark.parametrize("wrong", WRONG)
def test_the_line_of_a_wrong_protect_beside_an_opinion_says_every_write_is_refused(tmp_path, section, wrong):
    root = _project(tmp_path, {**section, "protect": wrong})
    lines = [line for line in _lines(root, "error") if "second_opinion.protect should be a non-empty" in line]
    assert lines and all(line.endswith(REFUSED) for line in lines), _lines(root)


def test_the_line_of_a_wrong_protect_without_an_opinion_says_no_refusal(tmp_path):
    root = _project(tmp_path, {"protect": 5})
    assert [line for line in _lines(root) if REFUSED in line] == [], _lines(root)


def test_the_line_of_a_dropped_item_of_protect_does_not_say_that_the_whole_is_wrong(tmp_path):
    """An exclusion with a note is dropped with its warning alone; any other wrong item refuses the rules file (the
    designer's letter 7 (a) of 2026-12-22), which says so in its own words"""
    root = _project(tmp_path, {"command": [PY, "tools/review.py"], "protect": ["tools/**", {"!tools/gen/**": "made"}]})
    assert [line for line in _lines(root) if REFUSED in line] == [], _lines(root)
    root = _project(tmp_path / "item", {"command": [PY, "tools/review.py"], "protect": ["tools/**", 5]})
    assert [line for line in _lines(root) if REFUSED in line] == [], _lines(root)
    assert [line for line in _lines(root) if "rules file cannot be loaded: " in line
            and "(second_opinion.protect[2] at line " in line], _lines(root)


# ---------- (d) DataSync is the lower class ----------

def test_api_md_says_which_sync_writer_asks_what_a_second_opinion_closes():
    """(d), widened by the second look's M1: every public writer of SyncManager asks"""
    text = " ".join((ROOT / "docs" / "API.md").read_text(encoding="utf-8").split())
    assert ("`SyncManager.export`, `auto_sync` (and `auto`) and the sync after a scan that `Headrace.enable_auto_sync` "
            "turns on ask first what a second opinion closes (CONFIG.md, section 18); `DataSync` is the lower class "
            "they build on, and writes where it is told.") in text


# ---------- the second look's M1 and L5: the writers, and the own cache (round 4) ----------

@pytest.mark.parametrize("words", [
    "every MCP tool that writes a file under the project asks it first with the path it will write (`safe_write` its "
    "`file_path`; `sync_export` its `output_path`, or `.headrace/graph.json` without one; `sync_auto` "
    "`.headrace/graph.json` and the sync marker; both `.headrace/.gitignore` while none exists)",
    "and so does every public writer of the Python API (`EnforcementLayer.safe_write`, `safe_write_file`, "
    "`SyncManager.export` and `auto_sync`, `Headrace.sync`, the sync after a scan that `enable_auto_sync` turns on, "
    "`RuleUI.export_config` and `TeamCollaboration.export_rules`)",
    "Headrace's own cache under `.headrace/cache/` is no output: a glob of `protect` that matches it leaves the checks "
    "going on."])
def test_config_md_names_every_writer_and_the_own_cache(words):
    assert words in _section_18(), words
    assert "every MCP tool that writes a file at a path it is given" not in _section_18()
