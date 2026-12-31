"""The one resolver of the names of a module of tests/ (queue row MX-9): the dotted name each local name stands for
through the module's imports, under any alias. The Windows-mark scan (tests/_windows_marks*.py) reads a call by it, and
so does the timed-test lister (tests/_timed.py) for a call that reaches a module by a name. It needs nothing but the
standard library, as the lister does."""
import ast


class Names:
    """The dotted name each local name of a module stands for (its imports, under any alias)"""

    def __init__(self, tree):
        self.origin = {}
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    local = alias.asname or alias.name.split(".")[0]
                    self.origin[local] = alias.name if alias.asname else local
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                self.origin.update((alias.asname or alias.name, f"{node.module}.{alias.name}") for alias in node.names)

    def dotted(self, node):
        """The dotted name a node stands for (`os.chmod`, `pathlib.Path.mkdir`), or None for a value the scan
        cannot name (a parameter, `self.x`, a call's result)"""
        if isinstance(node, ast.Name):
            return self.origin.get(node.id)
        if isinstance(node, ast.Attribute):
            base = self.dotted(node.value)
            return None if base is None else f"{base}.{node.attr}"
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__" \
                and node.args and isinstance(node.args[0], ast.Constant):
            return node.args[0].value
        return None

    def called(self, node):
        """The name a call's function stands for: dotted, else, for a name or an attribute no import binds, its own
        text (a builtin such as `getattr` or `vars`, an unbound `sys.modules`)"""
        found = self.dotted(node)
        return found if found is not None or not isinstance(node, (ast.Name, ast.Attribute)) else ast.unparse(node)
