"""The note of check for a rules file whose size.overrides entries are set aside (the designer's answers of
2026-12-06, section 1): a person who adds a top-level `overrides` list to a rules file that still holds entries under
`size.overrides` sets all the older entries aside, which makes the limits stricter; check says so once per run, as a
note of the same kind as the others: `size.overrides is not read: overrides is used (N entries set aside)`, only for
a rules file in that state.

The others are the skipped_checks notes, and the one of the same kind (a state of the rules that makes the results
stricter) is the baseline's `baseline (<file> cannot be used: ...; every finding is counted)`: the new note is made
where that one is made, so it reaches every place that one reaches and no other (the lead's ruling of 2026-12-06: one
road; widened by the designer's answers of 2026-12-07, 1c: test_not_read_notes). N is the number of items written under size.overrides, usable or not (the lead's ruling: all of them are set
aside, and rules check speaks of the key, not of patterns). rules check says it in its own words, unchanged."""
import json

import pytest

from conformance.entry_calls import cli, git_staged, tool
from headrace import Headrace
from headrace.baseline import fully_read
from headrace.cli_rules import lint_rules

SAID = "size.overrides is not read: overrides is used"
BASELINE_NOTE = "baseline (the rules key baseline cannot be used: it should be a mapping; every finding is counted)"
TOP = "overrides:\n  - {pattern: src/one.py, max_file_lines: 20, reason: one parser}\n"
SIZE = "size:\n  max_file_lines: 10\n"
OLD = "  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n    - {pattern: src/third.py, max_file_lines: 20}\n"
BOTH = TOP + SIZE + OLD


def note(count: int) -> str:
    return f"{SAID} ({count} {'entry' if count == 1 else 'entries'} set aside)"


def _project(root, rules: str, files=("src/one.py", "src/other.py", "src/third.py")):
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    for name in files:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("package a\n" if name.endswith(".go") else "x = 1\n" * 15, encoding="utf-8")
    return root


def _notes(root, name: str = "src/other.py"):
    return list(Headrace(str(root)).check_file(name).skipped_checks)


def test_check_says_the_designer_s_sentence_with_the_number_of_entries_set_aside(tmp_path):
    """The file whose older entry is set aside is judged at the stricter limit, and its result says why"""
    result = Headrace(str(_project(tmp_path / "p", BOTH))).check_file("src/other.py")
    assert [v.message for v in result.violations if v.type == "size"] == ["file exceeds 10 lines (15 lines)"]
    assert result.skipped_checks.count("size.overrides is not read: overrides is used (2 entries set aside)") == 1


def test_one_entry_is_said_in_the_singular(tmp_path):
    rules = TOP + SIZE + "  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n"
    assert "size.overrides is not read: overrides is used (1 entry set aside)" in _notes(_project(tmp_path / "p", rules))


def test_every_item_written_under_size_overrides_counts_usable_or_not(tmp_path):
    """The lead's ruling: N is the list's length; an item without a pattern is set aside with the others"""
    rules = TOP + SIZE + OLD + "    - {max_file_lines: 30}\n    - just a string\n"
    assert note(4) in _notes(_project(tmp_path / "p", rules))


@pytest.mark.parametrize("rules", [
    SIZE + OLD,  # size.overrides alone: read as before
    TOP + SIZE,  # overrides alone
    "overrides:\n" + SIZE + OLD,  # overrides null: size.overrides is read
    "overrides:\n  - {reason: no pattern}\n" + SIZE + OLD,  # no usable entry: size.overrides is read
    "overrides: src/**\n" + SIZE + OLD,  # not a list: size.overrides is read
    TOP + SIZE + "  overrides: []\n",  # nothing written under it: nothing is set aside
    TOP + SIZE + "  overrides:\n",  # null
], ids=["size.overrides alone", "overrides alone", "overrides null", "no usable entry", "overrides no list",
        "size.overrides empty", "size.overrides null"])
def test_the_note_is_given_only_for_a_rules_file_in_that_state(tmp_path, rules):
    assert not [said for said in _notes(_project(tmp_path / "p", rules)) if SAID in said]


def test_a_file_of_every_family_gets_the_note_and_a_file_no_check_ran_for_too(tmp_path):
    """The note is made with the result, not per language; a file outside the scope lists it after its own note, as
    every result does (the lead's ruling of 2026-12-08 on the look's H2: "every check result")"""
    rules = "scope: [src/other.py, src/a.go]\n" + BOTH
    root = _project(tmp_path / "p", rules, ("go.mod", "src/one.py", "src/other.py", "src/a.go"))
    (root / "go.mod").write_text("module m\n\ngo 1.21\n", encoding="utf-8")
    guard = Headrace(str(root), language="python,go")
    assert note(2) in guard.check_file("src/other.py").skipped_checks
    assert note(2) in guard.check_file("src/a.go").skipped_checks
    assert guard.check_file("src/one.py").skipped_checks == ["file outside scope", note(2)]
    assert note(2) in guard.check_new_code("src/other.py", "x = 1\n").skipped_checks


def test_a_result_made_again_from_its_own_notes_says_the_note_once(tmp_path):
    """A caller that makes a file's result again with the notes it already has (check <dir> joining an R project's
    findings to a file's result, core_directory) does not double the note, as it does not double the baseline's"""
    guard = Headrace(str(_project(tmp_path / "p", "baseline: 5\n" + BOTH)))
    first = guard.check_file("src/other.py")
    again = guard.make_result("src/other.py", [], list(first.skipped_checks))
    assert (again.skipped_checks.count(note(2)), again.skipped_checks.count(BASELINE_NOTE)) == (1, 1)


def test_the_note_is_not_one_of_what_could_not_be_measured():
    """It says a key is not read, as the baseline's note says a file is not used: the baseline's fixed count and
    headrace baseline's own notes read only the notes of what could not be measured"""
    assert fully_read([], [note(2)])


def _count(output, words: str) -> int:
    return (output if isinstance(output, str) else json.dumps(output)).count(words)


CODE = "x = 1\n" * 15
CLI_RUNS = [("check", "src/other.py"), ("check", "src"), ("check", "."), ("check", "src", "--format", "json"),
            ("check", "src/other.py", "--format", "json"), ("check", "src", "--format", "markdown"),
            ("check", "src", "--format", "sarif"), ("report",), ("report", "--format", "json"),
            ("report", "--format", "markdown"), ("report", "--format", "html"), ("baseline",), ("trend",)]
TOOL_CALLS = [("check_file", {"file_path": "src/other.py"}), ("check_new_code", {"file_path": "src/new.py", "code": CODE}),
              ("pre_flight_check", {"file_path": "src/new.py", "code": CODE}), ("check_project", {}),
              ("check_project", {"detail": "full"}), ("enforcement_check", {"file_path": "src/new.py", "content": CODE}),
              ("safe_write", {"file_path": "src/written.py", "content": CODE}),
              ("check_naming", {"code": CODE, "file_path": "src/other.py"}), ("suggest_refactoring", {}),
              ("analyze_architecture", {}), ("scan_project", {}), ("dependency_report", {}), ("generate_rules", {})]


@pytest.fixture(scope="module")
def both_states(tmp_path_factory):
    """A project whose rules are in both states at once: the baseline key cannot be used, and size.overrides is set
    aside"""
    return _project(tmp_path_factory.mktemp("road") / "p", "baseline: 5\n" + BOTH)


@pytest.mark.parametrize("argv", CLI_RUNS, ids=" ".join)
def test_every_command_and_format_gives_the_note_wherever_it_gives_the_baseline_s(both_states, argv):
    """One road: as often as an output of check or report holds the baseline's note, it holds this one (in a
    directory's text and Markdown once; in JSON and SARIF once for the whole and once in each file's own notes)"""
    _, output = cli(both_states, *argv)
    if argv[0] == "report" and "html" not in argv:  # and on its size suggestions (test_not_read_notes; answer 1c)
        assert _count(output, note(2)) > _count(output, BASELINE_NOTE) >= 1, output
    else:
        assert _count(output, note(2)) == _count(output, BASELINE_NOTE), output
    if argv[0] in ("check", "report"):
        assert _count(output, note(2)) >= 1, output
    if argv in (("check", "src"), ("check", "."), ("check", "src", "--format", "markdown")):
        assert _count(output, note(2)) == 1, output  # once per run, not once per file checked
    if argv == ("report",):  # once in Skipped checks, once beneath the suggestions (the lead's Q5 of 2026-12-08)
        assert _count(output, note(2)) == 2, output


@pytest.mark.parametrize("name, arguments", TOOL_CALLS, ids=[f"{name} {arguments.get('detail', '')}".strip()
                                                              for name, arguments in TOOL_CALLS])
def test_every_mcp_tool_gives_the_note_wherever_it_gives_the_baseline_s(both_states, name, arguments):
    answer = tool(both_states, name, arguments)
    if name in BEYOND_THE_BASELINE:
        assert _count(answer, note(2)) > _count(answer, BASELINE_NOTE), answer
    elif name == "check_project":
        # a note about the rules stands once, at the top of the answer, and each entry counts it (the designer's answer
        # 20 (c) of 2026-12-22, design K6, C2b); the baseline's note is no note of the loader and stays in every entry
        entries = answer["files"]
        assert note(2) in answer["skipped_checks"] and _count(answer, note(2)) == 1, answer
        assert _count(answer, BASELINE_NOTE) == 1 + len(entries), answer
        assert all(entry["notes_at_top_count"] == 1 for entry in entries), answer
    else:
        assert _count(answer, note(2)) == _count(answer, BASELINE_NOTE), answer


# Where the notes of the settings not read go beyond the baseline's note (the designer's answer 1c of 2026-12-07,
# test_not_read_notes): the two answers that changed silently, and check_naming (the lead's ruling of 2026-12-08), and
# scan_project, whose edges are built without what was not read (the lead's ruling C of 2026-12-18 on line R-C), and
# the other tools whose answer is a result built from the scan's map (brief w73, ruling 4, line R-C)
BEYOND_THE_BASELINE = ("suggest_refactoring", "analyze_architecture", "check_naming", "scan_project", "dependency_report",
                       "generate_rules", "visualize_dependencies", "visualize_cycles",
                       "sync_export", "sync_auto")


def test_pre_commit_says_it_once_in_a_skipped_line(tmp_path):
    """Merged as check <dir> merges the notes of the files; the baseline's note alone is printed apart (ruling G2)"""
    root = _project(tmp_path / "p", BOTH)
    git_staged(root, "src/one.py", "src/other.py", "src/third.py")
    _, output = cli(root, "pre-commit", "--staged")
    assert [line for line in output.splitlines() if SAID in line] == [f"Skipped: {note(2)}"], output


def test_rules_check_says_it_in_its_own_words_once_and_is_not_doubled(tmp_path):
    root = _project(tmp_path / "p", BOTH)
    found = [(f["level"], f["message"]) for f in lint_rules(root) if SAID in f["message"]]
    assert found == [("error", SAID)], found
    code, output = cli(root, "rules", "check")
    assert (code, _count(output, SAID), _count(output, "set aside")) == (1, 1, 0), output


def test_the_note_begins_with_the_words_of_rules_check(tmp_path):
    """One fact, worded in one place: the note is rules check's line with the count"""
    from headrace.config_lint_overrides import BOTH_LISTS
    assert BOTH_LISTS == SAID
    [said] = [said for said in _notes(_project(tmp_path / "p", BOTH)) if SAID in said]
    assert said == f"{BOTH_LISTS} (2 entries set aside)"


def test_config_md_and_the_changelog_quote_the_note_as_the_program_makes_it(tmp_path):
    """The documents' example is the note of a rules file with two items under size.overrides, word for word, and
    CONFIG.md says it beside rules check's error"""
    from pathlib import Path
    [said] = [said for said in _notes(_project(tmp_path / "p", BOTH)) if SAID in said]
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    [paragraph] = [line for line in config.splitlines() if f"reports the error `{SAID}`" in line]
    assert f"`{said}`" in paragraph and "a check result says so in `skipped_checks`" in paragraph, paragraph
    [line] = [line for line in (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
              if line.startswith("- A check result says when the entries of `size.overrides` are set aside")]
    assert f"`{said}`" in line and f"the error `{SAID}`" in line, line


def test_docs_api_lists_the_note_among_the_skipped_checks_sentences(tmp_path):
    """docs/API.md's list "The sentences are:" of skipped_checks holds the note as the program makes it, with N for the
    number of entries and its singular form"""
    from pathlib import Path
    [said] = [said for said in _notes(_project(tmp_path / "p", BOTH)) if SAID in said]
    text = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    start = text.index("The sentences are:")
    items = [line[2:] for line in text[start:text.index("\n\n", start + len("The sentences are:\n\n"))].splitlines()
             if line.startswith("- ")]
    [item] = [item for item in items if item.startswith(f"`{said.replace('(2 entries', '(N entries')}`: ")]
    assert f"({note(1).split('(')[1]}" in item, item


# ---------- the MCP instructions' Size overrides line (the designer's 1c of 2026-12-07) ----------

def _size_override_line(root, monkeypatch):
    from headrace import mcp_server
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 9)
    lines = mcp_server.server_instructions(Headrace(str(root))).split("\n")
    return [line for line in lines if line.startswith("Size overrides")]


def test_the_mcp_size_overrides_line_counts_the_entries_set_aside_in_its_head(tmp_path, monkeypatch):
    """His 1c: "The MCP instructions' `Size overrides` line adds '(N set aside)' where entries are set aside." The
    count is the one the result's note gives, in its words (count_noun), beside "first match applies", which it
    qualifies (the lead's ruling ii of 2026-12-08); nothing where no entry is set aside"""
    assert _size_override_line(_project(tmp_path / "two", BOTH), monkeypatch) == [
        "Size overrides (first match applies; 2 entries set aside): 'src/one.py' (20 lines per file)."]
    one = TOP + SIZE + "  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n"
    assert _size_override_line(_project(tmp_path / "one", one), monkeypatch) == [
        "Size overrides (first match applies; 1 entry set aside): 'src/one.py' (20 lines per file)."]
    assert _size_override_line(_project(tmp_path / "top", TOP + SIZE), monkeypatch) == [
        "Size overrides (first match applies): 'src/one.py' (20 lines per file)."]
    assert _size_override_line(_project(tmp_path / "old", SIZE + OLD), monkeypatch) == [
        "Size overrides (first match applies): 'src/other.py' (20 lines per file); 'src/third.py' (20 lines per file)."]


def test_entries_set_aside_with_no_size_entry_of_the_top_level_list_still_get_the_line(tmp_path, monkeypatch):
    """The lead's ruling y of 2026-12-08: where the top-level list holds no size entry, the line exists to carry the
    fact, "Size overrides: none (N entries set aside).", and the naming line follows as before"""
    rules = "overrides:\n  - {pattern: 'legacy/**', functions: camelCase, reason: old code}\n" + SIZE + OLD
    assert _size_override_line(_project(tmp_path / "p", rules), monkeypatch) == [
        "Size overrides: none (2 entries set aside)."]


def test_the_count_stays_in_the_head_when_the_list_is_cut(tmp_path, monkeypatch):
    """The count qualifies the whole line (the lead's ruling ii), so it stays in the head in the shortened forms of
    the list ("and N more"): twelve size entries of the top-level list, one entry set aside (the look's L1)"""
    top = "overrides:\n" + "".join(f"  - {{pattern: src/f{n}.py, max_file_lines: 20, reason: r}}\n" for n in range(1, 13))
    rules = top + SIZE + "  overrides:\n    - {pattern: src/other.py, max_file_lines: 20}\n"
    [line] = _size_override_line(_project(tmp_path / "p", rules), monkeypatch)
    assert line.startswith("Size overrides (first match applies; 1 entry set aside): 'src/f1.py' (20 lines per file)")
    assert line.endswith(" more.") and "; and " in line


def test_a_value_that_is_not_a_list_set_aside_is_said_in_the_mcp_line_in_the_note_s_words(tmp_path, monkeypatch):
    """The lead's ruling of 2026-12-08 on the join of gate 28 (invariant A): the MCP line carries the same fact as the
    result's note, in the same words, for a value under size.overrides that is not a list as well: "a value that is
    not a list set aside", in the head beside "first match applies", and in the line of its own where the top-level
    list holds no size entry"""
    not_a_list = "  overrides: src/**\n"
    words = "a value that is not a list set aside"
    root = _project(tmp_path / "top", TOP + SIZE + not_a_list)
    assert _size_override_line(root, monkeypatch) == [
        f"Size overrides (first match applies; {words}): 'src/one.py' (20 lines per file)."]
    assert f"{SAID} ({words})" in _notes(root)
    naming = "overrides:\n  - {pattern: 'legacy/**', functions: camelCase, reason: old code}\n"
    assert _size_override_line(_project(tmp_path / "none", naming + SIZE + not_a_list), monkeypatch) == [
        f"Size overrides: none ({words})."]
