"""
R globals - check (b) of design section 9: the implicit globals of an R script (r.implicit_globals)

A script uses a name it does not define and that another file of its sub-project (or of the loose set) defines at top
level. Read once per scan results (RGlobalsIndex): the definers of each name (r_defines of the R files that are no
test and no package code), the savers of each literal save() file name (r_saves), and the source edges in both
directions (the scan's imports, resolved by r_packages.RPackageIndex). For a checked file B, one breadth-first search
from B over source edges (at most MAX_VISITED files) tells whether a definer runs before B's code:

- hidden order (no definer reached, at the configured severity): B works only when a definer ran first, and a
  load(<literal>) of a file only another script saves likewise; one of B's direct importers that sources a definer
  directly is named (run.R sources both);
- global through source (a definer of a value reached, info): the value should be an argument.

An entry file (a path of r.entry_points, and _targets.R with r.targets_file on; Addendum 6) establishes the visible
order: it loads the files it sources, directly, through a directory loader (a directory's files in sorted path
order) or transitively, each at its first load (entry_order, computed once per entry file). When no definer of a
name is reached from B and an entry file loads B and a definer, a use inside a function body is resolved, and a
top-level use is resolved when every such entry file loads a definer before B; otherwise it is an order finding
(run.R sources this file before R/helpers.R, which defines 'clean_data'). Without such an entry file the hidden-order
rule stands. A literal load() of a file only other scripts save follows the same order, the savers in the place
of the definers (Addendum 7 (3)). A standalone Shiny application (a directory holding app.R, or server.R and ui.R) is an entry file
of its own that loads global.R, the files of its R/ directory in sorted path order, then ui.R, server.R and app.R
(shiny_load_lists), as Shiny runs them.

A load() whose path is not literal, or one no file saves, and the other calls r_symbols marks as opaque (attach(),
list2env(), sys.source(envir =), eval(parse())) end the search for candidates at their line, with a note. Names are
read with the data-masking functions (r_names.DATA_MASKING_FUNCTIONS and r.implicit_globals.nse_functions) and the
base call allowlist (r_names.BASE_CALLS) applied.
"""
import posixpath
from collections import deque
from typing import Dict, List, Optional, Set, Tuple

from .base import Violation, is_test_path, ruled
from ..visible import verb_for

MAX_VISITED = 2000
CAP_NOTE = "implicit globals (more than 2,000 sourced files)"
OPAQUE_NOTE = "implicit globals after line {line} (the file calls {call}(); the names it creates are unknown)"
# The name of a standalone Shiny application as an entry file (shiny_load_lists)
SHINY_ENTRY = "the Shiny application in {directory}"


class RGlobalsIndex:
    """The definers, savers and source edges of a project's R files (see the module docstring)"""

    def __init__(self, project_map: Dict, packages, entries=()):
        from ..r_packages import is_r_path, split_import
        self.packages = packages
        self.entries = list(dict.fromkeys(entries))
        self._orders: Optional[List[Tuple[str, Dict[str, int]]]] = None
        # the source targets of each file in the order its source() calls load them
        self.ordered: Dict[str, List[str]] = {}
        self.definers: Dict[str, List[Tuple[str, str]]] = {}
        self.savers: Dict[str, Set[str]] = {}
        self.saved: Dict[Tuple[str, str], Set[str]] = {}
        self.forward: Dict[str, Set[str]] = {}
        self.importers: Dict[str, Set[str]] = {}
        imports = project_map.get("imports") or {}
        paths: List[str] = []
        for entry in project_map.get("files") or ():
            path = str(entry.get("path", "")) if isinstance(entry, dict) else ""
            if not is_r_path(path):
                continue
            paths.append(path)
            for written in imports.get(path) or ():
                kind, rest = split_import(written)
                if kind != "source":
                    continue
                for target in packages.source_targets(rest, path):
                    self.ordered.setdefault(path, []).append(target)
                    self.forward.setdefault(path, set()).add(target)
                    self.importers.setdefault(target, set()).add(path)
            if is_test_path(path) or packages.is_package_code(path):
                continue
            for item in entry.get("r_defines") or ():
                if isinstance(item, (list, tuple)) and len(item) >= 3:
                    self.definers.setdefault(str(item[0]), []).append((path, str(item[2])))
            for item in entry.get("r_saves") or ():
                if isinstance(item, (list, tuple)) and len(item) >= 3 and item[0] == "save" and item[1]:
                    name = posixpath.basename(str(item[1]))
                    self.savers.setdefault(name, set()).add(path)
                    self.saved.setdefault((name, path), set()).update(str(saved) for saved in item[2] or ())
        self.shiny = shiny_load_lists(paths)

    def reached(self, start: str, wanted: Set[str]) -> Optional[Set[str]]:
        """The files of wanted a breadth-first search from start over source edges reaches, stopping once every one
        is seen; None when more than MAX_VISITED files would be visited"""
        seen, queue, found = {start}, deque([start]), set()
        while queue and found != wanted:
            for target in self.forward.get(queue.popleft(), ()):
                if target in seen:
                    continue
                if len(seen) >= MAX_VISITED:
                    return None
                seen.add(target)
                queue.append(target)
                if target in wanted:
                    found.add(target)
        return found

    def entry_orders(self) -> List[Tuple[str, Dict[str, int]]]:
        """(entry file, {file: the position of its first load}) per entry file of the scan results, in the order the
        entries are given; computed once"""
        if self._orders is None:
            self._orders = [(entry, self._load_order(entry)) for entry in self.entries if entry in self.importers
                            or entry in self.forward]
            self._orders += [(SHINY_ENTRY.format(directory=directory or "."), self._load_order(None, files))
                             for directory, files in self.shiny]
        return self._orders

    def _load_order(self, entry: Optional[str], loads=None) -> Dict[str, int]:
        """The files an entry file loads (or, for entry None, the files of loads in their order), each at the position
        of its first load: a depth-first walk over the source edges in the order the files source them (a sourced
        file runs before the next statement of its importer)"""
        order = {entry: 0} if entry is not None else {}
        stack = [iter(self.ordered.get(entry, ()) if entry is not None else loads)]
        while stack:
            target = next(stack[-1], None)
            if target is None:
                stack.pop()
            elif target not in order:
                order[target] = len(order)
                stack.append(iter(self.ordered.get(target, ())))
        return order


def shiny_load_lists(paths) -> List[Tuple[str, List[str]]]:
    """(directory, its files in the order Shiny runs them) per standalone Shiny application of paths
    (duplication_families.r_shiny_apps): global.R, the R files directly in its R/ directory in sorted path order, then
    ui.R, server.R and app.R"""
    from .duplication_families import r_shiny_apps
    apps = r_shiny_apps(paths)
    if not apps:
        return []
    present = set(paths)
    found = []
    for directory in sorted(apps):
        def at(name: str) -> str:
            return posixpath.join(directory, name) if directory else name
        helpers = sorted(path for path in paths if posixpath.dirname(path) == at("R"))
        files = [at("global.R")] + helpers + [at(name) for name in ("ui.R", "server.R", "app.R")]
        found.append((directory, [path for path in files if path in present]))
    return found


def _listed(paths) -> str:
    paths = sorted(paths)
    return paths[0] if len(paths) == 1 else ", ".join(paths[:-1]) + " and " + paths[-1]


class RGlobals:
    """Check (b) for one checked file under the normalized r.implicit_globals setting"""

    def __init__(self, settings: Dict, index: RGlobalsIndex):
        self.settings = settings
        self.index = index

    def _opaque(self, symbols, rel: str) -> Tuple[Optional[int], str, Dict[int, Set[str]]]:
        """(the first opaque line, the call there, the names each paired literal load() binds by line)"""
        line, call = symbols.opaque_from, "load"
        if line is not None:
            heads = [c for c in symbols.calls if c.line == line]
            call = min(heads, key=lambda c: c.args_span[0]).name.rsplit("::", 1)[-1] if heads else "load"
        bound: Dict[int, Set[str]] = {}
        for load in symbols.loads:
            if load.kind != "load" or load.path is None:
                continue
            name = posixpath.basename(load.path)
            savers = self.index.savers.get(name, set()) - {rel}
            if savers:
                bound[load.line] = set().union(*(self.index.saved[(name, saver)] for saver in savers))
            elif line is None or load.line < line:
                line, call = load.line, "load"
        return line, call, bound

    def check(self, rel: str, code: str, own_group, notes: Optional[List[str]]) -> List[Violation]:
        from ..r_names import BASE_CALLS, DATA_MASKING_FUNCTIONS
        from ..r_symbols import r_symbols
        masking = DATA_MASKING_FUNCTIONS | frozenset(self.settings.get("nse_functions") or ())
        symbols = r_symbols(code, rel, masking_calls=masking, base_calls=BASE_CALLS)
        if symbols.free_names is None:
            return []
        opaque, call, bound = self._opaque(symbols, rel)
        if opaque is not None and notes is not None:
            notes.append(OPAQUE_NOTE.format(line=opaque, call=call))
        own = {item.name for item in symbols.assignments} | {f.name for f in symbols.functions if f.top_level}
        now = dict(symbols.free_now)
        loaded = set().union(*bound.values()) if bound else set()
        candidates: Dict[str, Tuple[int, Dict[str, str]]] = {}
        for name, line in symbols.free_names:
            if name in own or name in loaded or (opaque is not None and line >= opaque):
                continue
            definers = {path: kind for path, kind in self.index.definers.get(name, ())
                        if path != rel and self.index.packages.subproject_of(path) == own_group}
            if definers:
                candidates[name] = (line, definers)
        loads, seen = {}, set()
        for load in symbols.loads:
            if load.line in bound and posixpath.basename(load.path) not in seen:  # each file once, at its first load
                name = posixpath.basename(load.path)
                seen.add(name)
                loads[load.line] = (load.path, self.index.savers[name] - {rel})
        wanted = {path for _, definers in candidates.values() for path in definers}
        wanted |= {path for _, savers in loads.values() for path in savers}
        if not wanted:
            return []
        reached = self.index.reached(rel, wanted)
        if reached is None:
            if notes is not None:
                notes.append(CAP_NOTE)
            return []
        found = [self._finding(rel, name, line, definers, reached, now.get(name))
                 for name, (line, definers) in candidates.items()]
        for line, (path, savers) in loads.items():
            if not savers & reached:
                found.append(self._load_finding(rel, line, posixpath.basename(path), savers, symbols))
        return [ruled(violation, "r.implicit_globals") for violation in found if violation is not None]

    def _finding(self, rel: str, name: str, line: int, definers: Dict[str, str], reached: Set[str],
                 top_line: Optional[int]) -> Optional[Violation]:
        """hidden order when no definer is reached (or the entry files' order, _entry_finding); global through source
        when a reached definer defines a value; top_line the line of the first top-level use, None for none"""
        hit = [path for path in definers if path in reached]
        if not hit:
            loading = [(entry, order) for entry, order in self.index.entry_orders()
                       if rel in order and any(path in order for path in definers)]
            if loading:
                return self._entry_finding(rel, name, definers, loading, top_line)
            only = "only " if len(definers) == 1 else ""  # "which only a.R defines", "which a.R and b.R define"
            text = f"uses '{name}', which {only}{_listed(definers)} {verb_for(len(definers), 'defines')}"
            return self._hidden(rel, line, text, set(definers))
        values = sorted(path for path in hit if definers[path] != "function")
        if not values:
            return None
        return Violation(type="implicit_global", severity="info", line=line, file=rel,
                         message=f"reads '{name}', a global that {values[0]} creates; pass it as an argument",
                         suggestion="pass the value to the functions that need it, or return it from a function")

    def _entry_finding(self, rel: str, name: str, definers: Dict[str, str], loading, top_line: Optional[int]
                       ) -> Optional[Violation]:
        """The entry files' order: a use inside a function body is resolved, a top-level use when each entry file
        that loads the file and a definer loads a definer first; otherwise the first such entry file is named with the
        first definer it loads"""
        if top_line is None:
            return None
        for entry, order in loading:
            if not any(order[path] < order[rel] for path in definers if path in order):
                first = min((path for path in definers if path in order), key=order.__getitem__)
                return Violation(type="implicit_global", severity=self.settings.get("severity") or "warning",
                                 line=top_line, file=rel,
                                 message=f"{entry} sources this file before {first}, which defines '{name}'",
                                 suggestion=f"source {first} before this file in {entry}, or use the name inside a "
                                            "function" if entry in self.index.entries else
                                            "define the name in global.R or the application's R/ directory, or use "
                                            "it inside a function")
        return None

    def _load_finding(self, rel: str, line: int, name: str, savers: Set[str], symbols) -> Optional[Violation]:
        """A literal load() of a file only other scripts save, none reached: the entry files' order when one loads
        this file and a saver (the saver is the definer, the load a use: resolved inside a function, or when every
        such entry file loads a saver first; Addendum 7 (3)), else the hidden order"""
        loading = [(entry, order) for entry, order in self.index.entry_orders()
                   if rel in order and any(path in order for path in savers)]
        if not loading:
            return self._hidden(rel, line, f"loads {name}, which only {_listed(savers)} writes", savers)
        if any(call.line == line and call.name.rsplit("::", 1)[-1] == "load" and not call.top_level
               for call in symbols.calls):
            return None
        for entry, order in loading:
            if not any(order[path] < order[rel] for path in savers if path in order):
                first = min((path for path in savers if path in order), key=order.__getitem__)
                return Violation(type="implicit_global", severity=self.settings.get("severity") or "warning",
                                 line=line, file=rel, message=f"{entry} sources this file before {first}, which "
                                                              f"writes {name}",
                                 suggestion=f"source {first} before this file in {entry}")
        return None

    def _hidden(self, rel: str, line: int, text: str, definers: Set[str]) -> Violation:
        """A hidden-order finding: the text, the reason, and a direct importer of the file that sources a definer"""
        if len(definers) == 1:
            text += f"; this file does not source it, so it works only when {posixpath.basename(next(iter(definers)))}" \
                    " ran first"
        else:
            text += "; this file sources none of them, so it works only when one of them ran first"
        both = sorted(importer for importer in self.index.importers.get(rel, ())
                      if self.index.forward.get(importer, set()) & definers)
        if both:
            text += f" ({both[0]} sources both)"
        return Violation(type="implicit_global", severity=self.settings.get("severity") or "warning", line=line,
                         file=rel, message=text,
                         suggestion="source() the file that defines it, or pass the value as an argument")
