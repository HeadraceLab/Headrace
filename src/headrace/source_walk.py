"""
Source walk - directory exclusion rules and the walk that lists a project's files

Depends only on the logger and the extension tables, so the scanner and language detection (utils.detect_language) can both use it without
depending on each other.
"""

import fnmatch
import os
import posixpath
import threading
from typing import List, Optional, Set

from .build_file_patterns import held_build_file, holds_build_file, matches_build_file
from .gitignore import GITIGNORE_NAME
from .languages import CSPROJ_SUFFIX, SWIFT_MANIFEST, XCODE_PROJECT_FILE, is_minified_js, is_swift_manifest
from .log import write_log
from .result_notes import Cut
from .source_links import WalkedLinks, link_not_entered
from .visible import count_noun, first_named, noun_for
from .source_walk_r import (  # noqa: F401  (re-exported: the R tables live in source_walk_r)
    PKGDOWN_SITE, R_DESCRIPTION, R_BUILD_IGNORE, R_MANIFESTS, R_MARKER_FILES, R_NAMESPACE, R_OUTPUT_DIRS,
    R_STRONG_MARKER_FILES, RENV_LOCK, RPROJ_FILE, TARGETS_SCRIPT, r_output_source, skips_r_output)


# Directories that are not scanned: version control, virtual environments, dependencies, build output, caches. Every place that walks directories uses should_skip_dir.
# Skipped at any depth: dependencies and caches (plus hidden directories, *.egg-info and virtual environments containing pyvenv.cfg)
# DerivedData (Xcode's build output, when a project sets a relative location) and xcuserdata (Xcode's per-user state)
# hold no sources; _deps (the sources CMake's FetchContent downloads) and vcpkg_installed (the packages vcpkg's
# manifest mode installs) hold dependencies
SKIP_DIR_NAMES_ANYWHERE = frozenset({"__pycache__", "node_modules", "site-packages", "bower_components", "DerivedData",
                                     "xcuserdata", "_deps", "vcpkg_installed"})
# The globs of directory names skipped at any depth, matched case-sensitively: the build directories CLion creates
# (cmake-build-debug, cmake-build-release)
SKIP_DIR_GLOBS_ANYWHERE = ("cmake-build-*",)
# The files whose presence in a directory skips it at any depth: CMakeCache.txt lies at the top of every CMake build
# tree (its CMakeFiles/ and _deps/ inside it), whatever the tree is called (a configured Conan tree is covered by this
# rule and the root build/ skip), and packrat.lock at the top of a packrat library (renv's predecessor)
SKIP_DIR_MARKERS_ANYWHERE = ("CMakeCache.txt", "packrat.lock")
# Skipped only at the project root level: build output, coverage reports, common virtual environment names and vendored dependencies (go mod vendor and
# Composer write vendor/ at the module root). Directories with the same names further down are source
# (for example axios's lib/env/, or subpackages named build or env in a Python package) and are scanned as usual,
# except a vendor directory next to a go.mod, a Cargo.toml or a composer.json (go mod vendor, cargo vendor and Composer
# write it for a nested module, crate or package as well, VENDOR_MARKERS), the build output of a JVM module, a Rust
# crate or a C# project (JVM_OUTPUT_DIRS, RUST_OUTPUT_DIRS, CSHARP_OUTPUT_DIRS) and the framework output next to a
# composer.json (PHP_OUTPUT_DIRS)
SKIP_DIR_NAMES_AT_ROOT = frozenset({"build", "dist", "out", "target", "coverage", "htmlcov", "env", "venv", "vendor"})
SKIP_DIR_NAMES = SKIP_DIR_NAMES_ANYWHERE | SKIP_DIR_NAMES_AT_ROOT
# The suffixes of the directory names skipped at any depth: a DocC catalog (*.docc) holds documentation whose tutorial
# code files are never compiled
SKIP_DIR_SUFFIXES_ANYWHERE = (".egg-info", ".docc")
GO_MODULE_FILE = "go.mod"
GO_VENDOR_DIR = "vendor"
CARGO_MANIFEST = "Cargo.toml"
COMPOSER_MANIFEST = "composer.json"
# The files next to which a vendor directory holds vendored dependencies: go mod vendor, cargo vendor and Composer
VENDOR_MARKERS = (GO_MODULE_FILE, CARGO_MANIFEST, COMPOSER_MANIFEST)
# Directories whose names start with _ are ignored by the go tool: inside a Go module (a directory below a go.mod), the
# Go files at any depth below such a directory are left out. The directory itself is walked, so the files of the other
# languages in it (a Python _internal package, a JavaScript __tests__ directory) are collected as usual
GO_IGNORED_PREFIX = "_"
GO_SOURCE_SUFFIX = ".go"
GRADLE_BUILD_FILES = ("build.gradle", "build.gradle.kts")
MAVEN_BUILD_FILE = "pom.xml"
# The build output of a JVM module, skipped at any depth: Gradle writes build/ next to each build.gradle(.kts) and
# Maven target/ next to each pom.xml (generated sources included). Such a directory that holds a build file of its
# own is a module named build or target, not output, and is scanned
JVM_OUTPUT_DIRS = {"build": GRADLE_BUILD_FILES, "target": (MAVEN_BUILD_FILE,)}
# The build output of a Rust crate or workspace, skipped at any depth on the same terms: cargo writes target/ next
# to a Cargo.toml (build-script output included)
RUST_OUTPUT_DIRS = {"target": (CARGO_MANIFEST,)}
# The output of the PHP frameworks next to a composer.json, skipped at any depth on the same terms: Symfony writes its
# container and cache to var/cache and its logs to var/log, Laravel its compiled services and packages to
# bootstrap/cache and its compiled views, sessions and cache to storage/framework. Each is a path of two directories,
# the first one next to the composer.json; that first directory itself is source
PHP_OUTPUT_DIRS = {"var/cache": (COMPOSER_MANIFEST,), "var/log": (COMPOSER_MANIFEST,),
                   "bootstrap/cache": (COMPOSER_MANIFEST,), "storage/framework": (COMPOSER_MANIFEST,)}
# The build output of a C# project, skipped at any depth on the same terms: the SDK writes bin/ and obj/ next to each
# project file, the test runner TestResults/ next to a solution or project file, and with UseArtifactsOutput the SDK
# writes artifacts/bin and artifacts/obj next to the Directory.Build.props that sets it (or a solution). A build file
# written *.suffix matches every file name with that suffix (App.csproj); packages/ (the restore folder of
# packages.config) is not skipped
CSHARP_PROJECT_FILE = "*" + CSPROJ_SUFFIX
CSHARP_SOLUTION_FILES = ("*.sln", "*.slnx")
CSHARP_BUILD_PROPS = "Directory.Build.props"
CSHARP_OUTPUT_DIRS = {"bin": (CSHARP_PROJECT_FILE,), "obj": (CSHARP_PROJECT_FILE,),
                      "TestResults": CSHARP_SOLUTION_FILES + (CSHARP_PROJECT_FILE,),
                      "artifacts/bin": (CSHARP_BUILD_PROPS,) + CSHARP_SOLUTION_FILES,
                      "artifacts/obj": (CSHARP_BUILD_PROPS,) + CSHARP_SOLUTION_FILES}
# The build files that keep an output directory of a C# project scanned when it holds one of its own, beyond the
# build files next to which it is output: a *.csproj inside artifacts/bin or artifacts/obj makes it a project
CSHARP_OUTPUT_KEEPERS = {"artifacts/bin": (CSHARP_PROJECT_FILE,), "artifacts/obj": (CSHARP_PROJECT_FILE,)}
# The build files of a C++ project (detection, the fallback below the root and the manifest signature of the project
# model share them). The strong ones are C/C++-only: CMake, Meson, vcpkg, Conan, a compilation database, a Visual C++
# project, and a solution (*.sln, *.slnx) that names a .vcxproj (utils._names_vcxproj reads it). The generic ones
# (Make and Bazel) mark a C++ project only after every other language's markers
CPP_STRONG_BUILD_FILES = ("CMakeLists.txt", "meson.build", "vcpkg.json", "conanfile.txt", "conanfile.py",
                          "compile_commands.json", "*.vcxproj", "*.sln", "*.slnx")
CPP_GENERIC_BUILD_FILES = ("Makefile", "GNUmakefile", "BUILD", "BUILD.bazel", "WORKSPACE", "MODULE.bazel")
CPP_BUILD_FILES = CPP_STRONG_BUILD_FILES + CPP_GENERIC_BUILD_FILES
# The dependencies of a Swift application, skipped at any depth on the same terms: CocoaPods installs them in Pods/
# next to a Podfile, Carthage in Carthage/ (Checkouts and Build) next to a Cartfile
SWIFT_OUTPUT_DIRS = {"Pods": ("Podfile",), "Carthage": ("Cartfile",)}
# The build output of a Visual C++ project, skipped at any depth on the same terms: MSBuild writes x64/, x86/, Debug/,
# Release/ and obj/ next to each *.vcxproj (obj then carries the C# and the C++ build files)
CPP_PROJECT_FILE = "*.vcxproj"
CPP_OUTPUT_DIRS = {"x64": (CPP_PROJECT_FILE,), "x86": (CPP_PROJECT_FILE,), "Debug": (CPP_PROJECT_FILE,),
                   "Release": (CPP_PROJECT_FILE,), "obj": (CPP_PROJECT_FILE,)}
# The project manifests that make a directory a project of its own: a directory skipped only by its name (an at-root
# name of SKIP_DIR_NAMES_AT_ROOT, or an output-directory name of OUTPUT_DIRS next to its build file) is scanned when one
# of them sits at its top or in one of its direct child directories (build/_build.csproj, the build project of Nuke;
# build/BenchmarkDotNet.Build/BenchmarkDotNet.Build.csproj, that of Cake). Manifests deeper down do not count
# (target/package/<crate>/Cargo.toml, which cargo package writes), nor do package.json,
# pyproject.toml and setup.py (dist/package.json is common build output); the other skip rules (hidden directories,
# the names, globs and suffixes skipped at any depth, CMakeCache.txt, pyvenv.cfg, vendor next to VENDOR_MARKERS) win
PROJECT_MANIFESTS = (GO_MODULE_FILE, CARGO_MANIFEST, COMPOSER_MANIFEST, CSHARP_PROJECT_FILE, SWIFT_MANIFEST,
                     MAVEN_BUILD_FILE) + GRADLE_BUILD_FILES + ("settings.gradle", "settings.gradle.kts",
                                                                "CMakeLists.txt")
# The build-output tables, each with what its directory is, in the words a reason of skip_reason gives
_OUTPUT_TABLE_KINDS = ((JVM_OUTPUT_DIRS, "the build output of a JVM module"),
                       (RUST_OUTPUT_DIRS, "the build output of a Rust crate"),
                       (PHP_OUTPUT_DIRS, "the output of a PHP framework"),
                       (CSHARP_OUTPUT_DIRS, "the build output of a C# project"),
                       (SWIFT_OUTPUT_DIRS, "the dependencies of a Swift application"),
                       (CPP_OUTPUT_DIRS, "the build output of a Visual C++ project"),
                       (R_OUTPUT_DIRS, "the output of an R tool"))
_OUTPUT_TABLES = tuple(table for table, _ in _OUTPUT_TABLE_KINDS)
# The build-output tables together: a directory name (or a path of two directories) and, per family, the build files
# next to which it is output; each family is judged on its own, so a build file of the other family inside the
# directory changes nothing, except a project manifest at its top or one level below it (PROJECT_MANIFESTS), which
# makes it a project. OUTPUT_KINDS gives, in the same order, what each family's directory is
OUTPUT_DIRS = {name: tuple(table[name] for table in _OUTPUT_TABLES if name in table)
               for name in sorted(set().union(*_OUTPUT_TABLES))}
OUTPUT_KINDS = {name: tuple(what for table, what in _OUTPUT_TABLE_KINDS if name in table) for name in OUTPUT_DIRS}


# The configuration names: the files that describe the project rather than make it (project and family manifests,
# build files, compilation databases, the markers of language detection and of the project root). The .gitignore
# verdict applies to source files only, so a walk keeps such a file in a directory it reaches whatever .gitignore
# says (a generated compile_commands.json, a root Makefile listed in .gitignore); a manifest in an ignored directory
# is still never reached. sync.FAMILY_INDEXES[*].manifests are among them (a test pins it)
CONFIGURATION_NAMES = (GO_MODULE_FILE, "go.work", CARGO_MANIFEST, COMPOSER_MANIFEST, MAVEN_BUILD_FILE, *R_MANIFESTS,
                       "settings.gradle", "settings.gradle.kts", CSHARP_PROJECT_FILE, CSHARP_BUILD_PROPS,
                       SWIFT_MANIFEST, "Package@swift-*.swift", XCODE_PROJECT_FILE, "Podfile", "Cartfile",
                       "CMakeCache.txt", "pyvenv.cfg", "setup.py", "setup.cfg", "pyproject.toml", "requirements.txt",
                       "package.json", "tsconfig.json", "jsconfig.json") + GRADLE_BUILD_FILES + CSHARP_SOLUTION_FILES + CPP_BUILD_FILES


def is_configuration_name(name: str) -> bool:
    """Whether a file name is a configuration name (CONFIGURATION_NAMES, read as matches_build_file reads build files):
    the walks keep such a file whatever the .gitignore files say"""
    return matches_build_file(name, CONFIGURATION_NAMES)


# The vendored directories of a C++ project, as the first component of a project-relative path: their files are
# scanned (file length, graph nodes, include targets with their layer) but external for the own rule, and take no
# part in naming, duplicates, the test-file check or the dangerous calls. vendor at the root is skipped already;
# subprojects is Meson's wrap directory, listed unconditionally
CPP_VENDORED_DIRS = ("third_party", "third-party", "thirdparty", "external", "extern", "deps", "vendor", "subprojects")
# The amalgamations of a C++ project (single-header or single-source builds of a library): a file below a root
# single_include/, or named *_amalgamated.* or *-all.cc, *-all.cpp, *-all.h, *-all.hpp; generated and vendored
CPP_AMALGAMATION_DIR = "single_include"
_CPP_AMALGAMATION_NAMES = ("*_amalgamated.*", "*-all.cc", "*-all.cpp", "*-all.h", "*-all.hpp")


def is_cpp_amalgamation(path: str) -> bool:
    """Whether a project-relative path names a C++ amalgamation: below a root single_include/ directory, or a base
    name matching *_amalgamated.*, *-all.cc, *-all.cpp, *-all.h or *-all.hpp (case-sensitively)"""
    parts = str(path).replace("\\", "/").lstrip("/").split("/")
    if len(parts) > 1 and parts[0] == CPP_AMALGAMATION_DIR:
        return True
    return any(fnmatch.fnmatchcase(parts[-1], pattern) for pattern in _CPP_AMALGAMATION_NAMES)


# The checks the vendored role of a C++ file leaves out, by their KIND names (core_findings; the foundation layer
# cannot import the table, tests/conformance/finding_places.py states the place): naming, duplicate detection (bodies
# and names), the test-file check and the dangerous calls (of the patterns)
_VENDORED_CHECKS = ("naming", "duplication", "duplicate_content", "test_presence", "pattern")
RULE_CPP_VENDORED, RULE_CPP_AMALGAMATION = "vendored c++ directory", "c++ amalgamation"


def is_cpp_vendored_path(path: str) -> bool:
    """Whether a project-relative path is vendored C++ code (cpp_vendored_reason gives a reason)"""
    return cpp_vendored_reason(path) is not None


def cpp_vendored_reason(path: str) -> Optional[Cut]:
    """Why a project-relative path is vendored C++ code, None when it is not (design K5, line L1's first part, for
    line L2: "each decider of a role returns its reason"): its first directory component is one of CPP_VENDORED_DIRS
    (case-sensitively; third_party/ further down is no vendored directory), the reason's source that directory, or it
    is an amalgamation (is_cpp_amalgamation), the source its root single_include/ directory or "" for a name that
    makes it one; a result_notes.Cut of cause ROLE whose file and covers are the path and whose checks are those the
    role leaves out (_VENDORED_CHECKS)"""
    parts = str(path).replace("\\", "/").lstrip("/").split("/")
    if parts and parts[0] == ".":
        parts = parts[1:]
    rel = "/".join(parts)
    if len(parts) > 1 and parts[0] in CPP_VENDORED_DIRS:
        return Cut(ROLE, RULE_CPP_VENDORED, f"vendored C++ code, under {parts[0]}/", checks=_VENDORED_CHECKS, file=rel,
                   source=parts[0], covers=rel)
    if is_cpp_amalgamation(rel):
        source = CPP_AMALGAMATION_DIR if len(parts) > 1 and parts[0] == CPP_AMALGAMATION_DIR else ""
        return Cut(ROLE, RULE_CPP_AMALGAMATION, "a C++ amalgamation, vendored", checks=_VENDORED_CHECKS, file=rel,
                   source=source, covers=rel)
    return None


def _in_go_module(parent: str, root=None) -> bool:
    """Whether parent lies in a Go module: it or one of its ancestors holds a go.mod, looking no higher than the
    project root root (up to the file system root without one)"""
    current = os.path.abspath(os.fspath(parent))
    top = os.path.abspath(os.fspath(root)) if root is not None else None
    while True:
        if os.path.isfile(os.path.join(current, GO_MODULE_FILE)):
            return True
        if top is not None and _same_dir(current, top):
            return False
        upper = os.path.dirname(current)
        if upper == current:
            return False
        current = upper


def holds_project_manifest(directory: str) -> bool:
    """Whether a project manifest (PROJECT_MANIFESTS) sits at the top of directory or in one of its direct child
    directories (symlinked directories are not entered); deeper manifests do not count"""
    if holds_build_file(directory, PROJECT_MANIFESTS):
        return True
    try:
        with os.scandir(directory) as it:
            children = [entry.path for entry in it if entry.is_dir(follow_symlinks=False)]
    except OSError:
        return False
    return any(holds_build_file(child, PROJECT_MANIFESTS) for child in children)


# The reason a directory is not entered (skip_reason; design K5, line L1, the lead's ruling of 2026-12-19: "each
# decider of a role returns its reason ... and the old answer is 'there is a reason'"): a result_notes.Cut of cause
# ROLE whose covers is the directory and whose rule is one of these. A directory skipped by its own name or by
# .gitignore has no file that decided (source ""); one a FILE switched off (a marker inside it, a build file beside
# it) has that file as its source, and only such a directory is named in the results (switched_off_by_a_file)
ROLE = "role"
RULE_GITIGNORE, RULE_HIDDEN, RULE_NAME, RULE_AT_ROOT = "gitignore", "hidden", "skipped name", "skipped name at the root"
RULE_VENDOR, RULE_OUTPUT, RULE_R_OUTPUT = "vendored dependencies", "build output", "r output"
# The files whose presence inside a directory switches it off (SKIP_DIR_MARKERS_ANYWHERE, then pyvenv.cfg), in the
# order they are looked for, each with its rule and what the directory is taken for (a marker added to the table
# without its words fails at import)
_MARKER_WORDS = {"CMakeCache.txt": ("cmake build tree", "a CMake build tree"),
                 "packrat.lock": ("packrat library", "a packrat library"),
                 "pyvenv.cfg": ("virtual environment", "a virtual environment")}
_MARKER_ROLES = tuple((marker, *_MARKER_WORDS[marker]) for marker in SKIP_DIR_MARKERS_ANYWHERE + ("pyvenv.cfg",))
# What the reason of a directory skipped by its name or by .gitignore says of it
_NAME_WORDS = {RULE_GITIGNORE: "the .gitignore files ignore it", RULE_HIDDEN: "its name begins with a dot",
               RULE_NAME: "the scan skips a directory of that name anywhere",
               RULE_AT_ROOT: "the scan skips a directory of that name at the project root"}
# What is not used when a directory is not entered: the consequence of every reason
NOT_ENTERED_CONSEQUENCE = "no file under it is checked"


def _joined(rel_dir: str, name: str) -> str:
    return rel_dir + "/" + name if rel_dir else name


def _by_name(rule: str, covers: str) -> Cut:
    """The reason of a directory skipped by its own name or by .gitignore: no file decided"""
    return Cut(ROLE, rule, f"the scan does not enter {covers}: {_NAME_WORDS[rule]}", NOT_ENTERED_CONSEQUENCE,
               covers=covers)


def _by_file(rule: str, what: str, covers: str, by: str) -> Cut:
    """The reason of a directory the file by (project-relative) switched off: the note names both, "<by>: marks
    <covers> as <what>, a directory the scan does not enter; no file under it is checked\""""
    return Cut(ROLE, rule, f"marks {covers} as {what}, a directory the scan does not enter", NOT_ENTERED_CONSEQUENCE,
               source=by, covers=covers)


# The rules a reason of skip_reason is given by: a record of a directory not entered is one of these (not_entered)
_NOT_ENTERED_RULES = frozenset((RULE_GITIGNORE, RULE_HIDDEN, RULE_NAME, RULE_AT_ROOT, RULE_VENDOR, RULE_OUTPUT,
                                RULE_R_OUTPUT) + tuple(rule for _, rule, _ in _MARKER_ROLES))


def not_entered(record: Optional[Cut]) -> bool:
    """Whether a record is a reason of skip_reason, a directory the scan does not enter (known by its cause and rule,
    never by its words), as against the other records of cause ROLE (a vendored file; a project root a marker chose
    below a rules file, project_roots.root_below_rules)"""
    return record is not None and record.cause == ROLE and record.rule in _NOT_ENTERED_RULES


def switched_off_by_a_file(reason: Optional[Cut]) -> bool:
    """Whether a reason of skip_reason is that of a directory a FILE switched off (a marker inside it, a build file
    beside it), which the results name; a directory skipped by its own name or by .gitignore is not named"""
    return reason is not None and bool(reason.source)


def skip_reason(parent: str, name: str, at_root: bool, *, rel_dir: str, gitignore, hidden: bool = True) -> Optional[Cut]:
    """Why the directory named name under parent is skipped (see should_skip_dir), None when it is entered: the one
    decider of a directory's skip. rel_dir is parent's project-relative POSIX path, which the .gitignore verdict of
    gitignore (a GitignoreIndex, or None) is asked with before the hard-coded rules, and under which the reason names
    the directory (covers) and the file that decided (source; "" for a skip by the name or by .gitignore); with hidden
    False, a leading dot is no reason of its own"""
    covers = _joined(rel_dir, name)
    if gitignore is not None and gitignore.ignores_entry(rel_dir, name, True):
        return _by_name(RULE_GITIGNORE, covers)
    if hidden and name.startswith("."):
        return _by_name(RULE_HIDDEN, covers)
    if name in SKIP_DIR_NAMES_ANYWHERE or name.endswith(SKIP_DIR_SUFFIXES_ANYWHERE) \
            or any(fnmatch.fnmatchcase(name, pattern) for pattern in SKIP_DIR_GLOBS_ANYWHERE):
        return _by_name(RULE_NAME, covers)
    if at_root and name in SKIP_DIR_NAMES_AT_ROOT and not holds_project_manifest(os.path.join(parent, name)):
        return _by_name(RULE_AT_ROOT, covers)
    if name == GO_VENDOR_DIR:
        marker = next((f for f in VENDOR_MARKERS if os.path.isfile(os.path.join(parent, f))), None)
        if marker is not None:
            return _by_file(RULE_VENDOR, "vendored dependencies", covers, _joined(rel_dir, marker))
    return _output_reason(parent, name, at_root, rel_dir, covers) or _marker_reason(parent, name, rel_dir, covers)


def _output_reason(parent: str, name: str, at_root: bool, rel_dir: str, covers: str) -> Optional[Cut]:
    """skip_reason's build-output rules (OUTPUT_DIRS, one directory or a path of two), then R's output"""
    directory = os.path.join(parent, name)
    for build_files, what in zip(OUTPUT_DIRS.get(name, ()), OUTPUT_KINDS.get(name, ())):
        held = held_build_file(parent, build_files)
        if held is not None and not holds_build_file(directory, build_files) and not holds_project_manifest(directory):
            return _by_file(RULE_OUTPUT, what, covers, _joined(rel_dir, held))
    # A path of two directories (var/cache): the build files lie next to the first one, inside the project (so never
    # when parent is the project root); the directory above is the current one for a relative parent such as
    # ./artifacts (a root given as .)
    first, upper = os.path.basename(os.path.normpath(parent)), os.path.dirname(os.path.normpath(parent)) or os.curdir
    path = first + "/" + name
    for build_files, what in zip(() if at_root else OUTPUT_DIRS.get(path, ()), OUTPUT_KINDS.get(path, ())):
        keepers = build_files + CSHARP_OUTPUT_KEEPERS[path] if build_files is CSHARP_OUTPUT_DIRS.get(path) else build_files
        held = held_build_file(upper, build_files)
        if held is not None and not holds_build_file(directory, keepers) and not holds_project_manifest(directory):
            return _by_file(RULE_OUTPUT, what, covers, _joined(posixpath.dirname(rel_dir), held))
    source = r_output_source(parent, name)
    if source is None:
        return None
    what = "a pkgdown site" if name == PKGDOWN_SITE else "the output of a document"
    return _by_file(RULE_R_OUTPUT, what, covers, _joined(rel_dir, source))


def _marker_reason(parent: str, name: str, rel_dir: str, covers: str) -> Optional[Cut]:
    """skip_reason's skip-when-holds form (the inverse of the keepers of _output_reason): one isfile per directory and
    marker (_MARKER_ROLES)"""
    for marker, rule, what in _MARKER_ROLES:
        if os.path.isfile(os.path.join(parent, name, marker)):
            return _by_file(rule, what, covers, _joined(covers, marker))
    return None


def _skip_dir(parent: str, name: str, at_root: bool, *, rel_dir: str, gitignore, hidden: bool = True) -> bool:
    """Whether to skip the directory named name under parent (see should_skip_dir): skip_reason gives a reason"""
    return skip_reason(parent, name, at_root, rel_dir=rel_dir, gitignore=gitignore, hidden=hidden) is not None


def _same_dir(a, b) -> bool:
    return os.path.normcase(os.path.abspath(os.fspath(a))) == os.path.normcase(os.path.abspath(os.fspath(b)))


def should_skip_dir(parent: str, name: str, root=None, *, gitignore) -> bool:
    """Whether to skip the directory named name under parent during a walk.

    Hidden directories, dependency and cache directories (SKIP_DIR_NAMES_ANYWHERE: DerivedData, xcuserdata, _deps
    and vcpkg_installed among them), *.egg-info, DocC catalogs (*.docc), cmake-build-* (SKIP_DIR_GLOBS_ANYWHERE),
    a directory holding CMakeCache.txt (a CMake build tree, SKIP_DIR_MARKERS_ANYWHERE) and any virtual environment
    (containing pyvenv.cfg) are skipped at any depth,
    and so are a vendor directory next to a go.mod, a Cargo.toml or a composer.json (the vendored dependencies of a
    nested Go module, Rust crate or Composer package), a build directory next to a build.gradle or build.gradle.kts
    and a target directory next to a pom.xml or a Cargo.toml (the build output of a JVM module or a Rust crate; see
    JVM_OUTPUT_DIRS and RUST_OUTPUT_DIRS), and var/cache, var/log, bootstrap/cache and storage/framework next to a
    composer.json (the output of Symfony and Laravel; see PHP_OUTPUT_DIRS), and bin and obj next to a *.csproj,
    TestResults next to a *.sln, *.slnx or *.csproj, and artifacts/bin and artifacts/obj next to a
    Directory.Build.props, *.sln or *.slnx (the output of a C# project; see CSHARP_OUTPUT_DIRS), and Pods next to a
    Podfile and Carthage next to a Cartfile (the dependencies of a Swift application; see SWIFT_OUTPUT_DIRS), and
    x64, x86, Debug, Release and obj next to a *.vcxproj (the output of a Visual C++ project; see CPP_OUTPUT_DIRS),
    and renv next to a renv.lock, _targets next to a _targets.R and revdep next to a DESCRIPTION (see R_OUTPUT_DIRS;
    a directory holding packrat.lock is skipped as one holding CMakeCache.txt is; pkgdown's docs and a document's
    <stem>_cache and <stem>_files, see source_walk_r.skips_r_output), unless
    it holds a
    build file of the same family (a pom.xml for Maven, a Cargo.toml for cargo, a composer.json for Composer, a
    Podfile for Pods, a Cartfile for Carthage, a
    *.csproj for bin and obj, and a *.csproj, Directory.Build.props, *.sln or *.slnx for artifacts/bin and
    artifacts/obj, see CSHARP_OUTPUT_KEEPERS);
    build output and the like (SKIP_DIR_NAMES_AT_ROOT) are skipped only when parent is the project root root. Without root it errs on the safe side: skipped at any depth.
    A directory skipped only by its name (an at-root name, or an output directory next to its build file) is scanned
    when a project manifest of PROJECT_MANIFESTS sits at its top or one level below it; the other rules above still
    skip it.
    With a .gitignore index (gitignore, a headrace.gitignore.GitignoreIndex; None for the hard-coded rules only), a
    directory the repository's .gitignore files ignore is skipped too, whatever manifest it holds; root is required
    then (ValueError without it), since the verdict needs the directory's project-relative path.
    """
    if gitignore is None:
        return _skip_dir(parent, name, root is None or _same_dir(parent, root), rel_dir="", gitignore=None)
    if root is None:
        raise ValueError("should_skip_dir needs the project root with a .gitignore index")
    rel_dir = _relative_dir(parent, root)
    return _skip_dir(parent, name, rel_dir == "", rel_dir=rel_dir, gitignore=gitignore)


def _relative_dir(directory, root) -> str:
    """The project-relative POSIX path of directory ("" for the root itself)"""
    rel = os.path.relpath(os.path.abspath(os.fspath(directory)), os.path.abspath(os.fspath(root)))
    return "" if rel == os.curdir else rel.replace(os.sep, "/")


def enters_go_ignored_dir(parent: str, name: str, inside: bool, root=None) -> bool:
    """Whether the directory named name under parent lies at or below a directory the go tool ignores (a name
    starting with _ inside a Go module); inside says whether parent does already"""
    return inside or (name.startswith(GO_IGNORED_PREFIX) and _in_go_module(parent, root))


def in_go_ignored_dir(root, rel_dir: str) -> bool:
    """Whether the project-relative POSIX directory rel_dir lies at or below a directory whose name starts with _
    inside a Go module (below a go.mod, up to root), where the go tool ignores the Go files"""
    parts = [part for part in str(rel_dir).replace("\\", "/").split("/") if part not in ("", ".")]
    base = os.fspath(root)
    for depth, part in enumerate(parts):
        if part.startswith(GO_IGNORED_PREFIX) and _in_go_module(os.path.join(base, *parts[:depth]), root):
            return True
    return False


def is_go_ignored_file(name: str, in_ignored_dir: bool) -> bool:
    """Whether a file named name is left out of the walk: a Go file in a directory where the go tool ignores the Go
    files (in_ignored_dir, see in_go_ignored_dir)"""
    return in_ignored_dir and name.endswith(GO_SOURCE_SUFFIX)


def begin_gitignore_listing(gitignore) -> Optional[dict]:
    """The listing record of a walk over the .gitignore index gitignore (GitignoreIndex.begin_listing; None without
    an index)"""
    return gitignore.begin_listing() if gitignore is not None else None


def enter_directory(gitignore, listing: Optional[dict], rel_dir: str, entries=None) -> None:
    """Record with the .gitignore index gitignore (None: nothing) that a walk enters the project-relative directory
    rel_dir, so the verdicts below it read its current .gitignore; entries is the directory's listing (its
    .gitignore DirEntry is taken from it), or None for one lstat"""
    if gitignore is None:
        return
    if entries is None:
        gitignore.enter(rel_dir, listing=listing)
    else:
        gitignore.enter(rel_dir, next((entry for entry in entries if entry.name == GITIGNORE_NAME), None), listing)


def ignores_file(gitignore, rel_dir: str, name: str) -> bool:
    """Whether the file name in the project-relative directory rel_dir is left out by the .gitignore index gitignore
    (None: never): ignored by the .gitignore files of its chain and no configuration name (is_configuration_name)"""
    return gitignore is not None and gitignore.ignores_entry(rel_dir, name, False) and not is_configuration_name(name)


def walk_source_files(root, extensions=None, unreadable: Optional[List[str]] = None,
                      swift_manifests: Optional[bool] = None, *, gitignore, links: Optional[WalkedLinks] = None,
                      gitignore_files: Optional[List[tuple]] = None, start: str = "", budget=None, passed=None) -> List[str]:
    """Relative POSIX paths of the files in the project, sorted lexicographically.

    Directories are excluded per should_skip_dir (with root as the project root), directory symlinks are not entered
    (links, a WalkedLinks, records them and every directory entered, and the reason of each directory a file switched
    off, switched_off_by_a_file) and only regular files are collected, and, with
    extensions, also a file of those extensions that is no regular file once links are resolved (a named pipe, a
    socket, a device), so that its check gives the `file` error rather than passing it in silence. Below a
    directory named _* inside a Go module the Go files are left out (the go tool ignores them; see in_go_ignored_dir),
    the others are collected. When extensions is None every file is collected, otherwise only those extensions, without
    minified JavaScript (languages.is_minified_js: generated code, which is not source) and without the Swift package
    manifests (languages.is_swift_manifest: Package.swift and Package@swift-*.swift end in .swift but are no sources)
    unless swift_manifests is true (by default: when extensions names Package.swift itself, as the walk of a family
    index does). Paths are joined with "/" on every platform. Unreadable directories are not skipped silently: a
    warning is logged (once per directory per process, with only the relative path and the reason), and their
    relative paths (the root itself is ".") are appended to the unreadable list, when one is given, in lexicographic
    order. gitignore (keyword-only, no default) is the project's .gitignore index (headrace.gitignore.GitignoreIndex)
    or None: with an index, the directories the .gitignore files ignore are not entered (their own .gitignore is
    never read) and the files they ignore are not collected, except the configuration names (is_configuration_name);
    when a gitignore_files list is given, (path, size, digest) of every .gitignore the walk read is appended to it
    (GitignoreIndex.signature of this listing). start (a project-relative POSIX directory) walks only below it;
    budget (detected_languages.WalkBudget, or None) counts the entries listed and stops the reading when it runs out;
    passed (with extensions) is called as passed(rel, entry) for each other file entry; passed without extensions is a
    TypeError (every file is collected then, so no file is "other").
    """
    if passed is not None and extensions is None:
        raise TypeError("walk_source_files: passed is given only with extensions")
    suffixes, manifests, found, failed, listing, pending = _walk_start(root, extensions, swift_manifests, gitignore, start)
    while pending:
        abs_dir, rel_dir, go_ignored = pending.pop()
        try:
            entries = _listing(abs_dir, budget)
        except OSError as e:
            failed.append((rel_dir or ".", e))
            continue
        _entered(gitignore, listing, rel_dir, entries, links, abs_dir, root)
        for entry in entries:
            rel = rel_dir + "/" + entry.name if rel_dir else entry.name
            try:
                if entry.is_dir(follow_symlinks=False):
                    reason = skip_reason(abs_dir, entry.name, not rel_dir, rel_dir=rel_dir, gitignore=gitignore)
                    if reason is None:
                        pending.append((entry.path, rel, enters_go_ignored_dir(abs_dir, entry.name, go_ignored, root)))
                    elif links is not None and switched_off_by_a_file(reason):
                        links.switched_off.append(reason)  # named in the results (design K5, line L1)
                elif (suffixes is None or (entry.name.endswith(suffixes) and not is_minified_js(entry.name)
                                           and (manifests or not is_swift_manifest(entry.name)))) \
                        and not is_go_ignored_file(entry.name, go_ignored) \
                        and not ignores_file(gitignore, rel_dir, entry.name) \
                        and (entry.is_file() or (suffixes is not None and is_special_entry(entry))):
                    found.append(rel)
                elif passed is not None and not entry.name.endswith(suffixes):
                    passed(rel, entry)
            except OSError as e:
                failed.append((rel, e))
    found.sort()
    _walk_end(root, listing, failed, unreadable, gitignore=gitignore, gitignore_files=gitignore_files)
    return found


def is_special_entry(entry) -> bool:
    """Whether a directory entry is, once links are resolved, neither a directory nor a regular file (a named pipe,
    a socket, a device): a source file of that kind is listed, so that its check says it cannot be read and does not
    pass (line R-C; the guide's "Unreadable files and unusable paths"), and the one reader of repository files refuses it
    without opening it. A link that leads nowhere is not (the walk's line on links names it)"""
    import stat
    try:
        mode = entry.stat().st_mode
    except (OSError, ValueError):
        return False
    return not stat.S_ISDIR(mode) and not stat.S_ISREG(mode)


def _entered(gitignore, listing, rel_dir: str, entries, links: Optional[WalkedLinks], abs_dir: str, root) -> None:
    """The walk enters the directory abs_dir (rel_dir) whose listing is entries: enter_directory, then record_links"""
    enter_directory(gitignore, listing, rel_dir, entries)
    record_links(links, entries, abs_dir, rel_dir, root, gitignore)


def record_links(links: Optional[WalkedLinks], entries, abs_dir: str, rel_dir: str, root, gitignore) -> None:
    """Record in links (None: nothing) that the walk entered rel_dir, and each symbolic link of entries (the listing of
    abs_dir, rel_dir its project-relative POSIX path) that the walk does not enter and whose name it does not skip as a
    directory, nor .gitignore as a file: the one classifier of a link for a listing (source_links.link_not_entered);
    which links are counted, and a link outside the scope, are the reader's (scan_links.scanned_links)"""
    if links is None:
        return
    links.entered.add(rel_dir)
    for entry in entries:
        rel = rel_dir + "/" + entry.name if rel_dir else entry.name
        try:
            if not entry.is_symlink() or _skip_dir(abs_dir, entry.name, not rel_dir, rel_dir=rel_dir, gitignore=gitignore) \
                    or ignores_file(gitignore, rel_dir, entry.name):
                continue
        except OSError:
            continue
        link = link_not_entered(entry.path, rel, root)
        if link is not None:
            links.found.append(link)


def _listing(directory: str, budget) -> list:
    """The entries of a directory, counted by budget (a detected_languages.WalkBudget, or None), which stops the
    reading and raises BudgetSpent when it runs out"""
    with os.scandir(directory) as it:
        return list(it) if budget is None else budget.take(it)


def _walk_start(root, extensions, swift_manifests: Optional[bool], gitignore, start: str = ""):
    """walk_source_files' start: the suffixes collected (None: every file), whether Swift manifests are collected, the
    empty found and failed lists, the .gitignore listing, and the root (or start below it) as the first directory"""
    suffixes = tuple(extensions) if extensions is not None else None
    manifests = suffixes is None or (SWIFT_MANIFEST in suffixes if swift_manifests is None else swift_manifests)
    found: List[str] = []
    failed: List[tuple] = []
    listing = begin_gitignore_listing(gitignore)
    start = "" if start in (".", "./") else start.strip("/")
    pending = [(os.path.join(os.fspath(root), *start.split("/")) if start else os.fspath(root), start,
                bool(start) and in_go_ignored_dir(root, start))]
    return suffixes, manifests, found, failed, listing, pending


def _walk_end(root, listing, failed: List[tuple], unreadable: Optional[List[str]], *, gitignore,
              gitignore_files: Optional[List[tuple]]) -> None:
    """walk_source_files' end: the signature of every .gitignore the walk read, and the unreadable directories
    reported (and appended to unreadable when a list is given)"""
    if gitignore_files is not None and gitignore is not None:
        gitignore_files.extend(gitignore.signature(listing))
    if failed:
        failed.sort(key=lambda item: item[0])
        _report_unreadable(root, failed)
        if unreadable is not None:
            unreadable.extend(rel for rel, _ in failed)


_UNREADABLE_REPORTED: Set[tuple] = set()
_UNREADABLE_LOCK = threading.Lock()


def _report_unreadable(root, failed: List[tuple]) -> None:
    """Unreadable directories: a warning the first time one is seen, and only debug after that (every change detection walks the tree again)"""
    base = os.path.normcase(os.path.abspath(os.fspath(root)))
    with _UNREADABLE_LOCK:
        new = [(rel, error) for rel, error in failed if (base, rel) not in _UNREADABLE_REPORTED]
        _UNREADABLE_REPORTED.update((base, rel) for rel, _ in new)
    for rel, error in failed:
        write_log(f"cannot read directory {rel}: {_strerror(error)}", "debug")
    if new:
        shown = first_named(f"{rel} ({_strerror(error)})" for rel, error in new)
        write_log(f"{count_noun(len(new), 'directory')} cannot be read; the files in {noun_for(len(new), 'it', 'them')} "
                  f"were not scanned: {shown}", "warning")


def _strerror(error: BaseException) -> str:
    return error.strerror if isinstance(error, OSError) and error.strerror else type(error).__name__
