"""The second opinion at the write gate (design section 4, test 7 of its section 9): the location is judged first; the
pre-write check asks once; a block writes nothing; the recheck of a written file carries the pre-write outcome, so
one safe_write starts the provider at most once; a forced write of the API asks at the recheck; past the time limit
the write goes ahead and says twice that the opinion was not checked, or is blocked with required; while the breaker
holds, a required project blocks every write at once; enforcement.enabled: false turns the blocks into warnings."""
import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consent, end, gone, without_ran
from _timing import fastest_and_result
from conformance.entry_calls import tool
from headrace import Headrace
from headrace import core_second_opinion_host as host
from headrace.enforcement import EnforcementLayer

NEW = "def new_value():\n    return 5\n"
ERROR = {"severity": "error", "message": "the refund path skips the audit log", "line": 1}
REMARK = {"severity": "warning", "message": "the stand-in has a remark", "line": 1}
DECIDES = "; the second opinion of 'reviewer' decides: without its findings this file passes"


@pytest.fixture
def provider(tmp_path):
    made = Provider(tmp_path / "provider")
    yield made
    for start in made.starts:
        end(start.get("pid"))


def _project(root, provider, enforcement=None, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion},
             **({"enforcement": enforcement} if enforcement else {})}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "fine.py").write_text("def fine_value():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def root(tmp_path, provider, monkeypatch):
    made = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(made))
    return made


def _layer(root):
    return EnforcementLayer(str(root), guard=Headrace(str(root)))


def _write(root, rel="src/new.py", content=NEW):
    return tool(root, "safe_write", {"file_path": rel, "content": content})


# ---------- 4.2: the order ----------

@pytest.mark.parametrize("rel", ["../outside.py", ".hidden/x.py", "src/notes.cfg", ".headrace/rules.yaml", "src"])
def test_the_location_is_judged_first_and_a_refused_write_asks_nothing(rel, root, provider):
    answer = _write(root, rel)
    assert answer["success"] is False and answer["action"] in ("rejected", "failed")
    assert provider.starts == []


def test_content_that_cannot_be_encoded_is_refused_before_any_check(root, provider):
    answer = _layer(root).safe_write("src/new.py", "x = '\ud800'\n")
    assert answer["action"] == "failed" and provider.starts == []


def test_one_safe_write_starts_the_provider_once_and_the_recheck_carries_the_answer(root, provider):
    provider.findings(REMARK)
    answer = _write(root)
    assert answer["action"] == "written" and (root / "src" / "new.py").read_text(encoding="utf-8") == NEW
    assert [start["request"] for start in provider.starts] == [{"format": 1, "file": "src/new.py", "content": NEW}]
    check = answer["check"]  # the recheck of the written file, with the pre-write outcome of the opinion
    assert without_ran(check["second_opinion"]) == {"source": "reviewer", "state": "answered", "findings": 1, "decides": False}
    assert [v["message"] for v in check["violations"] if v["type"] == "second_opinion"] == [REMARK["message"]]


def test_the_api_s_safe_write_starts_the_provider_once_too(root, provider):
    answer = _layer(root).safe_write("src/new.py", NEW)
    assert answer["action"] == "written" and len(provider.starts) == 1


def test_the_recheck_carries_a_failure_too(root, provider):
    """The content is the same: a failure of the pre-write asking is not asked about again by the same write"""
    provider.behave(answer="no json")
    answer = _write(root)
    assert answer["action"] == "written" and len(provider.starts) == 1
    assert without_ran(answer["check"]["second_opinion"]) == {"source": "reviewer", "state": "not_checked", "reason": "no_json",
                                                 "findings": 0, "decides": False}
    note = "second opinion of 'reviewer' (the command printed no JSON)"
    assert note in answer["check"]["skipped_checks"] and note in answer["skipped_checks"]


def test_the_next_write_of_a_failed_content_asks_again(root, provider):
    provider.behave(answer="no json")
    _write(root)
    _write(root)
    assert len(provider.starts) == 2  # a failure is not remembered beyond the write that met it


def test_a_block_writes_nothing(root, provider):
    provider.findings(ERROR)
    answer = _write(root)
    assert answer["action"] == "blocked" and answer["success"] is False
    assert not (root / "src" / "new.py").exists() and len(provider.starts) == 1
    assert answer["message"] == (f"check does not pass (error-level violations exist): risk {answer['risk_score']}"
                                 f"/100{DECIDES}")
    assert without_ran(answer["check"]["second_opinion"]) == {"source": "reviewer", "state": "answered", "findings": 1,
                                                 "decides": True}


def test_a_block_leaves_an_existing_file_as_it_was(root, provider):
    provider.findings(ERROR)
    before = (root / "src" / "fine.py").read_text(encoding="utf-8")
    assert _write(root, "src/fine.py", NEW)["action"] == "blocked"
    assert (root / "src" / "fine.py").read_text(encoding="utf-8") == before


def test_a_forced_write_of_the_api_asks_at_the_recheck(root, provider):
    """A forced write has no pre-write check: the recheck is the one asking, and it never blocks"""
    provider.findings(ERROR)
    answer = _layer(root).safe_write("src/new.py", NEW, force=True)
    assert answer["action"] == "written" and (root / "src" / "new.py").read_text(encoding="utf-8") == NEW
    assert [start["request"]["content"] for start in provider.starts] == [NEW]
    assert answer["check"]["second_opinion"]["state"] == "answered"
    assert "post-write recheck warning" in answer["post_check"] and answer["post_check"].count("decides") == 1


def test_a_forced_write_carries_nothing_of_an_earlier_write_of_the_file(root, provider):
    """The carried outcome is the same write's pre-write check's: a forced write has none, so its recheck asks about
    the new content, whatever an earlier write of the path was told"""
    layer = _layer(root)
    provider.behave(answer=NOTHING)
    assert layer.safe_write("src/new.py", NEW)["action"] == "written" and len(provider.starts) == 1
    provider.findings(ERROR)
    other = "def other_value():\n    return 6\n"
    answer = layer.safe_write("src/new.py", other, force=True)
    assert [start["request"]["content"] for start in provider.starts] == [NEW, other]
    assert without_ran(answer["check"]["second_opinion"]) == {"source": "reviewer", "state": "answered", "findings": 1,
                                                 "decides": True}


def test_the_recheck_never_blocks(root, provider):
    provider.findings(ERROR)
    (root / "src" / "new.py").write_text(NEW, encoding="utf-8")
    result = _layer(root).check_after_write("src/new.py")
    assert result.passed is True and result.action_taken == "warned"
    assert result.second_opinion["decides"] is True and DECIDES in result.message


# ---------- 4.3 and 4.4: a slow provider ----------

@pytest.fixture
def slow(root, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.4")
    provider.behave(kind="sleep", seconds=30)
    return root


def test_past_the_time_limit_the_write_goes_ahead_and_says_twice_that_the_opinion_was_not_checked(slow, provider):
    seconds, answer = fastest_and_result(_write, slow, runs=1)
    assert answer["action"] == "written" and (slow / "src" / "new.py").read_text(encoding="utf-8") == NEW
    note = "second opinion of 'reviewer' (the command did not finish in 0.4 seconds)"
    assert note in answer["check"]["skipped_checks"]
    assert without_ran(answer["check"]["second_opinion"]) == {"source": "reviewer", "state": "not_checked", "reason": "timed_out",
                                                 "ended": "tree", "findings": 0, "decides": False}  # ended: windows-tree
    assert len(provider.starts) == 1 and gone(provider.starts[0]["pid"])  # the write waited once, not twice
    assert seconds < 15


def test_no_word_of_a_write_past_the_time_limit_says_that_the_opinion_passed(slow):
    answer = _write(slow)
    words = " ".join(str(value) for value in (answer["message"], answer["post_check"], answer["check"]["message"],
                                               answer["check"]["summary"]))
    assert "second opinion" not in words and "reviewer" not in words  # the verdict's words are the built-in engine's


def test_with_required_a_write_past_the_time_limit_is_blocked_and_may_be_made_again(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.4")
    provider.behave(kind="sleep", seconds=30)
    answer = _write(root)
    assert answer["action"] == "blocked" and not (root / "src" / "new.py").exists()
    found = [v for v in answer["violations"] if v["type"] == "second_opinion"]
    assert [v["message"] for v in found] == ["the second opinion of 'reviewer' is required and was not given: the "
                                             "command did not finish in 0.4 seconds"]  # the message names the limit
    assert "the check may be made again" in found[0]["suggestion"]
    provider.behave(answer=NOTHING)  # and the call made again, with a provider that answers, writes
    assert _write(root)["action"] == "written"


def test_after_three_writes_at_a_limit_no_write_waits(slow, provider):
    """4.3: the breaker; without required the writes go ahead on the built-in verdict"""
    for n in range(3):
        assert _write(slow, f"src/new{n}.py", f"def new_value_{n}():\n    return {n}\n")["action"] == "written"
    assert len(provider.starts) == 3
    seconds, answer = fastest_and_result(_write, slow, "src/new3.py", "def new_value_3():\n    return 3\n", runs=1)
    assert answer["action"] == "written" and len(provider.starts) == 3
    assert answer["check"]["second_opinion"]["reason"] == "disabled" and seconds < 0.4 + 5


def test_while_the_breaker_holds_a_required_project_blocks_every_write_at_once(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.4")
    provider.behave(kind="sleep", seconds=30)
    for n in range(3):
        assert _write(root, f"src/new{n}.py", f"def new_value_{n}():\n    return {n}\n")["action"] == "blocked"
    answer = _write(root, "src/new3.py", "def new_value_3():\n    return 3\n")
    assert answer["action"] == "blocked" and len(provider.starts) == 3  # at once: no process, no waiting
    found = [v for v in answer["violations"] if v["type"] == "second_opinion"]
    assert "failed at a limit 3 times in a row; it is tried again in" in found[0]["message"]
    assert "a person must act" in found[0]["suggestion"]  # the message tells the agent so
    assert not list((root / "src").glob("new*.py"))


# ---------- 4.5: enforcement.enabled: false ----------

def test_with_the_enforcement_layer_off_the_blocks_are_warnings(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider, enforcement={"enabled": False})
    monkeypatch.setenv(host.ENV, consent(root))
    provider.findings(ERROR)
    answer = _write(root)
    assert answer["action"] == "written" and (root / "src" / "new.py").read_text(encoding="utf-8") == NEW
    assert answer["pre_check"].startswith("enforcement layer disabled (enforcement.enabled is false), not blocking: ")
    assert answer["pre_check"].endswith(DECIDES) and len(provider.starts) == 1


def test_with_the_enforcement_layer_off_a_required_absence_is_a_warning_too(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider, enforcement={"enabled": False}, required=True)  # nothing enabled
    answer = _write(root)
    assert answer["action"] == "written" and "not blocking" in answer["pre_check"] and provider.starts == []
    assert "second_opinion" in [v["type"] for v in answer["check"]["violations"]]  # the finding stays in the result


# ---------- 4.1: the content given, at every tool of the gate ----------

@pytest.mark.parametrize("name, key", [("pre_flight_check", "code"), ("check_new_code", "code"),
                                       ("enforcement_check", "content")])
def test_the_tools_of_the_gate_ask_about_the_content_they_were_given(name, key, root, provider):
    tool(root, name, {"file_path": "src/fine.py", key: NEW})
    assert [start["request"] for start in provider.starts] == [{"format": 1, "file": "src/fine.py", "content": NEW}]


def test_pre_flight_check_followed_by_safe_write_of_the_same_content_asks_once(root, provider):
    """D3.5: the answer is remembered for the content"""
    tool(root, "pre_flight_check", {"file_path": "src/new.py", "code": NEW})
    assert _write(root)["action"] == "written" and len(provider.starts) == 1
