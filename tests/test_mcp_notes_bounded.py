"""The notes of an MCP answer are bounded as its records are (the designer's answer 21 (a) of 2026-12-22, with his
condition; design K6, C2c; the lead's rulings LR-W K6 1 and of 2026-12-23 on items 3, 4, 9 and 10).

Every MCP answer that has skipped_checks lists its first 20 lines (core_result_json.SKIPS_SHOWN, the one bound of the
records too), gives skipped_checks_count, the number of every line it could list, and, when it lists fewer,
skipped_checks_omitted, the sentence that states the bound and, for each kind of note it leaves out, where every one
can be had: the notes about the rules files (the loader's) by headrace rules check, whatever was handed in; the other
notes of content on disk by check --format json and --format sarif; of content handed in by none ("the content was
handed in and no command gives the rest"). A sentence names a command only where a test here shows that the command
gives every line of that kind for the same project. The command line's JSON and SARIF list every note."""
import json
import sys

import pytest

from headrace.core_result_json import SKIPS_SHOWN

KEYS = 30
CARGO = '[package]\nname = "a"\nversion = "0.1.0"\n'
_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"
# A Rust use tree past its budget in lib.rs: a note of the scan's map that every other file's result names after the
# notes about the rules (a note of another kind, left out with them)
RUST = {"Cargo.toml": CARGO, "src/lib.rs": f"pub fn f() {{}}\n\nuse {_TREE};\n", "src/other.rs": "pub fn g() {}\n"}
PYTHON = {"a.py": "def f():\n    return 1\n", "b.py": "import a\n"}
RULES_CHECK = "headrace rules check gives every one"
EVERY_ONE = "check --format json and --format sarif give every one"
HANDED = "the content was handed in and no command gives the rest"


def _rules(keys):
    return "".join(f"unknown_{index:03d}: 1\n" for index in range(keys))


def _tree(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _project(root, keys=KEYS, files=PYTHON):
    return _tree(root, {".headrace/rules.yaml": _rules(keys), **files})


def _guard(root, language="python"):
    from headrace import Headrace
    return Headrace(str(root), language=language)


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def _cli(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    try:
        main()
    except SystemExit:
        pass
    return json.loads(capsys.readouterr().out)


# Each MCP answer that has skipped_checks: the tool, its arguments, whether the content it judged is on disk, and
# where the list stands in the answer (the top, the check of a write, an entry of files)
CODE = {"file_path": "c.py", "code": "x = 1\n"}
CALLS = {
    "check_file": ({"file_path": "a.py"}, True),
    "check_new_code": (CODE, False),
    "pre_flight_check": (CODE, False),
    "check_naming": ({"code": "x = 1\n", "file_path": "c.py"}, False),
    "check_dependency": ({"source": "b.py", "target": "a.py"}, True),
    "enforcement_check": ({"file_path": "c.py", "content": "x = 1\n"}, False),
    "safe_write": ({"file_path": "c.py", "content": "x = 1\n"}, True),
    "check_project": ({"detail": "full"}, True),
    "check_project.summary": ({}, True),
    "suggest_refactoring": ({}, True),
    "analyze_architecture": ({}, True),
    "scan_project": ({}, True),
    "scan_project.full": ({"detail": "full"}, True),
    "generate_rules": ({}, True),
    "visualize_dependencies": ({}, True),
    "visualize_cycles": ({}, True),
    "dependency_report": ({}, True),
    "sync_export": ({}, True),
    "sync_auto": ({}, True),
}


def _call(root, row, language="python"):
    arguments, _ = CALLS[row]
    return _tool(row.partition(".")[0]).execute_tool(_guard(root, language), dict(arguments))


def _whole(root, row, monkeypatch, language="python"):
    """The answer with no bound (SKIPS_SHOWN made larger than any list): every line the answer could list"""
    import headrace.core_result_json as result_json
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 10 ** 6)
    try:
        return _call(root, row, language)
    finally:
        monkeypatch.setattr(result_json, "SKIPS_SHOWN", SKIPS_SHOWN)


@pytest.mark.parametrize("row", sorted(CALLS))
def test_an_answer_of_few_notes_lists_them_all_and_counts_them(tmp_path, row):
    """The count key (added first, and kept): every MCP answer that has skipped_checks gives skipped_checks_count right
    after it, the number of its lines; with no more than 20 it states no bound (the twin of the test below)"""
    answer = _call(_project(tmp_path / "p", keys=5), row)
    notes = answer["skipped_checks"]
    assert 5 <= len(notes) <= SKIPS_SHOWN
    keys = list(answer)
    assert keys[keys.index("skipped_checks") + 1] == "skipped_checks_count", keys
    assert answer["skipped_checks_count"] == len(notes)
    assert "skipped_checks_omitted" not in answer


@pytest.mark.parametrize("row", sorted(CALLS))
def test_an_answer_of_many_notes_lists_the_first_20_counts_every_one_and_states_the_bound(tmp_path, row, monkeypatch):
    """The bound: the first 20 lines in their order, the count of every line the answer could list (the listed plus
    the left out), and the sentence; here every note left out is about the rules: headrace rules check gives every
    one, whatever was handed in (LR-W K6 1)"""
    root = _project(tmp_path / "p")
    whole = _whole(root, row, monkeypatch)["skipped_checks"]
    answer = _call(root, row)
    assert len(whole) > SKIPS_SHOWN
    assert answer["skipped_checks"] == whole[:SKIPS_SHOWN]
    assert answer["skipped_checks_count"] == len(whole)
    left = len(whole) - SKIPS_SHOWN
    assert answer["skipped_checks_omitted"] == (f"skipped_checks lists the first {SKIPS_SHOWN} of {len(whole)} notes "
                                                f"and leaves out the other {left}; {RULES_CHECK}")
    keys = list(answer)
    assert keys[keys.index("skipped_checks"):keys.index("skipped_checks") + 3] == [
        "skipped_checks", "skipped_checks_count", "skipped_checks_omitted"], keys


def test_headrace_rules_check_gives_every_note_about_the_rules(tmp_path, monkeypatch, capsys):
    """The honesty of the sentence (the designer's reason): every note of the loader, the kind the
    sentence names headrace rules check for, is a finding of headrace rules check of the same project"""
    root = _project(tmp_path / "p")
    _tree(root, {".headrace/rules.yaml": _rules(KEYS) + "scan:\n  js_aliases: maybe\n"})
    notes = _guard(root)._config_manager.not_read_notes
    assert len(notes) == KEYS + 1
    messages = [finding["message"] for finding in _cli(root, monkeypatch, capsys, "rules", "check", "--format", "json")]
    assert [note for note in notes if not any(note in message for message in messages)] == []


@pytest.fixture
def rust(tmp_path):
    return _tree(tmp_path / "r", {".headrace/rules.yaml": _rules(KEYS), **RUST})


def _rust_call(root, tool, arguments):
    return _tool(tool).execute_tool(_guard(root, "rust"), arguments)


def test_a_note_of_another_kind_left_out_names_its_own_way_on_disk(rust, monkeypatch, capsys):
    """Two kinds left out of check_file: the notes about the rules (headrace rules check) and the line of the scan's
    map (check --format json and --format sarif); one sentence per kind (Ruled 14: "one answer may carry two
    sentences about the rest, one per kind of note"), each true of its kind: the command line's JSON and SARIF of the
    same file give every note the answer leaves out"""
    answer = _rust_call(rust, "check_file", {"file_path": "src/other.rs"})
    import headrace.core_result_json as result_json
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 10 ** 6)
    whole = _rust_call(rust, "check_file", {"file_path": "src/other.rs"})["skipped_checks"]
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", SKIPS_SHOWN)
    rules = set(_guard(rust, "rust")._config_manager.not_read_notes)
    left = whole[SKIPS_SHOWN:]
    of_rules, others = [note for note in left if note in rules], [note for note in left if note not in rules]
    assert of_rules and others, left
    assert answer["skipped_checks_omitted"] == (
        f"skipped_checks lists the first {SKIPS_SHOWN} of {len(whole)} notes and leaves out the other {len(left)}; "
        f"{RULES_CHECK} of the {len(of_rules)} notes about the rules files; {EVERY_ONE} of the other {len(others)}")
    check = _cli(rust, monkeypatch, capsys, "check", "src/other.rs", "--format", "json")
    sarif = _cli(rust, monkeypatch, capsys, "check", "src/other.rs", "--format", "sarif")
    notifications = [item["message"]["text"] for item in
                     sarif["runs"][0]["invocations"][0]["toolExecutionNotifications"]]
    assert set(whole) <= set(check["skipped_checks"]) and set(whole) <= set(notifications)


PROJECT = "check . --format json and --format sarif give every one"
# A Rust function that a custom pattern forbids at the level error, so that safe_write blocks it
BLOCKED = "forbidden_patterns:\n  custom:\n    - id: no-bad\n      regex: 'fn bad'\n      severity: error\n"


def _project_notes_given_by_check_dot(root, left, monkeypatch, capsys):
    """Every note of left is at the top of check . --format json and among the notifications of its SARIF log"""
    check = _cli(root, monkeypatch, capsys, "check", ".", "--format", "json")
    sarif = _cli(root, monkeypatch, capsys, "check", ".", "--format", "sarif")
    notifications = {item["message"]["text"] for item in
                     sarif["runs"][0]["invocations"][0]["toolExecutionNotifications"]}
    assert set(left) <= set(check["skipped_checks"]) and set(left) <= notifications


@pytest.mark.parametrize("tool", ["check_new_code", "pre_flight_check"])
def test_content_handed_in_names_rules_check_and_check_dot_and_no_command_for_the_content(rust, tool, monkeypatch,
                                                                                          capsys):
    """Test 11 of design K6 as widened by the designer's answer 21 (a), Ruled 14 and the lead's ruling of 2026-12-23
    on finding k6c2-2: for code handed in, the notes about the rules name headrace rules check; a note about the
    project on disk (here the line of a use tree cut in src/lib.rs, kept with the scan's map) names check . --format
    json, which gives it (shown); a note of the content says that the content was handed in and no command gives the
    rest. No clause says no command gives a note about the project"""
    import headrace.core_result_json as result_json
    arguments = {"file_path": "src/new.rs", "code": "pub fn n() {}\n"}
    answer = _rust_call(rust, tool, dict(arguments))
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 10 ** 6)
    whole = _rust_call(rust, tool, dict(arguments))["skipped_checks"]
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", SKIPS_SHOWN)
    rules = set(_guard(rust, "rust")._config_manager.not_read_notes)
    left = whole[SKIPS_SHOWN:]
    of_rules, project = [note for note in left if note in rules], [note for note in left if note not in rules]
    assert of_rules and project, left
    sentence = answer["skipped_checks_omitted"]
    assert len(answer["skipped_checks"]) == SKIPS_SHOWN and answer["skipped_checks_count"] == len(whole)
    assert sentence == (f"skipped_checks lists the first {SKIPS_SHOWN} of {len(whole)} notes and leaves out the other "
                        f"{len(left)}; {RULES_CHECK} of the {len(of_rules)} notes about the rules files; {PROJECT} of "
                        f"the {len(project)} note{'s' if len(project) > 1 else ''} about the project")
    assert HANDED not in sentence and "check --format" not in sentence
    _project_notes_given_by_check_dot(rust, project, monkeypatch, capsys)


@pytest.mark.parametrize("content, written", [("pub fn n() {}\n", True), ("pub fn bad() {}\n", False)])
def test_safe_write_names_the_command_only_for_a_file_it_wrote(rust, content, written):
    """The two faces of safe_write (the lead's ruling of 2026-12-23 on K6 C2c, "A test holds both faces"): a write
    that took place is content on disk, as check_file's (the check command named for the other notes); one that a
    finding blocked is content handed in (the note about the project names check . --format json, no check of the
    file is named)"""
    (rust / ".headrace" / "rules.yaml").write_text(_rules(KEYS) + BLOCKED, encoding="utf-8")
    answer = _rust_call(rust, "safe_write", {"file_path": "src/new.rs", "content": content})
    sentence = answer["skipped_checks_omitted"]
    if written:
        assert answer["action"] == "written" and sentence.endswith(EVERY_ONE + " of the other 1"), sentence
    else:
        assert answer["action"] == "blocked", answer["action"]
        assert "check --format" not in sentence, sentence


@pytest.mark.parametrize("content, action", [("pub fn n() {}\n", "written"), ("pub fn bad() {}\n", "blocked")])
def test_the_schema_of_safe_write_declares_the_bound_of_the_notes_of_its_check(rust, content, action):
    """The check of a write has more than 20 notes: it gives skipped_checks_omitted after their count, as the top of
    the answer does, and the tool's outputSchema declares every key it gives, the bound as an optional string (an
    answer gives no key its schema does not name)"""
    from headrace.mcp_answer import output_schema
    (rust / ".headrace" / "rules.yaml").write_text(_rules(KEYS) + BLOCKED, encoding="utf-8")
    answer = _rust_call(rust, "safe_write", {"file_path": "src/new.rs", "content": content})
    assert answer["action"] == action
    check = answer["check"]
    assert len(check["skipped_checks"]) == SKIPS_SHOWN < check["skipped_checks_count"]
    assert check["skipped_checks_omitted"].startswith(f"skipped_checks lists the first {SKIPS_SHOWN} of ")
    schema = output_schema("safe_write")["properties"]["check"]
    assert sorted(set(check) - set(schema["properties"])) == []
    assert schema["properties"]["skipped_checks_omitted"] == {"type": "string"}
    assert "skipped_checks_omitted" not in schema["required"]


@pytest.mark.parametrize("action, tail", [("written", EVERY_ONE), ("blocked", HANDED), ("failed", HANDED),
                                          ("rejected", HANDED)])
def test_the_bound_of_safe_write_s_notes_follows_whether_it_wrote(action, tail):
    """The variant of safe_write's bound, by itself: only a write that took place is content on disk"""
    from types import SimpleNamespace
    from headrace.core_result_json import answer
    notes = [f"note {index}" for index in range(SKIPS_SHOWN + 2)]
    found = answer("mcp.safe_write", SimpleNamespace(skipped_checks=notes, skips=[], action=action))
    assert found["skipped_checks"] == notes[:SKIPS_SHOWN] and found["skipped_checks_count"] == SKIPS_SHOWN + 2
    assert found["skipped_checks_omitted"].endswith(f"; {tail}")


@pytest.mark.parametrize("on_disk, tail", [(True, EVERY_ONE), (False, HANDED)])
def test_the_notes_of_one_kind_left_out_get_one_sentence(on_disk, tail):
    """The sentence of each face for a list whose notes left out are all of one kind; the notes about the project
    have a clause of their own only for content handed in (on disk, the check command gives them with the others)"""
    from headrace.core_result_json import ABSENT, notes_omitted
    notes = [f"note {index}" for index in range(SKIPS_SHOWN + 3)]
    head = f"skipped_checks lists the first {SKIPS_SHOWN} of {SKIPS_SHOWN + 3} notes and leaves out the other 3"
    assert notes_omitted(notes, (), on_disk) == f"{head}; {tail}"
    assert notes_omitted(notes, notes[SKIPS_SHOWN:], on_disk) == f"{head}; {RULES_CHECK}"
    assert notes_omitted(notes, (), on_disk, notes[SKIPS_SHOWN:]) == f"{head}; {PROJECT if not on_disk else tail}"
    assert notes_omitted(notes[:SKIPS_SHOWN], (), on_disk) is ABSENT


def test_three_kinds_left_out_give_three_clauses():
    """Content handed in, with notes of all three kinds left out: one clause each, in the order rules, project, content"""
    from headrace.core_result_json import notes_omitted
    notes = [f"note {index}" for index in range(SKIPS_SHOWN + 6)]
    assert notes_omitted(notes, notes[SKIPS_SHOWN:SKIPS_SHOWN + 1], False, notes[SKIPS_SHOWN + 1:SKIPS_SHOWN + 3]) == (
        f"skipped_checks lists the first {SKIPS_SHOWN} of {SKIPS_SHOWN + 6} notes and leaves out the other 6; "
        f"{RULES_CHECK} of the 1 note about the rules files; {PROJECT} of the 2 notes about the project; "
        f"of the other 3, {HANDED}")


def test_the_bound_is_decided_where_the_records_bound_is(monkeypatch):
    """One place decides when a list is cut (finding k6c2-x4): bound_words; notes_omitted asks it"""
    import headrace.core_result_json as result_json
    calls = []
    real = result_json.bound_words
    monkeypatch.setattr(result_json, "bound_words", lambda *a, **k: calls.append(a) or real(*a, **k))
    assert result_json.notes_omitted(["n"] * SKIPS_SHOWN, (), True) is result_json.ABSENT and calls


def test_the_notes_and_the_records_share_one_bound(tmp_path, monkeypatch):
    """One bound for both lists: the notes' bound is SKIPS_SHOWN, read where it is used"""
    import headrace.core_result_json as result_json
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 7)
    answer = _call(_project(tmp_path / "p"), "check_file")
    assert len(answer["skipped_checks"]) == 7 and "the first 7 of" in answer["skipped_checks_omitted"]


def test_every_entry_of_check_project_bounds_its_own_notes(rust):
    """An entry lists its own notes bounded the same way; the notes about the rules stand at the top (C2b), so an
    entry of few own notes states no bound while the top states its own"""
    answer = _rust_call(rust, "check_project", {"detail": "full"})
    assert len(answer["skipped_checks"]) == SKIPS_SHOWN and "skipped_checks_omitted" in answer
    for entry in answer["files"]:
        assert entry["skipped_checks_count"] == len(entry["skipped_checks"]) <= SKIPS_SHOWN
        assert "skipped_checks_omitted" not in entry


def test_the_command_line_s_json_and_sarif_list_every_note(tmp_path, monkeypatch, capsys):
    """A pin (green on the base by intent): check --format json and SARIF list all 30 notes"""
    root = _project(tmp_path / "p")
    notes = set(_guard(root)._config_manager.not_read_notes)
    check = _cli(root, monkeypatch, capsys, "check", "a.py", "--format", "json")
    sarif = _cli(root, monkeypatch, capsys, "check", "a.py", "--format", "sarif")
    assert notes <= set(check["skipped_checks"]) and "skipped_checks_count" not in check
    assert notes <= {item["message"]["text"] for item in sarif["runs"][0]["invocations"][0]["toolExecutionNotifications"]}


def test_the_api_s_check_result_and_enforcement_result_keep_every_note(tmp_path):
    """The Python API's results list every note; its enforcement results count them as they count their records
    (skipped_checks_count beside skips_count: the lead's ruling of 2026-12-23, item 3; finding k6c2-15)"""
    from headrace.enforcement import get_enforcement
    root = _project(tmp_path / "p")
    guard = _guard(root)
    notes = set(guard._config_manager.not_read_notes)
    assert notes <= set(guard.check_file("a.py").skipped_checks)
    found = get_enforcement(str(root), guard=guard).check_before_write("c.py", "x = 1\n")
    assert notes <= set(found.skipped_checks) and found.skipped_checks_count == len(found.skipped_checks)


# The answers about content on disk whose notes left out a command must give: the check of that content
ON_DISK = {"check_project": ({"detail": "full"}, "."), "check_project.summary": ({}, "."),
           "check_dependency": ({"source": "src/other.rs", "target": "src/lib.rs"}, "src/other.rs"),
           **{name: ({}, ".") for name in ("suggest_refactoring", "analyze_architecture", "scan_project", "generate_rules",
                                           "visualize_dependencies", "visualize_cycles", "dependency_report",
                                           "sync_export", "sync_auto")}}


@pytest.mark.parametrize("row", sorted(ON_DISK))
def test_every_note_an_answer_on_disk_leaves_out_is_given_by_the_command_it_names(rust, row, monkeypatch, capsys):
    """The honesty rule, tool by tool (the lead's ruling of 2026-12-23, item 4): every note left out that is about the
    rules is a finding of headrace rules check; every other note left out is in skipped_checks of check --format json
    of the same target (the top of a directory's answer) and among the notifications of its SARIF log"""
    import headrace.core_result_json as result_json
    arguments, target = ON_DISK[row]
    tool = row.partition(".")[0]
    answer = _rust_call(rust, tool, dict(arguments))
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 10 ** 6)
    whole = _rust_call(rust, tool, dict(arguments))["skipped_checks"]
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", SKIPS_SHOWN)
    left = whole[SKIPS_SHOWN:]
    assert left and answer["skipped_checks_count"] == len(whole)
    rules = set(_guard(rust, "rust")._config_manager.not_read_notes)
    messages = [item["message"] for item in _cli(rust, monkeypatch, capsys, "rules", "check", "--format", "json")]
    assert [note for note in left if note in rules and not any(note in message for message in messages)] == []
    others = [note for note in left if note not in rules]
    check = _cli(rust, monkeypatch, capsys, "check", target, "--format", "json")
    sarif = _cli(rust, monkeypatch, capsys, "check", target, "--format", "sarif")
    notifications = {item["message"]["text"] for item in
                     sarif["runs"][0]["invocations"][0]["toolExecutionNotifications"]}
    assert set(others) <= set(check["skipped_checks"]) and set(others) <= notifications
    # the sentence names the way of each kind left out, and nothing is left without one (finding k6c2-17)
    sentence = answer["skipped_checks_omitted"]
    if others:
        assert sentence.endswith(f"{EVERY_ONE} of the other {len(others)}" if len(others) < len(left) else EVERY_ONE)
    else:
        assert sentence.endswith(f"; {RULES_CHECK}"), sentence


def test_an_entry_of_more_than_20_own_notes_lists_its_first_20(monkeypatch):
    """Finding k6c2-10: an entry whose file owns more notes than the bound lists its first 20 own notes, counts all
    its own, and states the bound; the notes about the rules, which the top gives once, are neither listed nor
    counted there"""
    from types import SimpleNamespace
    from headrace.core_result_json import AT_TOP, RULES, answer
    own = [f"own note {index:02d}" for index in range(SKIPS_SHOWN + 4)]
    rules = [f"rules note {index}" for index in range(3)]
    source = SimpleNamespace(file="a.py", risk_score=0, go_ahead=True, risk_level="low", violations=[],
                             skipped_checks=rules[:1] + own + rules[1:], skips=[], score_points={}, block_reason=None,
                             analysis_mode="ast")
    entry = answer("mcp.check_project:files[]", source, _part=True, context={AT_TOP: tuple(rules), RULES: tuple(rules)})
    assert entry["skipped_checks"] == own[:SKIPS_SHOWN] and entry["skipped_checks_count"] == len(own)
    assert entry["skipped_checks_omitted"] == (f"skipped_checks lists the first {SKIPS_SHOWN} of {len(own)} notes and "
                                               f"leaves out the other 4; {EVERY_ONE}")
    assert entry["notes_at_top_count"] == len(rules)
