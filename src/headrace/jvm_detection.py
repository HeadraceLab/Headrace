"""
JVM detection - whether a project with a Kotlin marker is Java: its application code has .java files and no .kt files

Gradle build logic (buildSrc, projects whose build script applies a plugin-development plugin), resources and build
output take no part. Split out of utils.py, which re-exports every name; detection.py uses it.
"""
import os
import re
import threading
from pathlib import Path
from typing import Dict, Optional, Tuple

from .log import write_log
from .source_walk import GRADLE_BUILD_FILES, walk_source_files
from .repository_files import FILE_KINDS, read_repository_file
from .safe_io import error_reason


GRADLE_SETTINGS_FILES = ("settings.gradle", "settings.gradle.kts")
# A Gradle project whose build script applies one of these plugins is build logic (convention plugins, Gradle plugins); its sources are not application code
GRADLE_PLUGIN_IDS = ("kotlin-dsl", "org.gradle.kotlin.kotlin-dsl", "java-gradle-plugin", "org.gradle.java-gradle-plugin",
                     "groovy-gradle-plugin", "org.gradle.groovy-gradle-plugin")
_BUILD_SCRIPT_HEAD = FILE_KINDS["gradle_head"].cap
_PLUGIN_ID = "(?:" + "|".join(re.escape(plugin) for plugin in GRADLE_PLUGIN_IDS) + ")"
# All of the patterns below match text already processed by _gradle_code: no comments, and every string in double quotes.
# The optional parenthesis is written \s*(?:\(\s*)?, not \s*\(?\s*: without a parenthesis the latter has two \s*
# competing for the same whitespace, and backtracking over long whitespace becomes quadratic
_PLUGINS_BLOCK = re.compile(r"\bplugins\s*\{([^{}]*)\}")
_PLUGIN_IN_BLOCK = re.compile(r"`(?:kotlin-dsl|java-gradle-plugin|groovy-gradle-plugin)`"
                              r"|\bid\s*(?:\(\s*)?\"" + _PLUGIN_ID + "\"")
_PLUGIN_APPLIED = re.compile(r"\bapply\s*(?:\(\s*)?plugin\s*[:=]\s*\"" + _PLUGIN_ID + "\""
                             r"|\.apply\s*\(\s*\"" + _PLUGIN_ID + "\"")
_GRADLE_PLUGIN_BLOCK = re.compile(r"\bgradlePlugin\s*\{")
_GRADLE_SPECIAL = re.compile(r"//|/\*|\"|'")
_PLAIN_STRING = re.compile(r"[A-Za-z0-9._-]*\Z")
_STRING_BODY = {
    '"': re.compile(r'(?:[^"\\\n]|\\.)*', re.S),
    "'": re.compile(r"(?:[^'\\\n]|\\.)*", re.S),
    '"""': re.compile(r'(?:[^"\\]|\\.|"(?!""))*', re.S),
    "'''": re.compile(r"(?:[^'\\]|\\.|'(?!''))*", re.S),
}
_RAW_STRING_BODY = re.compile(r'(?:[^"]|"(?!""))*')       # Kotlin """ strings have no escapes
_BLOCK_COMMENT_EDGE = re.compile(r"/\*|\*/")
_SCRIPT_WARNED = set()
_SCRIPT_WARNED_LOCK = threading.Lock()


def _block_comment_end(text: str, pos: int, kotlin: bool) -> int:
    """The position just after the end of a block comment (starting at pos, after /*); Kotlin block comments can nest, Groovy ones cannot"""
    if not kotlin:
        end = text.find("*/", pos)
        return len(text) if end < 0 else end + 2
    depth = 1
    while depth:
        edge = _BLOCK_COMMENT_EDGE.search(text, pos)
        if edge is None:
            return len(text)
        depth += 1 if edge.group() == "/*" else -1
        pos = edge.end()
    return pos


def _gradle_code(text: str, kotlin: bool) -> str:
    """The build script's code with // and /* */ comments removed. String literals (single, double and triple quoted)
    are rewritten in double-quoted form: kept as is when the content contains only characters that can occur in a
    plugin id, otherwise reduced to an empty pair of quotes. //, /*, braces and keywords inside strings are not taken
    for comments or code, and quotes inside comments are not taken for strings. Linear scan."""
    out = []
    pos, n = 0, len(text)
    while pos < n:
        found = _GRADLE_SPECIAL.search(text, pos)
        if found is None:
            out.append(text[pos:])
            break
        out.append(text[pos:found.start()])
        token, pos = found.group(), found.end()
        if token == "//":
            newline = text.find("\n", pos)
            pos = n if newline < 0 else newline
        elif token == "/*":
            pos = _block_comment_end(text, pos, kotlin)
            out.append(" ")
        else:
            quote = token * 3 if text.startswith(token * 3, found.start()) else token
            pos = found.start() + len(quote)
            body = _RAW_STRING_BODY if kotlin and quote == '"""' else _STRING_BODY[quote]
            content = body.match(text, pos).group()
            pos += len(content)
            if text.startswith(quote, pos):
                pos += len(quote)                # an unterminated single-line string runs to the end of the line
            out.append('"' + (content if _PLAIN_STRING.match(content) else "") + '"')
    return "".join(out)


def _applies_plugin_build(text: str, kotlin: bool) -> bool:
    """The build script (with comments removed) applies kotlin-dsl, java-gradle-plugin or groovy-gradle-plugin, or has
    a gradlePlugin { configuration block.
    Recognized forms: `kotlin-dsl`, id("java-gradle-plugin"), id 'groovy-gradle-plugin', etc. inside a plugins block;
    apply plugin: '…', apply(plugin = "…"), pluginManager.apply("…"). Forms that merely mention the name, such as
    gradlePluginPortal() or libs.xxx.gradlePlugin, do not count."""
    code = _gradle_code(text, kotlin)
    if _GRADLE_PLUGIN_BLOCK.search(code) or _PLUGIN_APPLIED.search(code):
        return True
    return any(_PLUGIN_IN_BLOCK.search(block.group(1)) for block in _PLUGINS_BLOCK.finditer(code))


def _read_script_head(project_path: Path, rel: str) -> str:
    """The first 64 KB of the build script at rel in the project, read by the one reader of repository files (a named
    pipe or a device is never opened; a refusal named by its path in the project). Raise OSError when it cannot be
    read, NotRegularFile when it is not a regular file, UnsafePath when its link leads outside the project and
    PathOutsideProject when its path does (both ValueError)"""
    return read_repository_file(project_path, rel, FILE_KINDS["gradle_head"]).raise_for_refusal().decode("utf-8", "replace")


def _script_applies_plugin_build(project_path: Path, rel: str) -> bool:
    """Whether the build script at the project-relative path rel applies a build-logic plugin. When it cannot be read,
    treat it as "not build logic": log a warning the first time (with only the project-relative path and the reason),
    and only a debug message after that"""
    try:
        text = _read_script_head(project_path, rel)
    except (OSError, ValueError) as e:  # NotRegularFile, UnsafePath (a link that leads outside the project)
        key = (os.path.normcase(os.path.abspath(project_path)), rel)
        with _SCRIPT_WARNED_LOCK:
            first = key not in _SCRIPT_WARNED
            _SCRIPT_WARNED.add(key)
        write_log(f"cannot read build script {rel} ({error_reason(e)}); treating it as application code when determining the project language",
                  "warning" if first else "debug")
        return False
    return _applies_plugin_build(text, kotlin=rel.endswith(".kts"))


# Build and IDE output directories under a Gradle project directory: Gradle's build, IntelliJ's out (when not delegating to Gradle), Eclipse Buildship's bin
_OUTPUT_DIR_NAMES = frozenset({"build", "out", "bin"})


def _is_resources_dir(directory: str) -> bool:
    """Whether directory (a project-relative POSIX path) is exactly some src/<source set>/resources directory: only this three-part form is recognized"""
    head, _, name = directory.rpartition("/")
    if name != "resources" or not head:
        return False
    head, _, source_set = head.rpartition("/")
    return bool(source_set) and head.rpartition("/")[2] == "src"


def _java_sources_only(project_path: Path, *, gitignore, at: str = "", budget=None) -> bool:
    """The application code has .java files and no .kt files (directory exclusion rules are the same as for scanning).

    .java and .kt files under src/<source set>/resources/ directories at any depth do not take part: those are never
    sources to compile, typically fixture projects for Gradle plugin functional tests
    (src/functionalTest/resources/<project>/, with their own build scripts and sources) and code templates.
    Directories named build, out or bin under a Gradle project directory (one containing build.gradle(.kts)) are build
    and IDE output (_OUTPUT_DIR_NAMES) and likewise do not take part: every build copies resources to
    build/resources/<source set>/, TestKit also writes test projects under build/, IntelliJ outputs to out/ when not
    delegating to Gradle, and Eclipse Buildship outputs to bin/. When the root directory contains a build script, its
    own three such directories are treated the same way (build/ and out/ are skipped by the scanner anyway, bin/ is
    not). A directory that contains its own build script is a Gradle subproject, not output; a directory that happens
    to be called build/out/bin but whose parent contains no build script counts as usual.
    These source files are not counted, so the fixtures' own build scripts are never read either. These two rules
    affect language detection; of the output directories, the scan itself skips build/ next to a build script at any
    depth (source_walk.JVM_OUTPUT_DIRS), and out/ and bin/ below the root are scanned.
    Output that cannot be recognized by directory name still counts: a custom buildDir (layout.buildDirectory), or the
    output of a subproject without its own build script (configured by the root script); a source directory configured
    as build/ under a project directory is ignored as output; when the only sources in the repository are generated
    into an output directory, they do not take part.

    Gradle build logic is not application code, and none of its .java or .kt files count. The decision is per project:
    each source file belongs to its nearest ancestor directory containing build.gradle(.kts) (the Gradle project
    directory). A source file is build logic if and only if it is under a directory named buildSrc (at any depth;
    every build can have its own buildSrc), or the build script of its project applies kotlin-dsl,
    java-gradle-plugin or groovy-gradle-plugin, or has a gradlePlugin { configuration block (see
    _applies_plugin_build).
    The build script of the root project (the repository root) does not take part: when the root itself is a plugin
    project, the code is the product.

    Fallback: when, after excluding build logic, the application code has neither .java nor .kt (e.g. a Gradle plugin
    that is itself the product, placed in a non-root subproject), decide by the old rule: .java counts anywhere; .kt
    counts only outside buildSrc at any depth and outside included builds that have their own settings file (.kt in
    plugin subprojects counts). Settings files are used only for the fallback.

    Known limitation: when a sample project is a standalone build placed outside resources (e.g. samples/java-app
    with its own settings file), the sources in the sample still count as application code.

    Linear in the number of files: each build script is read at most once, and only for projects that own source
    files; the project a source file belongs to is looked up in a dict directory by directory upward, and each
    directory is computed only once. With at, the rule reads the build at that project-relative directory as a root
    (_gradle_walk); budget (a detected_languages.WalkBudget, or None) counts the entries its walk lists and stops the
    walk when it runs out."""
    # The walk: the build scripts, settings files and sources of the repository (or of the build at at)
    found = _gradle_walk(project_path, gitignore, at, budget)
    scripts, included, sources, root_is_project = _gradle_layout(found)
    # The output-directory rule, per directory; then the verdict over the sources; the scripts are read in the
    # project at its root, by their path from it (brief w73, ruling 3), never with the start directory as the root
    place = _gradle_places(scripts, included, root_is_project)
    prefix = "" if at in ("", ".") else at.strip("/") + "/"
    return _java_verdict(project_path, prefix, scripts, sources, place)


def _gradle_walk(project_path: Path, gitignore, at: str, budget) -> list:
    """_java_sources_only's walk: the build scripts, settings files and sources below the root, or below the
    project-relative directory at, relative to it (the .gitignore verdicts still the repository's; the keywords are
    passed only when given)"""
    options = dict(({"start": at} if at not in ("", ".") else {}), **({"budget": budget} if budget is not None else {}))
    found = walk_source_files(project_path, (".java", ".kt") + GRADLE_BUILD_FILES + GRADLE_SETTINGS_FILES,
                              gitignore=gitignore, **options)
    if at in ("", "."):
        return found
    prefix = at.strip("/") + "/"
    return [rel[len(prefix):] for rel in found]


def _gradle_layout(found) -> Tuple[Dict[str, list], set, list, bool]:
    """_java_sources_only's walk sorted out: the build scripts of each Gradle project directory, the directories of
    included builds (with their own settings file), the source files as (directory, name), and whether the root holds a
    build script"""
    scripts: Dict[str, list] = {}
    included = set()
    sources = []
    root_is_project = False          # the root build script is not put in scripts (the root project takes no part in plugin detection); it only serves to recognize the root's output directories
    for rel in found:
        parent, _, name = rel.rpartition("/")
        if name in GRADLE_BUILD_FILES:
            if parent:
                scripts.setdefault(parent, []).append(rel)
            else:
                root_is_project = True
        elif name in GRADLE_SETTINGS_FILES:
            if parent:
                included.add(parent)
        elif name.endswith((".java", ".kt")):
            sources.append((parent, name))
    return scripts, included, sources, root_is_project


def _gradle_places(scripts: Dict[str, list], included: set, root_is_project: bool):
    """_java_sources_only's place(directory): what a directory lies below, each directory computed once"""
    # directory -> (whether under some buildSrc, whether under a directory that takes no part (src/<source set>/resources,
    #               build/out/bin of a Gradle project directory), nearest project directory, whether under an
    #               included build with its own settings file);
    # the root directory "" is neither a project nor an included build
    places: Dict[str, Tuple[bool, bool, Optional[str], bool]] = {"": (False, False, None, False)}

    def place(directory: str) -> Tuple[bool, bool, Optional[str], bool]:
        start = directory
        chain = []
        while directory not in places:
            chain.append(directory)
            directory = directory.rpartition("/")[0]
        in_build_src, ignored, project, in_included = places[directory]
        for current in reversed(chain):
            head, _, name = current.rpartition("/")
            in_build_src = in_build_src or name == "buildSrc"
            ignored = ignored or _is_resources_dir(current) or (
                name in _OUTPUT_DIR_NAMES and (head in scripts or (head == "" and root_is_project))
                and current not in scripts)
            in_included = in_included or current in included
            if current in scripts:
                project = current
            places[current] = (in_build_src, ignored, project, in_included)
        return places[start]

    return place


def _java_verdict(project_path: Path, prefix: str, scripts: Dict[str, list], sources: list, place) -> bool:
    """_java_sources_only's verdict over the sources, each build script read at most once (in the project at
    project_path, by its path from the root: prefix, the start directory's, then its path below it)"""
    plugin_projects: Dict[str, bool] = {}
    has_java = any_java = legacy_kotlin = False
    for parent, name in sources:
        in_build_src, ignored, project, in_included = place(parent)
        if ignored:
            continue
        kotlin = name.endswith(".kt")
        if not kotlin:
            any_java = True
        elif not (in_build_src or in_included):
            legacy_kotlin = True
        if in_build_src:
            continue
        if project is not None:
            if project not in plugin_projects:
                plugin_projects[project] = any(_script_applies_plugin_build(project_path, prefix + rel)
                                               for rel in scripts[project])
            if plugin_projects[project]:
                continue
        if kotlin:
            return False
        has_java = True
    if has_java:
        return True
    # The application code has neither .java nor .kt: fall back to the old rule
    return any_java and not legacy_kotlin
