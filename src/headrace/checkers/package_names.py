"""The names a Python package's __init__.py gives, for the layer of `from pkg import name` (the dependency
checker's _classify_choices, step c): the names it binds at module level, without the imports of its own
submodules (`from . import name` names the submodule, not a member), and the names its star imports of project
modules give (as Python does: a literal __all__, otherwise the names without a leading underscore), followed to a
depth of STAR_DEPTH. None means any name: a module-level __getattr__, a star import that
leaves the project or goes deeper, a star-imported module whose literal __all__ a module-level statement on __all__
itself changes after it is assigned, or a file that cannot be read or parsed. PartOfNames: git did not give one of the
files in a check of staged content, so a name it does not hold is neither given nor not given.

The check operation (check_operation): the files read for a package's names are checked for change once within one
operation (one CLI command, one MCP tool call, one scan snapshot, one call of the dependency checker), not at every
lookup (rework RF9); the resolution of a module from a directory and the layer of a path are kept for the length of
one operation (operation_memo, P1).

A check of staged content (staged_names, P3) reads the files for a package's names from the git index (IndexSource)
when the index holds the path, otherwise from the working tree; only while the staged files themselves are checked
(RP-1), through one git process. Where git does not give the index's list or a content, the working tree's file does not
stand in for it: the names are unknown (NamesNotGiven, PartOfNames), and the source keeps the first failure
(IndexSource.failure), for which pre-commit refuses the commit (the designer's answer (a) of 2026-12-26)."""
import ast
import functools
import os
import posixpath
import subprocess
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable, Container, Dict, FrozenSet, List, NamedTuple, Optional, Set, Tuple

from .. import children
from ..git_runs import NO_CONTENT, Contents, git_answer, list_cap, no_repository, whole_list
from ..repository_files import FILE_KINDS, read_repository_file
from ..unsearchable import ABSENT, repository_at

# How deep star imports are followed from the package's __init__.py (its own star imports are depth 1)
STAR_DEPTH = 5
# The check operation in progress (an object of its own per operation); None outside one
_OPERATION: ContextVar[Optional[object]] = ContextVar("headrace_check_operation", default=None)


def current_operation() -> Optional[object]:
    """The check operation in progress; None outside one (every lookup then checks the files for change)"""
    return _OPERATION.get()


@contextmanager
def check_operation():
    """One check operation for the length of the block: the files read for a package's names are checked for change
    (size, modification time, existence) once within it; a block inside another belongs to the outer operation, so it
    starts with the outermost block and ends with it"""
    if _OPERATION.get() is not None:
        yield
        return
    token = _OPERATION.set(object())
    try:
        yield
    finally:
        _OPERATION.reset(token)


# Regular file modes of an index entry (a symbolic link or a submodule is no source content: the working tree decides)
_REGULAR_MODES = ("100644", "100755")


class NamesNotGiven(Exception):
    """git did not give a file of a package in a check of staged content: what the file binds is not known"""


class _Asked(NamedTuple):
    """The repository git is asked in, and the limits of each call: its seconds, and the bytes of a list"""
    root: str
    seconds: float
    cap: int


def _list_index(asked: _Asked) -> Optional[Dict[str, str]]:
    """The regular files the git index of the repository at asked.root holds, relative to it: {path: blob id}; None when
    it lies in no repository. Raises where git gives no answer (OSError, CalledProcessError; git's "not a git repository"
    included where one is named or stands, or where that cannot be told: unsearchable.repository_at) or one that ends within a record (ValueError). A list that is empty, or ends between two
    records, cannot be told from a whole one"""
    try:
        out = git_answer(["ls-files", "--stage", "-z"], asked.root, seconds=asked.seconds, cap=asked.cap)
    except subprocess.CalledProcessError as error:
        if no_repository(error) and repository_at(asked.root).answer == ABSENT:
            return None
        raise
    entries = {}
    # Each entry is "<mode> <blob id> <stage>\t<path>"; a path in conflict (stages 1-3) is not held at stage 0
    for record in whole_list(out, "staged files").split(b"\0"):
        meta, _, path = record.partition(b"\t")
        fields = meta.decode("ascii", "replace").split()
        if len(fields) == 3 and fields[0] in _REGULAR_MODES and fields[2] == "0" and path:
            entries[os.fsdecode(path)] = fields[1]
    return entries


class IndexSource:
    """The git index of the repository at root (a project root), for the files read for a package's names in a check
    of staged content: listed at most once per check operation (the checker reads each file's content once per blob
    id, as it reads a file on disk once per stamp), and the contents read through one git process (git_runs.Contents),
    which ends with the staged_names block or with close(). failure: the first answer git did not give, None while it gave
    them all; the caller refuses the commit for it. seconds and cap: the limits of a call of git (the rows of
    children.LIMITS where none are given); a content has no cap"""

    def __init__(self, root, seconds: Optional[float] = None, cap: Optional[int] = None):
        self.root = os.fspath(root)
        self.failure: Optional[Exception] = None
        self._asked = _Asked(self.root, children.default("git time") if seconds is None else seconds,
                             list_cap() if cap is None else cap)
        self._listing: Tuple[object, Optional[Dict[str, str]], bool] = (None, None, False)
        self._reader: Optional[Contents] = None

    def _fails(self, error: Exception) -> None:
        if self.failure is None:
            self.failure = error

    def blob(self, path: str) -> Optional[str]:
        """The blob id of the index entry of path (project-relative); None when the index does not hold it as a
        regular file, or git did not list it (stamp tells the two apart)"""
        operation = _OPERATION.get()
        if self._listing[0] is not operation or operation is None:
            try:
                self._listing = (operation, _list_index(self._asked), True)
            except (OSError, ValueError, subprocess.CalledProcessError) as error:
                self._fails(error)
                self._listing = (operation, None, False)
        entries = self._listing[1]
        return entries.get(path) if entries is not None else None

    def stamp(self, path: str) -> Optional[Tuple[str, Optional[str]]]:
        """("index", the blob id) for a path the index holds, ("index", None) where git did not list the index, None where
        it did and does not hold the path"""
        blob = self.blob(path)
        return ("index", blob) if blob is not None or not self._listing[2] else None

    def read(self, blob: str) -> Optional[bytes]:
        """The content of a blob of the index; None when git does not give it"""
        if self._reader is None:
            self._reader = Contents(self.root, self._asked.seconds)
        try:
            return self._reader.content(blob)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            self._fails(error)
            return None

    def content(self, path: str, blob: Optional[str]) -> bytes:
        """The content of path, whose stamp named blob; raises NamesNotGiven, the failure kept, where git does not give it:
        an object git calls missing is one too, named by its path"""
        data = self.read(blob) if blob is not None else None
        if data is None:
            self._fails(ValueError(NO_CONTENT.format(file=path, side="the index")))
            raise NamesNotGiven(path)
        return data

    def close(self):
        """End the git process that reads the contents (a later read starts another)"""
        reader, self._reader = self._reader, None
        if reader is not None:
            reader.close()

    def __del__(self):
        self.close()


# The index source of a check of staged content in progress (staged_names); None: the working tree
_STAGED: ContextVar[Optional[IndexSource]] = ContextVar("headrace_staged_names", default=None)


@contextmanager
def staged_names(source: Optional[IndexSource]):
    """Within the block, the files read for a package's names come from source's index when it holds them (P3). Inside
    a check operation, the block is a check operation of its own: the names, stamps and memos taken from the working
    tree before it (the scan at the start of the check and its size-trend record, RP-1) are not used for the staged
    content, nor those of the staged content after it. The git process that reads the index ends with the block"""
    token = _STAGED.set(source)
    operation = _OPERATION.set(object()) if source is not None and _OPERATION.get() is not None else None
    try:
        yield
    finally:
        if operation is not None:
            _OPERATION.reset(operation)
        _STAGED.reset(token)
        if source is not None:
            source.close()


def staged_stamp(path: str) -> Optional[Tuple[str, Optional[str]]]:
    """The stamp of a project file in a check of staged content: ("index", its blob id) when the index holds it, ("index",
    None) when git did not list the index (the file is then not read at all); None otherwise (the file on disk decides)"""
    source = _STAGED.get()
    return source.stamp(path) if source is not None else None


def read_project_file(root, path: str, stamp) -> Optional[bytes]:
    """The content of a project file whose stamp was taken: the index's blob for an index stamp (staged_stamp), else the
    file under root; None when that cannot be read. NamesNotGiven where git does not give the index's: the file under root
    is another content, and never stands in for it"""
    source = _STAGED.get()
    if source is not None and isinstance(stamp, tuple) and stamp[0] == "index":
        return source.content(path, stamp[1])
    return read_repository_file(root, path, FILE_KINDS["source"]).data


def operation_memo(holder, attribute: str) -> Optional[dict]:
    """A memo kept on holder (as attribute) for the check operation in progress: a new, empty one at the first use
    within each operation, so nothing in it is used beyond the operation; None outside every operation (P1)"""
    operation = _OPERATION.get()
    if operation is None:
        return None
    held = getattr(holder, attribute, None)
    if held is None or held[0] is not operation:
        held = (operation, {})
        setattr(holder, attribute, held)
    return held[1]


def one_operation(method):
    """A method that runs as one check operation (or within the one in progress)"""
    @functools.wraps(method)
    def within(*args, **kwargs):
        with check_operation():
            return method(*args, **kwargs)
    return within


# Nodes whose names are not the module's own: the scopes of a lambda or comprehension (function and class bodies
# are skipped where their names are taken)
_OWN_SCOPES = (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
# The contexts of an item or slice of __all__ that change it: an assignment (also augmented) and del
_CHANGES = (ast.Store, ast.Del)


class ModuleBindings(NamedTuple):
    """What a module binds at module level, as read from its syntax tree alone"""
    # The names bound by a definition, an assignment target, a renamed import, or a plain import's top name
    names: FrozenSet[str]
    # (name, module as written): a name bound by an import of module.name under its own name (from module import
    # name, from module import name as name, import module.name as name); a submodule of the package when module
    # is the package itself, a member otherwise
    imports: Tuple[Tuple[str, str], ...]
    # The modules of the star imports, as written (with their leading dots)
    stars: Tuple[str, ...]
    # The module's __all__ when it is bound once, by a literal list or tuple of strings; None otherwise
    exported: Optional[FrozenSet[str]]
    # Whether a module-level statement on __all__ itself changes a literal __all__ besides (an augmented assignment,
    # an assignment that is not a literal, an item or slice assignment, del, a method call on it such as .append or
    # .sort): then it is no complete list, and the module gives any name
    all_changed: bool = False


def module_bindings(tree: ast.Module) -> ModuleBindings:
    """The bindings of a module at module level, also inside if, try, with, for, while and match blocks; the bodies
    of functions and classes and the scopes of lambdas and comprehensions do not count"""
    names: Set[str] = set()
    imports: List[Tuple[str, str]] = []
    stars: List[str] = []
    # The bindings of __all__ (an augmented assignment is one), those by a literal list, and whether it is changed in
    # place: a method called on it, an item or slice assigned or deleted, the name deleted (P4)
    all_bindings = literal_bindings = 0
    changed_in_place = False
    pending = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            continue
        if isinstance(node, _OWN_SCOPES):
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                module, _, last = alias.name.rpartition(".")
                if alias.asname and module and alias.asname == last:
                    imports.append((last, module))
                else:
                    names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            module = "." * (node.level or 0) + (node.module or "")
            for alias in node.names:
                if alias.name == "*":
                    stars.append(module)
                elif alias.asname in (None, alias.name):
                    imports.append((alias.name, module))
                else:
                    names.add(alias.asname)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
            all_bindings += node.id == "__all__"
        elif isinstance(node, ast.Assign) and _is_literal_all(node):
            literal_bindings += 1
        elif ((isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and _is_all(node.func.value))
              or (isinstance(node, ast.Subscript) and isinstance(node.ctx, _CHANGES) and _is_all(node.value))
              or (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Del) and node.id == "__all__")):
            changed_in_place = True
        pending.extend(ast.iter_child_nodes(node))
    literal = _literal_all(tree)
    changed = literal is not None and (changed_in_place or all_bindings > literal_bindings)
    return ModuleBindings(frozenset(names), tuple(imports), tuple(stars),
                          literal if all_bindings == 1 and not changed else None, changed)


def _is_all(node: ast.AST) -> bool:
    """Whether the expression is the name __all__"""
    return isinstance(node, ast.Name) and node.id == "__all__"


def _is_literal_all(node: ast.Assign) -> bool:
    """Whether the statement is __all__ = [...] (or a tuple) of strings alone"""
    return (len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "__all__"
            and isinstance(node.value, (ast.List, ast.Tuple))
            and all(isinstance(item, ast.Constant) and isinstance(item.value, str) for item in node.value.elts))


def _literal_all(tree: ast.Module) -> Optional[FrozenSet[str]]:
    """The strings of a statement __all__ = [...] (or a tuple) directly at module level; None when there is none"""
    for node in tree.body:
        if isinstance(node, ast.Assign) and _is_literal_all(node):
            return frozenset(item.value for item in node.value.elts)
    return None


def names_the_package(init_path: str, module: str, resolved: Optional[str],
                      files: Optional[Container[str]] = None) -> bool:
    """Whether an import's module (as written) names the package whose __init__.py is init_path: it resolves to that
    file, or, an absolute name that resolves to no project file (a namespace top package under a nested root, as
    backend/app/ without __init__.py for app.lowpkg), it is resolved against the root the package's path gives: the
    package's directory ends with the module's path, and the directory above that part is no package (P6)"""
    if resolved is not None or module.startswith(".") or files is None:
        return resolved == init_path
    directory, tail = posixpath.dirname(init_path), module.replace(".", "/")
    if not tail or not directory.endswith("/" + tail):
        return False
    return posixpath.join(directory[:-len(tail) - 1], "__init__.py") not in files


class PartOfNames(frozenset):
    """The names of a package of which git did not give a file: one it holds is given, and of any other it is not known"""


# What bindings_of answers for a file that git did not give (NamesNotGiven)
NOT_GIVEN = object()


def package_names(init_path: str, bindings_of: Callable[[str], object],
                  resolve: Callable[[str, str], Optional[str]],
                  files: Optional[Container[str]] = None) -> Optional[FrozenSet[str]]:
    """The names the package whose __init__.py is init_path gives; None for any name; PartOfNames where git did not give a
    file of it. bindings_of(path) gives the bindings of a project file (None: it cannot be read or parsed; NOT_GIVEN: git
    did not give it); resolve(importer, module) the project file an
    import resolves to (None: none); files, the project's files, lets an absolute name of the package's own
    submodule be recognized where it does not resolve (names_the_package). Each file is read once"""
    own = bindings_of(init_path)
    if own is None or own is NOT_GIVEN:
        return None if own is None else PartOfNames()
    names: Set[str] = set()
    kind = frozenset
    seen = {init_path}
    pending = [(init_path, own, 0)]
    while pending:
        path, bindings, depth = pending.pop(0)
        given, submodules = set(bindings.names), set()
        for name, module in bindings.imports:
            (submodules if names_the_package(init_path, module, resolve(path, module), files) else given).add(name)
        if path == init_path:
            if "__getattr__" in given:
                return None
            names |= given
        elif bindings.all_changed:
            # An __all__ changed after its literal assignment is no complete list: any name (RF12)
            return None
        elif bindings.exported is not None:
            # A star import of a module with __all__ gives exactly those names (its own star imports give no more)
            names |= bindings.exported - (submodules - given)
            continue
        else:
            # Without __all__, a star import gives the names that do not start with an underscore (RL8)
            names |= {name for name in given if not name.startswith("_")}
        for module in bindings.stars:
            target = resolve(path, module)
            if target in seen:
                continue
            found = bindings_of(target) if target is not None and depth < STAR_DEPTH else None
            if found is None:
                return None
            seen.add(target)
            if found is NOT_GIVEN:
                kind = PartOfNames
                continue
            pending.append((target, found, depth + 1))
    return kind(names)
