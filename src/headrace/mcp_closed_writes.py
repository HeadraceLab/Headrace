"""
MCP closed writes - the second opinion's closed paths asked first by the server (the lead's invariant 3 on the review
of 2026-11-30, M3, and on the second look's M1): before a nested checkout is chosen to answer a call, every tool that
writes a file (the tool table's writers) asks whether the path it will write is closed for the session
(core_second_opinion_closed.closed_reason): the value of each of its path arguments the call gives, and, when the call
gives none, the file it writes then, Headrace's export .headrace/graph.json. When it is closed, the session's own root
answers the call, and the tool refuses it there (the sync tools through SyncManager, which asks the same function).
"""
from typing import Any, Dict, Tuple

from .core_second_opinion_closed import closed_reason, closing_of
from .sync import EXPORT_GRAPH_JSON
from .tools.argument_kinds import A_FILE, PATH_KINDS
from .tools.argument_rows import ROWS, TOOLS

# tool -> the arguments that name a path, of every tool that writes a file
WRITTEN_PATHS: Dict[str, tuple] = {tool.name: () for tool in TOOLS if tool.writes == A_FILE}
for _row in ROWS:
    if _row.tool in WRITTEN_PATHS and _row.kind in PATH_KINDS:
        WRITTEN_PATHS[_row.tool] += (_row.name,)


def written_paths(tool_name: str, args: Dict) -> Tuple[str, ...]:
    """The paths a call of a writing tool will write: its path arguments as given, else the export it then writes"""
    if tool_name not in WRITTEN_PATHS:
        return ()
    given = tuple(value for value in (args.get(name) for name in WRITTEN_PATHS[tool_name])
                  if isinstance(value, str) and value.strip() and "\0" not in value)
    return given or (EXPORT_GRAPH_JSON.as_posix(),)


def closed_here(tool_name: str, guard: Any, args: Dict) -> bool:
    """Whether the call writes a path the session's second opinion closes, or every path while its rules file cannot be
    loaded (the session's root then answers it)"""
    opinion = closing_of(getattr(guard, "_checker", None))
    for value in written_paths(tool_name, args) if opinion is not None else ():
        if closed_reason(opinion, guard.project_path, value.replace("\\", "/"), value):
            return True
    return False
