"""
JVM builds - tell apart the separate Gradle and Maven builds inside one repository

A Java or Kotlin file belongs to the build of its nearest ancestor directory that holds settings.gradle or
settings.gradle.kts (a Gradle build, multi-project or not, is rooted at its settings file); without one, to the build of
the outermost ancestor that holds a pom.xml (a multi-module Maven build is one build, rooted at its top pom.xml); and
when neither exists, to the build of the project root. The imports of a file resolve against the files of its own build
only (see sync.JvmPackageIndex), so documentation snippets or samples that are builds of their own and reuse a package
name do not link to each other. Within a build, an import that the importer's own subproject declares links there
only (see jvm_subproject_of).

Depends only on languages (the Java and Kotlin extensions), so the scanner, the import resolver and the dependency
checker can all use it.
"""

import os
import posixpath
from pathlib import Path
from typing import Dict, Iterable, Optional

from .languages import JVM_SUFFIXES

GRADLE = "gradle"
MAVEN = "maven"
# A directory with a Gradle build script and neither a settings file nor a pom.xml: a subproject of a Gradle build
MODULE = "module"
GRADLE_SETTINGS_FILES = ("settings.gradle", "settings.gradle.kts")
GRADLE_BUILD_FILES = ("build.gradle", "build.gradle.kts")
MAVEN_BUILD_FILE = "pom.xml"


def _normalize(path: str) -> str:
    text = posixpath.normpath(str(path).replace("\\", "/"))
    return "" if text in (".", "/") else text.lstrip("/")


def _build_kind(directory: Path) -> Optional[str]:
    """gradle when the directory holds a Gradle settings file, otherwise maven when it holds a pom.xml, otherwise module
    when it holds a Gradle build script, otherwise None"""
    if any(os.path.isfile(directory / name) for name in GRADLE_SETTINGS_FILES):
        return GRADLE
    if os.path.isfile(directory / MAVEN_BUILD_FILE):
        return MAVEN
    if any(os.path.isfile(directory / name) for name in GRADLE_BUILD_FILES):
        return MODULE
    return None


def find_jvm_builds(root, files: Iterable[str]) -> Dict[str, str]:
    """The build files of a project's Java and Kotlin files: {directory prefix ("" for the project root): "gradle" or
    "maven"}, for every directory on the way from each .java or .kt file of files (project-relative paths) up to the
    project root (each directory once) that holds a Gradle settings file ("gradle", which wins when a pom.xml sits next
    to it), a pom.xml ("maven"), or only a Gradle build script, build.gradle or build.gradle.kts ("module"). Empty when
    files hold no Java or Kotlin file."""
    directories = set()
    for name in files or ():
        rel = _normalize(name)
        if posixpath.splitext(rel)[1].lower() not in JVM_SUFFIXES or rel.startswith("../"):
            continue
        directory = posixpath.dirname(rel)
        while directory not in directories:
            directories.add(directory)
            if not directory:
                break
            directory = posixpath.dirname(directory)
    base = Path(os.fspath(root))
    builds: Dict[str, str] = {}
    for prefix in sorted(directories):
        kind = _build_kind(base.joinpath(*prefix.split("/")) if prefix else base)
        if kind:
            builds[prefix] = kind
    return builds


def jvm_build_of(path: str, builds: Optional[Dict[str, str]]) -> str:
    """The build a file (project-relative path) belongs to, as the directory prefix of its root ("" for the project
    root): its nearest ancestor directory that builds marks "gradle", otherwise its outermost one marked "maven",
    otherwise the project root"""
    if not builds:
        return ""
    directory = posixpath.dirname(_normalize(path))
    outermost_maven = ""
    while True:
        kind = builds.get(directory)
        if kind == GRADLE:
            return directory
        if kind == MAVEN:
            outermost_maven = directory
        if not directory:
            return outermost_maven
        directory = posixpath.dirname(directory)


def jvm_subproject_of(path: str, builds: Optional[Dict[str, str]]) -> str:
    """The subproject a file (project-relative path) belongs to within its build (jvm_build_of), as a directory prefix:
    its nearest ancestor directory below the build root that builds marks "module" (a Gradle build script) or "maven" (the
    pom.xml of a module, in a Maven build or a Gradle build), otherwise the build root itself (the root project)"""
    build = jvm_build_of(path, builds)
    if not builds:
        return build
    directory = posixpath.dirname(_normalize(path))
    while directory != build and directory:
        if builds.get(directory) in (MODULE, MAVEN):
            return directory
        directory = posixpath.dirname(directory)
    return build


def project_jvm_builds(project_map: Optional[Dict], root) -> Dict[str, str]:
    """The JVM build files of scan results: their jvm_builds when present; otherwise, when they hold Java or Kotlin
    files and the project root is known, the build files on disk are read (find_jvm_builds)"""
    project_map = project_map or {}
    builds = project_map.get("jvm_builds")
    if isinstance(builds, dict):
        return builds
    if root is None:
        return {}
    paths = [str(entry.get("path", "")) for entry in project_map.get("files") or [] if isinstance(entry, dict)]
    return find_jvm_builds(root, paths)
