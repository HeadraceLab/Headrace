"""Every write of the package says where its path comes from (line R-B of the repair of 2026-12-12, the lead's ruling
5). A file the repository's text names was replaced on its word: `baseline.file: .git/hooks/post-commit` let
`headrace baseline --force` turn a Git hook into the baseline's JSON (findings 02-1 and C05b-7). The one writer whose
path the repository chooses now takes it from baseline.baseline_path, the one place that decides where such a file may
be; this guard keeps a new writer from going around it.

The guard reads every module of src/headrace with ast and finds each call that writes, replaces, creates, moves or
removes a file or a directory (PRIMITIVES, below; each form is planted in test_the_finder_finds_each_primitive). Every
such call is listed in the data file beside this test, _writers_allowed.json, one entry per call: its module, its
function, the primitive, the kind of its path's origin (KINDS) and a reason. A call that is not listed fails, and so
does a listed function that holds none any more (a stale entry), or one whose number of calls of a primitive differs
from its number of entries. A REPOSITORY entry names, as path_from, the function that takes the path from the
repository's text, and that function must call baseline.baseline_path or baseline.baseline_setting, which is built on
it.

What it sees of flags and modes: the flags of os.open and the mode of an open are read through a name, to every value
the module assigns to it (by =, an augmented or an annotated assignment, in any scope: scopes are not told apart) and,
for a name the package imports from another of its modules, to every value that module assigns to it. A name bound
anywhere in the module in any other way (a parameter, a for, a with ... as, a comprehension, an unpacking, an import
from outside the package, under its own name or another, an except ... as, an assignment expression, a function, a
class, a capture of a match), and a name never bound, cannot be told: a call whose flags or mode hold one is taken to
write, so the guard fails closed and a write cannot hide its flags or its mode in a variable.

Blind to it: a write through a name bound at run time (getattr(os, name)), a third-party library that writes, a
subprocess that writes (git checkout-index writes into the cycle step's temporary directory: its call is a program's
start, the other guard's matter); os under another name (import os as o; o.open) and a function of os imported by its
name (from os import open), which are not seen as os's; flags written as a number (os.open(p, 577)), which hold no name
of WRITE_FLAGS; io.FileIO, and a module's open whose writing mode is no mode of the builtin open (dbm.open(p, 'c'));
the open of a module outside FILE_MODULES (builtins.open) whose mode cannot be told; the one argument of a Path.open
or io.open held in a name that cannot be told, which is read as the path, not the mode; and an open(path, mode)
method of another object (not a module of FILE_MODULES) whose mode is a name that cannot be told."""
import ast
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"
DATA = Path(__file__).with_name("_writers_allowed.json")

# The writers of the package (safe_io) by their names, wherever they are imported from
FUNCTIONS = {"safe_write_text", "write_text_in_dir", "_replace_in_dir", "link_in_dir", "safe_mkdir", "ensure_cache_dir"}
# The functions of os that change a file, by kind (the review's L1: the list was closed by names and missed os.utime).
# A write to an open descriptor (os.write, os.pwrite, os.ftruncate, os.sendfile, ...) needs a descriptor opened for
# writing, and that open is the listed call; a descriptor's metadata can be changed on one opened for reading, so
# those functions are listed by themselves.
OS = (
    # its name: made, moved, linked or removed
    {"replace", "rename", "renames", "link", "symlink", "unlink", "remove", "rmdir", "removedirs", "makedirs", "mkdir",
     "mkfifo", "mknod"}
    # its bytes, by path
    | {"truncate"}
    # its metadata: mode, owner, times, flags and extended attributes, by path or by descriptor
    | {"chmod", "lchmod", "fchmod", "chown", "lchown", "fchown", "utime", "chflags", "lchflags", "setxattr",
       "removexattr"}
)
# The functions of shutil that change a file: copy, move or remove one, change its owner, write or unpack an archive
SHUTIL = {"copy", "copy2", "copyfile", "copytree", "copymode", "copystat", "move", "rmtree", "chown", "make_archive",
          "unpack_archive"}
TEMPFILE = {"mkdtemp", "mkstemp", "TemporaryDirectory", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile"}
# The methods of pathlib.Path that change a file, by the same kinds (Path.replace takes one argument, str.replace two
# or three; Path.copy and Path.move, of Python 3.14, take one target, dict.copy and list.copy none)
METHODS = {"unlink", "mkdir", "write_text", "write_bytes", "chmod", "lchmod", "rename", "touch", "rmdir", "symlink_to",
           "hardlink_to", "copy_into", "move_into"}
ONE_TARGET = {"replace", "copy", "move"}
WRITE_FLAGS = {"O_CREAT", "O_WRONLY", "O_RDWR", "O_TRUNC", "O_APPEND"}
# The modules whose open(path, mode) opens a file: a mode held in a name that cannot be told is taken to write there
FILE_MODULES = {"io", "codecs", "gzip", "bz2", "lzma"}

# The closed set of kinds an entry may have: where the path of the write comes from
KINDS = {
    "FIXED": "a name of the package's own (a constant, a default, a cache entry's key) in a place the package chose",
    "CALLER": "the path whoever calls gives: the person's argument, an MCP tool's argument under that tool's own rule, "
              "or the Python API caller's",
    "GIT": "git's answer (the hooks directory rev-parse reports)",
    "ENVIRONMENT": "an environment variable or the user's own cache directory",
    "TEMPORARY": "Headrace's own temporary file or directory",
    "PRIMITIVE": "safe_io's own implementation of the writers above (the checked directory, the atomic replace)",
    "REPOSITORY": "the repository's text (a rules key): the function named by path_from must ask baseline.baseline_path "
                  "(or baseline_setting, built on it)",
}
# baseline_setting is baseline_path with the key's switch (test_baseline_setting_decides_by_baseline_path)
PLACE_DECIDERS = {"baseline_path", "baseline_setting"}


def entries() -> list:
    return json.loads(DATA.read_text(encoding="utf-8"))["entries"]


# Among a name's values: it is bound somewhere in a way the guard does not follow, so it cannot be told (_leaves: None)
UNKNOWN = object()


def _bound_otherwise(node) -> list:
    """The names node binds in a way _assigned does not follow to a value: a parameter, the target of a for, of a
    comprehension, of with ... as or of an assignment expression, a name inside an unpacking, an except ... as, a name
    an import binds that is not followed into the package (an import from outside it, under any name), a function or
    a class, a capture of a match"""
    if isinstance(node, ast.arg):
        return [node.arg]
    targets = []
    if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
        targets = [node.target]
    elif isinstance(node, ast.withitem) and node.optional_vars is not None:
        targets = [node.optional_vars]
    elif isinstance(node, ast.NamedExpr):
        targets = [node.target]
    elif isinstance(node, ast.Assign):
        targets = [target for target in node.targets if not isinstance(target, ast.Name)]
    if targets:
        return [name.id for target in targets for name in ast.walk(target) if isinstance(name, ast.Name)]
    if isinstance(node, (ast.Import, ast.ImportFrom)) and not getattr(node, "level", 0):
        return [(alias.asname or alias.name).split(".")[0] for alias in node.names]
    if isinstance(node, ast.ExceptHandler) and node.name:
        return [node.name]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    return [name for name in (getattr(node, "name", None), getattr(node, "rest", None))
            if isinstance(name, str) and type(node).__name__ in ("MatchAs", "MatchStar", "MatchMapping")]


def _assigned(tree, module: str = "") -> dict:
    """Every value the module assigns to each name, in any scope (a name bound twice has all of them), and each name
    it imports from another module of the package, with that module's values for it; a name bound anywhere in the
    module in another way (_bound_otherwise) has UNKNOWN among its values, whatever its other values are: scopes are
    not told apart, so the guard fails closed"""
    values = collections.defaultdict(list)
    for node in ast.walk(tree):
        for name in _bound_otherwise(node):
            values[name].append(UNKNOWN)
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, (ast.AugAssign, ast.AnnAssign)) and node.value is not None else [])
        for target in targets:
            if isinstance(target, ast.Name):
                values[target.id].append(node.value)
        if isinstance(node, ast.ImportFrom) and node.level:
            source = _imported(module, node) if module else None
            for alias in node.names:
                found = _module_assigned(source).get(alias.name, []) if source is not None else []
                values[alias.asname or alias.name].extend(found or [UNKNOWN])
    return values


def _imported(module: str, node) -> "Path | None":
    """The file of the package a relative import names, None when it is none"""
    base = (PACKAGE / module).parent
    for _ in range(node.level - 1):
        base = base.parent
    target = base.joinpath(*(node.module or "").split(".")) if node.module else base
    for candidate in (target.with_suffix(".py"), target / "__init__.py"):
        if candidate.is_file() and PACKAGE in candidate.parents:
            return candidate
    return None


_MODULES: dict = {}


def _module_assigned(path) -> dict:
    if path not in _MODULES:
        _MODULES[path] = {}  # an import cycle reads what is known so far
        tree = ast.parse(path.read_text(encoding="utf-8"))
        _MODULES[path] = _assigned(tree, path.relative_to(PACKAGE).as_posix())
    return _MODULES[path]


def _leaves(expr, assigned, seen=frozenset()):
    """The string constants and attribute names an expression is built of, names followed through assigned; None when
    a name cannot be told (the module neither assigns nor imports it), so the caller decides what that means"""
    found = set()
    for item in ast.walk(expr):
        if isinstance(item, ast.Attribute):
            found.add(item.attr)
        elif isinstance(item, ast.Constant) and isinstance(item.value, str):
            found.add(item.value)  # a mode, or the name in getattr(os, "O_CREAT", 0)
        elif isinstance(item, ast.Name) and item.id not in ("getattr", "os") and item.id not in seen:
            if not assigned.get(item.id):
                return None
            for value in assigned[item.id]:
                more = None if value is UNKNOWN else _leaves(value, assigned, seen | {item.id})
                if more is None:
                    return None
                found |= more
    return found


def _is_write_mode(text: str) -> bool:
    return bool(text) and set(text) <= set("rwaxbt+U") and any(c in text for c in "wax+")


def _mode_writes(node, at: int, assigned, owner=None) -> bool:
    """Whether the mode argument at position at (or mode=) opens for writing; a mode that cannot be told is taken to
    write by the builtin open and by a module of FILE_MODULES (owner None: the builtin), but at position 0
    (Path.open(mode) or a module's open(path)) a name that cannot be told is read as a path"""
    given = node.args[at] if len(node.args) > at else None
    mode = given if given is not None else next((k.value for k in node.keywords if k.arg == "mode"), None)
    if mode is None:
        return False
    leaves = _leaves(mode, assigned)
    if leaves is None:
        return not (given is not None and at == 0) and owner in (None, *FILE_MODULES)
    return any(_is_write_mode(leaf) for leaf in leaves)


def _flags_write(node, assigned) -> bool:
    flags = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "flags"), None)
    leaves = None if flags is None else _leaves(flags, assigned)
    return leaves is None or bool(leaves & WRITE_FLAGS)


def primitive(node, assigned=None) -> str:
    """The primitive a call is, "" when it writes nothing; assigned: the module's names and their values"""
    assigned = {} if assigned is None else assigned
    func = node.func
    if isinstance(func, ast.Name):
        if func.id in FUNCTIONS:
            return func.id
        return "open" if func.id == "open" and _mode_writes(node, 1, assigned) else ""
    if not isinstance(func, ast.Attribute):
        return ""
    owner = func.value.id if isinstance(func.value, ast.Name) else None
    if owner == "os":
        if func.attr in OS:
            return f"os.{func.attr}"
        return "os.open" if func.attr == "open" and _flags_write(node, assigned) else ""
    if owner in ("shutil", "tempfile"):
        return f"{owner}.{func.attr}" if func.attr in (SHUTIL if owner == "shutil" else TEMPFILE) else ""
    if func.attr in FUNCTIONS:
        return func.attr
    if func.attr in METHODS or (func.attr in ONE_TARGET and len(node.args) == 1 and owner != "copy"
                                and (func.attr != "replace" or not node.keywords)):
        return f".{func.attr}"
    # Path.open(mode), or a module's open(path, mode): io.open, codecs.open, gzip.open and their kin
    return ".open" if func.attr == "open" and (_mode_writes(node, 0, assigned, owner)
                                                or _mode_writes(node, 1, assigned, owner or "")) else ""


class _Finder(ast.NodeVisitor):
    def __init__(self, module: str, assigned):
        self.module, self.stack, self.found, self.assigned = module, [], [], assigned

    def _scope(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def visit_Call(self, node):
        kind = primitive(node, self.assigned)
        if kind:
            self.found.append((self.module, ".".join(self.stack) or "<module>", kind))
        self.generic_visit(node)


def sites(source: str, module: str) -> list:
    tree = ast.parse(source)
    finder = _Finder(module, _assigned(tree, module if (PACKAGE / module).is_file() else ""))
    finder.visit(tree)
    return finder.found


def _package_sites() -> collections.Counter:
    found = collections.Counter()
    for path in sorted(PACKAGE.rglob("*.py")):
        found.update(sites(path.read_text(encoding="utf-8"), path.relative_to(PACKAGE).as_posix()))
    return found


def test_every_write_of_the_package_is_listed_with_the_origin_of_its_path():
    listed = collections.Counter((entry["module"], entry["function"], entry["primitive"]) for entry in entries())
    found = _package_sites()
    unlisted = sorted((site, count - listed[site]) for site, count in found.items() if count > listed[site])
    stale = sorted((site, count - found[site]) for site, count in listed.items() if count > found[site])
    assert unlisted == [], "say where the path of each of these writes comes from, in _writers_allowed.json"
    assert stale == [], "these entries list writes that are no longer there"


def test_each_entry_has_a_kind_of_kinds_and_a_reason():
    for entry in entries():
        assert set(entry) <= {"module", "function", "primitive", "kind", "reason", "path_from"}, entry
        assert entry["kind"] in KINDS and entry["reason"].strip(), entry
        assert ("path_from" in entry) is (entry["kind"] == "REPOSITORY"), entry


def _function(module: str, qualified: str):
    tree = ast.parse((PACKAGE / module).read_text(encoding="utf-8"))
    node = tree
    for name in qualified.split("."):
        node = next(child for child in ast.iter_child_nodes(node)
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and child.name == name)
    return node


def _calls(node, name: str) -> bool:
    return any(isinstance(call, ast.Call) and (getattr(call.func, "id", None) == name
                                               or getattr(call.func, "attr", None) == name)
               for call in ast.walk(node))


def test_a_path_from_the_repository_s_text_is_decided_by_baseline_path():
    repository = [entry for entry in entries() if entry["kind"] == "REPOSITORY"]
    assert repository  # the baseline's writer is one
    for entry in repository:
        module, function = entry["path_from"].split(":")
        assert any(_calls(_function(module, function), name) for name in PLACE_DECIDERS), entry


def test_baseline_setting_decides_by_baseline_path():
    assert _calls(_function("baseline.py", "baseline_setting"), "baseline_path")


def test_the_finder_finds_each_primitive():
    source = (
        "def w(p, d):\n"
        "    safe_write_text(p, 'x', 't'); io.write_text_in_dir(d, 'x', 't'); ensure_cache_dir(d)\n"
        "    os.replace(a, b); os.unlink(p); os.makedirs(d); os.chmod(p, 0o755)\n"
        "    shutil.rmtree(d); tempfile.mkdtemp(); p.write_text('t'); p.unlink(); p.mkdir(); p.replace(q)\n"
        "    open(p, 'w'); open(p, mode='a'); p.open('x'); os.open(p, os.O_WRONLY | os.O_CREAT)\n"
        "def r(p, s):\n"
        "    open(p); open(p, 'rb'); p.open(); os.open(p, os.O_RDONLY); s.replace('a', 'b'); x.remove(1)\n"
    )
    assert [kind for _, _, kind in sites(source, "m.py")] == [
        "safe_write_text", "write_text_in_dir", "ensure_cache_dir", "os.replace", "os.unlink", "os.makedirs",
        "os.chmod", "shutil.rmtree", "tempfile.mkdtemp", ".write_text", ".unlink", ".mkdir", ".replace", "open", "open",
        ".open", "os.open"]
    assert {function for _, function, _ in sites(source, "m.py")} == {"w"}


def test_the_finder_knows_each_kind_of_change_to_a_file_not_only_its_bytes():
    """The review's L1 (2026-12-12): os.utime was not seen, so the list was closed by names, not by kinds. A file is
    changed in its name (made, moved, linked, removed), its bytes (written, truncated) and its metadata (mode, owner,
    times, flags, extended attributes), by path or by an open descriptor; an archive is written or unpacked; a path
    is copied or moved (pathlib's own copy and move); a file is opened for writing by a module's open"""
    source = (
        "def w(p, d, fd):\n"
        "    os.utime(p, (1, 1)); os.chown(p, 1, 1); os.lchown(p, 1, 1); os.lchmod(p, 0o644); os.chflags(p, 0)\n"
        "    os.lchflags(p, 0); os.setxattr(p, 'user.a', b'x'); os.removexattr(p, 'user.a'); os.mknod(p)\n"
        "    os.fchmod(fd, 0o644); os.fchown(fd, 1, 1)\n"
        "    shutil.chown(p, 'u'); shutil.make_archive(p, 'zip', d); shutil.unpack_archive(p, d)\n"
        "    p.lchmod(0o644); p.copy(d); p.copy_into(d); p.move(d); p.move_into(d)\n"
        "    io.open(p, 'w'); codecs.open(p, 'a'); gzip.open(p, mode='wb')\n"
        "def r(p, d, fd):\n"
        "    os.stat(p); os.fstat(fd); os.access(p, 1); d.copy(); copy.copy(d); io.open(p); io.open(p, 'rb')\n"
        "    shutil.which('git'); shutil.disk_usage(p); x.move(1, 2)\n"
    )
    assert [kind for _, _, kind in sites(source, "m.py")] == [
        "os.utime", "os.chown", "os.lchown", "os.lchmod", "os.chflags", "os.lchflags", "os.setxattr", "os.removexattr",
        "os.mknod", "os.fchmod", "os.fchown", "shutil.chown", "shutil.make_archive", "shutil.unpack_archive",
        ".lchmod", ".copy", ".copy_into", ".move", ".move_into", ".open", ".open", ".open"]
    assert {function for _, function, _ in sites(source, "m.py")} == {"w"}


def test_the_finder_reads_flags_and_modes_held_in_a_name():
    """rb2's look of 2026-12-17 (the lead's order): an os.open whose flags are held in a variable was not seen, nor an
    open whose mode is. A name is followed to every value the module assigns to it; a name the module never assigns
    (a parameter, an import) cannot be told and is taken to write, so the guard fails closed"""
    source = (
        "R = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)\n"
        "def w(p, f, m):\n"
        "    flags = os.O_WRONLY | getattr(os, 'O_BINARY', 0)\n"
        "    os.open(p, flags); os.open(p, f); os.open(p, R | getattr(os, 'O_CREAT'))\n"
        "    mode = 'w'\n"
        "    open(p, mode); open(p, m); p.open(mode)\n"
        "def r(p):\n"
        "    os.open(p, R); reading = 'rb'; open(p, reading); os.open(p, flags=R)\n"
    )
    assert [kind for _, _, kind in sites(source, "m.py")] == ["os.open", "os.open", "os.open", "open", "open", ".open"]
    assert {function for _, function, _ in sites(source, "m.py")} == {"w"}


def test_a_name_bound_in_a_way_the_guard_does_not_follow_is_unknown_and_taken_to_write():
    """The look's F6 (2026-12-18), the lead's ruling 3 of w71: the guard fails closed. Each name below is assigned a
    reading value at the top of the module, and bound again inside a function in a way the guard does not follow (a
    parameter, a for, a with ... as, a comprehension, an unpacking, an import under another name, a relative import of
    a module the guard cannot read, an except ... as, an assignment expression, a function, a class, a capture of a
    match): that name is unknown, so the call with it as its flags or mode is taken to write; without such a binding
    the same names are followed to their reading values"""
    forms = {  # each form with a name of its own, so that each is shown alone
        "by_parameter": ("PA", "def by_parameter(p, PA):\n    os.open(p, PA)\n"),
        "by_for": ("FO", "def by_for(p):\n    for FO in (os.O_WRONLY,):\n        os.open(p, FO)\n"),
        "by_with": ("WI", "def by_with(p, c):\n    with c as WI:\n        open(p, WI)\n"),
        "by_comprehension": ("CO", "def by_comprehension(p, ms):\n    return [open(p, CO) for CO in ms]\n"),
        "by_unpacking": ("UN", "def by_unpacking(p, pair):\n    q, UN = pair\n    open(p, UN)\n"),
        "by_import": ("IM", "def by_import(p):\n    from os import O_WRONLY as IM\n    os.open(p, IM)\n"),
        "by_relative_import": ("RI", "def by_relative_import(p):\n    from .nowhere import RI\n    os.open(p, RI)\n"),
        "by_except": ("EX", "def by_except(p):\n    try:\n        pass\n    except OSError as EX:\n        open(p, EX)\n"),
        "by_assignment_expression": ("AE", "def by_assignment_expression(p):\n    if (AE := os.O_WRONLY):\n"
                                           "        os.open(p, AE)\n"),
        "by_function": ("FU", "def by_function(p):\n    def FU():\n        pass\n    os.open(p, FU)\n"),
        "by_class": ("CL", "def by_class(p):\n    class CL:\n        pass\n    os.open(p, CL)\n"),
        "by_match": ("MA", "def by_match(p, v):\n    match v:\n        case MA:\n            os.open(p, MA)\n"),
        "by_match_star": ("MS", "def by_match_star(p, v):\n    match v:\n        case [*MS]:\n            os.open(p, MS)\n"),
        "by_match_rest": ("MR", "def by_match_rest(p, v):\n    match v:\n        case {**MR}:\n            os.open(p, MR)\n"),
    }
    reading = "".join(f"{name} = os.O_RDONLY\n" for name, _ in forms.values())
    source = reading + "".join(code for _, code in forms.values()) + (
        "def reads(p):\n    os.open(p, os.O_RDONLY); open(p, 'r'); open(p)\n")
    assert sorted(function for _, function, _ in sites(source, "m.py")) == sorted(forms)
    assert sites(reading + "def reads(p):\n" + "".join(f"    os.open(p, {name})\n" for name, _ in forms.values()),
                 "m.py") == []


def test_each_rule_the_guard_follows_a_name_by_holds():
    """The look's F10, the lead's ruling 3 of w71: one case for each rule no test held (the look's survivors m09, m10,
    m12, m15). A flag added by |= is followed (a write); a name assigned with an annotation is followed (a read stays a
    read); a value made of other letters than a mode's is no mode ('rows' does not write); io's open with a mode
    that cannot be told is taken to write"""
    source = (
        "def w(p, q):\n"
        "    f = os.O_RDONLY\n    f |= os.O_CREAT\n    os.open(p, f)\n"
        "    io.open(p, q)\n"
        "def r(p):\n"
        "    g: int = os.O_RDONLY\n    os.open(p, g)\n"
        "    k = 'rows'\n    open(p, k)\n"
    )
    assert [(function, kind) for _, function, kind in sites(source, "m.py")] == [("w", "os.open"), ("w", ".open")]
