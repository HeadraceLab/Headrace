"""Python places - where the file of a Python absolute import is looked for. The one place that asks which directories
hold an __init__.py, which first names are the standard library's, and which stand at the project's top; resolution.py
and the checkers ask it (tests/test_python_lookup_in_one_place.py), and tests/test_python_lookup_kept.py holds its answers.

Two things are decided outside it. checkers.package_names.names_the_package finds a root of its own for a package's own
name, and asks whether the directory above holds an __init__.py. The directory a relative import starts from is found in
resolution.ImportResolver (which asks file_of here for the file) and, for a module that is not written, in
checkers.dependency_classify.

It knows the paths of the project's files and nothing of the scan, the rules or the disk."""
import posixpath
from functools import cached_property
from typing import AbstractSet, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple


class Stop(NamedTuple):
    """What stops an installed name for an importing file: the package or the module of that name (path), directly under a
    stated root of the file (root), or anywhere in the project where no stated root holds the file (root None)"""
    root: Optional[str]
    path: str
    name: str = ""

    @property
    def entry(self) -> str:
        """The entry it stops, as a line names it"""
        return f"installed_names: {self.name}"

    def words(self, held: str = "this file") -> str:
        kind = "package" if self.path.endswith("/__init__.py") else "module"
        if self.root is None:
            return f"{self.path} is a {kind} of the project, and " + (f"no stated root holds {held}" if held else "no root is stated")
        shown = posixpath.join(self.root, self.name) if kind == "package" else self.path
        return f"{shown} is a {kind} of the project directly under the stated root {self.root or '.'}"


class Reading(NamedTuple):
    """What the statement of the rules file makes of one import (PythonPlaces.reading). decided: whether an entry decided;
    where none did, main's own answer stands"""
    file: Optional[str] = None
    below: Tuple[str, ...] = ()  # the roots below which a module that is not written would lie
    entry: Optional[Tuple[str, str]] = None  # the key and the entry that decided: ("import_roots", "backend")
    decided: bool = False
    stop: Optional[Stop] = None  # why the installed name of the import has no effect for the file
    others: Tuple[Tuple[str, str], ...] = ()  # (root, file) of each further root that holds the module, in the order written


_MAIN_S = Reading()


class Compared(NamedTuple):
    """An import with the statement beside main's own answer (PythonPlaces.compared)"""
    main: Optional[str]  # the file main follows it to
    file: Optional[str]  # the file it loads now
    path: Optional[str]  # where a module that is not written is looked for now
    entry: Optional[Tuple[str, str]]
    decided: bool
    stop: Optional[Stop]
    others: Tuple[Tuple[str, str], ...]
    name: Reading  # the reading of the preferred name alone (pkg.name)

    @property
    def installed(self) -> bool:
        """Whether an installed name decided"""
        return self.entry is not None and self.entry[0] == "installed_names"


class PythonPlaces:
    """The places of the Python modules of one project.

    files: the paths of the project's files, of every language, relative to its top and with /; none where they are not
    known. standard_library: the first names of the standard library, whose modules are never files of the project. stated:
    what the rules file states, as config_python_start reads it: import_roots, the directories from which Python starts, for
    the whole project or for a part of it ({"files": directory, "roots": [directory]}), and installed_names."""

    def __init__(self, files: AbstractSet[str], standard_library: AbstractSet[str], stated: Optional[Dict] = None):
        self._files = files
        self._standard_library = standard_library
        roots = (stated or {}).get("import_roots") or ()
        self._whole: List[str] = [root for root in roots if isinstance(root, str)]
        self._parts: Dict[str, Sequence[str]] = {part["files"]: part["roots"] for part in roots if not isinstance(part, str)}
        self._installed = frozenset((stated or {}).get("installed_names") or ())
        self._starts: Dict[str, List[str]] = {}  # {directory of an importing file: starts}
        self.stated = bool(roots or self._installed)  # with nothing stated every answer is main's own

    def file_of(self, base: str) -> Optional[str]:
        """The file of a module path (without extension; "" for the project's top): a package (__init__.py) takes
        precedence over a module file of the same name, matching Python's lookup order; None when neither is there"""
        candidates = (base + "/__init__.py", base + ".py") if base else ("__init__.py",)
        for candidate in candidates:
            if candidate in self._files:
                return candidate
        return None

    def _directories(self, importer: str) -> List[str]:
        """The directories an absolute import of importer is looked up under: the project root, src/, the importer's
        directory for script-style imports, and the parent of the importer's topmost package along the __init__.py
        chain"""
        own = posixpath.dirname(importer)
        directories = ["", "src", own]
        top, directory = None, own
        while directory and posixpath.join(directory, "__init__.py") in self._files:
            top, directory = directory, posixpath.dirname(directory)
        if top is not None:
            directories.append(posixpath.dirname(top))
        return list(dict.fromkeys(directories))

    def own(self, importer: str, module: str) -> Optional[str]:
        """The project file an absolute import of module, written in importer, names: looked up only under _directories
        and found only on a unique match; None otherwise, for a module of the standard library, and where a part of
        module is no identifier. A package gives its __init__.py"""
        parts = module.split(".")
        if not all(part.isidentifier() for part in parts) or parts[0] in self._standard_library:
            return None
        path = "/".join(parts)
        found = {self.file_of(posixpath.join(directory, path)) for directory in self._directories(importer)} - {None}
        return found.pop() if len(found) == 1 else None

    @cached_property
    def _first_names(self) -> Tuple[Set[str], Set[str]]:
        """The names of the directories and of the files (without extension) at the project's top, and those directly
        under src/, whatever the language of the files; worked out on first use"""
        top: Set[str] = set()
        under_src: Set[str] = set()
        for path in self._files:
            parts = path.split("/")
            top.add(parts[0] if len(parts) > 1 else posixpath.splitext(parts[0])[0])
            if parts[0] == "src" and len(parts) > 1:
                under_src.add(parts[1] if len(parts) > 2 else posixpath.splitext(parts[1])[0])
        return top, under_src

    @property
    def names_at_the_top(self) -> Set[str]:
        return self._first_names[0]

    @property
    def names_under_src(self) -> Set[str]:
        return self._first_names[1]

    def at_the_top(self, name: str) -> bool:
        """Whether a first name is that of a directory or a module at the project's top or directly under src/"""
        return name in self.names_at_the_top or name in self.names_under_src

    def unwritten(self, module: str) -> List[str]:
        """The paths at which the file of an absolute import would lie, for a module that is not written: under the
        project's top and under src/, in each only where the import's first name stands there; none for a module of the
        standard library. Where no files are known, both for every other name"""
        name = module.split(".")[0]
        if name in self._standard_library:
            return []
        path = module.replace(".", "/")
        roots = [root for root, names in (("", self.names_at_the_top), ("src/", self.names_under_src))
                 if not self._files or name in names]
        return [root + path + suffix for root in roots for suffix in (".py", "/__init__.py")]

    # ---------- what the rules file states ----------

    def _spoken_roots(self, importer: str) -> Sequence[str]:
        """The stated roots that speak for a file: those of the innermost part that holds it, else those of the whole
        project; the two are never mixed"""
        directory = posixpath.dirname(importer)
        while self._parts:
            if directory in self._parts:
                return self._parts[directory]
            if not directory:
                break
            directory = posixpath.dirname(directory)
        return self._whole

    @staticmethod
    def _holding(roots: Sequence[str], importer: str) -> List[str]:
        """The roots of the file: those that are a directory above it, or the one it lies in, in the order written"""
        return [root for root in roots if not root or importer.startswith(f"{root}/")]

    @cached_property
    def _regular(self) -> Dict[str, str]:
        """Every name of a package with an __init__.py or of a module file, in whatever directory, with the first such file
        in path order; worked out on first use"""
        found: Dict[str, str] = {}
        for path in sorted(self._files):
            if path.endswith(".py"):
                base = path[:-len("/__init__.py")] if path.endswith("/__init__.py") else path[:-len(".py")]
                found.setdefault(posixpath.basename(base), path)
        return found

    def _stop(self, name: str, roots: Sequence[str]) -> Optional[Stop]:
        """What stops an installed name for a file with these roots: a regular package or module of that name directly under
        one of them; with no root, one that stands anywhere in the project. None where nothing does"""
        if not roots:
            path = self._regular.get(name)
            return Stop(None, path, name) if path is not None else None
        for root in roots:
            path = self.file_of(posixpath.join(root, name))
            if path is not None:
                return Stop(root, path, name)
        return None

    @cached_property
    def _directories_held(self) -> Set[str]:
        """Every directory that holds a file of the project, at any depth below it; worked out on first use"""
        found: Set[str] = set()
        for path in self._files:
            directory = posixpath.dirname(path)
            while directory and directory not in found:
                found.add(directory)
                directory = posixpath.dirname(directory)
        return found

    def _accounts(self, root: str, name: str) -> bool:
        """Whether a root accounts for a first name: it holds a directory, a package or a module of that name"""
        place = posixpath.join(root, name)
        return place in self._directories_held or self.file_of(place) is not None

    def reading(self, importer: str, module: str) -> Reading:
        """What the rules file's statement makes of an absolute import of module, written in importer: the file it loads, or
        the roots below which a module that is not written would lie, and the entry that decided; main's own answer (own,
        unwritten) wherever no entry decides. The first of these that holds decides (CONFIG.md, section 2):

        - nothing is stated for the file, or the first name is a standard-library module's, or a part of module is no
          identifier, or the files or the importing file are not known: main's own answer;
        - the first name is installed, and nothing stops it (_stop): no file and no path;
        - no stated root holds the file: main's own answer;
        - a root of the file holds the module: that file, of several the first written;
        - no root of the file holds a package or a module of the first name, and another stated root holds the module: that
          file, of several the first written;
        - a root of the file accounts for the first name: no file; it would lie below each such root;
        - otherwise main's own answer, until the last step of the row (C07-5, step 6)."""
        parts = module.split(".")
        name = parts[0]
        if (not importer or not self._files or name in self._standard_library
                or not all(part.isidentifier() for part in parts)):
            return _MAIN_S
        spoken = self._spoken_roots(importer)
        roots = self._holding(spoken, importer)
        stop = self._stop(name, roots) if name in self._installed else None
        if name in self._installed and stop is None:
            return Reading(entry=("installed_names", name), decided=True)
        if not roots:
            return Reading(stop=stop)
        path = "/".join(parts)
        groups = [roots]
        if not any(self.file_of(posixpath.join(root, name)) for root in roots):
            groups.append([root for root in spoken if root not in roots])
        for group in groups:
            found = [(root, file) for root in group for file in [self.file_of(posixpath.join(root, path))] if file is not None]
            if found:
                root, file = found[0]
                return Reading(file, (), ("import_roots", root), True, stop, tuple(each for each in found[1:] if each[1] != file))
        below = tuple(root for root in roots if self._accounts(root, name))
        if below:
            return Reading(None, below, ("import_roots", below[0]), True, stop)
        return Reading(stop=stop)

    def decided_roots(self, importer: str, choices: Sequence[str]) -> List[str]:
        """The stated roots by which an import that an entry decided is read: the one that gives its file, else those below
        which it would lie; none for an installed name"""
        said = [self.reading(importer, module) for module in choices]
        held = next((each for each in said if each.file is not None), None)
        if held is not None:
            return [held.entry[1]]
        return list(dict.fromkeys(root for each in said for root in each.below))

    def compared(self, importer: str, choices: Sequence[str]) -> Optional[Compared]:
        """What the statement makes of one import, all its readings together (choices: pkg.name, then pkg), beside main's own
        answer; None where no entry decides or is stopped"""
        said = [self.reading(importer, module) for module in choices]
        if not any(each.decided or each.stop for each in said):
            return None
        main = next((file for file in (self.own(importer, module) for module in choices) if file), None)
        files = [self.file(importer, module) for module in choices]
        # the reading that gives the file, else the module as written
        index = next((index for index, file in enumerate(files) if file), len(choices) - 1)
        chosen = said[index]
        if not chosen.decided and any(each.decided for each in said) and files[index] is None:
            chosen = next(each for each in said if each.decided)
        path = posixpath.join(chosen.below[0], choices[-1].replace(".", "/")) + ".py" if chosen.below else None
        return Compared(main, files[index], path, chosen.entry, chosen.decided, said[-1].stop, chosen.others, said[0])

    def file(self, importer: str, module: str) -> Optional[str]:
        """The project file an absolute import of module, written in importer, loads: by the statement of the rules file
        where one decides, else main's own answer (own); None where it loads none"""
        if not self.stated:
            return self.own(importer, module)
        said = self.reading(importer, module)
        return said.file if said.decided else self.own(importer, module)

    def paths(self, importer: str, module: str) -> List[str]:
        """The paths at which the file of an absolute import written in importer would lie, for a module that is not written:
        below the stated roots that account for its first name, else main's own (unwritten)"""
        said = self.reading(importer, module) if self.stated else _MAIN_S
        if not said.decided:
            return self.unwritten(module)
        path = module.replace(".", "/")
        return [posixpath.join(root, path) + suffix for root in said.below for suffix in (".py", "/__init__.py")]

    # ---------- the directories above the importing file ----------

    @staticmethod
    def above(importer: str) -> List[str]:
        """The directories above a file, each once: its own directory, each one on the way from it to the project's top, the
        top ("") and src/"""
        found, directory = [], posixpath.dirname(importer)
        while directory:
            found.append(directory)
            directory = posixpath.dirname(directory)
        return list(dict.fromkeys([*found, "", "src"]))

    def starts(self, importer: str) -> List[str]:
        """Those of the directories above from which Python may start: a directory with an __init__.py is a package and no
        start; the top and src/ always are, whatever they hold"""
        directory = posixpath.dirname(importer)
        if directory not in self._starts:
            self._starts[directory] = [each for each in self.above(importer)
                                       if each in ("", "src") or posixpath.join(each, "__init__.py") not in self._files]
        return self._starts[directory]

    def asks_above(self, importer: str, modules: Sequence[str]) -> bool:
        """Whether the starts above importer are asked for an absolute import with these readings, beside main's own answer:
        not for a module of the standard library, nor where a part of a reading is no identifier, or the files or the
        importing file are not known, nor where the rules file's statement decides a reading"""
        if not importer or not self._files or modules[0].split(".")[0] in self._standard_library:
            return False
        if not all(part.isidentifier() for module in modules for part in module.split(".")):
            return False
        return not (self.stated and any(self.reading(importer, module).decided for module in modules))

    def file_in(self, start: str, module: str) -> Optional[str]:
        """The file a module loads where Python starts in the directory start; None where it holds none"""
        return self.file_of(posixpath.join(start, module.replace(".", "/")))

    def starts_of_unwritten(self, importer: str, modules: Sequence[str]) -> List[str]:
        """The starts below which the file of an import would lie that no start and not main's own answer gives a file: each
        in which its first name stands, as a directory that holds files of the project or as a module, but for one in which
        the name is the importing file itself (_is_the_module). Where a file of the import is written in a directory that is no
        start, only those in which the name is a package with an __init__.py or a module, if there is one"""
        name = modules[0].split(".")[0]
        starts = [start for start in self.starts(importer)
                  if self._accounts(start, name) and not self._is_the_module(importer, posixpath.join(start, name))]
        regular = [start for start in starts if self.file_of(posixpath.join(start, name)) is not None]
        return regular if regular and any(map(self._written_somewhere, modules)) else starts

    def _is_the_module(self, importer: str, place: str) -> bool:
        """Whether a first name at place (a path without extension) is the module file importer and nothing else: no directory
        of that name that holds files of the project stands beside it. Python started there would load importer for the name,
        and a module file holds no module below it, so an import that goes further starts elsewhere"""
        return importer == f"{place}.py" and place not in self._directories_held

    @cached_property
    def _bases(self) -> Dict[str, List[str]]:
        """The path without its ending of every module file and every package, by its last name; worked out on first use"""
        found: Dict[str, List[str]] = {}
        for path in self._files:
            if path.endswith(".py"):
                base = path[:-len("/__init__.py")] if path.endswith("/__init__.py") else path[:-len(".py")]
                found.setdefault(posixpath.basename(base), []).append(base)
        return found

    def _written_somewhere(self, module: str) -> bool:
        """Whether some directory of the project holds the file of a module, whether or not Python may start there"""
        path = "/" + module.replace(".", "/")
        return any(f"/{base}".endswith(path) for base in self._bases.get(posixpath.basename(path), ()))

    def undecided(self, importer: str, name: str) -> Tuple[str, bool]:
        """For a first name that no entry of the rules file decided for a file: why the stated roots did not, in words ("" with
        none stated), and whether the name, stated as installed, would have no effect without a further root (_stop)"""
        spoken = self._spoken_roots(importer)
        roots = self._holding(spoken, importer)
        why = "" if not spoken else f"no stated root accounts for {name}" if roots else "no stated root holds this file"
        return why, self._stop(name, roots) is not None

    def stopped_somewhere(self, name: str, importers: Iterable[str]) -> Optional[str]:
        """That an installed name has no effect, for every file where no root is stated, else for some of these files, and why,
        in words; None where it has one for each: what lies directly under a stated root is named first"""
        if not (self._whole or self._parts):
            stop = self._stop(name, ())
            return f"has no effect: {stop.words('')}" if stop is not None else None
        found = None
        for importer in importers:
            stop = self._stop(name, self._holding(self._spoken_roots(importer), importer))
            if stop is not None and stop.root is not None:
                return f"has no effect for some files: {stop.words('them')}"
            found = found or stop
        return f"has no effect for some files: {found.words('them')}" if found is not None else None
