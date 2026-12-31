"""The public documents are consistent: what they say matches what the scripts do, and they are self-contained."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DOCS = [ROOT / "README.md", ROOT / "CONFIG.md", *sorted((ROOT / "docs").glob("*.md"))]
SCRIPT = ROOT / "scripts" / "test-matrix.sh"
TESTING = ROOT / "docs" / "TESTING.md"
VARIABLE = "HEADRACE_TEST_PARSE_ISOLATION"
# "does not pass this variable" / "the variable is not passed", within one sentence
NOT_PASSED = re.compile(r"\bnot pass(?:ed)?\b[^.;\n]*\bvariable\b|\bvariable\b[^.;\n]*\bnot passed\b")


def script_passes_variable_into_container(script):
    """Whether the matrix script passes HEADRACE_TEST_PARSE_ISOLATION into the containers with -e."""
    return bool(re.search(r"-e\s+\"?" + VARIABLE + "=", script))


def check_testing_md_parse_isolation(script, testing):
    """What TESTING.md says about the parse isolation level must agree with the matrix script; raises
    AssertionError when it does not.

    If the script passes the variable into the containers, one sentence must state that both the local
    environments and the --linux containers inherit it, and the document must not say that the variable is
    not passed or that the containers run at the default level; if the script does not pass it, the document
    must not claim that the containers inherit it.
    """
    sentences = re.split(r"(?<=[.;])\s+|\n", testing)
    inherits = [s for s in sentences if VARIABLE in s and "--linux" in s and "container" in s and "inherit" in s]
    if script_passes_variable_into_container(script):
        assert inherits, (f"the matrix script passes {VARIABLE} into the containers, but TESTING.md has no sentence "
                          "stating that both the local environments and the --linux containers inherit it")
        assert not NOT_PASSED.search(testing), \
            "the matrix script passes the level into the containers; TESTING.md should not say it is not passed"
        for sentence in sentences:
            assert not ("container" in sentence and "default level" in sentence), \
                f"should not say the containers run at the default level: {sentence}"
    else:
        assert not inherits, (f"the matrix script does not pass {VARIABLE} into the containers; "
                              f"TESTING.md should not claim the containers inherit it: {inherits[0]}")


def test_testing_md_agrees_with_matrix_script_on_parse_isolation():
    """The real script and TESTING.md agree (if the script passes the variable, the document says both inherit it;
    if not, the document does not claim they do)."""
    script = SCRIPT.read_text(encoding="utf-8")
    check_testing_md_parse_isolation(script, TESTING.read_text(encoding="utf-8"))


def _without_container_passthrough(script):
    lines = [line for line in script.splitlines() if not re.search(r"-e\s+\"?" + VARIABLE + "=", line)]
    assert len(lines) < len(script.splitlines()), "no -e line passing the variable found in the script; the mutation had no effect"
    return "\n".join(lines)


def test_inherit_claim_fails_when_script_stops_passing_variable():
    """Mutation check: once -e HEADRACE_TEST_PARSE_ISOLATION is removed from the script, the document's claim that
    the containers inherit it no longer holds."""
    script = _without_container_passthrough(SCRIPT.read_text(encoding="utf-8"))
    assert not script_passes_variable_into_container(script)
    with pytest.raises(AssertionError, match="should not claim the containers inherit it"):
        check_testing_md_parse_isolation(script, TESTING.read_text(encoding="utf-8"))


def test_docs_without_inherit_sentence_fail_when_script_passes_variable():
    """Mutation check: while the script passes the variable, dropping the "both inherit it" sentence from the
    document is caught."""
    script = SCRIPT.read_text(encoding="utf-8")
    testing = "\n".join(line for line in TESTING.read_text(encoding="utf-8").splitlines() if "inherit" not in line or VARIABLE not in line)
    with pytest.raises(AssertionError, match="has no sentence"):
        check_testing_md_parse_isolation(script, testing)


@pytest.mark.parametrize("claim, expected", [
    ("The containers outside macOS do not pass this variable.", "should not say it is not passed"),
    ("The --linux containers run at the default level.", "should not say the containers run at the default level"),
], ids=["not-passed", "default-level"])
def test_contradicting_sentences_fail_when_script_passes_variable(claim, expected):
    """Mutation check: while the script passes the variable, a sentence saying it is not passed, or that the
    containers run at the default level, is caught."""
    script = SCRIPT.read_text(encoding="utf-8")
    with pytest.raises(AssertionError, match=expected):
        check_testing_md_parse_isolation(script, TESTING.read_text(encoding="utf-8") + "\n" + claim + "\n")


def test_consistent_pair_without_passthrough_is_accepted():
    """When the script does not pass the variable, a document that makes no inheritance claim is consistent
    (the reverse consistent case must not be flagged)."""
    script = _without_container_passthrough(SCRIPT.read_text(encoding="utf-8"))
    testing = "\n".join(line for line in TESTING.read_text(encoding="utf-8").splitlines() if "inherit" not in line or VARIABLE not in line)
    check_testing_md_parse_isolation(script, testing)


def test_public_docs_are_self_contained():
    """The public documents do not refer to internal local directories."""
    for doc in PUBLIC_DOCS:
        text = doc.read_text(encoding="utf-8")
        assert "claude-work" not in text, f"{doc.relative_to(ROOT)} refers to an internal local directory"
