"""The import resolution context of one project map for the dependency checker (dependency_classify; moved out of it
with no change of behaviour by stream size-headroom, queue row SZ-1): its files, the directories that hold them, its
top-level names, and the names and stamps of the files read for it."""
import ast
import dataclasses
import os
import posixpath
from functools import cached_property
from typing import Dict, FrozenSet, Iterable, NamedTuple, Optional, Set, Tuple

from .base import normalize_rel_path
from .package_names import ModuleBindings, module_bindings, staged_stamp


def _file_stamp(root, path: str) -> Optional[tuple]:
    """The size and modification time (ns) of the file at path under root; None without a root or a readable file;
    in a check of staged content, ("index", blob id) for a file the git index holds (P3; None for the id where git did
    not list the index)"""
    staged = staged_stamp(path) if root is not None else None
    if root is None or staged is not None:
        return staged
    try:
        status = os.stat(os.path.join(os.fspath(root), path))
    except (OSError, ValueError):
        return None
    return status.st_size, status.st_mtime_ns


# What Python does in a directory from which it starts, with the path it finds or misses there
LOADS, LOOKS_FOR, TAKES = "loads {}", "looks for {}, which is not written", "takes the directory {}/"


class Place(NamedTuple):
    """What a directory above the importing file gives an import: the directory from which Python starts, what it does there
    (LOADS, LOOKS_FOR or TAKES) with which path, and the layer of that path"""
    start: str
    does: str
    path: str
    layer: str


class _ImportContext:
    """Import resolution context for one project_map: an ImportResolver over the project's resolution context
    (sync.ResolutionContext: its Go modules and JVM package index) plus the project's top-level names (to tell whether
    an import points at the project's own code)."""

    def __init__(self, paths: Iterable[str], resolution=None):
        from ..sync import ImportResolver, ResolutionContext
        self.files = {p for p in (normalize_rel_path(x) for x in paths if x) if p}
        self.resolution = resolution if resolution is not None else ResolutionContext()
        self.go_modules: Dict[str, str] = self.resolution.go_modules
        self.resolver = ImportResolver(sorted(self.files), context=self.resolution)
        # Where the file of a Python import is looked for, the resolver's own; it works out the first names of the
        # project's top and of src/, which the bare module names of JS/TS are compared with too
        self.python_places = self.resolver.python_places
        self.top_names = self.python_places.names_at_the_top
        self.src_names = self.python_places.names_under_src
        # The names each package's __init__.py gives (package_names; None: any name) with the stamps of the files read
        # for them and the operation they were last checked for change in (RF9), and the module-level bindings of each
        # Python file read (None: cannot be read or parsed) with its stamp: read once per context and on a new stamp
        self.package_names: Dict[str, Tuple[Tuple[Tuple[str, object], ...], Optional[FrozenSet[str]], object]] = {}
        self.module_bindings: Dict[str, Tuple[object, Optional["ModuleBindings"]]] = {}
        # The stamps taken within one check operation: (the operation, {path: stamp})
        self.stamps: Tuple[object, Dict[str, object]] = (None, {})
        self._directories: Optional[Set[str]] = None
        # The context without the files on no side of a commit (_DependencyClassify._as_git_holds); None: not worked out
        self.as_git_holds: Optional["_ImportContext"] = None

    @cached_property
    def without_statement(self) -> "_ImportContext":
        """The same context with nothing stated of the start of Python imports: what the line of an entry compares with"""
        return _ImportContext(self.files, dataclasses.replace(self.resolution, python_start=None))

    @property
    def directories(self) -> Set[str]:
        """Every directory that holds a project file, at any depth below it (built on first use)"""
        if self._directories is None:
            found: Set[str] = set()
            for path in self.files:
                directory = posixpath.dirname(path)
                while directory and directory not in found:
                    found.add(directory)
                    directory = posixpath.dirname(directory)
            self._directories = found
        return self._directories

    @property
    def known(self) -> bool:
        """Whether the project's files are known (when they are not, candidate paths are derived for every import)"""
        return bool(self.files)

    @property
    def kept(self) -> "_ImportContext":
        """The context that is kept between the questions about these files (see OfferedContext)"""
        return self


class OfferedContext:
    """The import context for the check of one file (_DependencyClassify._context): that of the project's files, kept, which also
    answers every question not answered here, and beside it the text of the file that is checked, as its syntax tree. The names
    the file gives are those of this text, whatever text the disk holds at its path. It is made for one check and handed on
    from call to call: nothing of the text is written into kept"""

    def __init__(self, kept: _ImportContext, path: str, tree: ast.Module):
        self.kept, self.path, self.tree = kept, path, tree
        # The names of each package that takes a name from the text (package_names; None: any name)
        self.package_names: Dict[str, Optional[FrozenSet[str]]] = {}

    def __getattr__(self, name: str):
        return getattr(self.kept, name)

    @cached_property
    def bindings(self) -> ModuleBindings:
        """The module-level bindings of the text"""
        return module_bindings(self.tree)

    @cached_property
    def without_statement(self) -> "OfferedContext":
        """The same with nothing stated of the start of Python imports (_ImportContext.without_statement)"""
        return OfferedContext(self.kept.without_statement, self.path, self.tree)
