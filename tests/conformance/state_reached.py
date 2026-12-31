"""Which functions of the package each cell of the row one-answer runs, in each of the three ways (IT-2, part E: the
listed exceptions of tests/test_is_it_there_one_function.py are each run, not only read): while a cell's call runs,
sys.monitoring records the code of every function of src/headrace it starts (once per cell and way; Python 3.12 on, a
cheap event switched off after its first call). A listed site counts as "reached while a cell is in the state" when one
cell reaches its function in each of the three ways: the cell's assertion (one answer, the state named) holds what the
entry point answers then. It does not prove that the cell's directory lies on that site's own path (the lead's ruling
3 of 2026-12-03; making each site name its directory is queue row IT-3). On the head of is-it-there-2: 121 of 241
listed sites reached in the three ways, 120 named as not yet run (conformance.state_sites_not_run), 24 reasons that
were untrue for a link that leads nowhere or a loop resolved."""
import ast
import contextlib
import sys
from pathlib import Path
from typing import Dict, Set, Tuple

SRC = Path(__file__).resolve().parents[2] / "src" / "headrace"
# (file, first line of the function) -> {(cell, way)} that started it
REACHED: Dict[Tuple[str, int], Set[Tuple[str, str]]] = {}
_NOW = []  # the (cell, way) running
_TOOL = []  # the monitoring tool id taken


def available() -> bool:
    return hasattr(sys, "monitoring")


def _started(code, offset):
    if code.co_filename.startswith(str(SRC)) and _NOW:
        REACHED.setdefault((code.co_filename, code.co_firstlineno), set()).add(_NOW[-1])
    return sys.monitoring.DISABLE


@contextlib.contextmanager
def reaching(cell: str, way: str):
    """Record the functions the code inside starts as reached by (cell, way); nothing before Python 3.12"""
    if not available():
        yield
        return
    monitoring = sys.monitoring
    if not _TOOL:
        free = next((tool for tool in (4, 3, 5) if monitoring.get_tool(tool) is None), None)
        if free is None:
            yield
            return
        monitoring.use_tool_id(free, "headrace-state-reached")
        monitoring.register_callback(free, monitoring.events.PY_START, _started)
        _TOOL.append(free)
    _NOW.append((cell, way))
    monitoring.restart_events()
    monitoring.set_events(_TOOL[0], monitoring.events.PY_START)
    try:
        yield
    finally:
        monitoring.set_events(_TOOL[0], 0)
        _NOW.pop()


def function_lines() -> Dict[str, Tuple[str, Set[int]]]:
    """"module.Class.function" (the guard's naming of a site) -> (its file, the lines its code may start at: the def's
    and its first decorator's)"""
    found: Dict[str, Tuple[str, Set[int]]] = {}
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).with_suffix("").as_posix()

        def visit(node, stack):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    name = ".".join([module, *stack, child.name])
                    if not isinstance(child, ast.ClassDef):
                        found[name] = (str(path), {child.lineno, *(d.lineno for d in child.decorator_list)})
                    visit(child, stack + [child.name])
                else:
                    visit(child, stack)
        visit(ast.parse(path.read_text(encoding="utf-8")), [])
    return found


def run_in_the_three_ways(ways) -> Set[str]:
    """The functions ("module.Class.function") that one cell reached in each of ways"""
    by_code = {}
    for name, (file, lines) in function_lines().items():
        for line in lines:
            by_code[(file, line)] = name
    cells: Dict[str, Dict[str, Set[str]]] = {}
    for code, reached in REACHED.items():
        name = by_code.get(code)
        for cell, way in reached if name else ():
            cells.setdefault(name, {}).setdefault(cell, set()).add(way)
    return {name for name, by_cell in cells.items() if any(set(ways) <= seen for seen in by_cell.values())}
