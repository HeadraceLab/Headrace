"""The budget of a second opinion counts per call (the designer's answer Q4 of 2026-11-30, B extended): per MCP tool
call, per command-line invocation (one process and one call, unchanged), and per call of a public method of the
Python API. A call made inside another belongs to the outer one. The breaker and the limit per file are unchanged.

Every provider here is the tests' own stand-in, bounded by itself (it sleeps at most 30 seconds); the budget of the
tests is set low by the variable, and each run sleeps 0.3 seconds, so that one run uses up a budget of 0.2."""
import json

import pytest
import yaml

from _second_opinion_provider import NOTHING, Provider, consent, consenting, end
from conformance.entry_calls import _request, cli
from headrace import EnforcementLayer, Headrace, safe_write_file
from headrace import core_second_opinion_host as host

FINE = "def fine_value():\n    return 1\n"
GOOD = "def good_value():\n    return 2\n"
SOURCES = {f"src/f{n}.py": f"def value_{n}():\n    return {n}\n" for n in range(3)}
SENTENCE = ("the command has run for more than 0.2 seconds in this call; raise HEADRACE_SECOND_OPINION_BUDGET or narrow "
            "the call")


@pytest.fixture
def provider(tmp_path, monkeypatch):
    made = Provider(tmp_path / "provider")
    made.behave(kind="sleep", seconds=0.3, answer=NOTHING)
    monkeypatch.setenv(host.BUDGET_ENV, "0.2")
    yield made
    for start in made.starts:
        end(start.get("pid"))


def _project(root, provider, **opinion):
    (root / ".headrace").mkdir(parents=True, exist_ok=True)
    rules = {"second_opinion": {"command": provider.command, "name": "reviewer", **opinion}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, text in {"src/fine.py": FINE, **SOURCES}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _call(root, guard, name, arguments):
    response = _request(root, "tools/call", {"name": name, "arguments": arguments}, guard)
    return json.loads(response["result"]["content"][0]["text"])


def _reasons(entries):
    return [(entry["second_opinion"]["state"], entry["second_opinion"].get("reason")) for entry in entries]


# ---------- the MCP server: per tool call ----------

def test_each_tool_call_starts_with_the_whole_budget(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    guard = Headrace(str(root))  # one server, one guard: the calls of a day
    answers = [_call(root, guard, "check_file", {"file_path": rel}) for rel in sorted(SOURCES)]
    assert [answer["second_opinion"]["state"] for answer in answers] == ["answered"] * 3
    assert len(provider.starts) == 3


def test_within_one_tool_call_the_budget_is_one_total(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    answer = _call(root, Headrace(str(root)), "check_project", {"path": "src", "detail": "full"})
    reasons = _reasons(answer["files"])
    assert reasons[0] == ("answered", None) and set(reasons[1:]) == {("not_checked", "over_budget")}, reasons
    assert len(provider.starts) == 1


def test_a_write_after_a_call_that_spent_the_budget_is_asked_again(tmp_path, provider, monkeypatch):
    """The reviewer's server of a day: a required project no longer blocks every write once a call spent the budget"""
    root = _project(tmp_path / "p", provider, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    guard = Headrace(str(root))
    _call(root, guard, "check_project", {"path": "src", "detail": "full"})
    written = _call(root, guard, "safe_write", {"file_path": "src/new.py", "content": GOOD})
    assert written["action"] == "written" and written["check"]["second_opinion"]["state"] == "answered", written


# ---------- the command line: per invocation, unchanged ----------

def test_one_invocation_is_one_call_and_the_next_starts_again(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    for again in range(2):  # two invocations in one process (in real use, two processes)
        for rel, text in SOURCES.items():  # new content: no answer remembered from the first invocation
            (root / rel).write_text(text + "#" * again + "\n", encoding="utf-8")
        answer = json.loads(cli(root, "check", "src", "--format", "json")[1])
        reasons = _reasons(answer["files"])
        assert reasons[0] == ("answered", None) and set(reasons[1:]) == {("not_checked", "over_budget")}, reasons


def test_the_reason_says_raise_the_budget_or_narrow_the_call(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider, required=True)
    monkeypatch.setenv(host.ENV, consent(root))
    answer = json.loads(cli(root, "check", "src", "--format", "json")[1])
    found = [v for v in answer["violations"] if v["type"] == "second_opinion"]
    assert found and all(v["message"].endswith(SENTENCE) for v in found), found
    advice = found[0]["suggestion"]
    assert host.BUDGET_ENV in advice and "narrow" in advice and "started again" not in advice, advice
    assert f"second opinion of 'reviewer' ({SENTENCE})" in cli(root, "check", "src")[1]


# ---------- the Python API: per call of a public method ----------

def _api_calls(root):
    guard = consenting(root)
    layer = EnforcementLayer(str(root), guard=guard)
    return {
        "check_file": lambda rel: guard.check_file(rel).second_opinion,
        "check_file_incremental": lambda rel: guard.check_file_incremental(rel).second_opinion,
        "check_new_code": lambda rel: guard.check_new_code(rel, FINE + "\n").second_opinion,
        "auto_check": lambda rel: guard.auto_check(rel, FINE + "\n\n").second_opinion,
        "check_bytes": lambda rel: guard.check_bytes(rel, (FINE + "#\n").encode()).second_opinion,
        "check_before_write": lambda rel: layer.check_before_write(rel, GOOD).second_opinion,
        "check_after_write": lambda rel: layer.check_after_write(rel).second_opinion,
        "safe_write": lambda rel: layer.safe_write(rel, GOOD)["check"]["second_opinion"],
    }


@pytest.mark.parametrize("method", ["check_file", "check_file_incremental", "check_new_code", "auto_check",
                                    "check_bytes", "check_before_write", "check_after_write", "safe_write"])
def test_each_call_of_a_public_method_starts_with_the_whole_budget(tmp_path, provider, method):
    root = _project(tmp_path / "p", provider)
    call = _api_calls(root)[method]
    fields = [call(rel) for rel in sorted(SOURCES)]
    assert [field["state"] for field in fields] == ["answered"] * 3, fields


def test_safe_write_file_is_one_call_per_write(tmp_path, provider, monkeypatch):
    root = _project(tmp_path / "p", provider)
    monkeypatch.setenv(host.ENV, consent(root))
    for n in range(2):
        answer = safe_write_file(f"src/new{n}.py", GOOD, str(root))
        assert answer["check"]["second_opinion"]["state"] == "answered", answer


def test_a_call_inside_another_belongs_to_the_outer_one(tmp_path, provider):
    guard = consenting(_project(tmp_path / "p", provider))
    with host.call():
        fields = [guard.check_file(rel).second_opinion for rel in sorted(SOURCES)]
    assert [field.get("reason") for field in fields] == [None, "over_budget", "over_budget"]
    assert guard.check_file("src/fine.py").second_opinion["state"] == "answered"  # the next call starts again


def test_nothing_is_spent_outside_a_call(tmp_path, provider):
    guard = consenting(_project(tmp_path / "p", provider))
    guard.check_file("src/fine.py")
    assert host.spent_seconds() == 0.0 and not host.over_budget()


# ---------- the breaker and the limit per file are unchanged ----------

def test_the_breaker_still_counts_across_calls(tmp_path, provider, monkeypatch):
    monkeypatch.setenv(host.TIMEOUT_ENV, "0.1")
    monkeypatch.setenv(host.BUDGET_ENV, "600")
    guard = consenting(_project(tmp_path / "p", provider))
    reasons = [guard.check_file(rel).second_opinion["reason"] for rel in [*sorted(SOURCES), "src/fine.py"]]
    assert reasons == ["timed_out"] * host.MAX_FAILURES + ["disabled"]


@pytest.mark.parametrize("method", ["check_file", "check_file_incremental", "check_new_code", "auto_check",
                                    "check_bytes", "check_before_write", "check_after_write", "safe_write"])
def test_each_public_method_asks_inside_a_call_of_its_own(tmp_path, provider, monkeypatch, method):
    """One file asks once, so a budget is reached only by several askings; that each method is a call is seen here"""
    from headrace.core_second_opinion import SecondOpinion
    seen = []
    real = SecondOpinion._run

    def run(self, *args):
        seen.append(host._CALL.get())
        return real(self, *args)
    monkeypatch.setattr(SecondOpinion, "_run", run)
    root = _project(tmp_path / "p", provider)
    _api_calls(root)[method]("src/f0.py")
    assert len(seen) == 1 and seen[0] is not None, seen
    assert host._CALL.get() is None  # and the call ends with the method


def test_a_call_that_raises_ends_and_the_next_starts_with_the_whole_budget(tmp_path, provider):
    guard = consenting(_project(tmp_path / "p", provider))
    with pytest.raises(RuntimeError):
        with host.call():
            guard.check_file("src/f0.py")
            assert host.spent_seconds() > 0
            raise RuntimeError("the call fails")
    assert host._CALL.get() is None and host.spent_seconds() == 0.0
    with host.call():
        assert guard.check_file("src/f1.py").second_opinion["state"] == "answered"


def test_calls_in_two_threads_keep_their_own_budgets(tmp_path, provider):
    """Thread a opens its call, thread b spends a whole budget in its own call meanwhile, then a asks: answered"""
    import threading
    guard = consenting(_project(tmp_path / "p", provider))
    seen, opened, spent = {}, threading.Event(), threading.Event()

    def first():
        with host.call():
            opened.set()
            spent.wait(timeout=30)
            seen["a"] = guard.check_file("src/f0.py").second_opinion["state"]

    def second():
        opened.wait(timeout=30)
        with host.call():
            seen["b"] = guard.check_file("src/f1.py").second_opinion["state"]
        spent.set()
    threads = [threading.Thread(target=first), threading.Thread(target=second)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert seen == {"a": "answered", "b": "answered"}, seen
