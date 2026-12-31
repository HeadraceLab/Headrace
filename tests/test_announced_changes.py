"""Guard 2 of the systemic guards (announced changes as a file, not a paragraph): an output of the conformance projects
or of the identity harness that differs from main's must match an entry of tests/conformance/announced.json, and each
entry of a change of the program names its CHANGELOG line under Changed or Added of [Unreleased].

The matcher (conformance.announced) is the one the suite, scripts/outputs_diff.py and the gate's classifier use."""

import pytest

from conformance import announced

import _changelog

ENTRY = {"id": "x", "outputs": ["plain|file|cli.check.*|src/case.py"], "harness_outputs": ["*/init.out"],
         "changelog": "a line"}


def _unreleased_lines(section: str):
    """The lines under ### <section> of the [Unreleased] heading and of the newest released section together (read
    by name through tests/_changelog.py): at a release cut [Unreleased] is empty and the merge's lines stand in the
    newest section; later streams write under [Unreleased] again and are still read"""
    return [line for version in ("Unreleased", _changelog.releases()[0]) if version in _changelog.versions()
            for line in _changelog.subsection(version, section).splitlines()]


def test_the_file_loads_and_each_entry_has_its_fields():
    entries = announced.load()
    for entry in entries:
        assert set(entry) <= announced.FIELDS, entry
        assert entry.get("id"), entry
        assert entry.get("new_only") is True or entry.get("changelog"), entry
    assert announced.schema_problems(entries) == []


def test_an_entry_names_its_reader_s_list():
    """Each entry says which reader its patterns are for, as data (the lead's ruling M2 of 2026-12-01): outputs for the
    suite, harness_outputs for the identity harness; an entry with neither is reported by its id, and a harness
    pattern holding | (no harness key has one) is reported as a pattern in the wrong list"""
    assert announced.schema_problems([{"id": "none", "changelog": "c"}]) == [
        "none: neither outputs (the suite's) nor harness_outputs (the identity harness's)"]
    assert announced.schema_problems([{"id": "w", "harness_outputs": ["a|b"], "changelog": "c"}]) == [
        "w: harness_outputs holds a|b, a suite key's form (no harness key holds |): it belongs in outputs"]
    assert announced.schema_problems([ENTRY]) == []


def test_a_harness_key_under_outputs_is_reported_as_a_pattern_in_the_wrong_list():
    """The mirror of the check above, from the one definition of a key's form (class F: a wrong form is never accepted
    in silence). engine-matrix met it at the merge of f8ba4bf4: four entries held the reference copies' keys under
    outputs, the suite stayed green, and the identity lane found no entry for any of 400 differences"""
    met = {"id": "test-file-reads-harness", "outputs": ["Alamofire/check.out", "py3.12/ky/init.out"], "changelog": "c"}
    assert announced.schema_problems([met]) == [
        "test-file-reads-harness: outputs holds Alamofire/check.out, a harness key's form (every suite key holds |): "
        "it belongs in harness_outputs",
        "test-file-reads-harness: outputs holds py3.12/ky/init.out, a harness key's form (every suite key holds |): "
        "it belongs in harness_outputs"]


def test_one_function_says_the_form_of_a_key():
    assert announced.form_of("plain|file|cli.check.json|src/case.py") == announced.SUITE
    assert announced.form_of("detected|*") == announced.SUITE
    assert announced.form_of("ts3.12/Catch2/init.out") == announced.HARNESS
    assert announced.form_of("*/init.out") == announced.HARNESS


def test_a_key_matches_by_pattern():
    assert announced.matching("plain|file|cli.check.json|src/case.py", [ENTRY]) == [ENTRY]
    assert announced.matching("plain|file|cli.report.json|src/case.py", [ENTRY]) == []


def test_a_harness_key_matches_with_and_without_its_environment():
    assert announced.matching("ts3.12/Catch2/init.out", [ENTRY], announced.HARNESS) == [ENTRY]
    assert announced.matching("Catch2/init.out", [ENTRY], announced.HARNESS) == [ENTRY]
    assert announced.matching("ts3.12/Catch2/init.err", [ENTRY], announced.HARNESS) == []
    assert announced.matching("ts3.12/Catch2/init.out", [ENTRY]) == []  # the suite reads outputs alone


def test_a_differing_key_without_an_entry_is_unannounced():
    frozen = {"a|file|e|p": "1", "b|file|e|p": "2"}
    now = {"a|file|e|p": "9", "b|file|e|p": "2"}
    assert announced.unannounced(frozen, now, []) == ["a|file|e|p"]
    assert announced.unannounced(frozen, now, [{"id": "a", "outputs": ["a|*"], "changelog": "c"}]) == []


def test_a_key_new_or_gone_needs_an_entry_too():
    assert announced.unannounced({"a": "1"}, {"b": "1"}, []) == ["a", "b"]


def test_a_new_only_entry_does_not_cover_a_changed_digest():
    entry = {"id": "n", "outputs": ["*|stderr"], "new_only": True}
    assert announced.unannounced({}, {"a|stderr": "1"}, [entry]) == []
    assert announced.unannounced({"a|stderr": "1"}, {"a|stderr": "2"}, [entry]) == ["a|stderr"]
    assert announced.unannounced({"a|stderr": "1"}, {}, [entry]) == ["a|stderr"]


def test_an_entry_is_exact():
    one = {"id": "one", "outputs": ["a|*"], "changelog": "c"}
    assert announced.too_wide({"a|1": "x", "a|2": "y"}, {"a|1": "z", "a|2": "y"}, [one]) == \
        ["one: matches 1 outputs that are not its change, the first a|2"]
    assert announced.too_wide({"a|1": "x"}, {"a|1": "z"}, [one]) == []
    assert announced.too_wide({}, {"b": "1"}, [one]) == ["one: matches no output"]
    new = {"id": "new", "outputs": ["a|*"], "new_only": True}
    assert announced.too_wide({"a|1": "x"}, {"a|1": "x", "a|2": "y"}, [new])[0].startswith("new: matches 1")


def test_an_entry_is_judged_by_each_reader_on_its_own_list():
    """The suite judges an entry's outputs, the gate's classifier its harness_outputs, never the other list (the lead's
    rulings of 2026-12-01 on init-names: the reader is data, not the pattern's text)"""
    harness = {"id": "h", "harness_outputs": ["framework/rules.yaml"], "changelog": "c"}
    before, now = {"a|1": "x"}, {"a|1": "z"}
    assert announced.too_wide(before, now, [harness]) == []  # the suite does not judge a harness entry
    stale = {"id": "s", "outputs": ["b|*"], "changelog": "c"}
    assert announced.too_wide(before, now, [stale]) == ["s: matches no output"]
    both = {"id": "b", "outputs": ["a|*"], "harness_outputs": ["framework/rules.yaml"], "changelog": "c"}
    assert announced.too_wide(before, now, [both]) == []
    gate = announced.HARNESS
    assert announced.too_wide({"ts3.12/framework/rules.yaml": "x"}, {"ts3.12/framework/rules.yaml": "y"}, [both],
                              gate) == []
    assert announced.too_wide({"ts3.12/framework/rules.yaml": "x"}, {"ts3.12/framework/rules.yaml": "x"}, [both],
                              gate) == ["b: matches 1 outputs that are not its change, the first ts3.12/framework/rules.yaml"]
    assert announced.too_wide({"ts3.12/x/init.out": "x"}, {"ts3.12/x/init.out": "y"}, [harness], gate) == \
        ["h: matches no output"]
    assert announced.too_wide({"ts3.12/x/init.out": "x"}, {"ts3.12/x/init.out": "y"}, [stale], gate) == []


def test_a_suite_pattern_without_a_bar_is_judged_by_the_suite():
    """state:* is the suite's pattern of the state grid (its keys are state:<name>|...), though it holds no |: the suite
    judges it (the second look's M2)"""
    state = {"id": "st", "outputs": ["state:*"], "changelog": "c"}
    assert announced.too_wide({"state:x|file|cli|a.py": "1"}, {"state:x|file|cli|a.py": "1"}, [state]) == [
        "st: matches 1 outputs that are not its change, the first state:x|file|cli|a.py"]
    assert announced.too_wide({"a|1": "x"}, {"a|1": "y"}, [state]) == ["st: matches no output"]
    assert announced.too_wide({"ts3.12/x/init.out": "x"}, {"ts3.12/x/init.out": "y"}, [state], announced.HARNESS) == []


def test_changed_lines_must_match_the_entry_s_patterns():
    entry = {"id": "l", "outputs": ["*"], "added": [r"^note: proposed "], "removed": [], "changelog": "c"}
    assert announced.stray_lines("a\nb\n", "a\nnote: proposed x\nb\n", [entry]) == []
    assert announced.stray_lines("a\nb\n", "a\nother\nb\n", [entry]) == ["+other"]
    assert announced.stray_lines("a\nb\n", "a\n", [entry]) == ["-b"]


def test_an_entry_without_line_patterns_accepts_any_change():
    assert announced.stray_lines("a\n", "b\n", [{"id": "k", "outputs": ["*"], "changelog": "c"}]) == []


def test_line_patterns_of_several_matching_entries_are_joined():
    one = {"id": "1", "outputs": ["*"], "added": ["^x"], "changelog": "c"}
    two = {"id": "2", "outputs": ["*"], "added": ["^y"], "changelog": "c"}
    assert announced.stray_lines("", "x1\ny1\n", [one, two]) == []


@pytest.mark.parametrize("entry", [entry for entry in announced.load() if not entry.get("new_only")],
                         ids=lambda entry: entry["id"])
def test_every_change_of_the_program_has_its_changelog_line(entry):
    lines = [line[2:].strip() for line in _unreleased_lines("Changed") + _unreleased_lines("Added")
             if line.startswith("- ")]
    assert entry["changelog"] in lines, entry["changelog"]  # the whole line, word for word


def test_the_changelog_reader_finds_both_sections():
    """The document test above reads something (it would pass on any entry if the reader found no line)"""
    assert _unreleased_lines("Added") and _unreleased_lines("Changed")


def test_an_entry_of_one_environment_is_read_in_that_environment_alone(monkeypatch):
    """An output that changes in one environment alone (class-methods-check: rules check's line without the extra) is
    announced for that table: the suite reads the entry there and ignores it in the other, so it is exact in both"""
    from conformance import base_outputs
    entry = {"id": "own-only", "outputs": ["a|*"], "environment": "own", "changelog": "c"}
    monkeypatch.setattr(base_outputs, "environment", lambda: "own")
    assert announced.matching("a|b", [entry]) == [entry]
    assert announced.too_wide({"a|b": "1"}, {"a|b": "2"}, [entry]) == []
    monkeypatch.setattr(base_outputs, "environment", lambda: "tree-sitter")
    assert announced.matching("a|b", [entry]) == []
    assert announced.too_wide({"a|b": "1"}, {"a|b": "1"}, [entry]) == []
    assert announced.matching("py3.12/x/rules.out", [{**entry, "harness_outputs": ["*/rules.out"]}], announced.HARNESS)


def test_every_test_that_reads_an_entry_by_name_goes_through_the_helper():
    """merge-to-main.sh empties announced.json at every merge, so a test that holds an entry's precision on its
    stream's branch finds no entry on main: it must skip with the reason, through announced.entry_or_skip (one road),
    not look the entry up by its id itself (twice red on main after a merge: size-words-2 and class-methods-check)"""
    import re
    from pathlib import Path
    by_name = re.compile(r"""\[\s*["']id["']\s*\]\s*(?:==|\.startswith\()""")
    found = [path.name for path in sorted(Path(__file__).resolve().parent.glob("test_*.py"))
             if "conformance.announced import" in (text := path.read_text(encoding="utf-8"))
             and "load" in text and by_name.search(text)]
    assert found == []


def test_the_helper_gives_the_entry_where_it_is_and_skips_where_the_merge_consumed_it(tmp_path):
    import json
    path = tmp_path / "announced.json"
    entry = {"id": "here", "outputs": ["a|*"], "changelog": "c"}
    path.write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
    assert announced.entry_or_skip("here", path) == entry
    with pytest.raises(pytest.skip.Exception, match="the entry gone is not in announced.json: it was consumed"):
        announced.entry_or_skip("gone", path)
