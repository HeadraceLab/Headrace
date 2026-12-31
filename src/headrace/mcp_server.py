"""
MCP server: exposes the Headrace checks as tools over the MCP protocol, and gives the instructions of the initialize
result: a summary of the rules, at most INSTRUCTIONS_MAX_CHARS characters with the path at its width (the lines are
made here, _instruction_lines; what is sent of them when they do not all fit is mcp_fitting's)
"""

import faulthandler
import sys
import os
import threading
from typing import Dict, Any, List, Optional, Union

from ._version import __version__
from .baseline import instruction_lines
from .core_road import road  # one tool call is one call: operation, the budget (Q4), the notes
from .mcp_closed_writes import closed_here  # the opinion's closed paths (Q5)
from .config import ConfigManager, env_languages
from .config_scope import scope_lines
from .guard import Headrace
from .mcp_answer import dumps_json, listed, tool_result  # dumps_json: docs/API.md names it here
from .mcp_switches import AUTO_SENSING, switch
from .mcp_input import Parsed, interrupt_deferred, parse_line, read_and_handle
from .mcp_progress import progress_reported
from .mcp_roots import NO_OPEN_ROOT, McpSession, ProjectPathError, _checked_project_path, nested_call  # noqa: F401
from .mcp_notes import RULES_BY_HAND, Unsendable, fitted as _fitted, in_session, with_notes
from .mcp_retry import recorded, retried
from .mcp_sections import (default_layers_lines, exemptions_line, family_rules_sentence,
                           project_named, section_lines, size_override_lines, workspace_sentence,
                           layers_sentence as _layers_sentence, size_sentences,
                           at_fixed_width, shown_in)
from .mcp_deviations import state_lines
from .mcp_fitting import fitted_lines
from .mcp_sections import _VALUE_CHARS, PATH, _listed, _packages, _value, path_value  # noqa: F401  (moved to mcp_sections)
from .tools import get_all_tools
from .tools.argument_resolver import argument_error
from .tools.base import is_error_result, languages_log_line, tool_failure, validate_arguments
from .utils import write_log


def create_guard_from_env() -> Headrace:
    """Create a Headrace instance from environment variables; use the current directory when HEADRACE_PROJECT is unset, and raise ProjectPathError when it is set but is not an existing directory"""
    from .unsearchable import built_or_refused, current_directory  # tail-5: a .headrace, a removed directory
    return built_or_refused(_guard_at, _checked_project_path(os.environ.get("HEADRACE_PROJECT") or
                                                             current_directory(ProjectPathError)), ProjectPathError)


def _guard_at(repo_path: str) -> Headrace:
    """The guard of a project root, with HEADRACE_CONFIG and HEADRACE_LANGUAGE"""
    return in_session(recorded(Headrace, repo_path, os.environ.get("HEADRACE_CONFIG"),  # its files' states (invariant A)
                               env_languages(os.environ.get("HEADRACE_LANGUAGE"))))


# -- MCP transport helpers (Isolate StdIO) ---------------------------
real_stdout = None

# Byte limit for a single message (one line); an over-long line is read in chunks up to its end and discarded, never loaded into memory whole
MAX_MESSAGE_BYTES = 64 * 1024 * 1024

# While a batch request is being handled, responses are collected here and finally written out as one array
_output = threading.local()
_write_lock = threading.Lock()
# The connection serve() handles (None outside it: no client roots, the guard given is the one in use)
_session: Optional[McpSession] = None


def _emit(payload: Any) -> None:
    """The one writer of stdout: responses, the roots/list request and progress notifications, one line each"""
    out = real_stdout if real_stdout is not None else sys.stdout
    with _write_lock:
        out.write(dumps_json(payload, ensure_ascii=True) + "\n")
        out.flush()


def write_response(req_id, result=None, error=None):
    """Write a response; while a batch request is being handled, collect it and write everything out at the end."""
    msg = {"jsonrpc": "2.0", "id": req_id}
    if error is not None:
        msg["error"] = error
    else:
        msg["result"] = result
    batch = getattr(_output, "batch", None)
    if batch is not None:
        batch.append(msg)
        return
    _emit(msg)


# Supported MCP protocol versions, newest first; if the client requests a version not in this list, reply with the newest one
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


def _parse_error(detail: str) -> None:
    write_response(None, error={"code": PARSE_ERROR, "message": f"Parse error: {detail}"})


def _invalid_request(req_id=None, detail: str = "") -> None:
    message = f"Invalid Request: {detail}" if detail else "Invalid Request"
    write_response(req_id, error={"code": INVALID_REQUEST, "message": message})


def _valid_id(value: Any) -> bool:
    """An MCP request id must be a string or an integer (not null, a float or a boolean)"""
    return isinstance(value, str) or (isinstance(value, int) and not isinstance(value, bool))


def handle_message(line: Union[str, bytes], guard: Headrace, tools_registry: Dict):
    """Handle one line from stdin: bytes are decoded as strict UTF-8; a decode or parse failure returns JSON-RPC error -32700."""
    handle_parsed(parse_line(line), guard, tools_registry)


def handle_parsed(parsed: Optional[Parsed], guard: Headrace, tools_registry: Dict) -> None:
    """Handle a line parsed by mcp_input.parse_line (None: a blank line, nothing to do)"""
    if parsed is None:
        return
    if parsed.error is not None:
        _parse_error(parsed.error)
    elif isinstance(parsed.message, list):
        _handle_batch(parsed.message, guard, tools_registry)
    else:
        handle_request(parsed.message, guard, tools_registry)


def _handle_batch(batch: list, guard: Headrace, tools_registry: Dict) -> None:
    """JSON-RPC batch request: handle each element in order and combine the responses into one array; write nothing if every element is a notification; an empty array is an invalid request."""
    if not batch:
        _invalid_request(None, "empty batch")
        return
    responses: list = []
    _output.batch = responses
    try:
        for item in batch:
            try:
                if (isinstance(item, dict) and item.get("method") == "initialize"
                        and item.get("jsonrpc") == "2.0" and _valid_id(item.get("id"))):
                    _invalid_request(item["id"], "initialize must not be part of a batch")
                    continue
                handle_request(item, guard, tools_registry)
            except Exception as e:
                write_log(f"failed to handle a message in a batch request: {type(e).__name__}: {e}", "error")
    finally:
        _output.batch = None
    if responses:
        _emit(responses)


def handle_request(req: Any, guard: Headrace, tools_registry: Dict):
    """Handle a single JSON-RPC message. A message without an id is a notification and gets no reply; response objects sent by the client are ignored."""
    if not isinstance(req, dict):
        _invalid_request(None)
        return
    if "method" not in req and ("result" in req or "error" in req):
        if _session is not None and _session.roots.consume(req):
            return
        # The only request this server sends the client is roots/list; any other response object has no matching request, and replying could even collide with the client's own ids
        write_log("ignoring a response object sent by the client", "debug")
        return
    if req.get("jsonrpc") != "2.0":
        _invalid_request(None, 'jsonrpc must be "2.0"')
        return
    has_id = "id" in req
    req_id = req.get("id")
    if not isinstance(req.get("method"), str):
        _invalid_request(req_id if has_id and _valid_id(req_id) else None)
        return
    if not has_id:
        request = _session.roots.on_notification(req["method"]) if _session is not None else None
        if request is not None:
            _emit(request)
        return
    if not _valid_id(req_id):
        _invalid_request(None, "id must be a string or an integer")
        return
    method = req["method"]
    params = req.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        write_response(req_id, error={"code": INVALID_PARAMS, "message": "params must be an object"})
        return
    try:
        _dispatch_method(req_id, method, params, guard, tools_registry)
    except Exception as e:
        write_log(f"Error handling {method}: {e}")
        write_response(req_id, error={"code": INTERNAL_ERROR, "message": str(e)})


# -- Instructions of the initialize result: a summary of the rules, this many characters with the path at its width
INSTRUCTIONS_MAX_CHARS = 1500
_WORKFLOW = ("check code with pre_flight_check before writing it, write the file with safe_write, and call "
             "explain_violation to understand a violation.")
_SESSION_RULES = "This summary gives the rules as they were read when the session started; enforcement_status says whether the rules file has changed since."
_OUTSIDE_PROJECT = "a rules file outside the project (set with HEADRACE_CONFIG)"
_UNREADABLE_RULES = f"The rules of this project could not be read for this summary; {_WORKFLOW}"
# What is sent in place of the summary when its last net refuses a line (mcp_notes.Unsendable): the rules were read,
# and the words say why the summary is not sent (the lead's work order w70 of 2026-12-18, ruling 2: a last net "never
# takes the summary away in silence")
UNSENT_SUMMARY = ("The summary of the rules of this project is not sent, as one of its lines held a character that no "
                  "line of it may hold (enforcement_status gives the rules)")


def _rules_sentence(manager: ConfigManager, project: Optional[str] = "this project", long: bool = True) -> str:
    """Which rules apply to project (mcp_server.project_named): the rules file read (named only when it lies inside
    the project), or the built-in defaults; with family files and no shared file read, the longer sentence of
    mcp_sections.family_rules_sentence unless long is False (main's words). project None: the roots case, whose
    first sentence says what is checked (ruling R8-7), so this one names the rules only"""
    head = f"Headrace checks {project} against" if project else "The rules are"
    own = not manager.rules_named_at_launch  # the origin of the path, decided where the file was found
    if manager.loaded_from is not None:
        inside = manager.path_in_project(manager.loaded_from)
        where = path_value(inside, own) if inside is not None else _OUTSIDE_PROJECT
        return f"{head} the rules in {where}." if project else f"The rules are those in {where}."
    subject = None
    if manager.unreadable_from is not None:
        inside = manager.path_in_project(manager.unreadable_from)
        subject = f"the rules file {path_value(inside, own)}" if inside is not None else _OUTSIDE_PROJECT
    family = family_rules_sentence(manager, project, subject) if long else None  # Part B 2
    if family or subject:
        return family or f"{head} the built-in default rules: {subject} could not be loaded (headrace rules check tells why)."
    from .config_files import no_shared_file_words  # family files without a shared file are named (R3-11)
    return f"{head} the built-in default rules ({no_shared_file_words(manager) or 'no rules file was found'})."


def _instruction_lines(guard: Headrace, limit: int, roots: bool = False, long: bool = True,
                       size_line: Optional[str] = None) -> List[str]:
    """The lines of the instructions with lists cut at limit entries, the size sentence in its plain form (size_line,
    mcp_sections.size_sentences, worked out once by server_instructions; its long form is the fitting's, mcp_fitting)"""
    manager = getattr(guard, "_config_manager", None)
    config = guard.config
    if not isinstance(manager, ConfigManager) or not isinstance(config, dict):
        raise TypeError("no rules to summarize")
    named = None if roots else project_named(guard.project_path)
    layers = list(config.get("layers") or [])
    lines = [_rules_sentence(manager, named, long), RULES_BY_HAND,
             _layers_sentence(layers, limit, manager.layers_from_file),  # the built-in defaults bare (answer 1, 12-17)
             *default_layers_lines(manager, layers, guard)]
    packages = list(config.get("forbidden_packages") or [])
    if packages:
        lines.append(f"No file may import {_packages(packages, limit)}.")
    aside = manager.size_overrides_set_aside  # the fact the result's note says (1c), kept once by the manager
    size_line = size_sentences(guard)[0] if size_line is None else size_line
    lines += [size_line, *size_override_lines(config, _listed, limit, aside)]
    lines += [stated.line for stated in state_lines(guard)]  # the pass rule with the state's sentences (L3); A3
    lines += instruction_lines(getattr(guard, "_checker", None), _value)  # a usable baseline (design ruling 11)
    lines += scope_lines(list(config.get("scope") or []), lambda items: _listed(items, limit))  # answer 36
    lines += exemptions_line(list(config.get("exemptions") or []), limit)  # each with its checks (W19, D9)
    lines += section_lines(config, guard.languages, lambda items: _listed(items, limit))
    lines.append(f"Workflow: {_WORKFLOW} {_SESSION_RULES}")
    return lines


def server_instructions(guard: Optional[Headrace], client_roots: bool = False) -> str:
    """The instructions of the initialize result: a plain-English summary of the rules in effect (rules file, layers,
    forbidden packages, size limits, pass threshold, scope, exemptions, dangerous calls, unused imports, the r section
    of an R project) and the workflow, sent once (U6: _SESSION_RULES), INSTRUCTIONS_MAX_CHARS characters at most with
    the path counted at mcp_sections.PATH_WIDTH (a longer path shown as its trailing part); the same rules give the same text, lists end "and N more". It never raises: when the rules cannot be summarized, one line says so. client_roots: the project is the client's workspace root, and a first sentence says so (A8.9)."""
    with at_fixed_width():  # the path counts at PATH_WIDTH (AZ13-5; the designer's answer 9 of 2026-12-05)
        lead = [workspace_sentence(guard.project_path)] if client_roots and isinstance(guard, Headrace) else []
    try:
        with at_fixed_width():  # what is sent of the lines when they do not all fit: mcp_fitting
            sizes = size_sentences(guard)  # the size sentence's plain and long forms, worked out once
            lines = fitted_lines(guard, lambda limit, long: lead + _instruction_lines(guard, limit, bool(lead), long,
                                                                                      sizes[0]),
                                 INSTRUCTIONS_MAX_CHARS, sizes)
            text = _fitted(lines, INSTRUCTIONS_MAX_CHARS)
        return shown_in(text, guard.project_path)
    except Unsendable as e:  # the last net refused a line: the rules were read, and the text says why it is not sent
        write_log(f"the MCP instructions are not sent: {e}", "warning")
        with at_fixed_width():
            named = project_named(guard.project_path) if not lead else "this project"
        text = "\n".join(lead + [f"{UNSENT_SUMMARY}; {_WORKFLOW}".replace("this project", named, 1)])
        return shown_in(text[:INSTRUCTIONS_MAX_CHARS], guard.project_path)
    except Exception as e:  # a summary must never stop the server from answering initialize
        write_log(f"cannot summarize the rules for the MCP instructions: {type(e).__name__}: {e}", "warning")
        with at_fixed_width():  # the path counts at PATH_WIDTH here too, shown at it (L3 of mcp-13's review)
            named = project_named(guard.project_path) if isinstance(guard, Headrace) and not lead else "this project"
        text = "\n".join(lead + [_UNREADABLE_RULES.replace("this project", named, 1)])[:INSTRUCTIONS_MAX_CHARS]
        return shown_in(text, guard.project_path) if isinstance(guard, Headrace) else text


def _dispatch_method(req_id, method, params, guard, tools_registry):
    """Dispatch a method call"""
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
        if _session is not None:
            _session.on_initialize(params, version)
        write_response(req_id, {
            "protocolVersion": version,
            "serverInfo": {"name": "headrace", "version": __version__},
            "capabilities": {"tools": {"listChanged": False}},
            "instructions": server_instructions(guard, _session is not None and _session.roots.enabled),
        })
    elif method == "ping":
        write_response(req_id, {})
    elif method == "tools/list":
        if params.get("cursor") is not None:
            # The tool list is returned in full in one go; there is no pagination, so any cursor is invalid
            write_response(req_id, error={"code": INVALID_PARAMS, "message": "invalid cursor: all tools are returned in a single page"})
            return
        write_response(req_id, {"tools": listed(tools_registry, _session.version if _session is not None else None)})
    elif method == "tools/call":
        _handle_tool_call(req_id, params, guard, tools_registry)
    else:
        write_response(req_id, error={"code": METHOD_NOT_FOUND, "message": f"Method not found: {method}"})


# -- Post-tool Active Sensing & Background Self-Healing ---------------
_sensing_lock = threading.Lock()


def _schedule_post_call_sensing(guard: Any, sync: bool = False) -> None:
    """After a tool runs, schedule active sensing and incremental self-healing (asynchronously or synchronously)"""
    # Off by default: sensing and syncing after a call happen only when HEADRACE_AUTO_SENSING is turned on (mcp_switches)
    if not switch(AUTO_SENSING, False):
        return

    def _worker():
        if not _sensing_lock.acquire(blocking=False):
            return
        try:
            if hasattr(guard, "post_call_sensing_and_sync"):
                res = guard.post_call_sensing_and_sync()
                if isinstance(res, dict) and res.get("status") == "synced":
                    write_log(f"[Auto-Sensing] Self-healed: changes={res.get('changes_detected')}, sync={res.get('sync_result')}")
        except Exception as e:
            write_log(f"[Auto-Sensing] Background sensing error: {e}")
        finally:
            _sensing_lock.release()

    if sync:
        _worker()
    else:
        # Ruling F19: an interrupt is deferred over the creation, start and release; a failed start is logged after it
        t = failure = None
        try:
            with interrupt_deferred():
                try:
                    t = threading.Thread(target=_worker, daemon=True)
                    t.start()
                except Exception as e:
                    failure = f"{type(e).__name__}: {e}"
                del t  # also after a failed start: the object is released inside the deferral
        finally:
            if failure is not None:
                write_log(f"[Auto-Sensing] Background sensing could not start: {failure}")


def _input_schema(tool) -> Any:
    schema = tool.get_schema()
    return schema.get("inputSchema") if isinstance(schema, dict) else None


def _handle_tool_call(req_id, params, guard, tools_registry):
    """Handle a tool call: protocol-level errors use a JSON-RPC error; arguments that do not match inputSchema and tool execution failures use an isError result."""
    tool_name = params.get("name")
    args = {} if params.get("arguments") is None else params.get("arguments")
    if not isinstance(tool_name, str) or tool_name not in tools_registry:
        write_response(req_id, error={"code": INVALID_PARAMS, "message": f"unknown tool: {tool_name}"})
        return
    if not isinstance(args, dict):
        write_response(req_id, error={"code": INVALID_PARAMS, "message": "arguments must be an object"})
        return
    tool = tools_registry[tool_name]
    try:
        result, is_error, ran_on = _tool_answer(tool_name, tool, args, params, guard)
    except Exception as e:
        # The one boundary of a tool call (C01-7): what raises before the tool runs (the retry of a file it could not
        # load, the closed paths, the nested checkout) is the tool's isError, as a failure of the tool itself is
        write_log(f"Tool {tool_name} failed: {type(e).__name__}: {e}")
        result, is_error, ran_on = {"error": tool_failure(e, guard.project_path)}, True, guard
    write_response(req_id, tool_result(tool_name, result, is_error, _session.version if _session is not None else None))
    if ran_on is not None:
        _schedule_post_call_sensing(ran_on)


def _tool_answer(tool_name, tool, args, params, guard):
    """The result of one tool call, whether it is an error, and the guard it ran on (None when no workspace root is
    open: the tool does not run and nothing is sensed after it)"""
    if _session is not None:
        guard = retried(_session, _session.guard_for_call())  # a file it could not load, tried again (Q2)
        if _session.roots.closed:
            # No open workspace root (follow-up tail T8): the tool does not run; answered as an argument error
            return {"error": NO_OPEN_ROOT}, True, None
    problem = validate_arguments(_input_schema(tool), args, tool_name)
    nested = None if problem or closed_here(tool_name, guard, args) else nested_call(_session, tool_name, guard, args)
    if problem:
        # Do not run the tool on invalid arguments; return a tool error instead so the caller (the model) can correct them
        return argument_error(problem), True, guard
    if nested is not None and nested.error is not None:
        return nested.named({"error": nested.error}), True, guard
    if nested is not None:
        guard, args = retried(_session, nested.guard), nested.args
    try:
        # One tool call is one check operation (the files read for a package's names are checked once in it)
        version = _session.version if _session is not None else None  # one call of the opinion's budget (Q4)
        with road(), progress_reported(params, getattr(guard, "_scanner", None),
                                                                         _emit, version):
            if _session is not None:  # what chose the root of this call's guard (letter 10 (a), row N-223)
                _session.tell(guard, nested=nested is not None)
            result = tool.execute(guard, args)
        is_error = is_error_result(result)
        result = result if is_error else with_notes(tool_name, guard, result, _session)
        result = result if nested is None else nested.named(result)
    except Exception as e:
        write_log(f"Tool {tool_name} failed: {type(e).__name__}: {e}")
        result = {"error": tool_failure(e, guard.project_path)}  # the state's sentence, as the project names it
        is_error = True
    return result, is_error, guard


def main():
    """MCP server entry point"""
    # stdout carries protocol messages only while it runs: real_stdout is the protocol's writer and sys.stdout points at
    # stderr; both are put back as they were when it returns or raises, so a caller in the same process is left as it was
    global real_stdout
    saved = real_stdout, sys.stdout
    real_stdout = sys.stdout
    sys.stdout = sys.stderr
    try:
        _serve_main()
    finally:
        real_stdout, sys.stdout = saved


def _serve_main():
    """main() with stdout set aside: the descriptor wall, the guard, the tools, then serve"""
    # If the interpreter dies from a fatal error (e.g. a segfault), leave a Python traceback on stderr; stdout carries protocol messages only.
    # Skip this when stderr is closed (sys.__stderr__ is None) or unsupported; that must not stop the server from starting
    if sys.__stderr__ is not None:
        try:
            faulthandler.enable(file=sys.__stderr__)
        except (RuntimeError, ValueError, OSError, AttributeError):
            pass
    write_log(f"Headrace MCP Server v{__version__} starting...")
    # MCP protocol handling: read stdin as bytes, independent of the locale, from a private descriptor, set up first,
    # so that the wall stands before the guard is built and detection reads manifests (independent of the one reader)
    protocol = protocol_input()

    try:
        guard = create_guard_from_env()
    except ProjectPathError as e:
        # Handle no requests at all: the caller sees "the server did not start", not a server that silently checks nothing
        write_log(str(e), "error")
        sys.exit(2)

    tools = get_all_tools()  # register all tools
    tools_registry = {tool.get_name(): tool for tool in tools}
    
    write_log(f"Registered {len(tools_registry)} tools")
    write_log(f"Project: {guard.project_path}")
    write_log(languages_log_line(guard))
    
    serve(protocol, guard, tools_registry)


def protocol_input():
    """The stream the protocol is read from: a duplicate of descriptor 0, which is then pointed at the null device, so
    that a file of the repository opened as /dev/stdin (or /dev/fd/0) and a child process that inherits standard input
    read an empty file, never the client's messages (line R-C of 2026-12-12). Standard input as it is when it is not
    descriptor 0 (a stream put in its place) or the descriptors cannot be moved"""
    fallback = getattr(sys.stdin, "buffer", None) or sys.stdin
    try:
        if fallback.fileno() != 0:
            return fallback
        private = os.dup(0)
    except (AttributeError, OSError, ValueError):  # io.UnsupportedOperation is an OSError and a ValueError
        return fallback
    try:
        null = os.open(os.devnull, os.O_RDONLY)
        try:
            os.dup2(null, 0)
        finally:
            os.close(null)
    except OSError:
        os.close(private)
        return fallback
    return os.fdopen(private, "rb")


def serve(stream, guard: Headrace, tools_registry: Dict, max_message_bytes: Optional[int] = None) -> None:
    """Handle messages from the input stream until EOF; any exception from a single message is only logged to stderr and does not end the loop."""
    global _session
    limit = MAX_MESSAGE_BYTES if max_message_bytes is None else max_message_bytes

    def handle(parsed: Optional[Parsed]) -> None:
        try:
            handle_parsed(parsed, guard, tools_registry)
        except Exception as e:
            write_log(f"error while handling a message: {type(e).__name__}: {e}", "error")

    _session = McpSession(guard, _guard_at, allow_roots=not os.environ.get("HEADRACE_PROJECT"))
    try:
        read_and_handle(stream, limit, handle, _session.roots, _emit)
    finally:
        _session = None

if __name__ == "__main__":
    main()
