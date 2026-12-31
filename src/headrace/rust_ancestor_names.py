"""The Rust rule of file cycle detection, read name by name (U1b, rule E1): a Rust file F's edge to the file T that
holds one of its own ancestor modules counts for no file cycle when at least one use path of F reaches T and every
such path is one of these, each also passing (g):
(t) test code (F's scan entry marks it, or every use of F is test code): not asked further;
(a) a name N of T's top level: the path's own settle on T (its last) finds N declared and no module of T; N is in T's
    top_names or is a macro_rules! of T; no named use written at T's file level binds N (unless it certainly names
    something outside the project), no extern crate of T binds it, no #[macro_export] macro of another file puts it
    at T as a crate root, T invokes no item macro, and no glob written at T's file level can bring N
    (rust_ancestor_globs: what the scan cannot see into may bring anything);
(b) the module itself (named or globbed), or a glob of an inline module of T: T invokes no item macro and every use of
    T at every scope reaches only T, F or F's descendants, and is no internal path that reaches no file nor a use
    (glob or named) through a module of T without its file (F may reach a sibling through the module's name in a body
    path, and T may reach it only from inside an inline module);
(g) when the path's first settle is on another file G that passed it on: a named use at G's file level binds the
    name, or G declares it, or G invokes no item macro, the glob search finds exactly one module and no other module
    G's globs reach can bring the name.
Any other path keeps the edge (a path through an inline module of T among them), and so does an edge no known path of
F reaches. A target whose scan entry records no top_names (an earlier scan, another tool) is judged by the rule before
U1b (rust_cycles._UseReading)."""
from typing import Set, Tuple

from .rust_ancestor_globs import GlobReading, last_rest, own_rest


class NameReading(GlobReading):
    """Rule E1 over the use paths of the project's Rust files (module docstring)"""

    def certain(self, importer: str, target: str) -> bool:
        """Whether every use path of importer that reaches target is test code or certain (module docstring); false
        when none of importer's use paths reaches target"""
        if self._top.get(target) is None:
            return self._main.certain(importer, target)
        modules, inline = self._modules.get(target, (set(), set()))
        reached = False
        for glob, _, files, settled, first, _, _, number in self.paths(importer):
            if target not in files:
                continue
            reached = True
            if self._is_test(importer, number):
                continue
            # The path's own settle on target is its last one (the glob search's settles come before it)
            own = [(tuple(rest), declared) for where, rest, declared in settled if where == target][-1:]
            if not own or not own[0][1]:
                return False  # no settle on target, or the fallback kept the path there
            if first is not None and first[0] != target and self._facade(first[0], first[1]):
                return False
            if self._kind(target, importer, own[0][0], glob, modules, inline):
                return False
        return reached

    def _is_test(self, importer: str, number: int) -> bool:
        flagged = self._tests.get(importer)
        return flagged is not None and (number in flagged or self._whole_test(importer))

    def _kind(self, target: str, importer: str, rest: Tuple[str, ...], glob: bool, modules: Set[str],
              inline: Set[str]) -> str:
        """Why a path whose own settle on target leaves rest is not certain ("" when it is)"""
        if not rest:
            return "" if self._stay_inside(target, importer) else "module-itself:uses-leave"
        if rest[0] not in modules:
            return self._not_own(target, rest[0])
        if rest[0] in inline and glob:
            # A glob of an inline module of target (of an enum or a module inside it)
            return "" if self._stay_inside(target, importer) else "inline-module-globbed:uses-leave"
        # Any other path through a module of target (an inline module named or passed through, a mod declaration
        # without its file): what it brings cannot be told from target's names
        return "through-a-module-of-T"

    def _not_own(self, target: str, name: str) -> str:
        """Why name, taken from target's top level, is not certainly target's own ("" when it is)"""
        self._asked = target
        for bound, held, _, number, segments in self.binds(target):
            if bound == name and not held and not self._outside(target, number, segments):
                return "named-use-binds"
        if name in self._extern.get(target, ()):
            return "extern-crate-binds"
        if name in self._foreign_macros.get(target, ()):
            return "exported-macro-of-another-file"
        if name not in (self._top.get(target) or ()) and name not in self._own_macros.get(target, ()):
            return "not-in-top-names"
        if target in self._item_macros:
            return "item-macro-in-T"
        return self.supplies(target, name, set())

    def _facade(self, facade: str, rest: Tuple[str, ...]) -> str:
        """Why a path whose first settle is on another file than the target (which passed it on) is not certain (""
        when it is): a named use of that file that binds the name is followed as the index does; a glob is certain
        only when the file invokes no item macro and nothing but the one module the index found can bring the name"""
        if not rest:
            return ""
        name = rest[0]
        self._asked = facade
        if any(bound == name and not held for bound, held, _, _, _ in self.certain_binds(facade)):
            return ""
        if any(bound == name and not held for bound, held, _, _, _ in self.binds(facade)):
            return "facade-alias-unclear(%s)" % facade  # the index may have followed the other import of that path
        if name in self._index._declared.get(facade, ()):
            return ""  # a module of the facade that has a file of its own, or a name it declares: not a glob
        if facade in self._item_macros:
            return "facade-item-macro(%s)" % facade
        found = self._index._search(facade, name, 0, frozenset()) if facade in self._index._visible else ()
        if len(found) != 1:
            return "facade-candidates(%s:%d)" % (facade, len(found))
        return self.supplies(facade, name, {(found[0], False, name)})

    def _stay_inside(self, target: str, importer: str) -> bool:
        """Kind (b): target invokes no item macro, and every use of target at every scope (the importer may reach a
        sibling through a module name in a body path, and target may reach it only from inside an inline module)
        reaches only target, the importer or its descendants, and is no internal path that reaches no file nor a use
        through a module of target without its file"""
        if target in self._item_macros:
            return False  # an item macro of target may write uses the scan does not see
        for _, internal, files, settled, _, written, _, _ in self.paths(target):
            if internal and not files:
                return False
            if target in files and \
                    self._hidden_module(target, own_rest(last_rest(settled, target), written)):
                return False
            if any(item not in (target, importer) and not self._index.holds_ancestor(item, importer)
                   for item in files):
                return False
        return True
