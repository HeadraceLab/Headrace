"""
Detection - the project language from the markers in the project root

DETECTION_ORDER is the table of languages and their marker predicates, tried in order; detect_language stops at the
first hit and falls back to the files near the root. Split out of utils.py, which re-exports every name.

The detection order of detect_language:

Look for the markers of Python, C# (a *.csproj, or a *.sln or *.slnx that names a .csproj), Swift (a
Package.swift, or an *.xcodeproj or *.xcworkspace directory with a .swift file within three directory levels),
C++ (CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt, conanfile.py, compile_commands.json, a *.vcxproj,
or a *.sln or *.slnx that names a .vcxproj, with a C++ source within three directory levels), PHP (a
composer.json with an autoload or autoload-dev table), R (a DESCRIPTION or _targets.R file in the root with an
.R or .r file within three directory levels), JavaScript (TypeScript when tsconfig.json is also present), Go
(go.mod, or go.work for a workspace whose modules lie below the root), Kotlin, Java, Rust, PHP (any other
composer.json), R again (a renv.lock or *.Rproj file) and C++ again (a Makefile, GNUmakefile, BUILD, BUILD.bazel, WORKSPACE or MODULE.bazel
with a C++ source within three directory levels) in that order, stopping at the first hit (DETECTION_ORDER, a
predicate per entry). Three C++ steps are weak (the generic Make and Bazel marker, the .cpp, .cc or .cxx files in
the root and the C++ build file below the root; root_language): one makes the project C++ only when the detection
walk counts at least as many C++ files (headers included) as Python files; otherwise detection goes on as if it
had not hit, and C++ is one more project language (detect_languages). Without the walk's counts (a walk the
budget stopped) the weak step decides, as the other steps do.
R: a regular file DESCRIPTION, renv.lock or _targets.R, or a *.Rproj file, in the root (none is read) when an .R
or .r file lies within three directory levels of the root (a document, .Rmd or .qmd, confirms nothing); a
DESCRIPTION beside a package.json (an R package shipping web assets) is R, one beside a Python marker Python, one
beside a Composer autoload table PHP; an *.Rproj beside a go.mod is Go.
C#: a *.csproj in the root, or a *.sln or *.slnx there whose project entries name a .csproj (read up to 1 MB as
utf-8-sig, CRLF or LF; a solution of C++, F# or Visual Basic projects only is no marker), comes directly after
the Python markers (ASP.NET applications ship a package.json for their assets); global.json and
Directory.Build.props are no markers.
Swift: a Package.swift file in the root (not read: it is a program), or a directory there whose name ends in
.xcodeproj or .xcworkspace when a .swift file lies within three directory levels of the root (the root is level
0; the directories a scan skips are not entered); an Xcode project without such a file is no marker (Objective-C),
and project.pbxproj is not read for detection (the module model reads it). A Package.swift counts unless a C++ source lies within three directory levels of
the root and no .swift file other than a manifest does (nlohmann/json ships a Package.swift beside C++ sources
only, and such a Package.swift is a strong C++ marker; a package whose .swift files lie deeper, or a fresh one
with none, stays Swift). Swift comes
directly after C#, so a Package.swift beside a package.json is Swift and one beside a pyproject.toml is Python.
C++: the build files are programs and are not read (a solution is read for its .vcxproj entries as for C#); a C++
source is a file with a C++ suffix other than .h (parts and module units included), compared as written as the
scan compares it (X.CPP is no source), outside the vendored directories (third_party/, external/ and the
others of source_walk.CPP_VENDORED_DIRS). A Package.swift with a C++ source and no .swift file within three
directory levels is a strong marker too (follow-up item 26). The strong markers come
directly after Swift, so a CMakeLists.txt with C++ sources beside a package.json, a go.mod, a Gradle or Maven
file or a Cargo.toml is C++, and one beside a pyproject.toml is Python (pybind11); the generic Make and Bazel
markers come after every other language, so a root Makefile beside another language's marker leaves the project
to that language; a solution naming both a .csproj and a .vcxproj is C#.
PHP: a composer.json whose JSON holds an autoload or autoload-dev table comes before package.json, go.mod, the
Gradle and Maven files and Cargo.toml (Laravel and Symfony applications ship a package.json for their assets, and
no JavaScript, Go, JVM or Rust project carries a Composer autoload table); a composer.json that is not valid JSON
has no autoload table; vendor/ alone is no marker. Kotlin: build.gradle.kts or settings.gradle.kts in the root,
or a src/main/kotlin directory; Java: pom.xml, build.gradle or settings.gradle (a gradle init multi-project root
holds only a settings file); Rust: Cargo.toml (a package or a workspace; Cargo.lock alone is no marker). Java and
Kotlin are one family whose files are all scanned and checked either way; a project with a Kotlin marker is still
Java when its application code has .java files and no .kt files (from Gradle 8.2 on, gradle init generates the
Kotlin DSL by default); source files under src/<source set>/resources/ (test fixtures,
templates) and build output in build/, out/ and bin/ under Gradle project directories are not counted; source
files in Gradle build logic (buildSrc, projects applying a plugin-development plugin) are not counted; when no
application code remains after these exclusions, the old rule is the fallback, see _java_sources_only.
When none match: tsconfig.json alone means TypeScript, .cpp, .cc or .cxx files in the root mean C++, a .csproj one
or two directory levels below the root means C# (a repository whose solution file is not at its root), a
Package.swift one or two directory levels below the root means Swift, a C++ build file one or two directory
levels below the root (src/Makefile, vc/App.sln naming a .vcxproj) with a C++ source within three directory
levels means C++; otherwise the language confirmed below the root with the most files (detect_languages), or
R when the .R and .r files within two directory levels of the root are at least as many as the Python files
there (numbered scripts without a marker; never over a family confirmed below the root), or Python.
"""
import contextlib
import json
from functools import partial
import os
import re
from contextvars import ContextVar
from pathlib import Path
from typing import Dict, Iterator, Optional, Tuple

from .languages import CPP_MARKER_SUFFIXES, R_SOURCE_SUFFIXES, SWIFT_MANIFEST, SWIFT_SUFFIXES, is_swift_manifest
from .build_file_patterns import named_as_build_file
from .source_walk import (begin_gitignore_listing, enter_directory, ignores_file, CPP_BUILD_FILES,
                          CPP_GENERIC_BUILD_FILES, CPP_STRONG_BUILD_FILES, CSHARP_PROJECT_FILE, CSHARP_SOLUTION_FILES,
                          R_MARKER_FILES, R_STRONG_MARKER_FILES, is_cpp_vendored_path, should_skip_dir)
from .jvm_detection import _java_sources_only
from .repository_files import FILE_KINDS, as_text_mode, load_repository_file, the_bytes


# A composer.json larger than this is not read for its autoload tables (real ones are a few KB)
_COMPOSER_READ_LIMIT = FILE_KINDS["detect_composer"].cap


def _start(project_path: Path, at: str) -> Path:
    """The directory a predicate starts at: the project root itself (a Path, as detect_language requires), or the
    project-relative directory at below it"""
    return project_path.joinpath(*at.split("/")) if at not in ("", ".") else project_path


def _below(at: str) -> str:
    """The project-relative prefix of the paths below the start directory at ("" for the root)"""
    return "" if at in ("", ".") else at.strip("/") + "/"


def _composer_autoloads(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """Whether the project root's composer.json is a JSON object holding an autoload or autoload-dev table (a JSON
    object); False when there is none, and when it cannot be read, is larger than 1 MB or is not valid JSON: a file
    not used, said and named by the one load"""
    manifest = _below(at) + "composer.json"  # relative to the project's root, as the reader is handed every path
    data = _detection_load(project_path, manifest, FILE_KINDS["detect_composer"]._replace(cap=_COMPOSER_READ_LIMIT),
                           _composer_json, "JSON")
    return isinstance(data, dict) and any(isinstance(data.get(key), dict) for key in ("autoload", "autoload-dev"))


def _composer_json(data: bytes):
    """The model of a root composer.json for detection: its JSON value (a BOM allowed)"""
    return json.loads(as_text_mode(data, "utf-8-sig"))


# A solution file larger than this is not read for its project entries (real ones are a few hundred KB at most)
_SOLUTION_READ_LIMIT = FILE_KINDS["solution"].cap
# The project entries of a .sln (Project("{GUID}") = "Name", "src\\App\\App.csproj", "{GUID}") and of a .slnx
# (<Project Path="src/App/App.csproj" />, the value in double or single quotes, the element on one line or several)
# that name a C# project file. A .sln entry is read within its line (Visual Studio reads the file line by line) and
# a .slnx entry within its tag (XML allows no < inside a tag or an attribute value), so an entry that is never
# closed costs the length of its line or tag, not of the rest of the file
_SLN_CSPROJ = re.compile(r'^[ \t]*Project\([^)\n]*\)[ \t]*=[ \t]*"[^"\n]*"[ \t]*,[ \t]*"[^"\n]*\.csproj"',
                         re.IGNORECASE | re.MULTILINE)
_SLNX_CSPROJ = re.compile(r'<Project\b[^<>]*\bPath\s*=\s*["\'][^"\'<]*\.csproj["\']', re.IGNORECASE)
# The same entries naming a Visual C++ project file (.vcxproj): the project path's extension decides, no GUID is read
_SLN_VCXPROJ = re.compile(r'^[ \t]*Project\([^)\n]*\)[ \t]*=[ \t]*"[^"\n]*"[ \t]*,[ \t]*"[^"\n]*\.vcxproj"',
                          re.IGNORECASE | re.MULTILINE)
_SLNX_VCXPROJ = re.compile(r'<Project\b[^<>]*\bPath\s*=\s*["\'][^"\'<]*\.vcxproj["\']', re.IGNORECASE)


def _root_files(project_path: Path, build_files, budget=None, *, at: str = "") -> list:
    """The paths, relative to the project's root project_path, of the entries directly in its directory at (the
    root itself by default) whose names the listing gives as one of build_files
    (build_file_patterns.matches_build_file: an exact name, or a *.suffix), whatever each entry is, sorted by name: a
    build file marks its language by its name (the lead's ruling E1 of 2026-12-18: one rule for every name; the name as
    the directory lists it, so a wrongly cased one marks nothing on a file system that ignores case;
    build_file_patterns.named_as_build_file). Nothing is read here: detection reads only what it uses itself (brief
    w73, ruling 1). budget (a detected_languages.WalkBudget, or None) counts the entries listed and stops the reading
    when it runs out (BudgetSpent). A path is the one a reader is handed with the root
    (read_repository_file(project_path, path, ...)): never one already joined to the root, which a relative root would
    join twice (the lead's ruling 1 of brief w75)"""
    try:
        with os.scandir(_start(project_path, at)) as it:
            entries = list(it) if budget is None else budget.take(it)
    except OSError:
        return []
    return sorted(_below(at) + entry.name for entry in entries if named_as_build_file(entry, build_files))


# Inside one_detection_run(): each file detection read in the run, by (its absolute path, the project, its kind)
_RUN_READS: ContextVar[Optional[Dict]] = ContextVar("headrace_detection_reads", default=None)


@contextlib.contextmanager
def one_detection_run() -> Iterator[None]:
    """Within the block, detection reads each file once: the C# and the C++ markers read one solution, and the root
    step and the confirmation read it again, so a refusal is said once a run (detected_languages.detect_languages)"""
    token = _RUN_READS.set({})
    try:
        yield
    finally:
        _RUN_READS.reset(token)


def _detection_read(root, path, kind) -> Optional[bytes]:
    """The bytes of a file detection reads (by the one reader), None for a refusal; inside one_detection_run() a file
    is read once. A refusal, a link that leads outside the project among them (the designer's answer 3 of 2026-12-12:
    "not used, with a warning that names the link"), is said by the reader in the kind's words, once for the file in
    its state, and handed to the collector in hand (result_notes), which the owner of detection keeps with it"""
    return _detection_load(root, path, kind, the_bytes, "bytes")



def _detection_load(root, path, kind, model, form: str):
    """As _detection_read, the model of the file made by the one load: None for a refusal, one of its model (UNPARSED)
    included, which the load says and names as it says a refusal of the read"""
    reads = _RUN_READS.get()
    key = (os.path.abspath(os.path.join(os.fspath(root), os.fspath(path))), os.path.abspath(os.fspath(root)), kind,
           model)
    if reads is not None and key in reads:
        return reads[key]
    value = load_repository_file(root, path, kind, model, form=form).value
    if reads is not None:
        reads[key] = value
    return value


def _names_csproj(root, solution: str) -> bool:
    """Whether a .sln or .slnx file names at least one .csproj; False when it cannot be read or is larger than 1 MB.
    The file is decoded as utf-8-sig (Visual Studio writes a byte order mark) and read with CRLF or LF line ends."""
    return _solution_names(root, solution, _SLN_CSPROJ, _SLNX_CSPROJ)


def _names_vcxproj(root, solution: str) -> bool:
    """Whether a .sln or .slnx file names at least one .vcxproj (a Visual C++ project), read as _names_csproj reads
    it"""
    return _solution_names(root, solution, _SLN_VCXPROJ, _SLNX_VCXPROJ)


def _solution_names(root, solution: str, sln_pattern, slnx_pattern) -> bool:
    """Whether the solution file (its path relative to the project's root root, as _root_files gives it: never a
    path already joined to root, brief w75 ruling 1) names a project of the patterns; read in the project at root, so
    a refusal names it by its path from the project's root (brief w73, ruling 3), never a path of this machine and
    never from a start directory below the root; read once a detection run (_detection_read)"""
    data = _detection_read(root, solution, FILE_KINDS["solution"]._replace(cap=_SOLUTION_READ_LIMIT))
    if data is None:  # none, no regular file, larger than the cap or unreadable: names no project (said by the reader)
        return False
    text = as_text_mode(data, "utf-8-sig", "replace")
    pattern = slnx_pattern if solution.lower().endswith(".slnx") else sln_pattern
    return pattern.search(text) is not None


def _csharp_markers(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """The C# marker: a *.csproj in the project root, or a *.sln or *.slnx there that names a .csproj (_names_csproj;
    a solution of C++, F# or Visual Basic projects only is no marker)"""
    if _root_files(project_path, (CSHARP_PROJECT_FILE,), budget, at=at):
        return True
    return any(_names_csproj(project_path, solution)
               for solution in _root_files(project_path, CSHARP_SOLUTION_FILES, at=at))


def _build_file_below(project_path: Path, build_files, accept=None, *, gitignore) -> bool:
    """Whether a build file of build_files (build_file_patterns.matches_build_file) lies one or two directory levels below the
    root and accept(path) admits it (every build file when accept is None; path relative to the project's root, as
    _root_files gives it); the directories a scan skips (should_skip_dir: hidden ones, node_modules and the like, and
    those the .gitignore index gitignore ignores) are not entered; a build file is a configuration name, read whatever
    .gitignore says"""
    return _build_file_dir_below(project_path, build_files, accept, gitignore=gitignore) is not None


def _build_file_dir_below(project_path: Path, build_files, accept=None, *, gitignore) -> Optional[str]:
    """The project-relative directory of the first build file _build_file_below finds, or None"""
    level = [(str(project_path), "")]
    listing = begin_gitignore_listing(gitignore)
    for depth in range(3):  # The root's directories, then the files one and two levels below
        below = []
        for directory, rel_dir in level:
            try:
                with os.scandir(directory) as it:
                    entries = list(it)
            except OSError:
                continue
            enter_directory(gitignore, listing, rel_dir, entries)
            for entry in entries:
                try:
                    if depth > 0 and named_as_build_file(entry, build_files) \
                            and (accept is None or accept(_below(rel_dir) + entry.name)):
                        return rel_dir  # by its name, whatever the entry is (one rule at every level)
                    if entry.is_dir(follow_symlinks=False):
                        if depth < 2 and not should_skip_dir(directory, entry.name, project_path,
                                                             gitignore=gitignore):
                            below.append((entry.path, f"{rel_dir}/{entry.name}" if rel_dir else entry.name))
                except OSError:
                    continue
        level = below
    return None


def _csharp_project_below(project_path: Path, *, gitignore) -> bool:
    """The last C# fallback: a *.csproj one or two directory levels below the root (App/App.csproj,
    src/App/App.csproj), for a repository without a solution file at its root"""
    return _build_file_below(project_path, (CSHARP_PROJECT_FILE,), gitignore=gitignore)


def _swift_package_below(project_path: Path, *, gitignore) -> bool:
    """The Swift fallback: a Package.swift one or two directory levels below the root (ios/Package.swift,
    apps/ios/Package.swift), for a monorepo whose Swift package does not lie at its root"""
    return _build_file_below(project_path, (SWIFT_MANIFEST,), gitignore=gitignore)


# The Xcode project and workspace directories that mark a Swift project when a .swift file lies close to the root
_XCODE_DIRECTORY_SUFFIXES = (".xcodeproj", ".xcworkspace")
# How deep below the root the .swift file of an Xcode marker may lie: the root is level 0, so A/B/C/x.swift counts
_XCODE_SWIFT_LEVELS = 3


def _source_file_within(project_path: Path, suffixes, levels: Optional[int], exclude=None, skip_path=None, *,
                        gitignore, at: str = "", budget=None) -> bool:
    """Whether a regular file whose name ends in one of suffixes (compared as written, as the scan's walk compares
    them; and that exclude(name) does not reject) lies in the root or in a directory at most levels levels below it, the
    directories a scan skips (should_skip_dir) not entered and the files whose project-relative POSIX path
    skip_path(path) holds passed over; stops at the first one. With the .gitignore index gitignore, the directories
    and the files the repository's .gitignore files ignore are passed over too (an ignored source is no source). With at, the search
    starts at that project-relative directory (its paths still project-relative); levels None searches at any depth;
    budget (a detected_languages.WalkBudget, or None) counts the entries listed, and stops the reading and raises
    BudgetSpent when it runs out"""
    suffixes = tuple(suffixes)
    level = [(str(_start(project_path, at)), _below(at))]
    listing = begin_gitignore_listing(gitignore)
    depth = 0
    while level and (levels is None or depth <= levels):
        below = []
        for directory, rel in level:
            try:
                with os.scandir(directory) as it:
                    entries = list(it) if budget is None else budget.take(it)
            except OSError:
                continue
            enter_directory(gitignore, listing, rel[:-1], entries)
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if (levels is None or depth < levels) \
                                and not should_skip_dir(directory, entry.name, project_path, gitignore=gitignore):
                            below.append((entry.path, rel + entry.name + "/"))
                    elif entry.name.endswith(suffixes) \
                            and (exclude is None or not exclude(entry.name)) \
                            and (skip_path is None or not skip_path(rel + entry.name)) \
                            and not ignores_file(gitignore, rel[:-1], entry.name) and entry.is_file():
                        return True
                except OSError:
                    continue
        level = below
        depth += 1
    return False


def _cpp_source_within(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """Whether a C++ source (languages.CPP_MARKER_SUFFIXES, compared as written: the scan collects no X.CPP, so it
    marks nothing; Addendum 11 item 3) lies within three directory levels of the root outside vendored code
    (source_walk.is_cpp_vendored_path: a C project vendoring googletest under third_party/ holds none; behaviour-A
    round 1, low 13)"""
    return _source_file_within(project_path, CPP_MARKER_SUFFIXES, _CPP_SOURCE_LEVELS, skip_path=is_cpp_vendored_path,
                               gitignore=gitignore, at=at, budget=budget)


def _swift_file_within(project_path: Path, levels: int, *, gitignore, at: str = "", budget=None) -> bool:
    """Whether a regular .swift file other than a manifest (Package.swift, Package@swift-*.swift: no source) lies in
    the root or in a directory at most levels levels below it (_source_file_within)"""
    return _source_file_within(project_path, SWIFT_SUFFIXES, levels, exclude=is_swift_manifest, gitignore=gitignore,
                               at=at, budget=budget)


def _swift_markers(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """The Swift marker: a regular file Package.swift in the root (it is not read: it is a program), unless a C++
    source (languages.CPP_MARKER_SUFFIXES) lies within three directory levels of the root and no .swift file other
    than a manifest does (nlohmann/json ships a Package.swift beside C++ sources only, and such a manifest is a strong
    C++ marker, _cpp_swift_manifest; a package whose .swift files all lie deeper is read the same way, and a fresh
    one with no C++ source within three levels stays Swift: regression round 1, finding 1); or a directory in the root
    whose name ends in .xcodeproj or .xcworkspace when a .swift file other than a manifest lies within three
    directory levels of the root (an Xcode project of Objective-C files only is no marker; project.pbxproj is not
    read for detection (the module model reads it))"""
    where = {"gitignore": gitignore, "at": at, "budget": budget}
    if bool(_root_files(project_path, (SWIFT_MANIFEST,), budget, at=at)):
        return _swift_file_within(project_path, _XCODE_SWIFT_LEVELS, **where) \
            or not _cpp_source_within(project_path, **where)
    try:
        with os.scandir(_start(project_path, at)) as it:
            xcode = any(entry.name.endswith(_XCODE_DIRECTORY_SUFFIXES)
                        and entry.name not in _XCODE_DIRECTORY_SUFFIXES and entry.is_dir() for entry in it)
    except OSError:
        return False
    return xcode and _swift_file_within(project_path, _XCODE_SWIFT_LEVELS, **where)


# How deep below the root the C++ source of a C++ marker may lie: the root is level 0, so A/B/C/x.cc counts
_CPP_SOURCE_LEVELS = 3


def _cpp_build_file(root, path: str) -> bool:
    """Whether a C++ build file found by name counts: a solution (*.sln, *.slnx) only when it names a .vcxproj (read
    in the project at root)"""
    return not path.lower().endswith((".sln", ".slnx")) or _names_vcxproj(root, path)


def _cpp_markers(build_files):
    def found(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
        if not any(_cpp_build_file(project_path, path)
                   for path in _root_files(project_path, build_files, budget, at=at)):
            return False
        return _cpp_source_within(project_path, gitignore=gitignore, at=at, budget=budget)
    return found


# The strong C++ build-file marker: a root CMakeLists.txt, meson.build, vcpkg.json, conanfile.txt, conanfile.py,
# compile_commands.json or *.vcxproj, or a root *.sln or *.slnx naming a .vcxproj, when a C++ source (every C++
# suffix but .h) lies within three directory levels of the root. The build files are programs and are not read
_cpp_strong_build_markers = _cpp_markers(CPP_STRONG_BUILD_FILES)


def _cpp_swift_manifest(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """A root Package.swift of C++ targets only: the manifest (not read) with a C++ source within three directory
    levels of the root and no .swift file other than a manifest there, the case _swift_markers passes over
    (nlohmann/json without its CMakeLists.txt; follow-up item 26). The .swift clause repeats what _swift_markers,
    tried first, already decides; it keeps this predicate right on its own"""
    return bool(_root_files(project_path, (SWIFT_MANIFEST,), budget, at=at)) \
        and not _swift_file_within(project_path, _XCODE_SWIFT_LEVELS, gitignore=gitignore, at=at, budget=budget) \
        and _cpp_source_within(project_path, gitignore=gitignore, at=at, budget=budget)


def _cpp_strong_markers(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """The strong C++ marker, tried directly after Swift: a strong C++ build file (_cpp_strong_build_markers), or a
    root Package.swift of C++ targets only (_cpp_swift_manifest)"""
    return _cpp_strong_build_markers(project_path, gitignore=gitignore, at=at, budget=budget) \
        or _cpp_swift_manifest(project_path, gitignore=gitignore, at=at, budget=budget)
# The generic C++ marker, tried after every other language: a root Makefile, GNUmakefile, BUILD, BUILD.bazel,
# WORKSPACE or MODULE.bazel with a C++ source within three levels
_cpp_generic_markers = _cpp_markers(CPP_GENERIC_BUILD_FILES)


def _cpp_build_file_below(project_path: Path, *, gitignore) -> bool:
    """The C++ fallback: a C++ build file (CPP_BUILD_FILES; a solution only when it names a .vcxproj) one or two
    directory levels below the root (src/Makefile, vc/Detours.sln) with a C++ source within three levels of the
    root"""
    return _cpp_build_file_dir_below(project_path, gitignore=gitignore) is not None


def _cpp_build_file_dir_below(project_path: Path, *, gitignore) -> Optional[str]:
    """The project-relative directory of the build file of _cpp_build_file_below, or None"""
    at = _build_file_dir_below(project_path, CPP_BUILD_FILES, accept=partial(_cpp_build_file, project_path),
                               gitignore=gitignore)
    return at if at is not None and _cpp_source_within(project_path, gitignore=gitignore) else None


# How deep below the root (or the candidate directory) the .R or .r file of an R marker may lie (the root is level 0,
# so A/B/C/x.R counts), and how deep the marker-less fallback of step 4 looks (A/B/x.R counts, A/B/C/x.R does not)
_R_SOURCE_LEVELS = 3
_R_FALLBACK_LEVELS = 2


def _r_script_within(project_path: Path, levels: int, *, gitignore, at: str = "", budget=None) -> bool:
    """Whether an R script (languages.R_SOURCE_SUFFIXES, compared as written; a document confirms nothing, design M8)
    lies in the root (or in at) or in a directory at most levels levels below it (_source_file_within: the
    directories a scan skips are not entered, and the files .gitignore ignores do not count)"""
    return _source_file_within(project_path, R_SOURCE_SUFFIXES, levels, gitignore=gitignore, at=at, budget=budget)


def _r_markers_of(names):
    """An R marker predicate: a regular file of names (*.Rproj by its suffix) in the root (none is read for
    detection) with an .R or .r file within three directory levels of the root (_R_SOURCE_LEVELS); a marker whose
    only R files are documents (.Rmd, .qmd) is none"""
    def predicate(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
        if not _root_files(project_path, names, budget, at=at):
            return False
        return _r_script_within(project_path, _R_SOURCE_LEVELS, gitignore=gitignore, at=at, budget=budget)
    return predicate


# Every R marker (source_walk.R_MARKER_FILES: DESCRIPTION, renv.lock, _targets.R, *.Rproj), and the strong ones that
# place R before package.json (R_STRONG_MARKER_FILES: DESCRIPTION, _targets.R)
_r_markers = _r_markers_of(R_MARKER_FILES)
_r_strong_markers = _r_markers_of(R_STRONG_MARKER_FILES)


def _root_holds(*names: str):
    """A detection predicate: the project root's listing holds an entry of one of these names, whatever it is (a
    marker by its name, read whatever .gitignore says: _root_files, the one listing of every name); at starts it at
    that project-relative directory"""
    return lambda project_path, *, gitignore, at="", budget=None: bool(_root_files(project_path, names, budget, at=at))


def _kotlin_markers(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    return _root_holds("build.gradle.kts", "settings.gradle.kts")(project_path, gitignore=gitignore, at=at) \
        or _holds_path(_start(project_path, at), ("src", "main", "kotlin"))


def _holds_path(directory: Path, parts) -> bool:
    """Whether the directory path of parts below directory is there, each part asked of its directory's listing by its
    exact name (build_file_patterns.named_as_build_file, as a build file's name is) and a directory, as on main (a
    file named src/main/kotlin is not the directory): so a wrongly cased path marks nothing, on a file system that
    ignores case too (brief w73, ruling 6; ledger N-31)"""
    for part in parts:
        try:
            with os.scandir(directory) as it:
                entry = next((entry for entry in it if named_as_build_file(entry, (part,)) and entry.is_dir()), None)
        except OSError:
            return False
        if entry is None:
            return False
        directory = Path(entry.path)
    return True


# detect_language's last step (step 4 of the design) and its weighing of a weak C++ step: detected_languages, which
# imports this module, enters its default_language here when it is loaded (utils loads it), so the call needs no
# import back from this module; it is called with root_language's result
_DEFAULT_LANGUAGE = []


# The detection table: each language with the predicate of its markers, in the order they are tried
DETECTION_ORDER = (
    ("python", _root_holds("setup.py", "pyproject.toml", "requirements.txt")),
    ("csharp", _csharp_markers),
    ("swift", _swift_markers),
    ("cpp", _cpp_strong_markers),
    ("php", _composer_autoloads),
    ("r", _r_strong_markers),
    ("javascript", _root_holds("package.json")),
    ("go", _root_holds("go.mod", "go.work")),
    ("kotlin", _kotlin_markers),
    ("java", _root_holds("pom.xml", "build.gradle", "settings.gradle")),
    ("rust", _root_holds("Cargo.toml")),
    ("php", _root_holds("composer.json")),
    ("r", _r_markers),
    ("cpp", _cpp_generic_markers),
)


def detect_language(project_path: str | os.PathLike, *, gitignore) -> str:
    """Detect the project language from markers in the project root; the result is always one of the languages this tool supports.

    The markers, their order and the fallbacks are the module docstring's detection order (DETECTION_ORDER holds
    one predicate per entry).
    Source files in languages this tool does not recognize (e.g. Fortran) are not used as markers. project_path: a str or any os.PathLike.
    gitignore (keyword-only, no default) is the project's .gitignore index (headrace.gitignore.GitignoreIndex) or None:
    with an index, the directories the repository's .gitignore files ignore are not entered and the source files they
    ignore are no sources, while the markers count whatever .gitignore says (source_walk.is_configuration_name).
    """
    project_path = Path(project_path)
    strong, weak = root_language(project_path, gitignore=gitignore)
    if strong is not None and weak is None:
        return strong
    if _DEFAULT_LANGUAGE:
        return _DEFAULT_LANGUAGE[0](project_path, strong, weak, gitignore=gitignore)
    return "cpp" if weak is not None else strong or "python"


def root_language(project_path: Path, *, gitignore) -> Tuple[Optional[str], Optional[str]]:
    """The root steps of detect_language before step 4: (strong, weak). strong is the language of the first step that
    hits and is no weak C++ step (None when none does); weak is the project-relative directory of the first weak C++
    step that hit before it ("." for the generic Make and Bazel marker and for a C++ source in the root, the build
    file's directory for a C++ build file one or two levels below), or None. A weak step makes C++ the primary only
    when the detection walk counts at least as many C++ files as Python files (follow-up ruling X1 of 2026-11-13,
    detected_languages); otherwise detection goes on as if it had not hit, and C++ is a project language confirmed
    at weak"""
    weak = None
    for lang, found in DETECTION_ORDER:
        if found(project_path, gitignore=gitignore):
            if found is _cpp_generic_markers:
                weak = weak or "."
            elif lang == "javascript" and bool(_root_files(project_path, ("tsconfig.json",))):
                return "typescript", weak
            elif lang == "kotlin" and _java_sources_only(project_path, gitignore=gitignore):
                return "java", weak
            else:
                return lang, weak
    if bool(_root_files(project_path, ("tsconfig.json",))):
        return "typescript", weak
    if any(not ignores_file(gitignore, "", path.name) for suffix in ("*.cpp", "*.cc", "*.cxx")
           for path in project_path.glob(suffix)):
        weak = weak or "."
    if _csharp_project_below(project_path, gitignore=gitignore):
        return "csharp", weak
    if _swift_package_below(project_path, gitignore=gitignore):
        return "swift", weak
    return None, weak or _cpp_build_file_dir_below(project_path, gitignore=gitignore)
