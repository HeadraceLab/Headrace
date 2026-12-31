"""The comparison keys of the duplicate checker: the keys of PHP, C# and C++ names, the C++ and Swift entries of the
family tables, whether two Swift conditional-compilation gates exclude each other, and the Rust crates whose items
compare."""
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

from ..swift_symbols import GATES_TRUNCATED as _SWIFT_GATES_TRUNCATED


def _php_key(namespace, name) -> str:
    """The key of a PHP free function or type in the duplicate indexes: its fully qualified name with its ASCII
    letters in lower case (php_lower: PHP resolves function, class and namespace names without regard to the case of
    their ASCII letters)"""
    namespace = str(namespace or "").strip("\\")
    from ..php_syntax import php_lower  # lazy (tests/test_split_d.py)
    return php_lower(f"{namespace}\\{name}" if namespace else str(name))


def _cpp_type_key(declared) -> str:
    """The duplicate key of a C++ type record: its qualified name, a class template's with its parameter count
    (ns::Box<2>), as the scan entries write exported_types"""
    return declared.qualified if declared.template is None else f"{declared.qualified}<{declared.template}>"


def _cpp_function_key(function) -> str:
    """The duplicate key of a C++ function record: its qualified name (an extern "C" function's unqualified name: C
    linkage ignores namespaces) and its parameter count, ns::f/2"""
    return f"{function.name if function.linkage == 'C' else function.qualified}/{function.parameters}"


def _cpp_unqualified(key: str) -> str:
    """The unqualified name of a C++ duplicate key (ns::Box<2> gives Box, ns::Cls::run/1 gives run)"""
    name = key.rsplit("/", 1)[0] if "/" in key and key.rsplit("/", 1)[1].isdigit() else key
    if name.endswith(">") and "<" in name:
        name = name[:name.rindex("<")]
    return name.rsplit("::", 1)[-1]


def _cpp_entry_records(entry: Dict, path: str, types: Dict[str, Set[str]], functions: Dict[str, Set[str]],
                       gates: Dict[Tuple[str, str], Tuple], ignored) -> None:
    """Add the exported types and functions of a C++ files entry to the type and function indexes (key -> files)
    and their #if stacks to gates ((key, path) -> stacks): each [key, linkage] of exported_types and [key, parameter
    count, linkage] of exported_functions (keyed key/count) but the names ignored(name) matches; the stacks are those
    of gated_types ([key, line, frames]) and gated_functions ([key, parameter count, line, frames]), plus () for each
    record of the key without one. A vendored file (source_walk.is_cpp_vendored_path) adds nothing"""
    from .. import source_walk
    if source_walk.is_cpp_vendored_path(path):
        return
    counts: Dict[Tuple[str, bool], int] = {}
    for field, is_function in (("exported_types", False), ("exported_functions", True)):
        for item in entry.get(field) or []:
            if not isinstance(item, (list, tuple)) or not item or (is_function and len(item) < 2):
                continue
            key = f"{item[0]}/{item[1]}" if is_function else str(item[0])
            if ignored(_cpp_unqualified(key)):
                continue
            counts[(key, is_function)] = counts.get((key, is_function), 0) + 1
    if not counts:
        return
    stacks: Dict[str, List[Tuple]] = {}
    for field, is_function in (("gated_types", False), ("gated_functions", True)):
        for item in entry.get(field) or []:
            if not isinstance(item, (list, tuple)) or len(item) < (4 if is_function else 3):
                continue
            key = f"{item[0]}/{item[1]}" if is_function else str(item[0])
            frames = tuple(tuple(frame) for frame in item[-1] or ()
                           if isinstance(frame, (list, tuple)) and len(frame) == 3)
            stacks.setdefault(key, []).append(frames)
    for (key, is_function), count in counts.items():
        (functions if is_function else types).setdefault(key, set()).add(path)
        gated = stacks.get(key, [])[:count]
        gates[(key, path)] = tuple(gated) + ((),) * (count - len(gated))


# Swift access levels: what a module that sees the declaring one can name, and what never leaves its file
_SWIFT_VISIBLE = frozenset({"open", "public"})
_SWIFT_FILE_SCOPED = frozenset({"private", "fileprivate"})


def _swift_entry_types(entry: Dict, path: str, types: Dict[str, Set[str]],
                       swift_types: Dict[Tuple[str, str], Tuple[FrozenSet[str], Tuple]], ignored) -> None:
    """Add the exported types of a Swift files entry to the type index (name -> files) and to swift_types ((name,
    path) -> (access levels, #if stacks)): each [name, access] of exported_types but the private and fileprivate ones
    and the names ignored(name) matches; the stacks are those of gated_types ([name, line, [[if line, branch,
    condition], ...]]), plus () for each declaration of the name without one"""
    counts: Dict[str, int] = {}
    accesses: Dict[str, Set[str]] = {}
    for item in entry.get("exported_types") or []:
        if not isinstance(item, (list, tuple)) or not item:
            continue
        name = str(item[0])
        access = str(item[1]) if len(item) > 1 else "internal"
        if access in _SWIFT_FILE_SCOPED or ignored(name):
            continue
        counts[name] = counts.get(name, 0) + 1
        accesses.setdefault(name, set()).add(access)
    if not counts:
        return
    stacks: Dict[str, List[Tuple]] = {}
    for item in entry.get("gated_types") or []:
        if not isinstance(item, (list, tuple)) or len(item) < 3 or str(item[0]) not in counts:
            continue
        frames = tuple(tuple(frame) for frame in item[2] or () if isinstance(frame, (list, tuple)) and len(frame) == 3)
        stacks.setdefault(str(item[0]), []).append(frames)
    for name, count in counts.items():
        gated = stacks.get(name, [])[:count]
        types.setdefault(name, set()).add(path)
        swift_types[(name, path)] = (frozenset(accesses[name]), tuple(gated) + ((),) * (count - len(gated)))


# The modules of a canImport(...) atom that do not exist on a platform of os(...) (Addendum 3, point 2): Darwin on
# Windows and Linux, Glibc and Musl on the Apple platforms, WinSDK outside Windows
_APPLE_PLATFORMS = frozenset({"macOS", "iOS", "tvOS", "watchOS", "visionOS", "OSX"})


def _absent_on(module: str, platform: str) -> bool:
    """Whether the module of a canImport(module) atom does not exist on the platform of os(platform)"""
    if module == "Darwin":
        return platform in ("Windows", "Linux")
    if module in ("Glibc", "Musl"):
        return platform in _APPLE_PLATFORMS
    if module == "WinSDK":
        return platform != "Windows"
    return False


def _atom(condition: str, function: str) -> Optional[str]:
    """The argument of a condition that is the single atom function(argument) (os(Linux) gives Linux), else None"""
    text = condition.strip()
    prefix = function + "("
    if not text.startswith(prefix) or not text.endswith(")"):
        return None
    argument = text[len(prefix):-1]
    if "(" in argument or ")" in argument or "," in argument:
        return None
    return argument.strip()


def _unwrapped(condition: str) -> str:
    """A condition without the parentheses that enclose all of it ((os(A) || os(B)) gives os(A) || os(B)); the
    parentheses are paired in one pass"""
    text = condition.strip()
    closing: Dict[int, int] = {}
    opened: List[int] = []
    for position, character in enumerate(text):
        if character == "(":
            opened.append(position)
        elif character == ")" and opened:
            closing[opened.pop()] = position
    start, end = 0, len(text) - 1
    while start < end and text[start] == "(" and closing.get(start) == end:
        start, end = start + 1, end - 1
        while start <= end and text[start].isspace():
            start += 1
        while end >= start and text[end].isspace():
            end -= 1
    return text[start:end + 1]


def _or_terms(condition: str) -> List[str]:
    """The top-level || terms of a condition (one pass; the condition itself when it has none)"""
    text = _unwrapped(condition)
    terms, depth, start, position = [], 0, 0, 0
    while position < len(text):
        character = text[position]
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif depth == 0 and text.startswith("||", position):
            terms.append(text[start:position])
            start = position + 2
            position += 1
        position += 1
    terms.append(text[start:])
    return [term.strip() for term in terms]


def _negated_os(condition: str) -> Optional[str]:
    """The platform of a condition !os(X) (or !(os(X)), the #else of #if os(X)), else None"""
    text = condition.strip()
    if not text.startswith("!"):
        return None
    return _atom(_unwrapped(text[1:]), "os")


def _and_terms(condition: str) -> List[str]:
    """The top-level && terms of a condition (one pass; the condition itself when it has none)"""
    text = _unwrapped(condition)
    terms, depth, start, position = [], 0, 0, 0
    while position < len(text):
        character = text[position]
        if character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
        elif depth == 0 and text.startswith("&&", position):
            terms.append(text[start:position])
            start = position + 2
            position += 1
        position += 1
    terms.append(text[start:])
    return [term.strip() for term in terms]


def _normalized(condition: str) -> str:
    """A condition in the form the frames are compared in: !(os(X)) (an #else) as !os(X) (C-6)"""
    platform = _negated_os(condition)
    return f"!os({platform})" if platform is not None else condition


def _conditions_exclusive(first: str, second: str) -> bool:
    """Whether two #if conditions can never both hold (Addendum 4, point 3, rules b and c): os(X) against !os(X) (or a
    condition with !os(X) among its top-level && terms: the #else after #elseif, C-6), or
    os(X) against a condition whose every top-level || term is an os(Y) with Y != X or a canImport(Z) of a module
    that does not exist on X; everything else, !os(X) against any other condition included, is compared"""
    for one, other in ((first, second), (second, first)):
        platform = _atom(_unwrapped(one), "os")
        if platform is None:
            continue
        if any(_negated_os(term) == platform for term in _and_terms(other)):
            return True  # !os(X), or an #else after #elseif that negates os(X) among the earlier conditions
        exclusive = True
        for term in _or_terms(other):
            target = _atom(_unwrapped(term), "os")
            module = _atom(_unwrapped(term), "canImport") if target is None else None
            if not ((target is not None and target != platform) or (module is not None and _absent_on(module, platform))):
                exclusive = False
                break
        if exclusive:
            return True
    return False


def swift_gates_exclusive(first, second, same_file: bool) -> bool:
    """Whether two Swift declarations' #if stacks (tuples of (if line, branch, condition) frames,
    swift_symbols.SwiftType.gates) are exclusive, so the two are never compiled together: at some depth at which
    every shallower frame of the two has the same condition, (a) the frames are two branches of one directive (the
    same #if line in one file, same_file, and different branches), or (b, c) their conditions exclude each other
    (_conditions_exclusive); frames are compared with !(os(X)) read as !os(X) (C-6). A declaration without a stack is
    never exclusive with another; one whose stack ends in swift_symbols.GATES_TRUNCATED (nested deeper than the
    recognizer keeps, RB-4) is exclusive with every other. The duplicate check compares a file with other files only
    (two declarations of a name in one file are the compiler's to reject), so it passes same_file False; rule (a)
    serves callers that compare within one file (C-7)"""
    if any(stack and tuple(stack[-1]) == _SWIFT_GATES_TRUNCATED for stack in (first, second)):
        return True  # a record under #if nesting deeper than the recognizer keeps is never paired (RB-4)
    for (first_line, first_branch, first_condition), (second_line, second_branch, second_condition) in zip(
            first, second):
        if same_file and first_line == second_line and first_branch != second_branch:
            return True
        if _conditions_exclusive(str(first_condition), str(second_condition)):
            return True
        if _normalized(str(first_condition)) != _normalized(str(second_condition)):
            return False
    return False


def parted_by_the_limit(gates, stacks, truncated, exclusive) -> bool:
    """Whether the limit of #if nesting alone parts a declaration of the checked file (its #if stack, gates) from those of
    another file (stacks, each exclusive with gates): one of these is cut at the limit (its last frame is truncated, the
    family's GATES_TRUNCATED), and the conditions still recorded of it do not exclude the checked one's (exclusive, the
    family's rule), so that nothing but the cut says that the two are never compiled together. Not where gates is cut
    itself: the checked file's own record says that its declaration is compared with none"""
    if gates and tuple(gates[-1]) == truncated:
        return False
    return any(stack and tuple(stack[-1]) == truncated and not exclusive(gates, stack[:-1]) for stack in stacks)


def _csharp_key(namespace, name) -> str:
    """The key of a C# type in the duplicate index: its fully qualified name with the CLR arity suffix (App.Result`1),
    as written (C# compares names case-sensitively)"""
    namespace = str(namespace or "")
    return f"{namespace}.{name}" if namespace else str(name)


class _RustCrates:
    """What Rust duplicate detection needs from the crate model of scan results (rust_crates.project_rust_crates):
    each file's places in the module trees (crate root, module path), the gates of the mod declarations
    (rust_crates.RustModuleGates; test_only is its rule), and each package's workspace and library"""

    def __init__(self, project_map: Dict, project_root=None):
        from ..rust_crates import RustModuleGates, RustModuleIndex, package_finder, project_rust_crates
        model = project_rust_crates(project_map, project_root)
        self._index = RustModuleIndex(model)
        self._packages = model.get("packages") or {}
        self._find_package = package_finder(self._packages)
        self._gates = RustModuleGates(self._index, project_map.get("files") or [])
        self.test_only = self._gates.test_only
        self._library: Dict[str, bool] = {}

    def _package(self, path: str) -> Tuple[Optional[str], str, bool]:
        directory = self._find_package(path)
        info = self._packages.get(directory) or {} if directory is not None else {}
        return directory, str(info.get("workspace", directory or "")), bool(info.get("lib"))

    def _in_library(self, path: str) -> bool:
        """Whether the file lies in the module tree of its package's library crate root"""
        known = self._library.get(path)
        if known is None:
            directory = self._find_package(path)
            lib = (self._packages.get(directory) or {}).get("lib") if directory is not None else None
            known = self._library[path] = bool(lib) and any(root == lib for root, _ in self._index.locations(path))
        return known

    def other_package(self, checked: str, other: str) -> bool:
        """Whether two Rust files lie in different packages"""
        return self._find_package(checked) != self._find_package(other)

    def comparable(self, checked: str, other: str) -> bool:
        """Whether two Rust files of different modules are compared: not a test-only file; library versus binary per
        crate root: two files of the library crates of one workspace (one package included), or two files of one
        binary crate (the modules of src/main.rs or of another binary target, which no other crate can name); and not
        two modules that part at siblings under mutually exclusive cfg predicates. A file the module trees do not
        place is judged by its package (the same package, or two library packages of one workspace)"""
        if self.test_only(other):
            return False
        mine, theirs = self._package(checked), self._package(other)
        roots = {root for root, _ in self._index.locations(checked)}
        other_roots = {root for root, _ in self._index.locations(other)}
        if roots and other_roots:
            libraries = self._in_library(checked) and self._in_library(other) and mine[1] == theirs[1]
            if not libraries and not (roots & other_roots and not self._in_library(checked)
                                      and not self._in_library(other)):
                return False
        elif mine[0] != theirs[0] and not (mine[1] == theirs[1] and mine[2] and theirs[2]):
            return False
        return not self._split_by_cfg(checked, other)

    def split_items(self, checked: str, scopes, other: str, other_scopes) -> bool:
        """Whether every item of a name in the checked file (at the inline module scopes of that file) and every item
        of it in the other file (at other_scopes) sit in modules that part under mutually exclusive cfg predicates
        (an inline module under a cfg is a gate, as a mod declaration is)"""
        if not any(scopes) and not any(other_scopes):
            return False
        return all(self._split_by_cfg(checked, other, mine, theirs) for mine in scopes for theirs in other_scopes)

    def _split_by_cfg(self, checked: str, other: str, scope: Tuple[str, ...] = (),
                      other_scope: Tuple[str, ...] = ()) -> bool:
        """Whether the module paths of the two files in one crate root (each followed by the inline modules scope of
        an item in it) part at sibling modules gated by mutually exclusive predicates
        (rust_symbols.cfg_mutually_exclusive: two different values of one platform key, or X and not(X))"""
        from ..rust_symbols import cfg_mutually_exclusive
        theirs = [(root, module + tuple(other_scope)) for root, module in self._index.locations(other)]
        for root, module in self._index.locations(checked):
            module = module + tuple(scope)
            for other_root, other_module in theirs:
                if other_root != root:
                    continue
                depth = next((i for i, (a, b) in enumerate(zip(module, other_module)) if a != b), None)
                if depth is None:
                    continue
                mine = self._gates.gate(root, module[:depth + 1])[0]
                yours = self._gates.gate(root, other_module[:depth + 1])[0]
                if cfg_mutually_exclusive(mine, yours):
                    return True
        return False
