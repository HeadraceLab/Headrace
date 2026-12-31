"""The cases of the row one-answer beyond `.headrace` (IT-2 of the queue): each entry point of the program's tables
(conformance.state_reach_inventory) with each directory it reads to answer, put in the three ways a directory cannot
be told (mode 0, a symbolic link that leads nowhere, a link loop): the project path itself, `.git` and its hooks
directory, a directory on the way to a file an argument names, the directory of a graph.json, of a named baseline, of
the trend's history, of an output, of a rules file named by --config. A case holds when the three answers are one
(conformance.state_ways.told) and, where the entry point needs the directory to answer (Case.stated), the answer
names the state of that directory in the one function's words (headrace.unsearchable), never a pass, "not there" or
"0 files" in silence."""
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Dict, NamedTuple, Tuple

import yaml

GIT = ("git", "-c", "user.name=grid", "-c", "user.email=grid@example.com")
GRAPH = {"directed": True, "multigraph": False, "graph": {}, "nodes": [{"id": "a.py"}, {"id": "b.py"}],
         "links": [{"source": "a.py", "target": "b.py", "relation": "imports"}]}
BAD = "def bad_value(text):\n    return eval(text)\n"
NEW = "def new_value():\n    return 1\n"
# The kinds of a case (the lead's rulings on IT-2 of 2026-12-03): READ, the entry needs the directory to answer: its
# three answers are one and name the directory's state; OWN, Headrace writes a file of its own under the directory: it
# does not write through a link that leads nowhere (the hardening of its own files), so the three ways refuse alike,
# nothing written, the state's sentence said, exit 2 at the command line; RESOLVED, a write of the project's files for
# an agent: judged and written by the resolved path (the designer: "a name not yet there; links resolved"), so mode 0
# and a loop refuse alike and a link that leads nowhere is written at its target; SILENT, the directory is not what the
# answer is about (its reason beside the case): the three answers are one
READ, OWN, RESOLVED, SILENT = "read", "own", "resolved", "silent"
WRITE_REASONS = {OWN: "Headrace's own writers do not write through a link that leads nowhere",
                 RESOLVED: "judged and written by the resolved path (the designer's text on safe_write: 'a name not yet "
                           "there; links resolved'; the lead's ruling (b))"}
PROJECT = "plain"  # the project's directory name (conformance.states): the cases of the project path itself name it from
# its parent


class Case(NamedTuple):
    entry: str  # a key of state_reach_inventory.inventory()
    argument: str  # the argument whose path leads through the directory ("" a directory the entry reads of its own)
    directory: str  # put in the three ways, relative to the project ("" the project path itself)
    call: Tuple  # the command line's argv ({p}: the project as named), a tool's arguments (a dict), or an API call
    prepare: Tuple[str, ...] = ()
    cwd: str = ""  # where it runs, relative to the project (".." its parent)
    kind: str = "read"  # READ, OWN, RESOLVED or SILENT (below)
    env: Tuple[Tuple[str, str], ...] = ()

    @property
    def cell(self) -> str:
        call = " ".join(self.call) if isinstance(self.call, tuple) else json.dumps(self.call, sort_keys=True)
        return f"reach:{self.entry}|{self.argument or '-'}|{call}|@{self.directory or PROJECT}"


def _root_cli(command: str, *argv: str, prepare=()) -> Case:
    return Case(f"cli:{command}", "file" if command == "graph validate" else "path", "", argv, prepare, "..")


ROOT = (_root_cli("check", "check", "{p}"), _root_cli("report", "report", "{p}"),
        *(_root_cli(f"sync {action}", "sync", action, "--path", "{p}") for action in ("status", "import", "export", "auto")),
        _root_cli("benchmark", "benchmark", "{p}", "--iterations", "1"), _root_cli("visualize", "visualize", "{p}"),
        *(_root_cli(f"hooks {action}", "hooks", action, "--path", "{p}") for action in ("status", "install", "uninstall")),
        _root_cli("init", "init", "{p}"), _root_cli("rules check", "rules", "check", "{p}"),
        _root_cli("trend", "trend", "{p}"), _root_cli("baseline", "baseline", "{p}"),
        _root_cli("graph validate", "graph", "validate", "{p}/data/g.json", prepare=("graph",)),
        Case("env:HEADRACE_PROJECT", "value", "", ("server",), (), "..", env=(("HEADRACE_PROJECT", "{p}"),)),
        *(Case(f"api:{name}", "project_path", "", (name,), ("graph",), "..") for name in (
            "Headrace.__init__", "ProjectScanning.__init__", "ProjectScanner.__init__", "GraphJsonReader.__init__",
            "DataSync.__init__", "SyncManager.__init__", "safe_write_file")),
        # the rules in effect (ConfigManager, the enforcement layer's status) and a visualizer or None (its contract):
        # no answer about the project's files; the three must be one
        *(Case(f"api:{name}", "project_path", "", (name,), ("graph",), "..", kind=SILENT) for name in (
            "ConfigManager.__init__", "create_visualization_from_graph_json", "EnforcementLayer.__init__",
            "get_enforcement")))

PKG = (Case("cli:check", "path", "pkg", ("check", "pkg/bad.py"), ("pkg",)),
       Case("cli:check", "path", "pkg", ("check", "pkg"), ("pkg",)),
       Case("cli:report", "path", "pkg", ("report", "pkg"), ("pkg",)),
       Case("cli:baseline", "path", "pkg", ("baseline", "pkg"), ("pkg",)),
       Case("cli:baseline", "only", "pkg", ("baseline", "--force", "--only", "pkg"), ("pkg", "baseline")),
       Case("cli:baseline", "moved", "pkg", ("baseline", "--update", "--moved", "pkg/bad.py", "pkg/new.py"),
            ("pkg", "baseline")),
       *(Case(f"tool:{name}", key, "pkg", {key: value}, ("pkg",)) for name, key, value in (
           ("check_file", "file_path", "pkg/bad.py"), ("check_project", "path", "pkg"),
           ("check_project", "path", "pkg/bad.py"), ("scan_project", "path", "pkg"),
           ("check_dependency", "source", "pkg/bad.py"), ("suggest_refactoring", "path", "pkg"),
           ("visualize_dependencies", "path", "pkg"), ("dependency_report", "path", "pkg"))),
       *(Case(f"api:{name}", "file_path", "pkg", (name,), ("pkg",)) for name in (
           "Headrace.check_file", "Headrace.check_file_incremental", "EnforcementLayer.check_after_write")),
       # the links the scan did not enter under a directory (queue row AZ14-2; links-named, round 4)
       Case("api:Headrace.links_not_entered", "path", "pkg", ("Headrace.links_not_entered",), ("pkg",)),
       # the directories a file switched off under a directory (design K5, line L1)
       Case("api:Headrace.directories_not_entered", "path", "pkg", ("Headrace.directories_not_entered",), ("pkg",)),
       # the checks and writes of a new name (the tools' own are the row's write: cells)
       *(Case(f"api:{name}", "file_path", "pkg", (name,), ("pkg",), kind=RESOLVED) for name in (
           "Headrace.check_new_code", "EnforcementLayer.check_before_write", "EnforcementLayer.safe_write",
           "safe_write_file")))

# H1 of the review of IT-2 (round 2): nine arguments once excused as a spelling or a part are read as paths
NAMED = (*(Case(f"api:{name}", key, "pkg", (name,), ("pkg",)) for name, key in (
    ("Headrace.dependency_diagram", "path"), ("Headrace.normalize_path", "file_path"), ("Headrace.unread_files", "path"),
    ("Headrace.skipped_checks", "file_path"), ("ProjectScanner.parse_path", "rel_path"),
    ("ProjectScanner.scan_files", "rel_paths"), ("ProjectScanner.get_function_body", "file_path"),
    ("benchmark_guard", "test_files"))),
         Case("api:Headrace.auto_check", "file_path", "pkg", ("Headrace.auto_check",), ("pkg",), kind=RESOLVED))

DATA = (Case("cli:visualize", "graph_json", "data", ("visualize", ".", "--source", "graph-json", "--graph-json",
                                                     "data/g.json"), ("graph",)),
        Case("cli:visualize", "graph_json", "data", ("visualize", ".", "--type", "edge-types", "--graph-json",
                                                     "data/g.json"), ("graph",)),
        Case("cli:graph validate", "file", "data", ("graph", "validate", "data/g.json"), ("graph",)),
        *(Case(f"tool:{name}", "graph_json_path", "data", {"graph_json_path": "data/g.json"}, ("graph",))
          for name in ("graph_json_visualize", "graph_json_cycles", "graph_json_edge_types", "sync_import")),
        *(Case(f"api:{name}", "graph_json_path", "data", (name,), ("graph",)) for name in (
            "GraphJsonReader.load", "DataSync.import_graph_json")),
        Case("api:create_visualization_from_graph_json", "graph_json_path", "data",
             ("create_visualization_from_graph_json",), ("graph",), kind=SILENT))

KEPT = tuple(Case(entry, "", "kept", call, ("kept",), kind=kind) for entry, call, kind in (
    ("cli:check", ("check", "."), READ), ("cli:baseline", ("baseline",), OWN),
    ("cli:baseline", ("baseline", "--update"), READ), ("cli:baseline", ("baseline", "--force"), OWN),
    ("tool:check_file", {"file_path": "src/case.py", "known": True}, READ)))

GIT_DIRS = (*(Case(f"cli:hooks {action}", "", directory, ("hooks", action), ("hooks",),
                   kind=OWN if action == "install" else READ)
              for directory in (".git", ".git/hooks") for action in ("status", "install", "uninstall")),
            Case("cli:pre-commit", "", ".git", ("pre-commit", "--staged")), Case("cli:pre-commit", "", ".git", ("pre-commit",)),
            Case("cli:check", "base", ".git", ("check", ".", "--base", "HEAD"), ("hooks",)))

ELSEWHERE = (Case("cli:trend", "", ".headrace/cache", ("trend",), ("history",)),
             Case("tool:scan_trend", "", ".headrace/cache", {}, ("history",)),
             Case("cli:check", "", ".headrace/cache", ("check", "."), ("history",), kind=SILENT),
             Case("cli:report", "output", "out", ("report", ".", "--output", "out/r.md"), ("out",), kind=OWN),
             Case("cli:visualize", "output", "out", ("visualize", ".", "--output", "out/v.md"), ("out",), kind=OWN),
             # the export Headrace writes by default, .headrace/graph.json, with .headrace in the three ways
             *(Case(entry, "", ".headrace", call, (), kind=OWN) for entry, call in (
                 ("tool:sync_export", {}), ("tool:sync_auto", {}), ("cli:sync export", ("sync", "export")),
                 ("cli:sync auto", ("sync", "auto")))),
             Case("tool:sync_export", "output_path", ".headrace/out", {"output_path": ".headrace/out/g.json"}, ("headrace-out",),
                  kind=OWN),
             *(Case(f"api:{name}", "output_path", ".headrace/out", (name,), ("headrace-out",), kind=OWN) for name in (
                 "DataSync.export", "DataSync.export_graph_json", "SyncManager.export")),
             Case("cli:check", "config", "cfg", ("check", ".", "--config", "cfg/rules.yaml"), ("cfg",)),
             Case("cli:rules check", "config", "cfg", ("rules", "check", "--config", "cfg/rules.yaml"), ("cfg",)),
             Case("env:HEADRACE_CONFIG", "value", "cfg", ("server",), ("cfg",), env=(("HEADRACE_CONFIG", "cfg/rules.yaml"),)),
             # ConfigManager and EnforcementLayer.get_status answer the rules in effect: the state of a rules file is said
             # by every check result (the rules_file finding), which Headrace's cases hold
             Case("api:Headrace.__init__", "config_path", "cfg", ("Headrace.__init__",), ("cfg",)),
             *(Case(f"api:{name}", "config_path", "cfg", (name,), ("cfg",), kind=SILENT) for name in (
                 "ConfigManager.__init__", "EnforcementLayer.__init__")),
             # H1: .headrace the only marker of the project, a command run from below it
             Case("cli:check", "path", ".headrace", ("check", "bad.py"), ("pkg", "only-marker"), "pkg"),
             Case("cli:check", "path", ".headrace", ("check", "."), ("pkg", "only-marker"), "pkg"))

# The default of earlier versions in the three ways while the new default is there (IT-3 round 3, H-a): the sync reads
# the new default, asking its time and its kind (sync._mtime, sync._to_read); the old one is not read, so its state is
# not what the answer is about and the three answers are one
GRAPH_PLACE = (Case("cli:sync auto", "", "graphify-out", ("sync", "auto", "--force"), ("new-graph",), kind=SILENT),
               Case("tool:sync_auto", "", "graphify-out", {"force": True}, ("new-graph",), kind=SILENT))

# The walk for the sub-projects of other families (layer_subprojects._walk_down, line K4, row C06-17), started by the
# inference of layers when the project holds a Go module: a directory it lists, the ignored gen/, in the three ways
# is passed over as os.walk passed it over (mode 0: entered and not listed; a link that leads nowhere or a loop: no
# directory), and gen/ is not what the proposal is about, so the three answers are one
SUBPROJECTS = tuple(Case(entry, "", "gen", call, ("go-sub",), kind=SILENT) for entry, call in (
    ("tool:generate_rules", {}), ("cli:init", ("init", ".", "--force"))))

CASES: Tuple[Case, ...] = ROOT + PKG + NAMED + DATA + KEPT + GIT_DIRS + ELSEWHERE + GRAPH_PLACE + SUBPROJECTS
# The scan's walk does not enter a directory symbolic link, whatever it leads to (source_walk.walk_source_files; the
# lead's ruling on IT-2 of 2026-12-03): mode 0 is a directory it cannot list and warns of, while a live link, one
# that leads nowhere and a loop are one case, a link not entered, alike and silent, the live link's files not listed
WALK: Tuple[Case, ...] = (Case("cli:check", "path", "pkg", ("check", ".", "--format", "json"), ("pkg",)),
                          Case("tool:scan_project", "path", "pkg", {}, ("pkg",)),
                          Case("tool:check_project", "path", "pkg", {}, ("pkg",)))
# The target of a directory symbolic link in the three ways (links-named, round 4, ruling 2): the walk reaches the
# link app/lib -> ../lib and asks where it leads (source_links.link_not_entered); at mode 0 it leads to a directory the
# walk cannot list, through a link that leads nowhere or a loop it leads nowhere: in each way the link is named, with
# its state (inside, nowhere, nowhere)
TARGET: Tuple[Case, ...] = (Case("cli:check", "path", "lib", ("check", ".", "--format", "json"), ("linked",)),)


def _git(root: Path, *argv: str) -> None:
    subprocess.run([*GIT, "-C", str(root), *argv], check=True, capture_output=True)


def _rules(root: Path, **changes) -> None:
    held = root / ".headrace" / "rules.yaml"
    held.write_text(yaml.safe_dump({**yaml.safe_load(held.read_text(encoding="utf-8")), **changes}, sort_keys=False),
                    encoding="utf-8")


def prepare(root: Path, steps: Tuple[str, ...]) -> None:
    """The project's files a case needs, before the directory is put in its way"""
    from conformance.entry_calls import cli, quiet
    for step in steps:
        if step == "pkg":
            (root / "pkg").mkdir()
            (root / "pkg/bad.py").write_text(BAD, encoding="utf-8")
            _git(root, "add", "pkg")
        elif step == "graph":
            (root / "data").mkdir()
            (root / "data/g.json").write_text(json.dumps(GRAPH), encoding="utf-8")
        elif step in ("kept", "baseline"):
            if step == "kept":
                (root / "kept").mkdir()
                _rules(root, baseline={"file": "kept/baseline.json"})
            quiet(cli, root, "baseline")
        elif step == "hooks":
            _git(root, "commit", "-qm", "grid")
            quiet(cli, root, "hooks", "install")
        elif step == "history":
            quiet(cli, root, "check", ".")
        elif step == "out":
            (root / "out").mkdir()
        elif step == "new-graph":
            (root / ".headrace/external-graph.json").write_text(json.dumps(GRAPH), encoding="utf-8")
        elif step == "headrace-out":
            (root / ".headrace/out").mkdir()
        elif step == "cfg":
            (root / "cfg").mkdir()
            shutil.copy(root / ".headrace/rules.yaml", root / "cfg/rules.yaml")
        elif step == "linked":
            (root / "lib").mkdir()
            (root / "lib/value.py").write_text(NEW, encoding="utf-8")
            (root / "app").mkdir()
            os.symlink("../lib", root / "app/lib")
        elif step == "go-sub":
            (root / "svc").mkdir()
            (root / "svc/go.mod").write_text("module example.com/svc\n\ngo 1.21\n", encoding="utf-8")
            (root / "svc/main.go").write_text("package main\n\nfunc main() {}\n", encoding="utf-8")
        elif step == "only-marker":
            shutil.rmtree(root / ".git")
            (root / "pyproject.toml").unlink()


def _data(value):
    """A result as JSON can carry it (the scan's dictionaries by their counts, an object by its attributes)"""
    from headrace import to_dict
    if isinstance(value, dict) and "files" in value and "imports" in value:  # a scan
        return {"files": len(value["files"]), "warnings": value.get("warnings")}
    data = json.loads(json.dumps(value, default=lambda item: to_dict(item) if hasattr(item, "__dict__") else repr(item)))
    return {key: item for key, item in data.items() if key != "timestamp"} if isinstance(data, dict) else data


def _api(name: str, project: str, config: bool) -> Callable:
    """The call of the API entry name with the project named project (its path, or its name from the parent); config:
    with the rules file cfg/rules.yaml named"""
    import headrace
    from headrace.graph_json import GraphJsonReader
    p, rules = project, os.path.join(project, "cfg/rules.yaml")
    if config:
        return {"Headrace.__init__": lambda: headrace.Headrace(p, rules).check_file(os.path.join(p, "src/case.py")),
                "ConfigManager.__init__": lambda: headrace.ConfigManager(p, rules).get_layers_config(),
                "EnforcementLayer.__init__": lambda: headrace.EnforcementLayer(p, rules).get_status()}[name]
    return {
        "Headrace.__init__": lambda: headrace.Headrace(p).scan_project(),
        "ConfigManager.__init__": lambda: headrace.ConfigManager(p).get_layers_config(),
        "ProjectScanning.__init__": lambda: headrace.ProjectScanning(p, gitignore=None).scan(),
        "ProjectScanner.__init__": lambda: headrace.ProjectScanner(p, gitignore=None).scan(),
        "GraphJsonReader.__init__": lambda: _loaded(GraphJsonReader(p), "data/g.json"),
        "GraphJsonReader.load": lambda: _loaded(GraphJsonReader(p), "data/g.json"),
        "create_visualization_from_graph_json": lambda: repr(headrace.create_visualization_from_graph_json(
            p, "data/g.json")).split(" object at ")[0],
        "DataSync.__init__": lambda: headrace.DataSync(p).import_graph_json("data/g.json")[1],
        "DataSync.import_graph_json": lambda: headrace.DataSync(p).import_graph_json("data/g.json")[1],
        "SyncManager.__init__": lambda: headrace.SyncManager(p).get_sync_status(),
        "EnforcementLayer.__init__": lambda: headrace.EnforcementLayer(p).get_status(),
        "get_enforcement": lambda: headrace.get_enforcement(p).get_status(),
        "safe_write_file": lambda: headrace.safe_write_file("pkg/new_value.py", NEW, p),
        "Headrace.check_new_code": lambda: headrace.Headrace(p).check_new_code(os.path.join(p, "pkg/new_value.py"), NEW),
        "EnforcementLayer.check_before_write": lambda: headrace.EnforcementLayer(p).check_before_write(
            "pkg/new_value.py", NEW),
        "EnforcementLayer.safe_write": lambda: headrace.EnforcementLayer(p).safe_write("pkg/new_value.py", NEW),
        "Headrace.check_file": lambda: headrace.Headrace(p).check_file(os.path.join(p, "pkg/bad.py")),
        "Headrace.check_file_incremental": lambda: headrace.Headrace(p).check_file_incremental(os.path.join(p, "pkg/bad.py")),
        "EnforcementLayer.check_after_write": lambda: headrace.EnforcementLayer(p).check_after_write("pkg/bad.py"),
        "DataSync.export": lambda: headrace.DataSync(p).export(headrace.Headrace(p).scan_project(), ".headrace/out/g.json"),
        "DataSync.export_graph_json": lambda: headrace.DataSync(p).export_graph_json(headrace.Headrace(p).scan_project(),
                                                                                   ".headrace/out/g.json"),
        "SyncManager.export": lambda: headrace.SyncManager(p).export(headrace.Headrace(p), ".headrace/out/g.json"),
        **_named(p),
    }[name]


def _normalized(found):
    """normalize_path's answer: the relative path, and its violation's message (the rest of a violation is the same)"""
    return found[0], found[1].message if found[1] is not None else None


def _functions(info):
    """parse_path's answer by what it read: None (not there), else the number of its functions (a version's parser
    reads the same file alike)"""
    return None if info is None else len(info.functions)


def _named(p: str) -> Dict[str, Callable]:
    """The calls of NAMED (H1 of the review, round 2): each names pkg/bad.py or pkg"""
    import headrace
    bad = os.path.join(p, "pkg/bad.py")
    return {
        "Headrace.dependency_diagram": lambda: headrace.Headrace(p).dependency_diagram("t", "pkg")[1:],
        "Headrace.normalize_path": lambda: _normalized(headrace.Headrace(p).normalize_path(bad)),
        "Headrace.unread_files": lambda: headrace.Headrace(p).unread_files("pkg"),
        "Headrace.links_not_entered": lambda: [link.as_json() for link in headrace.Headrace(p).links_not_entered("pkg")],
        "Headrace.directories_not_entered": lambda: [reason.as_entry() for reason in
                                                     headrace.Headrace(p).directories_not_entered("pkg")],
        "Headrace.skipped_checks": lambda: headrace.Headrace(p).skipped_checks(bad, BAD),
        "Headrace.auto_check": lambda: headrace.Headrace(p).auto_check(bad, BAD),
        "ProjectScanner.parse_path": lambda: _functions(headrace.ProjectScanner(p, gitignore=None).parse_path(
            "pkg/bad.py")),
        "ProjectScanner.scan_files": lambda: [info.path for info in headrace.ProjectScanner(p, gitignore=None).scan_files(
            ["pkg/bad.py"])],
        "ProjectScanner.get_function_body": lambda: headrace.ProjectScanner(p, gitignore=None).get_function_body(
            Path(bad), "bad_value"),
        "benchmark_guard": lambda: len(headrace.benchmark_guard(headrace.Headrace(p), [Path(bad)], iterations=1).results) > 0,
    }


def _loaded(reader, given: str):
    return {"loaded": reader.load(given), "kind": reader.last_error_kind, "error": reader.last_error,
            "refusal": getattr(reader, "refusal", None)}


def call_of(case: Case, root: Path) -> Callable:
    """The call of case in the project root (prepared, the directory in its way)"""
    from conformance import entry_calls, state_rows
    where = root.parent if case.cwd == ".." else root / case.cwd
    named = PROJECT if case.cwd == ".." else str(root)
    env = {key: value.format(p=named) for key, value in case.env}
    if isinstance(case.call, dict):
        arguments = {**state_rows._tool_arguments(case.entry[5:]), **case.call}
        return lambda: entry_calls._request(root, "tools/call", {"name": case.entry[5:], "arguments": arguments})
    if case.entry.startswith("api:"):
        call = _api(case.entry[4:], named, case.argument == "config_path")
        return lambda: _in(where, env, lambda: _data(call()))
    if case.call == ("server",):
        return lambda: _in(where, {"HEADRACE_PROJECT": named, **env}, _server)
    argv = tuple(part.format(p=PROJECT) for part in case.call)
    return lambda: _in(where, env, lambda: _cli(where, argv))


def _cli(where: Path, argv: Tuple[str, ...]):
    """headrace argv in where, the variables of the case kept (entry_calls.cli clears the program's own)"""
    from conformance import entry_calls
    saved = entry_calls._TOOL_ENV
    entry_calls._TOOL_ENV = ()
    try:
        return entry_calls.cli(where, *argv)
    finally:
        entry_calls._TOOL_ENV = saved


def _server():
    """The MCP server's start as mcp_server.main makes it: a refusal ends it with its sentence and exit 2"""
    from conformance import entry_calls
    from headrace import mcp_server
    try:
        entry_calls.quiet(mcp_server.create_guard_from_env)
        return "started"
    except mcp_server.ProjectPathError as error:
        entry_calls._record("stderr", f"{error}\n")
        entry_calls._record("exit", 2)
        return ""


def _in(where: Path, env: Dict[str, str], call: Callable):
    """call() with the working directory where and the variables env (the program's others cleared), restored after"""
    from conformance.entry_calls import inside
    saved = {key: os.environ.get(key) for key in env}
    try:
        with inside(where):
            os.environ.update(env)
            return call()
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
