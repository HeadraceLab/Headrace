"""
CLI - command-line interface

Provides the headrace command-line tool with these subcommands:
    - check: check a project or a file
    - pre-commit: pre-commit check
    - report: generate a report
    - sync: data sync
    - benchmark: performance benchmark
    - visualize: generate visualization charts
    - hooks: manage Git hooks
    - init: create .headrace/rules.yaml and .headrace/enforcement.json
    - rules: lint the rules files and the enforcement layer configuration (check), or print their JSON Schema (schema)
    - trend: show the size trend snapshots that full scans record
    - baseline: write the project's known findings to .headrace/baseline.json
    - graph: check a graph.json file against format 1 (graph validate <file>)
"""

import sys
import argparse
from pathlib import Path
from typing import Optional

from .unsearchable import error_words
from ._version import __version__
from .benchmark import MAX_ITERATIONS
from .core_road import road
from .config_keys import LEVELS
from .languages import LANGUAGE_NAMES, normalize_languages
from .cli_init_parser import _add_init_args
from .layer_graph_infer import DEFAULT_LAYERS_FROM
from .guard import Headrace
from .sync import EXPORT_GRAPH_JSON, SyncManager, default_graph_json
from .cli_pipe_closed import StdoutWatch, flush_stdout
from .cli_plain import parsed_arguments, plain_output, plain_requested, replace_unencodable
from .cli_options import add_common_options, explicit_values
from .cli_cycles import warn_cut_edges
from .cli_commands import cmd_check, cmd_pre_commit, cmd_report, init_project, rules_check, show_trend, write_output
from .cli_commands import _project_dir
from .project_roots import BY_ARGUMENT, _find_project_root
from .cli_rules_schema import add_rules_args, check_refuses, schema_command
from .cli_graph import add_graph_args, graph_command, graph_path_refused, own_places_first
from .trend import DEFAULT_LIMIT, HISTORY_LIMIT
from .visible import visible, visible_lines

# Exit codes: 0 on success; 1 when the check fails or the operation fails; 2 on a usage error, a path that does
# not exist or is not a directory, an output file that cannot be written, or an internal error; 130 when interrupted
# (128 + SIGINT); 141 when the reader of standard output closed it early (128 + SIGPIPE, as a shell shows for a filter
# ended by a closed pipe), with no line on standard error
EXIT_OK, EXIT_FAILED, EXIT_ERROR = 0, 1, 2
EXIT_PIPE_CLOSED = 141


class _Parser(argparse.ArgumentParser):
    """The command line's parser. Every message argparse writes for a person (a value a converter or a choice refuses,
    an argument it does not know, a usage error of Headrace given to error()) is written through the one escape, on one
    line (invariant E): the one place for what a person typed, so a converter passes the typed text raw. argparse makes
    each subparser of the parent's class, so every command's parser is one"""

    def error(self, message):
        super().error(visible(message))


def create_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser"""
    parser = _Parser(
        prog="headrace",
        description="Headrace: a lightweight code architecture checker that does not depend on Git history",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    
    subparsers = parser.add_subparsers(dest="command", help="available commands")
    _add_check_args(subparsers)
    _add_pre_commit_args(subparsers)
    _add_report_args(subparsers)
    _add_sync_args(subparsers)
    _add_benchmark_args(subparsers)
    _add_visualize_args(subparsers)
    _add_hooks_args(subparsers)
    _add_init_args(subparsers)
    add_rules_args(subparsers)
    _add_trend_args(subparsers)
    _add_baseline_args(subparsers)
    add_graph_args(subparsers)
    add_common_options(parser, subparsers)  # --plain on every command (G-27); --external-commands on the checks
    return parser


def _add_check_args(subparsers):
    p = subparsers.add_parser("check", help="check a project or a file")
    p.add_argument("path", nargs="?", default=".", help="project path or file path")
    # The help lists the languages supported publicly; the other values are still accepted (option superset) and
    # will be announced in a later version
    p.add_argument("--language", "-l", metavar="LANGUAGE", type=_language_option, choices=_LanguageChoices(LANGUAGE_NAMES),
                   help="language: " + ", ".join(LANGUAGE_NAMES))
    p.add_argument("--config", "-c", help="rules file path")
    p.add_argument("--format", "-f", choices=["text", "json", "markdown", "sarif"], default="text",
                   help="output format (sarif: a SARIF log for code hosts)")
    p.add_argument("--severity", "-s", choices=list(LEVELS), default="info", help="minimum severity")
    p.add_argument("--no-baseline", action="store_true", help="count every finding, the known ones of the baseline too")
    p.add_argument("--base", metavar="REF", help="check only the files that differ from the git revision REF and the "
                                                 "untracked files git does not ignore")


def _add_pre_commit_args(subparsers):
    p = subparsers.add_parser("pre-commit", help="pre-commit check")
    p.add_argument("--staged", action="store_true", help="check the staged content about to be committed")


def _add_report_args(subparsers):
    p = subparsers.add_parser("report", help="generate a report")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--format", "-f", choices=["markdown", "json", "html"], default="markdown", help="report format")
    p.add_argument("--language", "-l", metavar="LANGUAGE", type=_language_option, choices=_LanguageChoices(LANGUAGE_NAMES),
                   help="language: " + ", ".join(LANGUAGE_NAMES))
    p.add_argument("--output", "-o", help="output file path")
    p.add_argument("--no-baseline", action="store_true", help="count every finding, the known ones of the baseline too")


def _add_sync_args(subparsers):
    p = subparsers.add_parser("sync", help="data sync")
    p.add_argument("action", choices=["export", "import", "status", "auto"], help="sync action")
    p.add_argument("--path", default=".", help="project path")
    p.add_argument("--force", action="store_true", help="force sync")


def _add_benchmark_args(subparsers):
    p = subparsers.add_parser("benchmark", help="performance benchmark")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--iterations", "-i", type=_iterations, default=5, help=f"number of iterations (1 to {MAX_ITERATIONS})")


class _LanguageChoices(tuple):
    """The choices of --language: the language names (as listed and iterated), holding every comma-separated list of
    them that _language_option gives"""

    def __contains__(self, value) -> bool:
        return isinstance(value, str) and all(tuple.__contains__(self, name) for name in value.split(","))


def _language_option(text: str) -> str:
    """--language accepts one language name or a comma-separated list of them, the primary first (names stripped and
    lower-cased, a repeated name counted once); the value is the names joined with commas (one name stays as it is
    today). An unknown name exits as a usage error"""
    try:
        names = normalize_languages(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None
    if not names:
        raise argparse.ArgumentTypeError(f"no language named; use {', '.join(LANGUAGE_NAMES)}")
    return ",".join(names)


def _bounded_int(text: str, maximum: int) -> int:
    """An option value that must be an integer in 1..maximum (the same range the MCP tool takes); anything else raises
    ArgumentTypeError, which exits as a usage error"""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be an integer: {text}") from None
    if not 1 <= value <= maximum:
        raise argparse.ArgumentTypeError(f"must be between 1 and {maximum}: {text}")
    return value


def _iterations(text: str) -> int:
    """--iterations accepts only integers in 1..MAX_ITERATIONS (same as the MCP tool); anything else exits as a
    usage error"""
    return _bounded_int(text, MAX_ITERATIONS)


def _add_visualize_args(subparsers):
    p = subparsers.add_parser("visualize", help="generate Mermaid diagrams")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--type", "-t", choices=["dependencies", "cycles", "edge-types"], default="dependencies", help="diagram type")
    p.add_argument("--source", choices=["scan", "graph-json"], default="scan", help="data source: scan is this tool's scan result, graph-json is a node-link graph.json")
    p.add_argument("--graph-json", dest="graph_json", help="graph path (default .headrace/external-graph.json)")
    p.add_argument("--output", "-o", help="output file path")


def _add_hooks_args(subparsers):
    p = subparsers.add_parser("hooks", help="manage Git hooks")
    p.add_argument("action", choices=["install", "uninstall", "status"], help="hook action")
    p.add_argument("--path", default=".", help="project path")


def _add_trend_args(subparsers):
    p = subparsers.add_parser("trend", help="show the size trend snapshots that full scans record")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--format", "-f", choices=["text", "json"], default="text", help="output format")
    p.add_argument("--limit", type=_trend_limit, default=DEFAULT_LIMIT,
                   help=f"number of most recent snapshots (1 to {HISTORY_LIMIT}, default {DEFAULT_LIMIT})")


def _add_baseline_args(subparsers):
    p = subparsers.add_parser("baseline", help="write the known findings to .headrace/baseline.json")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--update", action="store_true", help="remove the fixed findings and lower the measures; adds none")
    p.add_argument("--force", action="store_true", help="replace the baseline with the findings of today")
    p.add_argument("--only", action="append", metavar="PATH", help="with --force or --update: touch only the entries "
                   "of the files under PATH (may be given several times)")
    p.add_argument("--moved", nargs=2, action="append", metavar=("OLD", "NEW"), help="with --force or --update: OLD is at NEW")


def _trend_limit(text: str) -> int:
    """--limit accepts only integers in 1..HISTORY_LIMIT (same as the MCP tool); anything else exits as a usage
    error"""
    return _bounded_int(text, HISTORY_LIMIT)


def _load_graph_json(project: Path, graph_json_path: Optional[str] = None):
    """A visualizer of a node-link graph.json, or None after the reason (missing and unparsable told apart)"""
    from .graph_json import GraphJsonReader, GraphJsonVisualizer
    reader = GraphJsonReader(str(project))
    loaded = reader.load(graph_json_path)
    _warn_format(reader.format_note, reader.path_note)
    if loaded:
        return GraphJsonVisualizer(reader)
    shown = graph_json_path or default_graph_json(project)[0].as_posix()
    if reader.last_error_kind == "not_found":
        print(visible(f"❌ graph.json does not exist: {shown}"))
    else:  # a default that leads to Headrace's own export: nothing was parsed, its own sentence (reader.refusal)
        print(visible(f"❌ {reader.refusal}" if reader.refusal
                      else f"❌ graph.json cannot be parsed: {shown} ({reader.last_error})"))
    return None


def _warn_format(note: Optional[str], path_note: Optional[str] = None) -> None:
    """The path note of a reading without a path (info) and the format note (warning), one line each on stderr"""
    for level, line in (("info", path_note), ("warning", note)):
        if line:
            print(visible(f"{level}: {line}"), file=sys.stderr)


def _print_sync_status(status) -> None:
    """sync status: each file by its path (export, the graph sync import reads, marker) or why it cannot be examined"""
    _warn_format(None, status.get("path_note"))
    for label, key in (("Exported graph.json", "exported_graph_json"), ("External graph.json", "graph_json"),
                       ("Sync marker", "sync_marker")):
        state = f"{status[key + '_path']} {'exists' if status[key + '_exists'] else 'does not exist'}"
        print(visible(f"{label}: {status.get(key + '_error') or state}"))
    print("Needs sync: " + ("yes" if status["needs_sync"] else "no"))


def cmd_sync(args):
    """Execute sync command"""
    project = _project_dir(args.path)
    if project is None:
        return EXIT_ERROR
    manager = SyncManager(str(project))
    own_places_first(manager, args.action)  # status: its own places before the graph's, as the MCP tool (M-1)
    if args.action != "export" and graph_path_refused(project, None):
        return EXIT_ERROR  # every action but export reads the external graph: its place refused, exit 2 (AZL-50)
    if args.action == "status":
        _print_sync_status(manager.get_sync_status())
        
    elif args.action == "export":
        # Export only our own scan result: do not read the external graph and do not update the sync marker
        # (same as MCP sync_export)
        result = manager.sync.export(Headrace(str(project), root_taken_from=BY_ARGUMENT).scan_project())  # a person's command (CONFIG.md 18)
        if not result.success:
            print(visible(f"❌ {result.message}"))
            return EXIT_ERROR if result.details.get("cannot_tell") else EXIT_FAILED  # (L9)
        print(visible(f"✅ {result.message}"))
        print(f"   Nodes: {result.nodes_synced}, edges: {result.edges_synced}")
        warn_cut_edges(result.details.get("notes"))  # as graph.json's graph object says it
            
    elif args.action == "import":
        # Read-only: the external graph.json's size; a missing file and an unparsable one are told apart
        _, result = manager.sync.import_graph_json()
        _warn_format(result.details.get("format_note"), result.details.get("path_note"))
        if not result.success:
            print(visible(f"❌ {result.message}"))
            return EXIT_FAILED
        print(visible(f"✅ {result.message}"))
        print(f"   Nodes: {result.nodes_synced}, edges: {result.edges_synced}")
            
    elif args.action == "auto":
        result = manager.sync.auto(Headrace(str(project), root_taken_from=BY_ARGUMENT).scan_project(),
                                   force=args.force)  # a person's command
        _warn_format(result.success and result.details.get("format_note"), result.details.get("path_note"))
        if not result.success:
            print(visible(f"❌ {result.message}"))
            return EXIT_ERROR if result.details.get("cannot_tell") else EXIT_FAILED  # (L9)
        external_error = result.details.get("external_error")
        if external_error:
            # The export succeeded but reading the external graph failed: a warning overall. The combined
            # message already contains the failure reason, so it is not printed: the first line only reports the
            # export (the CLI always exports to the default location), and the failure reason is taken from the
            # structured external_error and appears only on the second line
            print(f"⚠️ exported to {EXPORT_GRAPH_JSON.as_posix()}, but the external graph could not be read:")
            print(visible(f"   ⚠️ {external_error}"))
        else:
            print(visible(f"✅ {result.message}"))
    
    return EXIT_OK


def cmd_benchmark(args):
    """Execute benchmark command"""
    project = _project_dir(args.path)
    if project is None:
        return EXIT_ERROR
    guard = Headrace(str(project), root_taken_from=BY_ARGUMENT)
    
    suite = guard.benchmark(iterations=args.iterations)
    
    print(visible(f"Benchmark results: {suite.name}"))
    print("-" * 50)
    
    for result in suite.results:
        print("\n" + visible(f"{result.name}:"))
        for line in result.stat_lines():
            print(visible(f"  {line}"))
    
    return EXIT_OK


def cmd_visualize(args):
    """Execute visualize command"""
    project = _project_dir(args.path)
    if project is None:
        return EXIT_ERROR
    graph_json = getattr(args, "graph_json", None)
    if (args.source == "graph-json" or args.type == "edge-types") and graph_path_refused(project, graph_json):
        return EXIT_ERROR
    from .guard_analysis import edge_note
    from .visualization import with_diagram_notes
    if args.source == "graph-json":
        visualizer = _load_graph_json(project, graph_json)
        if not visualizer:
            return EXIT_FAILED
        
        if args.type == "dependencies":
            mermaid = visualizer.generate_mermaid()
        elif args.type == "cycles":
            mermaid = visualizer.generate_circular_mermaid()
        else:
            mermaid = visualizer.generate_edge_type_mermaid()
        # the cut of the edges a graph.json Headrace wrote holds (its graph object's notes), in the diagram and where
        # it is seen
        mermaid = with_diagram_notes(mermaid, visualizer.reader.notes)
        warn_cut_edges(visualizer.reader.notes)
    else:
        guard = Headrace(str(project), root_taken_from=BY_ARGUMENT)
        mermaid = guard.visualize(args.type) if args.type in ("dependencies", "cycles") else None
        if mermaid is not None:
            warn_cut_edges(edge_note(guard))  # the diagram's edges cut (H2 of 2026-12-12), said where it is seen
        if mermaid is None:
            visualizer = _load_graph_json(project, graph_json)
            mermaid = visualizer.generate_edge_type_mermaid() if visualizer else None
            if mermaid:  # the cut a graph.json Headrace wrote holds, as above
                mermaid = with_diagram_notes(mermaid, visualizer.reader.notes)
                warn_cut_edges(visualizer.reader.notes)
            if not mermaid:
                print("❌ edge type visualization requires graph.json data")
                return EXIT_FAILED
    
    # held to the project's root found from its markers, as report holds its output (the second look's M1 (a))
    root = _find_project_root(project)
    return EXIT_OK if write_output(mermaid, args.output, "diagram generated", plain=False, project=root) else EXIT_ERROR


def cmd_hooks(args):
    """Execute hooks command"""
    from .cli_git import git_seconds
    from .hooks import GitHooks
    
    hooks = GitHooks(args.path, seconds=git_seconds())
    if hooks.path_error is not None:
        print(visible(f"error: {hooks.path_error}"), file=sys.stderr)
        return 2
    
    if args.action == "install":
        result = hooks.install()
        if result["success"]:
            print(visible_lines(f"✅ {result['message']}"))
        else:
            print(visible_lines(f"❌ {result['message']}"))
            return 1
            
    elif args.action == "uninstall":
        result = hooks.uninstall()
        if result["success"]:
            print(visible_lines(f"✅ {result['message']}"))
        else:
            print(visible_lines(f"❌ {result['message']}"))
            return 1
            
    elif args.action == "status":
        result = hooks.status()
        if result["success"]:
            print(visible_lines(result["message"]))
        else:
            print(visible_lines(f"❌ {result['message']}"))
            return 1
    return 0


def cmd_init(args):
    """Execute init command"""
    project = _project_dir(args.path)
    if project is None:
        return EXIT_ERROR
    return init_project(project, force=args.force, template=args.template,
                        enforcement=not getattr(args, "no_enforcement", False),
                        layers_from=getattr(args, "layers_from", DEFAULT_LAYERS_FROM),
                        single_file=getattr(args, "single_file", False), schema=getattr(args, "schema", False),
                        proposals=not getattr(args, "no_proposals", False))


def cmd_rules(args):
    """Execute rules command: rules check, or rules schema (cli_rules_schema)"""
    if args.action == "schema":
        return schema_command(args)
    project = None if check_refuses(args) else _project_dir(args.path)
    if project is None:
        return EXIT_ERROR
    return rules_check(project, config_path=args.config, format_type=args.format,
                       families=getattr(args, "families", False))


def cmd_trend(args):
    """Execute trend command"""
    project = _project_dir(args.path)
    if project is None:
        return EXIT_ERROR
    return show_trend(project, limit=args.limit, format_type=args.format)


def cmd_baseline(args):
    """Execute baseline command"""
    from .cli_baseline import baseline_command
    return baseline_command(args)


def main():
    """Command line entry point"""
    replace_unencodable()
    
    parser = create_parser()
    try:
        # --plain with --no-plain: a usage error; --external-commands takes a value only in its = form
        args = parsed_arguments(parser, explicit_values(sys.argv[1:]))
    except SystemExit as e:
        # argparse: 0 for --help / --version, 2 for a usage error (keep the original exit code)
        if e.code is None:
            return EXIT_OK
        return e.code if isinstance(e.code, int) else EXIT_ERROR
    
    if not args.command:
        parser.print_help()
        return EXIT_OK
    
    # Run the command
    commands = {
        "check": cmd_check,
        "pre-commit": cmd_pre_commit,
        "report": cmd_report,
        "sync": cmd_sync,
        "benchmark": cmd_benchmark,
        "visualize": cmd_visualize,
        "hooks": cmd_hooks,
        "init": cmd_init,
        "rules": cmd_rules,
        "trend": cmd_trend,
        "baseline": cmd_baseline,
        "graph": graph_command,
    }
    
    handler = commands.get(args.command)
    if not handler:
        parser.print_help()
        return EXIT_ERROR
    watch = StdoutWatch()  # a reader of standard output that left early, told apart from another broken pipe
    try:
        # One command is one check operation (the files read for a package's names are checked once in it)
        with watch, road(), plain_output(plain_requested(args)):  # one call: operation, budget (Q4), notes
            code = handler(args)
            flush_stdout()  # what is still buffered reaches the reader here, where a reader that left is told
        return EXIT_PIPE_CLOSED if watch.closed_early else code  # 141: standard output's reader left early
    except KeyboardInterrupt:
        print("error: interrupted", file=sys.stderr)
        return 130
    except Exception as e:  # internal error: print a single line, no traceback (tail-5 item 1: or a directory's sentence)
        print(visible(f"error: {error_words(e)}"), file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
