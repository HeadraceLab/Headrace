"""A wrong project binding is visible (decision D10 of the designer's round of 2026-11-12): the MCP initialize instructions
name the project directory in their first sentence at a fixed width, mcp_sections.PATH_WIDTH (50, the smallest width at
or above the designer's floor of 40 that holds his criterion 2: his 2b of 2026-12-07, the lead's ruling of 2026-12-08): whole when it is no longer, else as its
trailing part, an ellipsis and its last components; within the length limit with the directory counted at that width
(answer 9 replaces the answer 5 B of 2026-12-03, queue AZ13-5, which showed it whole); and the "file does not exist"
and "not a file" results say what a path is resolved against."""
import json
import os

import pytest

from _size_limits import size_sentence
from headrace import Headrace
from headrace import mcp_sections
from headrace.mcp_sections import PATH_WIDTH, PATH_WIDTH_FLOOR, at_width, path_shown, project_named
from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS, handle_request, server_instructions
from headrace.tools.check_tools import CheckFileTool
from _instructions_budget import budgeted_length
import _changelog

# Rework RN3: true for the Python API as well, where the directory given to Headrace decides
# Ruling 10 of design A8 (2026-11-13): the MCP server's project may be the client's workspace root
RESOLVED_AGAINST = ("the path is resolved against the project directory (the directory given to Headrace, HEADRACE_PROJECT "
                    "or the client's workspace root for the MCP server, or the directory the server or the command was "
                    "started in)")
# The built-in default layers, the server's own words, bare (the designer's answer 1 of 2026-12-17)
DEFAULT_LAYERS = ("Layers: views (src/views/**) must not depend on repositories; services (src/services/**) must not "
                  "depend on views; repositories (src/repositories/**) must not depend on views, services; models "
                  "(src/models/**) has no forbidden dependencies.")
WORKFLOW = ("Workflow: check code with pre_flight_check before writing it, write the file with safe_write, and call "
            "explain_violation to understand a violation. This summary gives the rules as they were read when the "
            "session started; enforcement_status says whether the rules file has changed since.")


def _project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


# The project lies directly in pytest's temporary directory, or one long directory deeper: the expected sentence is
# built with the server's own naming of the directory (pinned on its own below), so the tests hold whatever the
# length of TMPDIR
WHERE = ["p", "d" * 130 + "/p"]


@pytest.mark.parametrize("where", WHERE, ids=["short", "long"])
def test_the_first_sentence_names_the_project_directory(tmp_path, where):
    root = _project(tmp_path / where)
    lines = server_instructions(Headrace(str(root))).splitlines()
    assert lines[0] == (f"Headrace checks {project_named(root)} against the built-in default rules "
                        "(no rules file was found).")


@pytest.mark.parametrize("where", WHERE, ids=["short", "long"])
def test_the_initialize_result_names_it(tmp_path, capsys, where):
    root = _project(tmp_path / where)
    handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, Headrace(str(root)), {})
    instructions = json.loads(capsys.readouterr().out.strip())["result"]["instructions"]
    assert instructions.startswith(f"Headrace checks {project_named(root)} against ")


def test_the_project_directory_is_named_at_the_width_whatever_its_length():
    """The designer's answer 9 of 2026-12-05: a directory no longer than the width is named whole; a longer one by an
    ellipsis and its last components, the width at most (it counts at the width inside the budget)"""
    short = os.path.abspath(os.sep + "a" * (PATH_WIDTH - 2))
    assert len(short) <= PATH_WIDTH and project_named(short) == f"this project ('{short}')"
    long = os.path.abspath(os.sep + "h" * 60 + os.sep + "m" * 100 + os.sep + "t" * (PATH_WIDTH - 10))
    assert len(long) > PATH_WIDTH
    assert project_named(long) == f"this project ('...{os.sep}{'t' * (PATH_WIDTH - 10)}')"


def test_the_width_is_the_lead_s_figure():
    """80 characters: the designer's rule (2b of 2026-12-07; 4 of 2026-12-08: "The width is chosen by the rule each time
    the figures move"), the smallest width at or above his floor of 40 at which the fitting leaves out no more than
    main bde211fd did over the review's 840 configurations (his criterion 2). Without his wording A of the weights'
    sentence the rule gave 50 (2026-12-08: 40 fails by 30 pieces); with it, 40 holds (1,872 / 4,938 against 1,914 /
    6,306), the lead's ruling of 2026-12-08 that this branch stands on A. With the size sentence naming the primary
    family where the families read have different limits (design A, the lead's ruling M1 of 2026-12-13), 40 fails
    (1,932 pieces) and 80 is the smallest that holds (1,830 / 426); the lead's ruling of 2026-12-13
    (tests/test_mcp_fitting.py holds that it is the one the rule chooses, and says which when it is not). On the texts
    of before design A, with every value that is free text, a path or a pattern quoted (his answer 1 of 2026-12-12),
    the rule chose 80 too (40: 2,028 pieces / 0 counted; 80: 1,842 / 648, against 1,914 / 6,306). With both together
    and his answers of 2026-12-17 (the directory quoted, no apostrophe of the server's own) 80 is the one width that
    holds (40: 2,070 pieces; 50: 1,950; 60: 2,010; 80: 1,866 / 216; 120: 2,022), measured on 2026-12-17; with his
    answers 1 and 2 of 2026-12-17 (built-in defaults bare, the pointer due wherever the range is not sent) 80 is the
    smallest that holds (40: 1,968 pieces; 50: 2,070; 60: 2,112; 80: 1,830 / 426; 120: 1,890 / 6), measured on
    2026-12-18"""
    assert PATH_WIDTH == 80


def test_the_documents_say_the_width_the_program_holds():
    """GUIDE, docs/API.md and the CHANGELOG's [Unreleased] say PATH_WIDTH, so a width re-chosen by the rule (his 4,
    condition 1) moves the documents with it"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    readme = (root / "docs/GUIDE.md").read_text(encoding="utf-8")
    api = (root / "docs" / "API.md").read_text(encoding="utf-8")
    unreleased = _changelog.section("0.1.0")
    assert f"at most 1,500 characters with the project's path counted as {PATH_WIDTH}:" in readme
    assert f"the path counts as {PATH_WIDTH} characters whatever its length" in readme
    assert f"`headrace.mcp_sections.PATH_WIDTH` ({PATH_WIDTH}) characters" in api
    assert f"at a fixed width of {PATH_WIDTH} characters inside their budget, not 60" in unreleased
    assert f"its last components that fit in {PATH_WIDTH} characters" in unreleased


def test_the_floor_of_40_stays_and_the_width_is_never_below_it():
    """The designer's 4 of 2026-12-08, condition 2: "The floor of 40 stays" (at 40 the project directory's own name
    still shows; his answer 3 of 2026-12-10: the own name is the floor, the parent is not part of it)"""
    assert PATH_WIDTH_FLOOR == 40 and PATH_WIDTH >= PATH_WIDTH_FLOOR


def test_the_sentence_of_the_floor_names_the_own_name_and_not_the_parent():
    """The designer's answer 3 of 2026-12-10: "The parent is not part of the floor; the own name is. [...] A parent
    that fits is shown, and one that does not is not. As built. The floor's sentence is corrected to say "the own
    name," so that the two sentences of mine agree." (and his reply of that evening: the floor's comment "should say
    the own name only"). The sentence is the comment above mcp_sections.PATH_WIDTH_FLOOR"""
    with open(mcp_sections.__file__, encoding="utf-8") as source:
        lines = source.read().splitlines()
    at = lines.index("PATH_WIDTH_FLOOR = 40")
    first = max(number for number in range(at) if not lines[number].startswith("#")) + 1
    sentence = " ".join(line.lstrip("#").strip() for line in lines[first:at])
    assert sentence.startswith("The floor (") and "the project directory's own name still shows whole" in sentence
    assert "parent" not in sentence.lower(), sentence


# The 42 reference copies of the identity harness, each at the harness's work path (its environment directory the
# parent), and four typical places of a project: the paths the lead checked on 2026-12-08 at the floor
REFERENCE_COPIES = (
    "Alamofire Catch2 Detours Exposed FluentValidation MediatR Newtonsoft.Json Stockfish SwiftyJSON abseil-cpp axum chi "
    "clap cobra composer dplyr express fmt framework gin googletest gson json jsts-proj ky lag-py laravel headrace monolog "
    "moshi phpunit ripgrep sample-backyard-birds serilog shiny spdlog spring-petclinic swift-argument-parser "
    "swift-composable-architecture swift-dependencies swift-nio vapor").split()
# The home parts are joined at run time, so that the scan for machine paths (tests/test_release_hygiene.py) does not
# flag this file, as that file does for its own samples
HARNESS_WORK = "/Us" + "ers/someone/Projects/claude-work/infra/identity/work/work.AbCdEf/ts3.12/"
TYPICAL = ("/Us" + "ers/someone/Projects/swift-composable-architecture",
           "/ho" + "me/someone/src/github.com/an-organisation/a-service-name",
           "C:\\" + "Users\\someone\\source\\repos\\Company.Product.Service",
           "/ho" + "me/runner/work/a-repository-name/a-repository-name")


@pytest.mark.parametrize("width", ["floor", "width"])
def test_the_project_directory_s_own_name_is_not_cut(monkeypatch, width):
    """The designer's 4 of 2026-12-08, condition 2: "the check that the project's own name is not cut holds at 50 as
    it did at 40": at the width, and at the floor, the path shown ends with the directory's own name, whole, over the
    42 reference copies (Headrace's own tree among them) and four typical paths; for the 42 copies its parent shows too
    (the lead's check of 2026-12-08). A typical path whose own name is long (29 characters under Projects) loses its
    parent at 40, its own name whole"""
    monkeypatch.setattr(mcp_sections, "PATH_WIDTH", PATH_WIDTH_FLOOR if width == "floor" else PATH_WIDTH)
    assert len(REFERENCE_COPIES) == 42
    copies = [HARNESS_WORK + copy for copy in REFERENCE_COPIES]
    for path in copies + list(TYPICAL):
        parts = path.replace("\\", "/").split("/")
        shown = mcp_sections.at_width(path).replace("\\", "/")
        assert len(path) > mcp_sections.PATH_WIDTH or shown == path.replace("\\", "/"), path
        kept = parts[-2:] if path in copies else parts[-1:]
        assert shown.endswith("/" + "/".join(kept)), (path, shown)


def test_a_very_long_project_path_does_not_push_the_rules_out(tmp_path):
    root = tmp_path
    while len(str(root)) < 300:
        root = root / ("d" * 60)
    root = _project(root / "project_end")
    shown = path_shown(root)
    assert len(shown) >= 300
    text = server_instructions(Headrace(str(root)))
    lines = text.splitlines()
    # The directory stands once, as its trailing part at the width, and counts at the width (answer 9)
    tail = at_width(shown)
    assert tail.startswith("...") and tail.endswith(os.sep + "project_end") and len(tail) <= PATH_WIDTH
    assert text.count(tail) == 1 and shown not in text
    assert budgeted_length(text, root) <= INSTRUCTIONS_MAX_CHARS and len(text) <= INSTRUCTIONS_MAX_CHARS
    assert lines[0] == (f"Headrace checks this project ('{tail}') against the built-in default rules "
                        "(no rules file was found).")
    assert lines[1] == "Rules files are written by hand (headrace rules check validates them)."
    assert lines[2] == DEFAULT_LAYERS
    assert lines[3].startswith("None of these built-in default layers matches a file of this project")
    assert lines[4] == size_sentence()  # the whole text fits, the range in it (DEFAULT_TEXT of test_mcp_instructions)
    assert lines[-1] == WORKFLOW


def test_the_project_path_is_written_as_plain_text(tmp_path):
    root = _project(tmp_path / 'say "hi"\tnow')
    first = server_instructions(Headrace(str(root))).splitlines()[0]
    assert '"' not in first and "\t" not in first
    assert "say ''hi'' now') against" in first  # a value's transformations, then quoted, its quotes doubled


def test_a_missing_file_says_what_the_path_is_resolved_against(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p")))
    result = guard.check_file("kernel/fork.c")
    assert result.summary == "❌ file does not exist: kernel/fork.c"
    assert [(v.message, v.suggestion) for v in result.violations] == [
        ("file does not exist: kernel/fork.c", RESOLVED_AGAINST)]
    assert str(tmp_path) not in result.violations[0].message + result.violations[0].suggestion


def test_a_directory_says_it_as_well(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p")))
    result = guard.check_file("src")
    assert [(v.message, v.suggestion) for v in result.violations] == [("not a file: src", RESOLVED_AGAINST)]


def test_the_mcp_tool_carries_the_suggestion(tmp_path):
    guard = Headrace(str(_project(tmp_path / "p")))
    result = CheckFileTool().execute_tool(guard, {"file_path": "kernel/fork.c"})
    assert result["violations"][0]["suggestion"] == RESOLVED_AGAINST
    outside = CheckFileTool().execute_tool(guard, {"file_path": "/usr/src/linux/kernel/fork.c"})
    # Q6 row a: the verdict form, the path violation of Headrace.check_file
    assert [(v["type"], v["message"]) for v in outside["violations"]] == [
        ("path", "path is outside the project directory: /usr/src/linux/kernel/fork.c")]
    assert outside["risk_score"] == 100 and outside["go_ahead"] is False


def test_through_the_python_api_the_directory_given_to_headrace_decides(tmp_path, monkeypatch):
    """Review round 1, L2-3: HEADRACE_PROJECT and the working directory name another project that has the file; the
    path is still resolved against the directory given to Headrace, and the suggestion says so"""
    elsewhere = _project(tmp_path / "elsewhere")
    (elsewhere / "native").mkdir()
    (elsewhere / "native" / "x.c").write_text("int x;\n", encoding="utf-8")
    monkeypatch.setenv("HEADRACE_PROJECT", str(elsewhere))
    monkeypatch.chdir(elsewhere)
    result = Headrace(str(_project(tmp_path / "p"))).check_file("native/x.c")
    assert [(v.message, v.suggestion) for v in result.violations] == [("file does not exist: native/x.c",
                                                                        RESOLVED_AGAINST)]


def test_the_api_reference_gives_the_same_words():
    from pathlib import Path
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("its `suggestion` says that the path is resolved against the project directory (the directory given to "
            "`Headrace`, `HEADRACE_PROJECT` or the client's workspace root for the MCP server, or the directory the server or "
            "the command was started in)") in api
