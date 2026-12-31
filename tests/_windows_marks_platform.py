"""What a condition is on Windows and which nodes are Windows marks (the Windows-mark scan's reading of a mark,
tests/_windows_marks.py): a mark is the mark's own node, never its text"""
import ast

from _windows_marks_calls import _constants

# What Windows answers for the names a condition reads (the platform as Python reports it there)
_PLATFORM = {"sys.platform": "win32", "os.name": "nt"}
_NOT_ON_WINDOWS = {"geteuid", "getuid", "getegid", "getgid", "fork", "mkfifo", "killpg", "setsid", "getpgid"}


class Marks:
    """The reading of conditions and marks of one module of tests/ (a part of _windows_marks.Module, which gives
    names, bindings, owner and bound)"""

    def _platform(self, node):
        if isinstance(node, ast.Call) and not node.args and self.names.dotted(node.func) == "platform.system":
            return "Windows"
        return _PLATFORM.get(self.names.dotted(node)) if isinstance(node, (ast.Name, ast.Attribute)) else None

    def on_windows(self, node, depth=0):
        """True or False when the condition is so on Windows, None when the scan cannot tell"""
        if depth > 20:
            return None
        if isinstance(node, ast.Constant):
            return bool(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            value = self.on_windows(node.operand, depth + 1)
            return None if value is None else not value
        if isinstance(node, ast.BoolOp):
            values = [self.on_windows(item, depth + 1) for item in node.values]
            decides, other = (True, False) if isinstance(node.op, ast.Or) else (False, True)
            return decides if decides in values else other if all(value is other for value in values) else None
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            return self._compare(node)
        if isinstance(node, ast.Call):
            return self._called(node)
        bound = self.bound(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        return bound[0].on_windows(bound[1], depth + 1) if bound is not None else None

    def _compare(self, node):
        left, right, op = node.left, node.comparators[0], node.ops[0]
        value = self._platform(left)
        if value is None:
            left, right, value = right, left, self._platform(right)
        constants = _constants(right)
        if value is None or constants is None:
            return None
        if isinstance(op, (ast.Eq, ast.NotEq)) and len(constants) == 1:
            return (value == constants[0]) == isinstance(op, ast.Eq)
        if isinstance(op, (ast.In, ast.NotIn)) and isinstance(right, (ast.Tuple, ast.List, ast.Set)):
            return (value in constants) == isinstance(op, ast.In)
        return None

    def _called(self, node):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "startswith" and len(node.args) == 1:
            value, constants = self._platform(func.value), _constants(node.args[0])
            return None if value is None or constants is None else value.startswith(tuple(constants))
        if isinstance(func, ast.Name) and func.id == "hasattr" and len(node.args) == 2 \
                and self.names.dotted(node.args[0]) == "os" and isinstance(node.args[1], ast.Constant):
            return False if node.args[1].value in _NOT_ON_WINDOWS else None
        return None

    def windows_mark(self, node, depth=0) -> bool:
        """Whether a decorator, a `pytestmark` value or a case's marks skip the test on Windows"""
        if depth > 20:
            return False
        if isinstance(node, (ast.List, ast.Tuple)):
            return any(self.windows_mark(item, depth + 1) for item in node.elts)
        if isinstance(node, ast.Call):
            dotted = self.names.dotted(node.func)
            if dotted == "pytest.mark.skipif":
                conditions = node.args or [item.value for item in node.keywords if item.arg == "condition"]
                return any(self.on_windows(condition) is True for condition in conditions)
            if dotted == "pytest.mark.parametrize":
                values = node.args[1:2] or [item.value for item in node.keywords if item.arg == "argvalues"]
                return any(self._case_marked(case, depth) for value in values for case in ast.walk(value))
            return False
        bound = self.bound(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        return bound is not None and bound[0].windows_mark(bound[1], depth + 1)

    def _case_marked(self, case, depth) -> bool:
        if not (isinstance(case, ast.Call) and self.names.dotted(case.func) == "pytest.param"):
            return False
        return any(self.windows_mark(item.value, depth + 1) for item in case.keywords if item.arg == "marks")

    def _marks_of(self, function):
        """The mark nodes that apply to a test: its decorators, its class's, the class's and the module's
        `pytestmark`"""
        owner = self.owner.get(function)
        marks = list(function.decorator_list)
        if owner is not None:
            marks += owner.decorator_list + [node.value for node in owner.body if isinstance(node, ast.Assign)
                                             and any(getattr(t, "id", "") == "pytestmark" for t in node.targets)]
        return marks + ([self.bindings["pytestmark"]] if "pytestmark" in self.bindings else [])

    def marked(self, function) -> bool:
        return any(self.windows_mark(node) for node in self._marks_of(function))

    def _usefixtures(self, function):
        for node in self._marks_of(function):
            for item in (node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node]):
                if isinstance(item, ast.Call) and self.names.dotted(item.func) == "pytest.mark.usefixtures":
                    yield from (arg.value for arg in item.args if isinstance(arg, ast.Constant))
