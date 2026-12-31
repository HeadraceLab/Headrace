"""The leftovers of stream init-paths, the first group of stream scope-empty (the classification of init-paths'
identity, "Doubtful" 5 and 6): under an overrides entry that sets severity info (the test-files entry init writes)
every size finding names the entry, also one at info before the entry (the design's oracle point 3; G8); and the
clause of a proposal about the function length the environment did not measure is true (G9)."""
import json

import pytest

from conformance.entry_calls import cli

SUFFIX = "; set by overrides 'tests/**'"


def _project(root, severity="info", extra=""):
    (root / "tests").mkdir(parents=True)
    (root / ".headrace").mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    body = ["def test_outer():", "    def inner():", "        return 1"] + [f"    x{i} = {i}" for i in range(80)]  # past Python's range (A)
    (root / "tests" / "test_big.py").write_text("\n".join(body + ["    assert inner() == 1", ""]), encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(
        f"{extra}overrides:\n  - pattern: \"tests/**\"\n    reason: test files\n    severity: {severity}\n",
        encoding="utf-8")
    return root


def _size(root):
    answer = json.loads(cli(root, "check", "tests/test_big.py", "--format", "json")[1])
    return [(v["severity"], v["message"]) for v in answer["violations"] if v["type"] == "size"]


def test_every_size_finding_under_a_test_files_entry_names_it(tmp_path):
    found = _size(_project(tmp_path / "p"))
    assert len(found) == 2 and any(message.startswith("container function") for _, message in found), found
    assert all(severity == "info" and message.endswith(SUFFIX) for severity, message in found), found


def test_a_soft_threshold_finding_under_the_entry_names_it(tmp_path):
    root = _project(tmp_path / "p", extra="size:\n  warn_function_lines: 20\n  max_function_lines: 100\n")
    found = _size(root)
    assert found and all(message.endswith(SUFFIX) for _, message in found), found


@pytest.mark.parametrize("severity", ["warning", "error"])
def test_an_entry_that_does_not_set_info_leaves_the_container_finding_unnamed(tmp_path, severity):
    """The container finding stays at info under such an entry: the entry did not set its level"""
    found = _size(_project(tmp_path / "p", severity=severity))
    container = [message for _, message in found if message.startswith("container function")]
    assert container and not container[0].endswith(SUFFIX), found


# ---------- G9: the clause on the function length not measured ----------

class _Result:
    def __init__(self, notes):
        self.violations, self.skipped_checks = [], notes


NOT_INSTALLED = ("function length for Swift (install the tree-sitter extra: '/path/to/headrace[tree-sitter]' with pip "
                 "install, pipx install --force or uv tool install)")
UNREADABLE = "function length for Swift (tree-sitter could not read 2 functions of this file)"


def _sentence(notes_per_file, monkeypatch, here):
    """here: what core_analysis_mode.function_length_unmeasured_here answers in the environment the notes come from
    (the environment decides whether nothing was measured, never a note's text: engine-matrix, the lead's ruling of
    2026-12-02 evening)"""
    from headrace import core_analysis_mode
    from headrace.config_proposals import TEST_FILES, Proposal, _counted, proposal_sentence
    monkeypatch.setattr(core_analysis_mode, "function_length_unmeasured_here", lambda language, path, parser=None: here)
    results = {f"t{index}.swift": _Result(notes) for index, notes in enumerate(notes_per_file)}
    _, _, unmeasured, partly = _counted(results, list(results), True)
    return proposal_sentence(Proposal(TEST_FILES, "overrides", [{"pattern": "Tests/**"}], 1, 3, 0, 2, [], unmeasured,
                                      False, partly))


def test_nothing_measured_for_a_language_keeps_the_clause(monkeypatch):
    sentence = _sentence([[NOT_INSTALLED], [NOT_INSTALLED]], monkeypatch, "not_installed")
    assert ", counted without function length for Swift (Tests/**)" in sentence


def test_some_functions_not_measured_say_so(monkeypatch):
    text = _sentence([[UNREADABLE], []], monkeypatch, None)
    assert "counted without function length for Swift" not in text, text
    assert ", counted without the Swift functions whose length could not be measured (Tests/**)" in text, text


def test_a_container_finding_above_info_by_its_own_key_is_not_named(tmp_path):
    """size.container_severity sets that finding's level, not the entry"""
    found = _size(_project(tmp_path / "p", extra="size:\n  container_severity: warning\n"))
    container = [(severity, message) for severity, message in found if message.startswith("container function")]
    assert container == [("warning", container[0][1])] and not container[0][1].endswith(SUFFIX), found
