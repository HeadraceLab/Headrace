"""
Sub-projects - the sub-projects of each language family, read from the family models a scan builds

A sub-project is (family, root, manifest): the family's own unit (the Go module, the JVM build of item 17, the Cargo
package, the Composer package, the C# project, the Swift package, for C++ the roots the C++ model records, the R
package or project of a DESCRIPTION or renv.lock, and for JS/TS the package of a workspace the repository declares,
with the workspace root itself), its
root a repository-relative POSIX directory ("." for the repository root) and its manifest a repository-relative path.
Within a family a file belongs to the nearest enclosing sub-project in the family's own sense (subproject_of); a file
of no sub-project is loose. Python has no sub-projects, and JS/TS has them only where a workspace is declared (a lone
nested package.json is none). Nothing here reads a source file: the roots come
from the scan results' go_modules, go_links, jvm_builds, rust_crates, php_packages, csharp_projects, swift_packages,
cpp_projects, r_packages and js_workspaces, and the manifest names from disk only where the model does not record them.
"""
import os
import posixpath
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .safe_io import path_is_file
from .language_table import SUBPROJECT_FAMILIES  # noqa: F401  (the table's subset, offered here as before)
from .language_table import family_row
from .languages import EXTENSION_MAP, language_family
from .build_file_patterns import matches_build_file
from .source_walk import CPP_STRONG_BUILD_FILES


_FAMILY_OF_SUFFIX = {suffix: language_family(language) for language, suffixes in EXTENSION_MAP.items()
                     for suffix in suffixes}


def _norm(path) -> str:
    """A repository-relative POSIX path with "" for the root (the models' own form)"""
    text = posixpath.normpath(str(path or "").replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def _shown(directory: str) -> str:
    return directory or "."


def _join(directory: str, name: str) -> str:
    return f"{directory}/{name}" if directory else name


def _ancestors(path: str):
    """The directories enclosing a repository-relative file path, nearest first, ending with the root ("")"""
    directory = posixpath.dirname(_norm(path))
    while True:
        yield directory
        if not directory:
            return
        directory = posixpath.dirname(directory)


def _nearest(path: str, roots) -> Optional[str]:
    """The nearest directory of roots (in the models' form) enclosing path, shown as a root; None for none"""
    return next((_shown(directory) for directory in _ancestors(path) if directory in roots), None)


def _on_disk(root, directory: str, names, fallback: str) -> str:
    """The first of names (build_file_patterns.matches_build_file entries) that directory holds as a regular file under the
    project root root, in the order of names; without root, or when it holds none, the fallback name ("" for none)"""
    if root is not None:
        base = Path(os.fspath(root)).joinpath(*directory.split("/")) if directory else Path(os.fspath(root))
        try:
            present = sorted(os.listdir(base))
        except OSError:
            present = []
        for name in names:
            match = next((entry for entry in present if matches_build_file(entry, (name,)) and path_is_file(base / entry)),
                         None)
            if match:
                return _join(directory, match)
    return _join(directory, fallback) if fallback else ""


def _entry(directory: str, manifest: str, kind: str) -> Dict[str, str]:
    return {"root": _shown(directory), "manifest": manifest, "kind": kind}


# ---------- the roots of each family ----------

def _go_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    entries = [_entry(_norm(prefix), _join(_norm(prefix), "go.mod"), "module")
               for prefix in project_map.get("go_modules") or {}]
    workspaces = ((project_map.get("go_links") or {}).get("workspaces") or {})
    return entries + [_entry(_norm(prefix), _join(_norm(prefix), "go.work"), "workspace") for prefix in workspaces]


def _jvm_root(path_dirs: Iterable[str], builds: Dict[str, str]) -> Optional[str]:
    """The build of the directories enclosing a file (nearest first): the nearest Gradle settings directory, else the
    outermost pom.xml directory, else the outermost directory with a lone Gradle build script; None for none"""
    maven = module = None
    for directory in path_dirs:
        kind = builds.get(directory)
        if kind == "gradle":
            return directory
        if kind == "maven":
            maven = directory
        elif kind == "module":
            module = directory
    return maven if maven is not None else module


_JVM_MANIFESTS = {"gradle": (("settings.gradle", "settings.gradle.kts"), "settings.gradle"),
                  "maven": (("pom.xml",), "pom.xml"),
                  "module": (("build.gradle", "build.gradle.kts"), "build.gradle")}


def _jvm_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    builds = {_norm(directory): kind for directory, kind in (project_map.get("jvm_builds") or {}).items()}
    roots = {_jvm_root(_ancestors(_join(directory, "x")), builds) for directory in builds}
    entries = []
    for directory in sorted(roots - {None}):
        names, fallback = _JVM_MANIFESTS[builds[directory]]
        entries.append(_entry(directory, _on_disk(root, directory, names, fallback), builds[directory]))
    return entries


def _rust_packages(model: Dict) -> List[str]:
    """The package directories of the crate model that hold a Cargo.toml: the files of no manifest form the model's
    package of the project root, which is no sub-project (its files are loose, as Go files without a go.mod)"""
    manifests = model.get("manifests") or {}
    return [d for d in model.get("packages") or {} if d in manifests]


def _rust_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    model = project_map.get("rust_crates") or {}
    entries = [_entry(_norm(d), _join(_norm(d), "Cargo.toml"), "package") for d in _rust_packages(model)]
    return entries + [_entry(_norm(d), _join(_norm(d), "Cargo.toml"), "workspace")
                      for d, manifest in (model.get("manifests") or {}).items()
                      if isinstance(manifest, dict) and manifest.get("workspace")]


def _php_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    packages = (project_map.get("php_packages") or {}).get("packages") or {}
    return [_entry(_norm(d), _join(_norm(d), "composer.json"), "package") for d in packages]


def _csharp_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    projects = (project_map.get("csharp_projects") or {}).get("projects") or {}
    return [_entry(_norm(d), _join(_norm(d), record["name"] + ".csproj"), "project")
            for d, record in projects.items() if isinstance(record, dict) and record.get("name")]


def _xcode_projects(model: Dict) -> Dict[str, str]:
    """The directories holding an Xcode project or workspace (models' form) -> the project path, "" when unknown"""
    found = {_norm(directory): "" for directory in model.get("xcode") or ()}
    for project in model.get("projects") or {}:
        found[_norm(posixpath.dirname(_norm(project)))] = _norm(project)
    return found


def _swift_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    model = project_map.get("swift_packages") or {}
    entries = [_entry(_norm(d), _join(_norm(d), "Package.swift"), "package") for d in model.get("packages") or {}]
    return entries + [_entry(d, project, "xcode") for d, project in _xcode_projects(model).items()]


def _cpp_root_records(model: Dict) -> Dict[str, str]:
    """The C++ roots the model records ("roots": directories, or records with a root and a manifest) -> manifest;
    the records of kind "database" are left to _cpp_roots, which lists each read database once"""
    found = {}
    for item in model.get("roots") or ():
        if isinstance(item, dict) and item.get("kind") != "database":
            found[_norm(item.get("root"))] = str(item.get("manifest") or "")
        elif isinstance(item, str):
            found[_norm(item)] = ""
    return found


def _cpp_build_roots(project_map: Dict, root) -> Dict[str, str]:
    """The C++ roots the model records (_cpp_root_records) and the repository root when it is the one C++ root
    (decision F1: the model records roots only when one other than "." exists): read from disk under root
    (cpp_projects.cpp_root_build_file) when the project has C++ files, else from the scan's own subprojects key"""
    model = project_map.get("cpp_projects") or {}
    found = _cpp_root_records(model)
    if "" in found or not model.get("include_roots"):
        return found
    if root is not None:
        from .cpp_projects import cpp_root_build_file
        name = cpp_root_build_file(root)
        if name:
            found[""] = name
        return found
    shown = ((project_map.get("subprojects") or {}).get("roots") or {}).get("cpp") or ()
    for entry in shown:
        if isinstance(entry, dict) and entry.get("root") == "." and entry.get("kind") == "build":
            found[""] = str(entry.get("manifest") or "")
    return found


def _cpp_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    model = project_map.get("cpp_projects") or {}
    entries = [_entry(d, manifest or _on_disk(root, d, CPP_STRONG_BUILD_FILES, ""), "build")
               for d, manifest in _cpp_build_roots(project_map, root).items()]
    return entries + [_entry(_norm(posixpath.dirname(_norm(path))), _norm(path), "database")
                      for path in model.get("databases") or {}]


def _r_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    """The R sub-projects the package model records (r_packages.r_package_model: a DESCRIPTION with a Package field or
    a renv.lock, kind package or project), each shown with its DESCRIPTION, else its renv.lock; a working directory
    alone (*.Rproj, _targets.R) is none"""
    entries = []
    for directory, record in ((project_map.get("r_packages") or {}).get("subprojects") or {}).items():
        if not isinstance(record, dict):
            continue
        manifests = [str(item) for item in record.get("manifests") or ()]
        shown = next((item for item in manifests if posixpath.basename(item) == "DESCRIPTION"),
                     manifests[0] if manifests else _join(_norm(directory), "DESCRIPTION"))
        entries.append(_entry(_norm(directory), shown, str(record.get("kind") or "project")))
    return entries


def _js_roots(project_map: Dict, root) -> List[Dict[str, str]]:
    """The JS/TS sub-projects the workspace model records (js_workspaces.js_workspace_model): each workspace
    package (kind package, its package.json) and each workspace root (kind workspace, the file that declares its
    packages); a package that is itself a root is listed as both"""
    model = project_map.get("js_workspaces") or {}
    entries = [_entry(_norm(d), _join(_norm(d), "package.json"), "package") for d in model.get("packages") or {}]
    return entries + [_entry(_norm(d), str(record.get("manifest") or _join(_norm(d), "package.json")), "workspace")
                      for d, record in (model.get("roots") or {}).items() if isinstance(record, dict)]


def subproject_roots(project_map: Optional[Dict], root=None) -> Dict[str, List[Dict[str, str]]]:
    """The sub-projects of scan results, {family: [{"root", "manifest", "kind"}, ...]} sorted by root and kind, only
    the families that have one. kind is module or workspace (Go), gradle, maven or module (JVM), package or workspace
    (Rust), package (PHP), project (C#), package or xcode (Swift), build or database (C++), package or project (R),
    package or workspace (JS/TS).
    root (the project root, or None) is read only for a manifest name the model does not record (the Gradle settings
    file, a C++ build file). Each family's roots are read by the function named after it, _<family>_roots"""
    project_map = project_map or {}
    found = {}
    for family in SUBPROJECT_FAMILIES:
        reader = globals()[f"_{family}_roots"]
        entries = {(entry["root"], entry["kind"]): entry for entry in reader(project_map, root)}
        if entries:
            found[family] = [entries[key] for key in sorted(entries)]
    return found


# ---------- the sub-project of a file ----------

class _Owners:
    """The roots of every family of one set of scan results, built once (review M2: per scan, not per file), so the
    sub-project of a file costs the depth of its path (of): the Go modules, the JVM builds, the Rust and PHP
    packages, the C# projects with the files they compile, the Swift packages, Xcode project directories and module
    of each file, the C++ roots (_cpp_build_roots) with the database directories, the R sub-projects with the
    files their .Rbuildignore leaves out (loose), and the JS/TS workspace packages (js_declared: whether the scan has
    a workspace root at all; without one no JS/TS file counts as loose)"""

    def __init__(self, project_map: Dict, root):
        self.go = {_norm(prefix) for prefix in project_map.get("go_modules") or {}}
        self.jvm = {_norm(d): kind for d, kind in (project_map.get("jvm_builds") or {}).items()}
        self.rust = {_norm(d) for d in _rust_packages(project_map.get("rust_crates") or {})}
        self.php = {_norm(d) for d in (project_map.get("php_packages") or {}).get("packages") or {}}
        csharp = project_map.get("csharp_projects") or {}
        self.csharp_files = {_norm(path): owner for path, owner in (csharp.get("files") or {}).items()}
        self.csharp = {_norm(d) for d in csharp.get("projects") or {}}
        swift = project_map.get("swift_packages") or {}
        self.swift_files = {_norm(path): module for path, module in (swift.get("files") or {}).items()}
        self.swift_packages = {_norm(d) for d in swift.get("packages") or {}}
        self.swift_xcode = set(_xcode_projects(swift))
        cpp = project_map.get("cpp_projects") or {}
        self.cpp = set(_cpp_build_roots(project_map, root)) | {_norm(posixpath.dirname(_norm(p)))
                                                               for p in cpp.get("databases") or {}}
        r_subprojects = (project_map.get("r_packages") or {}).get("subprojects") or {}
        self.r = {_norm(d) for d in r_subprojects}
        self.r_build_ignored = {_norm(path) for record in r_subprojects.values() if isinstance(record, dict)
                                for path in record.get("build_ignored") or ()}
        workspaces = project_map.get("js_workspaces") or {}
        self.js = {_norm(d) for d in workspaces.get("packages") or {}}
        self.js_declared = bool(workspaces.get("roots"))

    def of(self, path: str, family: str) -> Optional[str]:
        """subproject_of over these roots: the table says whether the family has sub-projects (its row's
        subprojects; Python and any value outside the table have none) and the reader is the one named after its row,
        _of_<family>"""
        row = family_row(family)
        if row is None or not row.subprojects:
            return None
        return getattr(self, f"_of_{row.name}")(path)

    def _of_go(self, path: str) -> Optional[str]:
        return _nearest(path, self.go)

    def _of_js(self, path: str) -> Optional[str]:
        return _nearest(path, self.js)

    def _of_jvm(self, path: str) -> Optional[str]:
        owner = _jvm_root(_ancestors(path), self.jvm)
        return None if owner is None else _shown(owner)

    def _of_rust(self, path: str) -> Optional[str]:
        return _nearest(path, self.rust)

    def _of_php(self, path: str) -> Optional[str]:
        return _nearest(path, self.php)

    def _of_csharp(self, path: str) -> Optional[str]:
        owner = self.csharp_files.get(_norm(path))
        return _shown(_norm(owner)) if owner is not None else _nearest(path, self.csharp)

    def _of_cpp(self, path: str) -> Optional[str]:
        return _nearest(path, self.cpp)

    def _of_r(self, path: str) -> Optional[str]:
        return None if _norm(path) in self.r_build_ignored else _nearest(path, self.r)

    def _of_swift(self, path: str) -> Optional[str]:
        """The sub-project of a Swift file by the module model's owner order (decision F2): the package of the
        manifest target its module is ("<package dir>/<target>"), else the Xcode project whose target compiles it
        ("<project path>/<target>"), else the folder module its place gives ("<dir>/<folder>/", "<package dir>/"):
        the nearest package or directory holding an Xcode project around it. A file the model does not place (one
        not scanned yet) takes the nearest package, then the Xcode claim, as the model would place a file no target
        excludes"""
        module = self.swift_files.get(_norm(path))
        if isinstance(module, str):
            if ".xcodeproj/" in module:
                return _shown(_norm(posixpath.dirname(module.split(".xcodeproj/")[0] + ".xcodeproj")))
            package, _, target = module.rpartition("/")
            if target and _norm(package) in self.swift_packages:
                return _shown(_norm(package))
            return _nearest(path, self.swift_packages | self.swift_xcode)
        owner = _nearest(path, self.swift_packages)
        return owner if owner is not None else _nearest(path, self.swift_xcode)


# The models _Owners reads (the subprojects key for the C++ root without a project root); the roots built last are kept
# with the models and the root they were built from, never the scan results themselves
_MODEL_KEYS = ("go_modules", "jvm_builds", "rust_crates", "php_packages", "csharp_projects", "swift_packages",
               "cpp_projects", "r_packages", "js_workspaces", "subprojects")
_OWNERS_MEMO: tuple = ((), None, None)


def _owners(project_map: Dict, root) -> _Owners:
    """The _Owners of scan results, memoised on the identity of each model they hold and on root (as go_modules
    memoises its module index), so the duplicate messages of one scan build the roots once"""
    global _OWNERS_MEMO
    held_models, held_root, owners = _OWNERS_MEMO
    models = tuple(project_map.get(key) for key in _MODEL_KEYS)
    if owners is not None and held_root == root and all(a is b for a, b in zip(held_models, models)):
        return owners
    owners = _Owners(project_map, root)
    _OWNERS_MEMO = (models, root, owners)
    return owners


def subproject_of(path: str, family: str, project_map: Optional[Dict], root=None) -> Optional[str]:
    """The root of the sub-project a file (repository-relative path) belongs to in a family, or None for a loose file
    (and for a family without sub-projects): the nearest go.mod (go); the item 17 build (jvm); the nearest package
    (rust, php); the project compiling the file, else the nearest project (csharp); the owner of its module, the
    manifest target's package, then the Xcode project, then the folder's package or Xcode directory (swift); the
    nearest root the C++ model records or database directory, or the repository root when its strong build file makes
    it the one C++ root (cpp; read under the project root root when given, else from the scan's subprojects key); the
    nearest DESCRIPTION or renv.lock directory unless the package's .Rbuildignore leaves the file out (r); the
    nearest workspace package (js).
    The roots are built once per scan results (_owners)"""
    return _owners(project_map or {}, root).of(path, family)


def subprojects_summary(project_map: Optional[Dict], root=None) -> Dict[str, Dict]:
    """The scan key subprojects: {"roots": subproject_roots(...), "loose": {family: the scanned files of the family
    that belong to no sub-project}}, the loose counts only for the families that have such a file (for JS/TS only
    when the scan has a workspace root: without one its files are in no sub-project by nature); the roots of each
    family are built once (_Owners), so the summary is linear in the files and the roots"""
    project_map = project_map or {}
    owners = _Owners(project_map, root)
    loose: Dict[str, int] = {}
    for item in project_map.get("files") or ():
        path = item.get("path") if isinstance(item, dict) else item
        family = _FAMILY_OF_SUFFIX.get(posixpath.splitext(str(path or ""))[1].lower())
        if family in SUBPROJECT_FAMILIES and owners.of(str(path), family) is None \
                and (family != "js" or owners.js_declared):
            loose[family] = loose.get(family, 0) + 1
    return {"roots": subproject_roots(project_map, root),
            "loose": {family: loose[family] for family in SUBPROJECT_FAMILIES if family in loose}}
