"""The documents of the MCP server's project root (design A8 of 2026-11-13: ruling 10, ruling 11, and the lead's
A8.18): the precedence HEADRACE_PROJECT, then the client's workspace root, then the start directory; a project entry
sets HEADRACE_PROJECT, a user-level entry leaves it out, HEADRACE_PROJECT=. pins the start directory; the project is never
chosen by a tool argument, and enforcement_status names it."""
import re
from pathlib import Path

import _changelog

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "docs" / "AGENTS.md").read_text(encoding="utf-8")


def _section(text, heading):
    start = text.index(heading + "\n")
    rest = text[start + len(heading) + 1:]
    level = heading.split(" ")[0]
    found = re.search(rf"^{level} ", rest, re.MULTILINE)
    return rest[:found.start()] if found else rest


def _one_line(text):
    return " ".join(text.split())


def test_readme_environment_row_gives_the_precedence():
    row = next(line for line in README.splitlines() if line.startswith("| `HEADRACE_PROJECT` |"))
    assert row.endswith("| When unset or empty: the client's workspace root when the client declares the MCP roots "
                        "capability, otherwise the server process's current directory (the precedence is "
                        "`HEADRACE_PROJECT`, then the client's workspace root, then the current directory) |")


def test_api_names_the_precedence_and_the_resolved_against_text():
    section = _one_line(_section(API, "### MCP server (`headrace.mcp_server`, `headrace.tools`)"))
    assert ("The project directory is `HEADRACE_PROJECT` when set, otherwise the client's workspace root when the "
            "client declares the roots capability, otherwise the directory the server was started in") in section
    assert ("(the directory given to `Headrace`, `HEADRACE_PROJECT` or the client's workspace root for the MCP server, or "
            "the directory the server or the command was started in)") in API


def test_readme_mcp_section_says_which_entry_sets_headrace_project():
    section = _one_line(_section(README, "## MCP server and AI agents"))
    assert ("An entry for one project sets `HEADRACE_PROJECT`, as above and as `headrace init` prints it. A user-level "
            "entry, shared by the projects the client opens, leaves `HEADRACE_PROJECT` out: the server then follows the "
            "workspace the client opens (its workspace roots) and checks the directory it was started in for a client "
            "that gives none. `HEADRACE_PROJECT=.` pins the directory the server is started in.") in section


def test_agents_md_says_the_project_is_never_chosen_by_a_tool_argument():
    text = _one_line(AGENTS)
    assert ("The project is never chosen by a tool argument (a tool refuses an argument it does not have); "
            "`enforcement_status` names the project directory in use.") in text


# -- R8-7 of the follow-up round: the texts say what the code does after the rework --------------------------------

CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")


def test_agents_md_names_enforcement_status_for_a_path_resolved_elsewhere():
    text = _one_line(AGENTS)
    assert ("means the path was resolved against another directory: `enforcement_status` names the project directory "
            "in use (`HEADRACE_PROJECT` when set, otherwise the client's workspace root or the directory the server was "
            "started in).") in text
    assert "the first sentence of the server's instructions names the project directory it checks" not in text


def test_the_changelog_says_what_stays_as_before():
    unreleased = _one_line(_changelog.since("internal 0.1.1"))
    assert "nothing changes" not in unreleased
    assert ("With `HEADRACE_PROJECT` set, or a client without roots, the server reads its input on the main thread as "
            "before, with no other thread, and checks the same directory as before.") in unreleased


def test_api_says_which_sessions_have_the_reader_thread():
    section = _one_line(_section(API, "### MCP server (`headrace.mcp_server`, `headrace.tools`)"))
    assert ("The main thread reads the stream; only when `HEADRACE_PROJECT` is unset and the client declares the roots "
            "capability does a reader thread (`headrace.mcp_input`) read it after `initialize`, so that a tool call can "
            "wait for the roots answer, and SIGINT then ends the process at once.") in section


def test_readme_describes_the_first_sentence_of_the_roots_case():
    section = _one_line(_section(README, "## MCP server"))
    assert ("When `HEADRACE_PROJECT` is unset and the client declares workspace roots, the first sentence says instead "
            "that Headrace checks the project in the client's workspace root (which `enforcement_status` names) and "
            "names the directory the rules were read in, and the next one names the rules.") in section


# -- Follow-up tail T8, round four with Amendment B (2026-11-14): the request sent again and the refusal -------------

REFUSAL = '"the client reports no open workspace root: open a folder, or set HEADRACE_PROJECT"'


def test_the_changelog_has_the_request_sent_again_and_the_refusal():
    unreleased = _one_line(_changelog.since("internal 0.1.1"))
    assert ("- MCP server, roots session: when the `roots/list` request sent early (for a tool call that came before "
            "`notifications/initialized`) has brought no root, the server sends `roots/list` once more at "
            "`notifications/initialized`, and the root its answer names is used from the first tool call after that "
            "answer, in place of the start directory; a tool call that comes before that answer runs on the start "
            "directory, as before. When a root is in use and the client answers a roots request with an empty list "
            "(it has no folder open), every tool call is answered with the error " + REFUSAL + " until an answer "
            "names a usable root; an error answer, a list of unusable roots, and a missing answer keep the root in "
            "use, as before. With `HEADRACE_PROJECT` set, or a client without roots, the server answers as before."
            ) in unreleased


def test_api_says_when_the_request_is_sent_again_and_where_its_root_is_used():
    section = _one_line(_section(API, "### MCP server (`headrace.mcp_server`, `headrace.tools`)"))
    assert ("When the request sent for a call before `notifications/initialized` has brought no root by the time "
            "that notification comes (no answer yet, an error, an empty list, no usable root), the server sends "
            "`roots/list` once more, with the id `headrace-roots-again` (`AGAIN_REQUEST_ID`). The root that answer "
            "names is used where the start directory would be, from the first tool call after the answer (an answer "
            "that arrives after a `notifications/roots/list_changed` made a newer request is left unused, as that of "
            "any older request). It stays in use until the answer to another request names a root, or until such an "
            "answer is an empty list (every tool call is then refused, as described below); when that root cannot be "
            "checked at its first use, the start directory stays in use. A tool call that arrives before the answer "
            "runs on the start directory, as before.") in section
    assert "answered at once from the start directory" not in section


def test_api_says_what_an_empty_roots_list_does():
    section = _one_line(_section(API, "### MCP server (`headrace.mcp_server`, `headrace.tools`)"))
    assert ("A later answer without a usable root (an error, a list whose roots are all unusable) keeps the root in "
            "use. A roots list that is empty while a root is in use says that the client has no folder open: every "
            "tool call is then answered with the error " + REFUSAL + " (`NO_OPEN_ROOT`, with `isError` true) until "
            "an answer names a usable root; an empty list while no root of the client has been named changes "
            "nothing.") in section
    assert "while the start directory is in use changes nothing" not in section


def test_readme_mcp_section_says_what_a_closed_folder_gives():
    section = _one_line(_section(README, "## MCP server and AI agents"))
    assert ("`HEADRACE_PROJECT=.` pins the directory the server is started in. When the client reports that the folder "
            "it had open is closed (an empty list of workspace roots while a folder was in use), every tool call is "
            "answered with " + REFUSAL + " until a folder is open again. The project is never chosen by a tool "
            "argument; `enforcement_status` names the directory in use.") in section


def test_the_texts_these_documents_quote_are_the_servers():
    from headrace import mcp_roots
    assert REFUSAL == f'"{mcp_roots.NO_OPEN_ROOT}"'
    assert mcp_roots.AGAIN_REQUEST_ID == "headrace-roots-again" and mcp_roots.ROOTS_WAIT_SECONDS == 5
    assert "second wait" not in _one_line(API) + _one_line(README) + _one_line(CHANGELOG)


# -- F17 (ruling of 2026-11-14): an interrupt that arrives as the server starts waiting for input ends it at once ----

def test_the_changelog_says_an_interrupt_ends_a_server_that_starts_waiting_at_once():
    unreleased = _one_line(_changelog.since("internal 0.1.1"))
    assert ("- MCP server: an interrupt (SIGINT) that arrives just as the server starts waiting for the next message "
            "ends it at once on Linux and macOS. While the server waits for a message on its main thread (with "
            "`HEADRACE_PROJECT` set, or a client without roots), SIGINT ends the process by the signal itself, with "
            "the signal's exit status, as SIGTERM does and as in a roots session; an interrupt during a tool call "
            "raises `KeyboardInterrupt` as before, so the cleanup of the call runs.") in unreleased


def test_api_says_what_sigint_does_while_the_main_thread_waits_for_a_line_and_while_a_message_is_handled():
    section = _one_line(_section(API, "### MCP server (`headrace.mcp_server`, `headrace.tools`)"))
    assert ("so that a tool call can wait for the roots answer, and SIGINT then ends the process at once. While the "
            "main thread itself waits for the next line, SIGINT has its default action on POSIX systems (Linux, "
            "macOS) and ends the process at once, when Python's own SIGINT handler is in force (a handler or "
            "`SIG_IGN` set by the caller is kept); while a message is handled, SIGINT raises `KeyboardInterrupt` as "
            "before.") in section


def test_api_says_for_a_program_that_embeds_serve_when_the_switch_is_made_and_what_is_kept():
    section = _one_line(_section(API, "### MCP server (`headrace.mcp_server`, `headrace.tools`)"))
    assert ("SIGINT raises `KeyboardInterrupt` as before. For a program that embeds `serve()`: the switch to the "
            "default action is made only in the main thread, on POSIX systems, when Python's own SIGINT handler is in "
            "force and the process is not process 1 of its PID namespace; a handler, `SIG_IGN` or a block of SIGINT "
            "chosen by the caller is kept, and such a caller that wants its cleanup to run on an interrupt installs "
            "its own SIGINT handler. The main loop handles the messages in order.") in section
