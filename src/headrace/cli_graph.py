"""
CLI graph - headrace graph validate <file>: whether the file is graph.json format 1 (graph_validate), for a program that
writes graph.json for Headrace to read

The text output (the default) is one line with the verdict, then a line for each problem shown and one with the
number of the rest, or the note; it follows the plain mode as every text for a person does (cli_plain). --format json
prints graph_validate's result as ASCII-only JSON, the same in either mode. Exit code 0 for a valid file, 1 for any
other (not valid, missing, too large, no JSON); argparse's 2 for a usage error. Split out of cli.py, which calls
add_graph_args and graph_command, and graph_path_refused before every reading of the external graph.
"""
import os
import sys
from typing import Optional

from .graph_json import default_graph_json
from .unsearchable import access_words, read_refusal
from .graph_validate import TOO_DEEP, TOO_LARGE, UNREADABLE, VALID, validate
from .utils import REFUSED_NAME_ERRNOS, count_noun, error_reason, json_output
from .visible import visible

EXIT_VALID, EXIT_NOT_VALID = 0, 1


def add_graph_args(subparsers) -> None:
    """The parser of headrace graph: its one action and the file"""
    p = subparsers.add_parser("graph", help="check a graph.json file against format 1 (graph validate <file>)")
    p.add_argument("action", choices=["validate"], help="graph action")
    p.add_argument("file", help="the graph.json file to check (any path; no project is read)")
    p.add_argument("--format", "-f", choices=["text", "json"], default="text", help="output format")


def _text(kind: str, result) -> str:
    shown = visible(result["file"])
    if kind == VALID:  # a note names the producer's generator: escaped, as every text of the file shown
        lines = [f"✅ {shown} is graph.json format 1: {count_noun(result['nodes'], 'node')}, "
                 f"{count_noun(result['links'], 'link')}"]
        return "\n".join(lines + [f"note: {visible(note)}" for note in result["notes"]])
    problems, total = result["problems"], result["problems_total"]
    if kind == UNREADABLE:  # the file could not be checked: its one sentence
        return f"❌ {problems[0]['message']}"
    if kind in (TOO_LARGE, TOO_DEEP):  # one problem line at the file (A4, the nesting limit)
        return f"❌ {shown}: {problems[0]['message']}"
    lines = [f"❌ {shown} is not graph.json format 1: {count_noun(total, 'problem')}"]
    lines += [f"  {problem['at']}: {problem['message']}" for problem in problems]
    if total > len(problems):
        lines.append(f"  and {total - len(problems)} more")
    return "\n".join(lines)


def graph_command(args) -> int:
    """headrace graph validate <file>"""
    kind, result = validate(args.file)
    print(json_output(result) if args.format == "json" else _text(kind, result))
    return EXIT_VALID if result["valid"] else EXIT_NOT_VALID


def own_places_first(manager, action: str) -> None:
    """For `sync status`: CannotTell raised when the status's own places (the export, the sync marker) cannot be told,
    asked before graph_path_refused, the order SyncManager.own_places_or_refused gives both doors of the status
    (IT-3's last look, M-1); nothing for any other action"""
    if action == "status":
        manager.own_places_or_refused()


def graph_path_refused(project, graph_json_path: Optional[str]) -> bool:
    """Whether what lies at the graph.json path cannot be told (unsearchable.read_refusal: no search permission on its
    way, a whole path longer than the system takes; a link that leads nowhere or in a loop is not there, the reader's
    "does not exist"), or the system refuses one of its names for itself (AZL-46; a lookup that ends earlier, at a
    missing directory, is a missing file); if so, it is answered as every command answers a path that cannot be used,
    exit 2. Every command that reads the external graph asks it before it reads (AZL-50's rule, held by a test that
    finds the readers by the syntax tree; IT-3 round 2: one exit code for one state across the readers).
    The path is looked up from the project's absolute path, as its readers resolve it (DataSync._root), so a project
    named `.` and one named absolutely answer alike (AZL-50)"""
    root = os.path.abspath(project)
    shown = graph_json_path or default_graph_json(root)[0].as_posix()
    refused = read_refusal(os.path.join(root, shown), shown, root)
    if refused is None:
        try:
            os.stat(os.path.join(root, shown))
        except OSError as error:
            refused = access_words(shown, error_reason(error)) if error.errno in REFUSED_NAME_ERRNOS else None
        except ValueError:
            pass
    if refused:
        print(visible(f"error: {refused}"), file=sys.stderr)
    return refused is not None
