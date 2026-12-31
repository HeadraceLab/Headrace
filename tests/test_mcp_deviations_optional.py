"""The review's repairs of the MCP instructions' deviations (ruling Q9; the reviews of 2026-11-26 and 2026-11-27):
a key that only one of main's optional sentences states (the cycles sentence, the weights, the families' sentence or
its pointer) is named or counted where that sentence is left out, falsy values included; the level of implicit
globals in an R project; the order within a tier; and test_presence.enabled against the default of the project's
languages. Split out of tests/test_mcp_deviations.py, whose helpers it uses."""
import pytest

from _instructions_fitting import sent_in
from headrace import Headrace, mcp_deviations, mcp_sections, mcp_server
from test_mcp_deviations import PYTHON, R, _found, _text, _write, short_path  # noqa: F401  (a fixture)

# ---------- repair M1: the keys of main's optional sentences, and the level of implicit globals ----------

SCOPE = [f"{'s' * 40}{index:02}/**" for index in range(6)]


@pytest.mark.parametrize("doc, path, words", [
    ({"dependency_cycles": {"severity": "warning"}}, "dependency_cycles.severity",
     "dependency_cycles.severity warning"),
    ({"dependency_cycles": {"layers": True}}, "dependency_cycles.layers", "dependency_cycles.layers true"),
    ({"languages": {"python": {"size": {"max_file_lines": 9}}}}, "languages", "size.max_file_lines 9 (python)"),
    ({"duplication": {"max_score": 30}}, "duplication.max_score", "duplication.max_score 30"),
    ({"duplication": {"max_score": 0}}, "duplication.max_score", "duplication.max_score 0"),
    ({"size": {"max_score": 50}}, "size.max_score", "size.max_score 50"),
    ({"size": {"max_score": 0}}, "size.max_score", "size.max_score 0"),
], ids=["sev326", "lay280", "lang356", "max-score", "max-score-0", "size-max-score", "size-max-score-0"])
def test_a_key_main_s_optional_sentence_leaves_out_is_named_or_counted(tmp_path, monkeypatch, doc, path, words):
    """A Python project with a scope of seven entries whose budget shrinks until main's optional sentence (the cycles
    sentence, the weights, the families' sentence or its pointer) no longer fits (the path counts at 120 characters
    whatever its length, AZ13-5, so the budget moves the edge): wherever the text does not state the key, the
    deviations line names it or counts it, always (the review's M1: sev326, lay280, lang356; ID-1: the count is always
    said; languages as the status lists it, key by key)"""
    # a source file inside the scope, so that the family's rules are read and are a deviation (the status lists a
    # family's keys only for a family the project reads: ID-1, one list)
    inside = {SCOPE[0].replace("/**", "/a.py"): "x = 1\n"}
    guard = Headrace(str(_write(tmp_path / "p", {**doc, "scope": SCOPE + ["x" * 38 + "/**"]}, {**PYTHON, **inside})))
    seen = set()
    for padding in range(0, 660, 6):  # down to where the lines no budget cuts and the count still fit
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1500 - padding)
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * 119)  # the width the budget counts
        text = mcp_server.server_instructions(guard)
        missing = any(item.path == path or (path == "languages" and item.family) for item in _found(guard, text))
        if missing:
            counted = "more: ask enforcement_status" in text or " changed from the built-in defaults: ask" in text
            assert words in text or counted, (padding, text)  # named or counted, always
            seen.add("named" if words in text else "counted")
        else:
            seen.add("stated")
    assert "stated" in seen and seen & {"named", "counted"}, seen


def test_the_level_of_implicit_globals_is_named_in_an_r_project(tmp_path, short_path):  # noqa: F811  (the fixture)
    """The r line says implicit globals reported, never their level (the review's riginfo)"""
    doc = {"r": {"implicit_globals": {"enabled": True, "severity": "info"}}}
    text = _text(tmp_path / "p", doc, {**PYTHON, **R})
    assert "implicit globals reported" in text and "r.implicit_globals.severity info" in text
    assert "r.implicit_globals.severity" not in _text(tmp_path / "q", {"r": {"implicit_globals": {"enabled": True}}},
                                                      {**PYTHON, **R})
    assert "r.implicit_globals" not in _text(tmp_path / "s", doc)  # not an R project


def _lines_without(guard, *drop: str) -> list:
    """The main lines of guard's summary with the sentences of drop cut out of them (each from its first word to the
    end of its line), as a summary without room for them would send them"""
    from test_mcp_instructions_weights import main_part
    lines = main_part(mcp_server.server_instructions(guard)).splitlines()
    for start in drop:
        lines = [line.split(f" {start}")[0] if f" {start}" in line else line for line in lines]
    return lines


def _paths(guard, lines) -> list:
    """The keys the deviations line names or counts; a family's entry as languages (the status lists it per key)"""
    return ["languages" if item.family else item.path for item in mcp_deviations.deviations(guard, sent_in(guard, lines))]


def test_a_falsy_value_away_from_its_default_counts_where_its_sentence_is_left_out(tmp_path, short_path):  # noqa: F811  (the fixture)
    """The second look's M1-b: dependency_cycles.enabled false (the off sentence is too short for any count to fit in
    its place today) and duplication.max_score 0, each with its sentence cut out of the lines"""
    off = Headrace(str(_write(tmp_path / "off", {"dependency_cycles": {"enabled": False}}, PYTHON)))
    assert "dependency_cycles.enabled" in _paths(off, _lines_without(off, "New dependency cycles"))
    assert "dependency_cycles.enabled" not in _paths(off, _lines_without(off))
    zero = Headrace(str(_write(tmp_path / "zero", {"duplication": {"max_score": 0}}, PYTHON)))
    assert "duplication.max_score" in _paths(zero, _lines_without(zero, "Risk score:"))
    assert "duplication.max_score" not in _paths(zero, _lines_without(zero))
    size = Headrace(str(_write(tmp_path / "size", {"size": {"max_score": 0}}, PYTHON)))
    assert "size.max_score" in _paths(size, _lines_without(size, "Risk score:"))
    assert "size.max_score" not in _paths(size, _lines_without(size))


def test_within_a_tier_the_keys_come_in_the_order_of_the_table(tmp_path, short_path):  # noqa: F811  (the fixture)
    """The cycles level (row 57) before enforcement.ignore_patterns (68), the level of implicit globals and
    r.file_targets (94, 96), all silences, so the key dropped first is the last of the table"""
    doc = {"dependency_cycles": {"severity": "warning"}, "enforcement": {"ignore_patterns": ["gen/**"]},
           "r": {"file_targets": True, "implicit_globals": {"enabled": True, "severity": "info"}}}
    guard = Headrace(str(_write(tmp_path / "p", doc, {**PYTHON, **R})))
    assert _paths(guard, _lines_without(guard, "New dependency cycles")) == [
        "dependency_cycles.severity", "enforcement.ignore_patterns", "r.implicit_globals", "r.file_targets"]


def test_an_optional_key_written_at_its_default_is_not_named(tmp_path, short_path):  # noqa: F811  (the fixture)
    guard = Headrace(str(_write(tmp_path / "p", {"dependency_cycles": {"severity": "error", "enabled": True},
                                               "duplication": {"max_score": 20}, "size": {"max_score": 100}},
                                     PYTHON)))
    assert _paths(guard, _lines_without(guard, "New dependency cycles", "Risk score:")) == []


def test_the_level_of_implicit_globals_is_not_named_while_the_check_is_off(tmp_path, short_path):  # noqa: F811  (the fixture)
    doc = {"r": {"implicit_globals": {"enabled": False, "severity": "info"}}}
    guard = Headrace(str(_write(tmp_path / "p", doc, {**PYTHON, **R})))
    assert "r.implicit_globals" not in _paths(guard, _lines_without(guard))


def test_the_families_pointer_states_the_languages_key(tmp_path, short_path):  # noqa: F811  (the fixture)
    """Where main sends the shorter form of the families' sentence (ruling L7), languages is not named again"""
    from headrace.mcp_sections import LANGUAGES_POINTER
    guard = Headrace(str(_write(tmp_path / "p", {"languages": {"python": {"size": {"max_file_lines": 9}}}}, PYTHON)))
    lines = [LANGUAGES_POINTER if line.startswith("Rules per language (") else line
             for line in _lines_without(guard)]
    assert LANGUAGES_POINTER in lines and "languages" not in _paths(guard, lines)
    assert "languages" in _paths(guard, [line for line in lines if line != LANGUAGES_POINTER])


# ---------- repair L1: test_presence.enabled by the project's languages ----------

@pytest.mark.parametrize("sources, value, named", [
    (R, False, False), (R, True, True),
    ({**PYTHON, **R}, False, True), ({**PYTHON, **R}, True, True),
    (PYTHON, False, True), (PYTHON, True, False),
], ids=["r-only-false", "r-only-true", "python-r-false", "python-r-true", "python-false", "python-true"])
def test_test_coverage_enabled_is_named_against_the_default_of_the_project_s_languages(tmp_path, short_path, sources,  # noqa: F811  (the fixture)
                                                                                      value, named):
    """False is the default for every file of an R-only project, true for every file of a project without R; with R
    and another language, either value differs from the default of some files"""
    text = _text(tmp_path / "p", {"test_presence": {"enabled": value}}, sources)
    assert ("test_presence.enabled" in text) == named, text


# ---------- the join of Q1 and Q9: the cycles sentence of two families of different levels ----------

MIXED = {**PYTHON, "cs/App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
         "cs/Program.cs": "class P { void M() {} }\n"}
# main's sentence for these projects (every family at error on main): its length bounds where it fitted
MAIN_SENTENCE = "New dependency cycles (dependency_cycles.enabled): on, at level error (dependency_cycles.severity)."


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_the_cycles_sentence_of_mixed_families_is_sent_wherever_main_s_fitted(tmp_path, monkeypatch, roots):
    """The identity run of 2026-11-27 (Alamofire, Exposed, FluentValidation, MediatR, framework, laravel, swift-nio: a
    family at error beside one at warning, no family rules, a long path): the per-family sentence is sent wherever
    main's fitted (its short form); where it is left out it is no deviation and is not counted (ID-1), and the pointer
    says it where it fits (the lead's rulings of 2026-12-04); the budget moves the edge, the path counting at 120"""
    from test_mcp_instructions_weights import main_part
    guard = Headrace(str(_write(tmp_path / "p", {"scope": ["**"]}, MIXED)))
    seen = set()
    # from 1,600 down: in the roots case the long sentence (other values per language) fits from 1,530 since a text
    # without the range above the size limits carries the pointer (the designer's answer 2 of 2026-12-17); from 1,425
    # before (measured on 0085fc0e, ts3.12)
    for padding in range(0, 1000, 5):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1600 - padding)
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * 119)  # the width the budget counts
        text = mcp_server.server_instructions(guard, roots)
        assert len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS
        sent = "(dependency_cycles.enabled)" in text
        # with the pointer's room where it is due, in its short form (the designer's answer 9 of 2026-12-05)
        lines = text.splitlines()
        pointer = 1 + len(mcp_deviations.SHORT_POINTER) if {mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER} & set(
            lines) else 0
        main_fitted = len(main_part(text)) + 1 + len(MAIN_SENTENCE) + pointer <= mcp_server.INSTRUCTIONS_MAX_CHARS
        # never lost where main's sentence fitted, unless the part that holds it was left out whole (the lead's
        # invariant D of 2026-11-30: a part is cut whole), which the pointer then says where it fits, or the weights
        # gave way to the pointer after it (the designer's answer 9: the room they free is not given again)
        whole = any(line.startswith("Dangerous-call patterns") for line in text.splitlines())
        weights_out = "Risk score: " not in text and pointer
        assert sent or not main_fitted or not whole or weights_out, (padding, text)
        assert "more: ask enforcement_status" not in text, (padding, text)  # a line at its default is not counted
        seen.add("long" if "other values per language" in text else "short" if sent else "left out")
    assert {"long", "short", "left out"} <= seen, seen


def test_the_pointer_s_room_comes_first_then_the_weights_then_the_cycles(tmp_path, monkeypatch):
    """The designer's answer 2 of 2026-12-06 (the pointer's room set aside first, then everything that may be left
    out added in one written order, each thing once, where it fits), which changes the words of his answer 9 ("takes
    the place of the lowest line that may give way"): nothing gives way. With room for the weights and the short
    pointer and not a character more, the text has the weights, which come before the cycles' sentence in the order,
    and the short pointer for the sentence left out. With one character less the weights do not fit beside the
    pointer and are left out, and the cycles' sentence, tried after them, is sent where it fits (in its short form:
    since the designer's wording A of 2026-12-08 the weights are shorter than its long form). The budgets are built
    from the parts' lengths at the width"""
    from headrace.mcp_sections import cycle_families, cycle_sentence, checked_families, size_sentences, weights_sentence
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * (mcp_sections.PATH_WIDTH - 1))
    guard = Headrace(str(_write(tmp_path / "p", {"scope": ["**"]}, MIXED)))
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 5)
    whole = mcp_server.server_instructions(guard)
    weights = f" {weights_sentence(guard.config)}"
    forms = [f" {cycle_sentence(guard.config, cycle_families(guard, checked_families(guard)), short)}"
             for short in (False, True)]
    assert weights in whole and forms[0] in whole, whole
    plain, long = size_sentences(guard)  # the size sentence's long form: the last kind of the order (design A)
    base = len(whole) - len(weights) - len(forms[0]) - (len(long) - len(plain))  # neither piece, no pointer
    budget = base + len(weights) + 1 + len(mcp_deviations.SHORT_POINTER)  # the weights and the short pointer
    assert base + 1 + len(mcp_deviations.SHORT_POINTER) + len(forms[1]) < budget
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget)
    text = mcp_server.server_instructions(guard)
    assert weights in text and not any(form in text for form in forms) and len(text) == budget, (budget, text)
    assert mcp_deviations.SHORT_POINTER in text.splitlines(), text
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", budget - 1)
    text = mcp_server.server_instructions(guard)
    assert weights not in text and forms[1] in text and len(text) <= budget - 1, (budget, text)
    assert {mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER} & set(text.splitlines()), text


def test_the_short_form_is_no_longer_than_main_s_sentence():
    config = {}
    short = mcp_sections.cycle_sentence(config, ["python", "csharp"], short=True)
    assert short == "New dependency cycles (dependency_cycles.enabled): on, family levels (dependency_cycles.severity)."
    assert len(short) <= len(MAIN_SENTENCE)
    long = mcp_sections.cycle_sentence(config, ["python", "csharp"])
    assert long.endswith(", other values per language (headrace rules check --families).")
    layers = {"dependency_cycles": {"layers": True}}
    assert len(mcp_sections.cycle_sentence(layers, ["python", "csharp"], short=True)) <= len(
        MAIN_SENTENCE[:-1] + ", between layers too (dependency_cycles.layers).")


def test_a_main_line_left_out_is_not_counted_and_the_pointer_says_it(tmp_path, monkeypatch):
    """A C#-only project, whose sentence (at level warning) is two characters longer than main's: where it is left
    out, it is no deviation and is not counted (ID-1); the pointer says it where it fits after the lines, long or
    short (the lead's rulings of 2026-12-04)"""
    sources = {key: value for key, value in MIXED.items() if key.startswith("cs/")}
    guard = Headrace(str(_write(tmp_path / "p", {"scope": ["**"]}, sources)))
    seen = set()
    for padding in range(0, 900, 1):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1500 - padding)
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * 119)  # the width the budget counts
        text = mcp_server.server_instructions(guard)
        if "(dependency_cycles.enabled)" not in text:
            assert mcp_deviations.more_words(1) not in text, (padding, text)
            lines = text.splitlines()
            seen.add("long" if mcp_deviations.POINTER in lines else "short" if mcp_deviations.SHORT_POINTER in lines
                     else "no room")
    assert {"long", "short"} <= seen, seen


def test_a_cycles_key_no_sentence_states_does_not_stand_for_the_cycles_sentence(tmp_path, monkeypatch):
    """dependency_cycles.commits off (the designer's answer 22), which the deviations line names and the cycles
    sentence never states: wherever the cycles sentence is left out, the deviations line names or counts the commits
    key and never the sentence (ID-1: a line at its default is no deviation)"""
    guard = Headrace(str(_write(tmp_path / "p", {"scope": ["**"], "dependency_cycles": {"commits": False}}, PYTHON)))
    seen = set()
    for padding in range(0, 500, 1):  # down to where the lines no budget cuts and the count still fit
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1500 - padding)
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * 119)  # the width the budget counts
        text = mcp_server.server_instructions(guard)
        if "(dependency_cycles.enabled)" in text:
            seen.add("stated")
            continue
        named = "dependency_cycles.commits false" in text
        counted = mcp_deviations.more_words(1) in text or "1 setting changed from the built-in defaults" in text
        assert named != counted and mcp_deviations.more_words(2) not in text, (padding, text)
        seen.add("named" if named else "counted")
    assert {"stated", "named"} <= seen, seen


@pytest.mark.parametrize("doc, words", [
    ({"dependency_cycles": {"severity": "warning"}}, "dependency_cycles.severity warning"),
    ({"layers": [{"name": "core", "pattern": "**"}], "dependency_cycles": {"layers": True}},
     "dependency_cycles.layers true"),
], ids=["severity", "layers"])
def test_a_key_of_the_cycles_sentence_named_stands_for_the_left_out_sentence(tmp_path, monkeypatch, doc, words):
    """The other half of the count of the cycles sentence (the review of the answer 22, L2): where the sentence is left
    out and the deviations line names one of its own keys, the sentence is not counted besides it (never "and 2 more"
    for the one deviation), and the pointer follows where it fits (the lead's rulings of 2026-12-04)"""
    guard = Headrace(str(_write(tmp_path / "p", {"scope": ["**"], **doc}, PYTHON)))
    pointer = len("\n" + mcp_deviations.SHORT_POINTER)
    seen = set()
    for padding in range(0, 900, 1):
        monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 1500 - padding)
        monkeypatch.setattr(mcp_sections, "path_shown", lambda path: "/" + "p" * 119)  # the width the budget counts
        text = mcp_server.server_instructions(guard)
        if "(dependency_cycles.enabled)" in text:
            seen.add("stated")
            continue
        assert mcp_deviations.more_words(2) not in text, (padding, text)
        if words in text:
            assert "more: ask enforcement_status" not in text, (padding, text)
            room = mcp_server.INSTRUCTIONS_MAX_CHARS - len(text)
            lines = text.splitlines()
            assert {mcp_deviations.POINTER, mcp_deviations.SHORT_POINTER} & set(lines) or room < pointer, (padding, text)
            seen.add("named")
        else:
            seen.add("counted" if mcp_deviations.more_words(1) in text else "no room")
    assert {"stated", "named"} <= seen, seen
