"""Follow-up tail T8 (b), round four: the fields of the roots bookkeeping are written by its own statements only,
read off the source of headrace.mcp_roots (the statements that write them, the functions that call the two methods
that do, and the property and condition of waiting and give_up as they were before T8).

Split out of tests/test_mcp_roots_closed.py. These tests read source text and start no server, so the two autouse
fixtures of that file (closing the servers, keeping guards inside the test's directory) have nothing to do here."""
import ast
from pathlib import Path

from headrace import mcp_roots


# -- The bookkeeping is written by its own statements only -------------------------------------------------------------

# Every statement of headrace.mcp_roots that writes a field the bookkeeping had before T8 (the function, the statement)
WRITES = [
    ("__init__", "self.initialized = False"),
    ("__init__", "self.asked = False"),
    ("__init__", "self.pending: Optional[str] = None"),
    ("__init__", "self._sent: set = set()"),
    ("__init__", "self.root: Optional[str] = None"),
    ("__init__", "self._gave_up = False"),
    ("__init__", "self._ids = itertools.count(1)"),
    ("give_up", "self._gave_up = True"),
    ("on_notification", "self.initialized = True"),
    ("_request", "self.asked = True"),
    ("_request", 'self.pending = f"{REQUEST_ID_PREFIX}{next(self._ids)}"'),
    ("_request", "self._sent.add(self.pending)"),
    ("_request", "self._gave_up = False"),
    ("consume", "self._sent.discard(answered)"),
    ("consume", "self.pending = None"),
    ("consume", "self.root = root"),
    ("keep", "self.root = None if same_directory(path, self.start) else str(path)"),
    ("__init__", "self.guard = guard"),
    ("guard_for_call", "self.guard = self.build(wanted)"),
]
# The functions that call the two methods of the bookkeeping that write its fields
CALLS = [("on_notification", "_request"), ("on_notification", "_request"), ("ask_before_call", "_request"),
         ("guard_for_call", "keep")]
FIELDS = {"asked", "initialized", "pending", "_sent", "root", "_gave_up", "_ids", "guard"}


def _attribute_names(node):
    return {part.attr for part in ast.walk(node) if isinstance(part, ast.Attribute)}


def _writes_a_field(node):
    """An assignment to a field of the bookkeeping, or a call that changes its set of sent ids"""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    else:
        targets = []
    if any(FIELDS & _attribute_names(target) for target in targets):
        return True
    changing = {"add", "discard", "remove", "clear", "update", "pop"}
    return (isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and bool(changing & _attribute_names(node.value.func)) and bool(FIELDS & _attribute_names(node)))


def test_the_fields_of_the_bookkeeping_are_written_by_its_own_statements_only():
    """The ruling's core sentence, read off the source: T8 adds statements, and none of them assigns a field the
    bookkeeping had before, changes its set of sent ids, takes a number of its counter, or calls a method that
    does"""
    source = Path(mcp_roots.__file__).read_text(encoding="utf-8")
    writes, calls = [], []
    for function in (node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)):
        for node in ast.walk(function):
            if _writes_a_field(node):
                writes.append((function.name, " ".join(ast.get_source_segment(source, node).split())))
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("_request", "keep"):
                calls.append((function.name, node.func.attr))
            if isinstance(node.func, ast.Name) and node.func.id == "next" and function.name != "_request":
                writes.append((function.name, " ".join(ast.get_source_segment(source, node).split())))
    assert sorted(writes) == sorted(WRITES)
    assert sorted(calls) == sorted(CALLS)


def test_waiting_and_give_up_are_the_bookkeepings_own_lines():
    """Amendment B of 2026-11-14: no call waits for the request sent again, so the property the loop reads and the
    condition of give_up are the lines they were before T8"""
    source = Path(mcp_roots.__file__).read_text(encoding="utf-8")
    assert ('    def waiting(self) -> bool:\n'
            '        """A roots/list request is outstanding and tool calls wait for its answer"""\n'
            '        return self.pending is not None and not self._gave_up\n') in source
    assert "        if self.waiting:\n            self._gave_up = True\n" in source
    assert "_again_gave_up" not in source
