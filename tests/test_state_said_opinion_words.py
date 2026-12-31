"""A state that has a word is said in every output (queue GS-1, cells G-1, G-2 and G-3 of the state grid), held here
directly beside the grid's cells:

- G-1: `check <file> --format markdown` that refuses a file no check ran for at threshold 0 says "the file was not
  checked", as the text output does;
- G-2: check_project's summary lists a file a required second opinion refuses with the opinion's words;
- G-3 (the lead's ruling of 2026-12-02): the behaviour stands, the sentence changes: the instructions say that a
  required opinion blocks every write of a file the checks run for, and safe_write's answer for a file no check runs
  for says that the opinion was not asked and why."""
import json

from conformance.entry_calls import cli, instructions, tool
from conformance.states import build_state
from headrace.core_not_checked import NOT_CHECKED_SAID


def test_g1_markdown_says_the_file_was_not_checked(tmp_path):
    root = build_state(tmp_path / "t", "threshold-0")
    code, out = cli(root, "check", "src/legacy.py", "--format", "markdown")[:2]
    assert NOT_CHECKED_SAID.lstrip("; ") in out, out


def test_g2_the_summary_gives_the_opinion_s_words(tmp_path):
    root = build_state(tmp_path / "o", "opinion")
    answer = tool(root, "check_project", {})
    listed = {entry["file"]: entry for entry in answer["files"]}
    assert "src/case.py" in listed, answer
    assert "is required and was not given" in json.dumps(listed["src/case.py"]), listed["src/case.py"]


def test_g3_the_instructions_say_which_writes_a_required_opinion_blocks(tmp_path):
    text = instructions(build_state(tmp_path / "o", "opinion"))
    assert "no file the opinion is asked for passes, so safe_write blocks every write of such a file" in text, text
    assert "no file passes, so safe_write blocks every write." not in text


def test_g3_safe_write_says_the_opinion_was_not_asked_and_why(tmp_path):
    root = build_state(tmp_path / "e", "exempt+opinion")
    answer = tool(root, "safe_write", {"file_path": "src/legacy.py", "content": (root / "src/legacy.py").read_text()})
    assert answer["action"] == "written", answer
    assert answer["message"] == ("file written: src/legacy.py; the second opinion of 'reviewer' was not asked: "
                                 "exempt from checks (kept as it is)"), answer["message"]


def test_g3_safe_write_of_a_checked_file_says_nothing_of_an_opinion_not_asked(tmp_path):
    root = build_state(tmp_path / "r", "rules")
    answer = tool(root, "safe_write", {"file_path": "src/fine.py", "content": (root / "src/fine.py").read_text()})
    assert answer["message"] == "file written: src/fine.py", answer


# ---------- M4 of the review of mcp-13: the files the opinion is asked for ----------

ASKED_FOR = "no file the opinion is asked for passes, so safe_write blocks every write of such a file"


def test_m4_the_sentence_names_the_files_the_opinion_is_asked_for(tmp_path):
    """A required opinion blocks the writes of the files it is asked for (the review of mcp-13, M4): not of every file
    the checks run for, since an exemption of the check second_opinion leaves the checks running"""
    text = instructions(build_state(tmp_path / "o", "opinion"))
    assert ASKED_FOR in text and "the checks run for" not in text, text


def test_m4_a_per_check_exemption_of_the_opinion_is_true_to_the_sentence(tmp_path):
    """The review's reproduction: opinion plus an exemption of src/fine.py from the check second_opinion: the checks run
    for it and safe_write writes it, saying the opinion was not asked; the sentence makes no claim that is untrue"""
    import yaml
    root = build_state(tmp_path / "x", "opinion")
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["exemptions"] = [{"pattern": "src/fine.py", "reason": "r", "checks": ["second_opinion"]}]
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    text = instructions(root)
    assert ASKED_FOR in text and "no file the checks run for passes" not in text, text
    checked = tool(root, "check_file", {"file_path": "src/fine.py"})
    assert checked["risk_level"] != "not_checked" and checked["second_opinion"]["state"] == "not_asked", checked
    answer = tool(root, "safe_write", {"file_path": "src/fine.py", "content": (root / "src/fine.py").read_text()})
    assert answer["action"] == "written" and "an exemption exempts the file from the check second_opinion" in \
        answer["message"], answer


def test_m4_the_files_form_names_second_opinion_files(tmp_path):
    """With second_opinion.files set, the sentence says the files are of that key (the review's mutant R3, L2)"""
    import yaml
    root = build_state(tmp_path / "f", "opinion")
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["second_opinion"]["files"] = ["src/**"]
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    text = instructions(root)
    assert "no file of second_opinion.files the opinion is asked for passes, so safe_write blocks every write of such " \
           "a file" in text, text


# ---------- L2 of the review of mcp-13: the reviewer's surviving mutants R4 and R5 ----------

def test_l2_safe_write_outside_second_opinion_files_says_that_reason(tmp_path):
    """R4: a file outside second_opinion.files is written, and the answer gives that reason, not an exemption's"""
    import yaml
    root = build_state(tmp_path / "f", "opinion")
    rules = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    rules["second_opinion"]["files"] = ["src/case.py"]
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    answer = tool(root, "safe_write", {"file_path": "src/fine.py", "content": (root / "src/fine.py").read_text()})
    assert answer["action"] == "written" and answer["message"] == (
        "file written: src/fine.py; the second opinion of 'reviewer' was not asked: the file is outside "
        "second_opinion.files"), answer


def test_l2_markdown_reason_keeps_the_rule_s_own_words(tmp_path):
    """R5: the Markdown reason of a file no check ran for that a rule at threshold 0 refuses gives the rule's reason
    and then the state's word, not the word alone"""
    root = build_state(tmp_path / "t", "threshold-0")
    out = cli(root, "check", "src/legacy.py", "--format", "markdown")[1]
    assert "**Reason**: risk score reached threshold 0; the file was not checked" in out.splitlines(), out
