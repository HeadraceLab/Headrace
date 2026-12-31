"""Every road collects the refusals of the files its readers do not use (line R-C; the lead's ruling A of 2026-12-18,
conditions 2 and 4, and his word on the switch): with repository_files.UNCOLLECTED_RAISES on, a refusal of a kind
named in the result met with no collector in hand raises (Uncollected, a BaseException no road's handler turns into an
answer), so an owner or a road that forgot to collect is found. The roads are TAKEN FROM THE PRODUCT'S REGISTRIES (the
command line's table of commands, the MCP server's tools, the facade's public methods), not typed here: a new command,
tool or method is walked without anyone adding it. An entry point that is not walked is named in NOT_WALKED with its
reason, and a test holds that every name there is one of the registry's. With the switch off (the product), the same
refusal is said as on main and never raises, and a refusal of a named kind met with no collector in hand leaves a
line of its own in the log, for every named kind (the lead's ruling 7 of brief w73, the fourth look's F8).
The test covers two axes, not their product (ruling 7 (b)): every road with one kind (Cargo.toml, here), and every
named kind on one road, the check road (tests/test_every_named_kind_named_on_the_check_road.py, derived from the
kinds)."""
import inspect
import io
import json
import logging
import subprocess
import sys

import pytest

from headrace import Headrace, cli, repository_files
from headrace.tools import get_all_tools

CARGO = "cannot read Cargo.toml: not a regular file; its crates are not used to resolve Rust imports"

# The arguments a road needs to be walked (the registry decides which roads exist; this table only fills them in)
CLI_ARGS = {
    "check": ["check", "."], "pre-commit": ["pre-commit"], "report": ["report", "--format", "json"],
    "visualize": ["visualize"], "trend": ["trend"], "baseline": ["baseline"], "benchmark": ["benchmark"],
    "sync": ["sync", "status"],
}
MCP_ARGS = {
    "check_new_code": {"file_path": "src/lib.rs", "code": "pub fn b() -> i32 { 2 }\n"},
    "check_file": {"file_path": "src/lib.rs"},
    "pre_flight_check": {"file_path": "src/lib.rs", "code": "pub fn b() -> i32 { 2 }\n"},
    "check_naming": {"code": "pub fn b() -> i32 { 2 }\n", "file_path": "src/lib.rs"},
    "check_dependency": {"source": "src/lib.rs", "target": "src/lib.rs"},
    "explain_violation": {"violation_type": "dependency", "message": "x"},
    "enforcement_check": {"file_path": "src/lib.rs", "content": "pub fn b() -> i32 { 2 }\n"},
    "safe_write": {"file_path": "src/new.rs", "content": "pub fn c() -> i32 { 3 }\n"},
    "enforcement_config": {"action": "get"},
}
API_ARGS = {
    "check_file": ("src/lib.rs",), "check_new_code": ("src/lib.rs", "pub fn b() -> i32 { 2 }\n"),
    "check_bytes": ("src/lib.rs", b"pub fn b() -> i32 { 2 }\n"), "auto_check": ("src/lib.rs", "pub fn b() {}\n"),
    "check_file_incremental": ("src/lib.rs",), "check_naming": ("pub fn b() {}\n", "src/lib.rs"),
    "naming_skips": ("pub fn b() {}\n", "src/lib.rs"), "skipped_checks": ("src/lib.rs", "pub fn b() {}\n"),
    "in_scope": ("src/lib.rs",), "is_gitignored": ("src/lib.rs",), "left_out": ("src/lib.rs",),
    "normalize_path": ("src/lib.rs",), "rules_for": ("src/lib.rs",), "rules_for_language": ("rust",),
    "dependency_diagram": ("deps",),
}
# The entry points not walked, each with its reason
NOT_WALKED = {
    "cli init": "writes the rules files and asks no reader of a named kind beyond detection, which the guard collects",
    "cli hooks": "installs Git hooks: it writes into .git and checks nothing",
    "cli rules": "reads and checks the rules files only (rules_file, no kind named in the result)",
    "cli graph": "validates a graph.json given by path (graph_json_validate, not named)",
    "mcp graph_json_visualize": "reads graphify-out/graph.json only (graph_json, not named)",
    "mcp graph_json_cycles": "reads graphify-out/graph.json only (graph_json, not named)",
    "mcp graph_json_edge_types": "reads graphify-out/graph.json only (graph_json, not named)",
    "mcp sync_import": "needs an export file of a team; it reads that file (named_input, not named)",
    "api make_result": "builds a result from violations given to it; it reads nothing",
    "api set_violation_callback": "stores a callback; it reads nothing",
    "api enable_auto_sync": "switches a setting; it reads nothing",
    "api operation": "a context manager of the check operation, opened by road()",
    "api scan_snapshot": "a context manager that holds the scan results; the roads that use it are walked",
    "api invalidate_cache": "drops the cached scan; it reads nothing",
    "api sync": "the team sync object (an attribute holder), walked through mcp sync_status and cli sync",
}


# The MCP tools whose error is the expected answer to the arguments of MCP_ARGS, each with its reason: none (every
# walked tool must answer without error, so that no tool passes the note's check by an error of the test's own
# arguments: the fifth look's F3, the lead's ruling 4 of brief w75)
ERROR_EXPECTED: dict = {}
# The MCP tools whose answer is not a result built from the scan's map or from detection, each with its reason
NOT_A_RESULT = {
    "check_naming": "a check of the code given to it that reads neither the scan's map nor a file of the project",
    "explain_violation": "an explanation of a kind of finding: text of the product, no result of the project",
    "benchmark": "a measurement of the guard's own speed, not a result of the project",
    "sync_status": "the state of the sync files, read from them; nothing is built from the scan's map",
    "enforcement_status": "the state of the enforcement settings, read from them; no result of the project",
    "enforcement_config": "the enforcement settings themselves (action get), read from the configuration; no result of "
                          "the project",
    "scan_trend": "the size snapshots recorded by earlier scans (history.jsonl), not the scan's map in hand",
}


def _cli_commands():
    parser = cli.create_parser()
    action = next(a for a in parser._actions if a.__class__.__name__ == "_SubParsersAction")
    return list(action.choices)


def _mcp_tools():
    return [tool.get_name() for tool in get_all_tools()]


def _api_methods():
    return [name for name, member in inspect.getmembers(Headrace) if not name.startswith("_") and callable(member)]


ROADS = ([("cli", n) for n in _cli_commands()] + [("mcp", n) for n in _mcp_tools()]
         + [("api", n) for n in _api_methods()])


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A Rust project whose Cargo.toml is a directory (refused, a kind named in the result), with a Python file"""
    root = tmp_path / "p"
    subprocess.run(["git", "init", "-q", str(root)], check=True)  # a real one: safe_write refuses over one git cannot use
    (root / "src").mkdir()
    (root / "src" / "lib.rs").write_text("pub fn a() -> i32 { 1 }\n", encoding="utf-8")
    (root / "a.py").write_text("X = 1\n", encoding="utf-8")
    (root / "Cargo.toml").mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    return root


@pytest.fixture
def switch(monkeypatch):
    monkeypatch.setattr(repository_files, "UNCOLLECTED_RAISES", True)


def test_every_name_not_walked_is_an_entry_point_of_a_registry_with_a_reason():
    known = {f"{kind} {name}" for kind, name in ROADS}
    assert set(NOT_WALKED) <= known, sorted(set(NOT_WALKED) - known)
    assert all(reason.strip() for reason in NOT_WALKED.values())


@pytest.mark.parametrize("kind, name", [road for road in ROADS if f"{road[0]} {road[1]}" not in NOT_WALKED],
                         ids=lambda value: str(value))
def test_every_road_collects_the_refusal_of_a_named_kind(project, switch, monkeypatch, capsys, kind, name):
    """The road runs to its end with the switch on (no refusal met outside a collector)"""
    if kind == "cli":
        assert name in CLI_ARGS, f"cli {name}: give its arguments in CLI_ARGS or a reason in NOT_WALKED"
        monkeypatch.setattr(sys, "argv", ["headrace", *CLI_ARGS[name]])
        try:
            cli.main()
        except SystemExit:
            pass
        out = capsys.readouterr().out
        if name in ("check", "report"):
            assert CARGO in out, out
    elif kind == "mcp":
        from headrace import mcp_server
        monkeypatch.setattr(mcp_server, "_schedule_post_call_sensing", lambda guard: None)
        out = io.StringIO()
        monkeypatch.setattr(mcp_server, "real_stdout", out)
        registry = {tool.get_name(): tool for tool in get_all_tools()}
        mcp_server._handle_tool_call(1, {"name": name, "arguments": MCP_ARGS.get(name, {})}, Headrace(str(project)),
                                     registry)
        answer = json.loads(out.getvalue().strip().splitlines()[-1])
        assert bool(answer.get("result", {}).get("isError")) is (name in ERROR_EXPECTED), answer
        if not answer.get("result", {}).get("isError") and name not in NOT_A_RESULT:
            # every tool whose answer is a result built from the scan's map or detection names the refusal (ruling 4)
            assert CARGO in json.dumps(answer), answer
    else:
        method = getattr(Headrace(str(project)), name)
        parameters = [p for p in inspect.signature(method).parameters.values()
                      if p.default is inspect.Parameter.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
        if parameters:
            assert name in API_ARGS, f"api {name}: give its arguments in API_ARGS or a reason in NOT_WALKED"
        result = method(*API_ARGS.get(name, ()))
        if name in ("check_file", "check_new_code", "check_bytes"):
            assert CARGO in result.skipped_checks, result.skipped_checks


def test_with_the_switch_off_a_refusal_outside_a_collector_is_said_and_never_raises(tmp_path, caplog):
    """The product: no collector in hand, the refusal is said as on main (a WARNING-road kind by the reader) and the
    call returns"""
    (tmp_path / "Cargo.toml").mkdir()
    assert repository_files.UNCOLLECTED_RAISES is False
    with caplog.at_level(logging.WARNING, logger="headrace"):
        read = repository_files.read_repository_file(tmp_path, "Cargo.toml", repository_files.FILE_KINDS["go_work"]
                                                     ._replace(what="its crates are not used to resolve Rust imports"))
    assert read.data is None
    assert CARGO in [record.getMessage() for record in caplog.records]


NO_COLLECTOR = "a refusal of a named kind with no collector in hand: "


@pytest.mark.parametrize("kind", sorted(name for name, row in repository_files.FILE_KINDS.items() if row.named))
def test_with_the_switch_off_every_named_kinds_refusal_outside_a_collector_leaves_its_line(tmp_path, caplog, kind):
    """For every named kind, a refusal met with no collector in hand is not silent: the reader leaves the line
    "a refusal of a named kind with no collector in hand: <its words>" in the log (the fault, for the next owner who
    forgets), whatever road the kind's own warning takes, and the call returns (ruling 7 (a), derived from the kinds)"""
    row = repository_files.FILE_KINDS[kind]
    name = next((name for name in row.names if "*" not in name), "A" + row.names[0].lstrip("*"))
    (tmp_path / name).mkdir()
    with caplog.at_level(logging.DEBUG, logger="headrace"):
        read = repository_files.read_repository_file(tmp_path, name, row)
    assert read.data is None
    said = [record.getMessage() for record in caplog.records if record.getMessage().startswith(NO_COLLECTOR)]
    assert said == [f"{NO_COLLECTOR}cannot read {name}: not a regular file; {row.what}"], said


def test_with_the_switch_on_a_refusal_outside_a_collector_raises(tmp_path, switch):
    (tmp_path / "Cargo.toml").mkdir()
    with pytest.raises(repository_files.Uncollected):
        repository_files.read_repository_file(tmp_path, "Cargo.toml", repository_files.FILE_KINDS["cargo_manifest"])
