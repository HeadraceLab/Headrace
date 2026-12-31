"""Code given together with a path that no language of the project reads (stage S0, brief b; review finding 8),
generated from tests/conformance/tool_arguments.py (CODE_PATH_TOOLS, CODE_PATH_API, NO_LANGUAGE_PATHS).

Demand: every MCP tool and API call that takes code with a path either checks the code (the bad name of
BAD_NAME_CODE is found, as it is with a file of the project's language) or says that it did not (a skipped_checks note
"all checks (...)", a path or file violation, a tool error, a refusal). A call that answers as if the code had been
checked and passed is a wrong answer to a user, not a missing connection; such a call is a named exception
(EXCEPTIONS), a strict xfail with the fact. Nothing is repaired in S0."""
import json

import pytest

from conformance import tool_arguments as listed
from headrace import Headrace
from conformance.tool_calls import TOOLS, call

# The MCP tool check_naming says in skipped_checks when it did not check (AZL-27); the API call returns a list by
# design (structure/design-target-result.md: a partial entry point that returns the violations; queue row NL-1)
_NAMING_LIST_ONLY = ("Headrace.check_naming returns an empty list for code with a bad name when its file_path has no "
                     "extension a language of the project reads (a directory, nosuchdir/, notes.txt, a file without "
                     "an extension, a .go file in a Python project): by design, the API's check_naming is a partial "
                     "entry point that returns the naming violations only, and the reason it did not check comes "
                     "from Headrace.naming_skips, not from the call itself")
# EXCEPTIONS counts the code paths that do not do what the demand says, each held as a strict expected failure; an entry
# is added only by the lead, with a reason, seen by an independent look (L2).
EXCEPTIONS = {"Headrace.check_naming": _NAMING_LIST_ONLY}


def _param(name):
    marks = [pytest.mark.xfail(strict=True, reason=EXCEPTIONS[name])] if name in EXCEPTIONS else []
    return pytest.param(name, id=name, marks=marks)


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("code_paths") / "project"
    for rel, text in {"pyproject.toml": "[project]\nname = 'app'\n", "src/app.py": "VALUE = 1\n"}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return Headrace(str(root))


def _tool_answer(guard, tool: str, path: str) -> str:
    """"checked", "says" or "nothing" for an MCP tool's answer to BAD_NAME_CODE at path"""
    code_arg = "code" if "code" in TOOLS[tool].get_schema()["inputSchema"]["properties"] else "content"
    response, escaped = call(guard, tool, {code_arg: listed.BAD_NAME_CODE, "file_path": path})
    assert escaped is None and "result" in response, response
    if response["result"]["isError"]:
        return "says"
    return _judge(json.loads(response["result"]["content"][0]["text"]))


def _judge(answer) -> str:
    if isinstance(answer, dict):
        violations = answer.get("violations") or (answer.get("pre_check") or {}).get("violations") or []
        notes = answer.get("skipped_checks") or (answer.get("pre_check") or {}).get("skipped_checks") or []
    else:
        violations, notes = answer, []
    types = [v.get("type") if isinstance(v, dict) else v.type for v in violations]
    points = answer.get("score_points") or {} if isinstance(answer, dict) else {}
    if "naming" in types or "naming" in points:  # safe_write gives its findings as points
        return "checked"
    if {"path", "file"} & set(types) or any(str(note).startswith("all checks (") for note in notes):
        return "says"
    if isinstance(answer, dict) and answer.get("success") is False and answer.get("action") != "blocked":
        return "says"
    return "nothing"


def _api_answer(guard, name: str, path: str) -> str:
    from headrace.enforcement import EnforcementLayer
    code = listed.BAD_NAME_CODE
    if name == "Headrace.check_naming":
        return _judge(guard.check_naming(code, path))
    if name.startswith("Headrace."):
        result = getattr(guard, name.split(".")[1])(path, code)
        return _judge({"violations": [vars(v) for v in result.violations], "skipped_checks": result.skipped_checks})
    layer = EnforcementLayer(guard.project_path, guard=guard)
    if name == "EnforcementLayer.safe_write":
        return _judge(layer.safe_write(path, code))
    result = layer.check_before_write(path, code)
    return _judge({"violations": result.violations, "skipped_checks": result.skipped_checks})


def _answers(project, name):
    answer = (lambda path: _tool_answer(project, name, path)) if name in TOOLS else \
        (lambda path: _api_answer(project, name, path))
    return answer(listed.CONTROL_PATH), {shape: answer(path) for shape, path in listed.NO_LANGUAGE_PATHS.items()}


@pytest.mark.parametrize("name", [_param(name) for name in listed.CODE_PATH_TOOLS + listed.CODE_PATH_API])
def test_code_with_a_path_of_no_language_is_checked_or_the_answer_says_it_was_not(name, project):
    control, others = _answers(project, name)
    assert control in ("checked", "says")  # safe_write may refuse to write a file that does not pass
    assert all(outcome in ("checked", "says") for outcome in others.values()), others


def test_the_control_path_is_checked_by_every_call_that_checks(project):
    """With a file of the project's language, the bad name is found (or the write is refused for it): the demand
    above sees the difference"""
    for name in listed.CODE_PATH_TOOLS + listed.CODE_PATH_API:
        assert _answers(project, name)[0] in ("checked", "says"), name


def test_the_list_of_calls_is_every_tool_that_takes_content_beside_a_path():
    """Completeness by the schemas: the tools with a content-kind argument are those that also take file_path"""
    found = {name for name, tool in TOOLS.items()
             if {"code", "content"} & set(tool.get_schema()["inputSchema"].get("properties") or {})}
    assert found == set(listed.CODE_PATH_TOOLS)
    assert all("file_path" in TOOLS[name].get_schema()["inputSchema"]["properties"] for name in found)
    from headrace.enforcement import EnforcementLayer
    owners = {"Headrace": Headrace, "EnforcementLayer": EnforcementLayer}
    assert all(callable(getattr(owners[name.split(".")[0]], name.split(".")[1])) for name in listed.CODE_PATH_API)
