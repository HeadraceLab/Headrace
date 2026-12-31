"""What a call of a test does to the file system by the name it resolves to (the Windows-mark scan's reading of a
call, tests/_windows_marks.py): a mode set or given at creation, a mask, a mode copied, a user asked for, a link"""
import ast
import stat


_OWNER = stat.S_IRWXU  # read, write and search (execute) of the owner
_CHMODS = {"os.chmod", "os.lchmod", "os.fchmod", "pathlib.Path.chmod", "pathlib.Path.lchmod"}
_METHOD_CHMODS = {"chmod", "lchmod"}
_USERS = {"os.geteuid", "os.getuid"}
_COPIED = {"shutil.copymode", "shutil.copystat"}

def _argument(call, position, keyword):
    """The node a call passes as its positional argument or as its keyword, else None"""
    given = next((item.value for item in call.keywords if item.arg == keyword), None)
    return given if given is not None or len(call.args) <= position else call.args[position]


# ---------- modes ----------

def _constant_mode(names, node):
    """The mode a constant expression gives (an int, stat.S_*, | of them), or None"""
    if isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
        return node.value
    dotted = names.dotted(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
    if dotted and dotted.startswith("stat."):
        value = getattr(stat, dotted[len("stat."):], None)
        return value if isinstance(value, int) else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left, right = _constant_mode(names, node.left), _constant_mode(names, node.right)
        return None if left is None or right is None else left | right
    return None


_LOCKS, _SEARCH, _KEEPS = "locks", "search", "keeps"


def _mode_effect(names, node) -> str:
    """What a chmod's mode does to the owner: _LOCKS takes away read or write (or cannot be evaluated, and so may),
    _SEARCH keeps read and write and takes away search (a directory locked, 0o600, or a file given back its mode,
    0o644: which of the two, the function's other modes tell), _KEEPS keeps all three or only adds bits"""
    mode = _constant_mode(names, node)
    if mode is not None:
        return _KEEPS if mode & _OWNER == _OWNER else _SEARCH if mode & 0o600 == 0o600 else _LOCKS
    if isinstance(node, ast.IfExp):
        effects = {_mode_effect(names, node.body), _mode_effect(names, node.orelse)}
        return next(effect for effect in (_LOCKS, _SEARCH, _KEEPS) if effect in effects)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):  # st_mode | S_IXUSR: adds bits
        return _KEEPS
    return _LOCKS  # a parameter, a computed mode, st_mode & ~S_IWRITE


def _made_with(names, node, bits) -> bool:
    """Whether a mode given when a file or a directory is made takes away any of the owner's bits named"""
    mode = _constant_mode(names, node)
    return mode is None or mode & bits != bits


def classify(names, call):
    """(what a call does, its argument) when it makes a lock, a link or a check of one, else None:
    ("chmod", mode), ("made", locks), ("umask", mask), ("copied"|"user"|"access"|"link", None)"""
    dotted = names.dotted(call.func)
    attr = call.func.attr if isinstance(call.func, ast.Attribute) else None
    method = attr is not None and dotted is None  # a method of an object the scan cannot name
    if dotted in _CHMODS:
        return "chmod", _argument(call, 1, "mode")
    if method and attr in _METHOD_CHMODS:
        return "chmod", _argument(call, 0, "mode")
    if dotted in ("os.mkdir", "os.makedirs", "pathlib.Path.mkdir") or (method and attr == "mkdir"):
        mode = _argument(call, 0 if method else 1, "mode")
        return None if mode is None else ("made", _made_with(names, mode, _OWNER))
    if dotted in ("os.open", "pathlib.Path.touch") or (method and attr == "touch"):
        mode = _argument(call, 2 if dotted == "os.open" else 0 if method else 1, "mode")
        return None if mode is None else ("made", _made_with(names, mode, 0o600))
    if dotted == "os.umask":
        return "umask", _argument(call, 0, "mask")
    if dotted in _COPIED:
        return "copied", None
    if dotted in _USERS:
        return "user", None
    if dotted == "os.access":
        return "access", None
    if dotted == "os.symlink" or attr == "symlink_to" or (method and attr == "symlink"):
        return "link", None
    if dotted == "shutil.copytree":
        given = _argument(call, 2, "symlinks")
        return ("link", None) if given is not None and not (isinstance(given, ast.Constant) and not given.value) \
            else None
    return None


def _constants(node):
    """The constant values a node holds (a constant, or a tuple, list or set of constants), else None"""
    items = node.elts if isinstance(node, (ast.Tuple, ast.List, ast.Set)) else [node]
    return [item.value for item in items] if all(isinstance(item, ast.Constant) for item in items) else None


def _body_ends(names, nodes) -> bool:
    """Whether statements skip the test, return or raise"""
    return any(isinstance(node, (ast.Return, ast.Raise)) or (isinstance(node, ast.Call)
                                                              and names.dotted(node.func) == "pytest.skip")
               for statement in nodes for node in ast.walk(statement))
