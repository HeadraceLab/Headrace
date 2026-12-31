"""
Xcode project files - a bounded, literal read of a project.pbxproj for the Swift module model

read_pbxproj(text) reads the targets of one Xcode project file (the old-style property list Xcode writes) without
evaluating anything:

    {"targets": {name: {"product_type": "com.apple.product-type.application",   # "" when none
                        "test": False,                  # a unit-test or UI-testing bundle
                        "module_name": "App",           # from the build settings, see read_pbxproj
                        "files": ["Sources/App.swift", ...],   # the .swift files of the Sources phases
                        "additions": {"Helpers": ["Sub", "X.swift"]},   # per folder, the entries added to it
                        "folders": {"App": ["Legacy.swift", ...]},   # owned synchronized folders: exclusions
                        "dependencies": ["Kit", ...]}}}   # the targets of this project it depends on

Every path (a file, a folder) is POSIX and relative to the directory holding the .xcodeproj (the project's
projectDirPath prefixed), normalised; a path may start with ../ (the caller decides what to keep). An exclusion or an
addition is relative to its folder ("" for the folder itself) and is never joined to it here: the module model joins
it at claim time, so a long folder path with many entries costs its length once (Addendum 5, H2). The reader is pure:
no file system, never raises, linear in the length of the text in time and in memory, no recursion; what it produces
is at most _OUTPUT_FACTOR times the length of the text in characters, else it gives no targets and
"over_budget": True (the module model logs a warning for it). The module model
(swift_packages.swift_package_model) reads the file, places its targets and makes the paths repository-relative.
"""
import itertools
import posixpath
from typing import Dict, List, Optional, Tuple

from .budgets import limit
from .project_paths import absolute_as_written, join_written

# The literal reader of the property list (its tokens and objects) and the tables it shares with the target
# resolution live in swift_pbxproj; every name is re-exported from here
from .swift_pbxproj import (_END, _EQUALS, _ESCAPE, _ESCAPED, _EXCEPTION_SET, _FILE_REFERENCE, _GROUP,  # noqa: F401
                            _KEPT_KINDS, _KEY, _LIST, _LIST_KEYS, _MAX_PBXPROJ_DEPTH, _MAX_PBXPROJ_OBJECTS,
                            _MODULE_NAME, _OBJECT, _OBJECTS, _OPENER_OF, _PBX_TOKEN, _PRODUCT_NAME, _PUNCTUATION,
                            _RESYNC, _ROOT, _SCALAR, _SCALAR_KEYS, _SETTINGS, _SKIP, _SYNCHRONIZED_GROUP, _VALUE,
                            _objects, _string_end, _tokens, _unescape)

# Above any of these the project file reads as no targets
_MAX_PBXPROJ_BYTES = 8 << 20
# A group deeper than this below the main group, or a path longer than this, resolves to nothing
_MAX_GROUP_CHAIN = 256
_MAX_PATH_LENGTH = 4096
# The characters a read may produce in all (paths, folders, exclusions, additions), per character of the text: the
# number of the row "xcode model" of the one table (budgets.TABLE), asked once here
_OUTPUT_FACTOR = limit("xcode model")

XCODE_TEST_PRODUCT_TYPES = frozenset({"com.apple.product-type.bundle.unit-test",
                                      "com.apple.product-type.bundle.ui-testing"})

# The source trees a path resolves from; any other (<absolute>, BUILT_PRODUCTS_DIR, SDKROOT, DEVELOPER_DIR) is dropped
_IN_GROUP, _SOURCE_ROOT = "<group>", "SOURCE_ROOT"


def _isa(records: Dict[str, Dict], ident, kind: str) -> Optional[Dict]:
    record = records.get(ident) if isinstance(ident, str) else None
    return record if record is not None and record.get("isa") == kind else None


def _project(records: Dict[str, Dict], root_object: Optional[str]) -> Optional[Dict]:
    """The PBXProject the root's rootObject names; without a rootObject, the only PBXProject"""
    if root_object is not None:
        return _isa(records, root_object, "PBXProject")
    projects = [record for record in records.values() if record.get("isa") == "PBXProject"]
    return projects[0] if len(projects) == 1 else None


def _place(record: Dict, parent: Optional[str], base: Optional[str]) -> Optional[str]:
    """The path of a group or reference: from its parent group's path (<group>) or the project's directory
    (SOURCE_ROOT, base); None for another source tree, a reference with no path, a path that is absolute as written
    (project_paths.absolute_as_written, asked before the join: a backslash is a character of a name here), a place with
    nothing to start from, or a path longer than _MAX_PATH_LENGTH"""
    own = record.get("path")
    if own is None and record.get("isa") == _FILE_REFERENCE:
        return None
    tree = record.get("sourceTree", _IN_GROUP)
    start = parent if tree == _IN_GROUP else base if tree == _SOURCE_ROOT else None
    if start is None or (own and absolute_as_written(own)):
        return None
    joined = posixpath.join(start, own) if own else start
    return joined if len(joined) <= _MAX_PATH_LENGTH else None


def _paths(records: Dict[str, Dict], main_group, base: Optional[str], budget: "_Budget"
           ) -> Optional[Dict[str, Optional[str]]]:
    """{id: path or None} of the groups, synchronized groups and file references, in the order a depth-first walk
    from the main group reaches them (the children in order; a group reached twice keeps its first path, so a cycle
    ends), then those the walk does not reach, which resolve only from SOURCE_ROOT. Iterative; a group deeper than
    _MAX_GROUP_CHAIN resolves to None, and so does everything below it, and everything where base is None. None when
    the paths overspend the budget's characters."""
    resolved: Dict[str, Optional[str]] = {}
    pending = [(main_group, base, 1)]
    while pending:
        ident, parent, depth = pending.pop()
        record = records.get(ident) if isinstance(ident, str) else None
        if record is None or ident in resolved:
            continue
        kind = record.get("isa")
        if kind not in (_GROUP, _SYNCHRONIZED_GROUP, _FILE_REFERENCE):
            continue
        path = None if kind != _FILE_REFERENCE and depth > _MAX_GROUP_CHAIN else _place(record, parent, base)
        if path is not None and not budget.produce(len(path)):
            return None
        resolved[ident] = path
        if kind == _GROUP:
            for child in reversed(record.get("children") or ()):
                pending.append((child, path, depth + 1))
    for ident, record in records.items():
        if ident not in resolved and record.get("isa") in (_SYNCHRONIZED_GROUP, _FILE_REFERENCE):
            path = _place(record, None, base)   # without a parent, only SOURCE_ROOT resolves
            if path is not None and not budget.produce(len(path)):
                return None
            resolved[ident] = path
    return resolved


def _clean(path: Optional[str]) -> Optional[str]:
    """The normalised path; None for none or an absolute one"""
    if path is None:
        return None
    path = posixpath.normpath(path)
    return None if path.startswith("/") else path


def _member(folder: str, name) -> Optional[str]:
    """A membership exception or an explicit folder, relative to its synchronized folder (a leading / stripped: Xcode
    writes these relative to the folder, so the / is no root; then normalised by the one judge of a written path,
    project_paths.join_written, with the folder as its root, "" for the folder itself); None for an empty one, one
    leaving the folder, one of which what is left is absolute as written (a drive, a leading backslash), or one whose
    path joined to the folder would be _MAX_PATH_LENGTH characters or more. The common case, one name, comes back as
    the same string, no copy"""
    if not isinstance(name, str):
        return None
    name = name.lstrip("/")
    if not name or len(folder) + len(name) >= _MAX_PATH_LENGTH:
        return None
    return join_written("", name)


def xcode_module_name(text: str) -> str:
    """Xcode's default module name of a product name (its c99extidentifier form): each character other than a letter,
    a digit or _ becomes _, and a leading digit gets a _ before it"""
    name = "".join(character if character.isalnum() or character == "_" else "_" for character in text)
    return "_" + name if name[:1].isdigit() else name


class _Budget:
    """The entries a read may list in all (files, exclusions, dependencies): the length of the text; and the
    characters it may produce in all (resolved paths, files, folders, exclusions, additions): _OUTPUT_FACTOR times
    the length of the text (H2). A project file that lists or produces more (a Sources phase or a folder shared by
    thousands of targets, thousands of references below a long chain of groups) reads as no targets, so the output
    stays linear in the input with a small constant."""

    def __init__(self, size: int):
        self.left = size
        self.characters = _OUTPUT_FACTOR * size

    def spend(self, count: int) -> bool:
        self.left -= count
        return self.left >= 0

    def produce(self, characters: int) -> bool:
        self.characters -= characters
        return self.characters >= 0


def _settings(records: Dict[str, Dict], list_id, memo: Dict) -> Tuple[Optional[str], Optional[str]]:
    """(PRODUCT_MODULE_NAME, PRODUCT_NAME) of a configuration list: of each, the first configuration that sets it
    to a non-empty scalar gives its value; once per list"""
    if not isinstance(list_id, str):
        return None, None
    if list_id not in memo:
        found: List[Optional[str]] = [None, None]
        configurations = _isa(records, list_id, "XCConfigurationList")
        for config_id in (configurations or {}).get("buildConfigurations") or ():
            configuration = _isa(records, config_id, "XCBuildConfiguration")
            settings = (configuration or {}).get("buildSettings") or {}
            for index, key in enumerate((_MODULE_NAME, _PRODUCT_NAME)):
                if found[index] is None and settings.get(key):
                    found[index] = settings[key]
        memo[list_id] = (found[0], found[1])
    return memo[list_id]


def _module_name(name: str, own: Tuple, project: Tuple) -> str:
    """The target's PRODUCT_MODULE_NAME, the project's, the target's PRODUCT_NAME, the project's, else the target
    name; a value that refers to a build setting ($(TARGET_NAME), ${TARGET_NAME}, $(PROJECT_NAME), ...) gives the
    target name; then Xcode's c99extidentifier rule"""
    for value in (own[0], project[0], own[1], project[1]):
        if value:
            return xcode_module_name(name if "$(" in value or "${" in value else value)
    return xcode_module_name(name)


def _synchronized(records: Dict[str, Dict], resolved: Dict[str, Optional[str]]):
    """({group id: its folder} of the synchronized groups with a path, in walk order; {target id: [(group id, the
    membership exceptions of the group's exception sets for that target)], in walk order}). An exception set listed
    by several groups belongs to the first."""
    folders: Dict[str, str] = {}
    exceptions: Dict[str, Dict[str, List[str]]] = {}
    used = set()
    for ident, path in resolved.items():
        group = records[ident]
        folder = _clean(path)
        if group.get("isa") != _SYNCHRONIZED_GROUP or folder is None:
            continue
        folders[ident] = folder
        for set_id in group.get("exceptions") or ():
            exception_set = _isa(records, set_id, _EXCEPTION_SET)
            if exception_set is None or set_id in used or not isinstance(exception_set.get("target"), str):
                continue
            used.add(set_id)
            names = exception_set.get("membershipExceptions") or ()
            exceptions.setdefault(exception_set["target"], {}).setdefault(ident, []).extend(names)
    return folders, exceptions


def read_pbxproj(text: str) -> Dict:
    """The targets of a project.pbxproj (see the module docstring for the shape), {"targets": {}} for anything that is
    not a complete project file: not a str, longer than _MAX_PBXPROJ_BYTES, more than _MAX_PBXPROJ_OBJECTS objects,
    brackets nested deeper than _MAX_PBXPROJ_DEPTH, an objects dictionary that never closes, no PBXProject.

    The targets are the PBXNativeTarget entries of the project's targets list, in order, the first of a name kept;
    one without a name is skipped. files: the .swift references of the target's Sources phases (through their
    PBXBuildFile entries; a package product's build file is skipped), each once. additions: per synchronized folder
    the target does not own, every entry its exception sets name for the target, relative to the folder (_member),
    each once, whatever it names (a file, or a directory adding the files at or under it: the module model expands
    both against the scanned files). folders: each synchronized folder the target lists in
    fileSystemSynchronizedGroups, with its exclusions relative to it: the membership exceptions of the folder's
    exception sets for this target and the folder's explicitFolders. Above a budget of entries or characters (_Budget) the
    read gives no targets and over_budget: True. Paths resolve through the groups from the main
    group (see _paths); name never contributes. module_name: see _module_name. dependencies: the targets of the
    project's list its PBXTargetDependency entries name (a dependency on another project's target has none)."""
    nothing: Dict = {"targets": {}}
    if not isinstance(text, str) or len(text) > _MAX_PBXPROJ_BYTES:
        return nothing
    walked = _objects(text)
    if walked is None:
        return nothing
    records, root_object = walked
    project = _project(records, root_object)
    if project is None:
        return nothing
    base = project.get("projectDirPath") or ""
    base = None if absolute_as_written(base) else "" if base == "." else base   # None: no path starts from there
    budget = _Budget(len(text))
    resolved = _paths(records, project.get("mainGroup"), base, budget)
    targets = None if resolved is None else _targets(records, project, resolved, budget)
    if targets is None:
        return {"targets": {}, "over_budget": True}   # stopped by a budget (_Budget): the model logs a warning
    return {"targets": targets}


def _targets(records: Dict[str, Dict], project: Dict, resolved: Dict[str, Optional[str]], budget: _Budget
             ) -> Optional[Dict[str, Dict]]:
    """The targets of the project by name, in the order of its targets list (read_pbxproj): each target is read in
    four steps that draw on the one budget in this order (its source files, the additions to folders it does not own,
    the exclusions of the folders it owns, its dependencies). None as soon as a step overspends the budget"""
    folders, exceptions = _synchronized(records, resolved)
    names = _target_names(records, project)
    memo: Dict = {}
    project_settings = _settings(records, project.get("buildConfigurationList"), memo)
    targets: Dict[str, Dict] = {}
    for ident, name in names.items():
        if name in targets:
            continue
        target = records[ident]
        files = _source_files(records, resolved, target, budget)
        if files is None:
            return None
        sets = exceptions.get(ident, {})
        owned = dict.fromkeys(group_id for group_id in target.get("fileSystemSynchronizedGroups") or ()
                              if isinstance(group_id, str) and group_id in folders)
        additions = _additions(folders, sets, owned, budget)
        if additions is None:
            return None
        target_folders = _exclusions(records, folders, sets, owned, budget)
        if target_folders is None:
            return None
        dependencies = _dependencies(records, names, target, budget)
        if dependencies is None:
            return None
        product_type = target.get("productType") or ""
        targets[name] = {
            "product_type": product_type,
            "test": product_type in XCODE_TEST_PRODUCT_TYPES,
            "module_name": _module_name(name, _settings(records, target.get("buildConfigurationList"), memo),
                                        project_settings),
            "files": files,
            "additions": additions,
            "folders": target_folders,
            "dependencies": dependencies,
        }
    return targets


def _target_names(records: Dict[str, Dict], project: Dict) -> Dict[str, str]:
    """{target id: name} of the PBXNativeTarget entries of the project's targets list, in order; one without a name
    is left out"""
    names: Dict[str, str] = {}
    for ident in project.get("targets") or ():
        target = _isa(records, ident, "PBXNativeTarget")
        if target is not None and target.get("name"):
            names.setdefault(ident, target["name"])
    return names


def _source_files(records: Dict[str, Dict], resolved: Dict[str, Optional[str]], target: Dict, budget: _Budget
                  ) -> Optional[List[str]]:
    """The .swift files of a target's Sources phases, each once, in order (a package product's build file has no
    file reference and is skipped); None when the budget runs out"""
    files: List[str] = []
    listed = set()
    for phase_id in target.get("buildPhases") or ():
        phase = _isa(records, phase_id, "PBXSourcesBuildPhase")
        build_files = (phase or {}).get("files") or ()
        if not budget.spend(len(build_files)):
            return None
        for build_id in build_files:
            build = _isa(records, build_id, "PBXBuildFile")
            reference = build and build.get("fileRef")
            path = _clean(resolved.get(reference)) if _isa(records, reference, _FILE_REFERENCE) else None
            if path is not None and path.endswith(".swift") and path not in listed:
                if not budget.produce(len(path)):
                    return None
                listed.add(path)
                files.append(path)
    return files


def _additions(folders: Dict[str, str], sets: Dict[str, List[str]], owned: Dict, budget: _Budget
               ) -> Optional[Dict[str, List[str]]]:
    """Per synchronized folder a target does not own (owned: the ids of the groups it owns), the entries its exception
    sets (sets: {group id: names}) add to it, relative to the folder; None when the budget runs out"""
    additions: Dict[str, List[str]] = {}
    for group_id, names_here in sets.items():
        if group_id in owned:
            continue
        folder = folders[group_id]
        if not budget.spend(len(names_here) + 1) or not budget.produce(len(folder)):
            return None
        if not _add_members(additions.setdefault(folder, []), folder, names_here, budget):
            return None
    return additions


def _exclusions(records: Dict[str, Dict], folders: Dict[str, str], sets: Dict[str, List[str]], owned: Dict,
                budget: _Budget) -> Optional[Dict[str, List[str]]]:
    """Per synchronized folder a target owns, its exclusions relative to the folder: the membership exceptions of the
    folder's exception sets for the target (sets) and the folder's explicitFolders; None when the budget runs out"""
    target_folders: Dict[str, List[str]] = {}
    for group_id in owned:
        folder = folders[group_id]
        names_here = sets.get(group_id, ())
        explicit = records[group_id].get("explicitFolders") or ()
        if not budget.spend(len(names_here) + len(explicit) + 1) or not budget.produce(len(folder)):
            return None
        if not _add_members(target_folders.setdefault(folder, []), folder, itertools.chain(names_here, explicit),
                            budget):
            return None
    return target_folders


def _add_members(entries: List[str], folder: str, members, budget: _Budget) -> bool:
    """Append to entries each of members, made relative to folder (_member), that entries does not hold yet; False
    when the budget's characters run out"""
    seen = set(entries)
    for member in members:
        entry = _member(folder, member)
        if entry is not None and entry not in seen:
            if not budget.produce(len(entry) + 1):
                return False
            seen.add(entry)
            entries.append(entry)
    return True


def _dependencies(records: Dict[str, Dict], names: Dict[str, str], target: Dict, budget: _Budget
                  ) -> Optional[List[str]]:
    """The names of the project's targets (names: {target id: name}) a target depends on, each once, in order; None
    when the budget runs out"""
    dependencies: List[str] = []
    named_once = set()  # each once without a list search (repair line R-E, 15-7)
    listed_dependencies = target.get("dependencies") or ()
    if not budget.spend(len(listed_dependencies)):
        return None
    for dependency_id in listed_dependencies:
        dependency = _isa(records, dependency_id, "PBXTargetDependency")
        named = names.get((dependency or {}).get("target"))
        if named is not None and named not in named_once:
            named_once.add(named)
            dependencies.append(named)
    return dependencies
