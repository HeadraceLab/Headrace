"""Over the budget as a state (queue BG-1, the rest of SO-G, the lead's ruling of 2026-12-04;
conformance/state_opinions.OVER_BUDGET_STATE).

The second opinion's budget is one of seconds per call. A directory entry point asks once per file in one call, so
the files after the budget is spent are not asked. Each directory entry point runs on a fresh host
(core_second_opinion_host.reset): the host remembers answers, and without a reset each run would leave other files
over the budget. Per entry point:
- the state is reached (some file is over the budget);
- the number over the budget is the total less the files asked before it ran out (the stand-in's own record of
  its starts);
- every file of the directory says either its answer or the over-budget word, never nothing. The files owed the word
  come from the directory answer itself: the JSON's files[].second_opinion, and for a text the files named with the
  word (check_file asks once per call, so it is never over and cannot say which files are owed).
The one-file entry points can never be over the budget (state_opinions.CANNOT_OCCUR); held by asking each file once.

The directory's note of an opinion the budget left unasked names those files (core_directory_summary.
with_files_over_budget). report, which still says the word once for the whole directory, is a strict expected failure:
the repair BG-1 still owes (see reports/mcp-14-report.md)."""
import json

import pytest

from _timing import fastest_and_result
from conformance import state_opinions
from conformance.entry_calls import cli, git_staged, tool
from headrace import core_second_opinion_host as host
from headrace.core_second_opinion_reasons import OVER_BUDGET, REASONS

_host = state_opinions.host_fixture()
WORD = REASONS[OVER_BUDGET].split(" {")[0]  # "the command has run for more than"
FILES = state_opinions.OVER_BUDGET_FILES
SILENT = pytest.mark.xfail(strict=True, reason="BG-1: the output says the over-budget word once for the directory, "
                                               "not for each file over the budget (the repair is owed)")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return state_opinions.over_budget_project(tmp_path_factory.mktemp("over-budget"))


@pytest.fixture
def project(built, monkeypatch):
    """The state's project with the host's consent and budget, set for each test (the conftest clears them)"""
    from _second_opinion_provider import consent  # the item of the command (design K9, line A)
    monkeypatch.setenv(state_opinions.VARIABLES[0], consent(built[0].resolve()))
    monkeypatch.setenv(state_opinions.VARIABLES[2], state_opinions.OVER_BUDGET)
    return built


def _run(project, entry: str):
    """(the answer of the entry point on a fresh host, the number of files the stand-in was asked about in it)"""
    root, provider = project
    host.reset()
    before = len(provider.starts)
    if entry == "mcp.check_project":
        call = lambda: tool(root, "check_project", {})  # noqa: E731
    elif entry == "cli.pre-commit --staged":
        git_staged(root, *FILES)
        call = lambda: cli(root, "pre-commit", "--staged")[1]  # noqa: E731
    else:
        argv = entry[len("cli."):].replace("<dir>", "src").split()  # check src [--format ...], or report
        call = lambda: cli(root, *argv)[1]  # noqa: E731
    answer = fastest_and_result(call, runs=1)[1]  # one run: the budget is spent once (tests/_timing.py)
    return answer, len(provider.starts) - before


def _owed_in_text(text: str) -> set:
    """The files a text names on a line that says the over-budget word"""
    return {rel for line in text.splitlines() if WORD in line for rel in FILES if rel in line}


@pytest.mark.parametrize("entry", [
    "cli.check <dir> --format json", "cli.check <dir>", "cli.check <dir> --format markdown",
    pytest.param("cli.report", marks=SILENT), "mcp.check_project", "cli.pre-commit --staged"])
def test_every_file_says_its_answer_or_the_over_budget_word(project, entry):
    answer, asked = _run(project, entry)
    over = len(FILES) - asked
    assert 0 < over < len(FILES), (entry, asked)  # the state is reached, and some file is answered
    if entry.endswith("--format json"):
        states = {item["file"]: (item.get("second_opinion") or {}) for item in json.loads(answer)["files"]}
        assert sorted(states) == sorted(FILES), states
        said = [(field.get("state"), field.get("reason")) for field in states.values()]
        assert sorted(said) == sorted([("answered", None)] * asked + [("not_checked", OVER_BUDGET)] * over), said
        return
    text = answer if isinstance(answer, str) else json.dumps(answer)
    assert len(_owed_in_text(text)) == over, (entry, over, text)


@pytest.mark.parametrize("entry", state_opinions.ONE_FILE_ENTRY_POINTS)
def test_an_entry_point_that_asks_once_per_call_is_never_over_the_budget(project, entry):
    """state_opinions.CANNOT_OCCUR: each file asked in a call of its own is answered, whatever was spent before"""
    root, _ = project
    host.reset()
    for rel in FILES:
        if entry == "cli.check":
            out = cli(root, "check", rel, "--format", "json")[1]
            field = json.loads(out).get("second_opinion") or {}
        elif entry == "api.check_file":
            from headrace import Headrace
            field = Headrace(str(root)).check_file(rel).second_opinion or {}
        elif entry == "mcp.safe_write":
            answer = tool(root, "safe_write", {"file_path": rel, "content": (root / rel).read_text()})
            assert WORD not in json.dumps(answer), answer
            continue
        else:
            arguments = {"file_path": rel} if entry == "mcp.check_file" else {
                "file_path": rel, "code": (root / rel).read_text()}
            field = tool(root, entry.split(".", 1)[1], arguments).get("second_opinion") or {}
        assert field.get("reason") != OVER_BUDGET, (entry, rel, field)
