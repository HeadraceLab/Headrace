"""PHP visibility - which Composer packages a PHP file sees (a mixin of php_packages.PhpPackageIndex)

Moved out of php_packages with no change of behaviour (stream size-headroom, queue row SZ-1).
"""
import posixpath
from typing import Dict, FrozenSet, Iterable, List, Optional, Tuple

from .budgets import PrefixIndex
from .php_composer import _holds, _normalize, component_closures


class _PackageVisibility:
    """Which Composer packages a file sees (design section 6, decision 5): its own package (the nearest one above it),
    every package enclosing it, and the path-repository packages of those, transitively. A view is the own package
    and the enclosing ones; a package is seen when the closure of one of them holds it (a package and its
    path-repository packages, transitively, computed once per strongly connected component of the path-repository
    graph, as are the namespaces its files declare). With one package, or
    for a file under no package, every package is seen (view None)."""

    def _init_visibility(self) -> None:
        packages = self._model.get("packages") or {}
        self._packages = frozenset(key for key, value in packages.items() if isinstance(value, dict))
        # Package -> the packages its path repositories name (each once, only packages of the model)
        self._repositories = {key: tuple(dict.fromkeys(
            str(item) for item in packages[key].get("path_repositories") or () if str(item) in self._packages))
            for key in self._packages}
        # The package of each prefix (aligned with _prefixes) and the (path, package) of each classmap path and
        # autoloaded file
        self._prefix_packages = [str(item[4]) if len(item) >= 5 else "" for item in self._model.get("prefixes") or ()
                                 if isinstance(item, (list, tuple)) and len(item) >= 4]
        self._autoload_owners = [(str(item[0]), str(item[2])) for key in ("classmap", "files")
                                 for item in self._model.get(key) or ()
                                 if isinstance(item, (list, tuple)) and len(item) >= 3]
        self._package_of: Dict[str, Optional[str]] = {}
        # Package -> its strongly connected component of the path-repository graph, and each component's closure;
        # computed for every package at once on first use (_compute_closures)
        self._components: Optional[Dict[str, int]] = None
        self._component_closures: List[FrozenSet[str]] = []
        self._views: Dict[str, Tuple[str, ...]] = {}
        # Package (None for a file under none) -> view (tests or not) -> the namespaces its files declare; the same
        # per closure, computed once
        self._package_namespaces: Dict[Optional[str], Dict[bool, PrefixIndex]] = {}
        self._closure_namespaces: Dict[Tuple[int, bool], PrefixIndex] = {}

    def package_of(self, path: str) -> Optional[str]:
        """The directory of the Composer package a file belongs to (the nearest one above it); None for none"""
        rel = _normalize(path)
        if rel in self._package_of:
            return self._package_of[rel]
        place, found = posixpath.dirname(rel), None
        while True:
            if place in self._packages:
                found = place
                break
            if not place:
                break
            place = posixpath.dirname(place)
        self._package_of[rel] = found
        return found

    def _closure(self, package: str) -> FrozenSet[str]:
        """A package and its path-repository packages, transitively: the closure of its component, shared by every
        package of the component"""
        component = self._component(package)
        return frozenset((package,)) if component is None else self._component_closures[component]

    def _component(self, package: str) -> Optional[int]:
        """The strongly connected component of a package of the model (None for any other place)"""
        if self._components is None:
            self._components, self._component_closures = component_closures(self._packages, self._repositories)
        return self._components.get(package)

    def _view(self, importer: str) -> Optional[Tuple[str, ...]]:
        """The importer's own package and the packages enclosing it, whose closures it sees; None when it sees every
        package"""
        own = self.package_of(importer) if len(self._packages) > 1 else None
        if own is None:
            return None
        held = self._views.get(own)
        if held is None:
            place, chain = own, []
            while True:
                if place in self._packages:
                    chain.append(place)
                if not place:
                    break
                place = posixpath.dirname(place)
            held = self._views[own] = tuple(chain)
        return held

    def _in_view(self, view: Optional[Tuple[str, ...]], package: Optional[str]) -> bool:
        return view is None or any(package in self._closure(place) for place in view)

    def _sees_file(self, view, path: str) -> bool:
        """Whether a file is seen: no view, a file under no package or in a package of the view, or one a classmap
        path or autoloaded file of a package of the view holds"""
        if view is None:
            return True
        package = self.package_of(path)
        return package is None or self._in_view(view, package) or any(
            self._in_view(view, owner) and _holds(place, path) for place, owner in self._autoload_owners)

    def _note_package_namespaces(self, path: str, namespaces: Iterable[str], views) -> None:
        if len(self._packages) > 1:
            held = self._package_namespaces.setdefault(self.package_of(path),
                                                       {True: PrefixIndex("\\"), False: PrefixIndex("\\")})
            for view in views:
                held[view].update(namespaces)

    def _sees_namespace(self, view, namespace: str, tests: bool) -> bool:
        """Whether a file the view sees (every file without a view) declares the namespace or one below it"""
        if view is None:
            return namespace in self._namespaces[tests]
        if namespace in (self._package_namespaces.get(None) or {}).get(tests, ()):
            return True
        for place in view:
            key = (self._component(place), tests)
            held = self._closure_namespaces.get(key)
            if held is None:
                held = PrefixIndex("\\")
                for package in self._closure(place):
                    held.update((self._package_namespaces.get(package) or {}).get(tests, ()))
                self._closure_namespaces[key] = held
            if namespace in held:
                return True
        return False
