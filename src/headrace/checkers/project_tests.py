"""
Test files - the one predicate of a test file by its path and by the project's own test locations (the lead's ruling L7
of 2026-11-29 on the refresh of init's proposals)

A file is a test file when the path rule says so (checkers.base.is_test_path), or when it lies in a test location the
project itself declares: for PHP the autoload-dev paths of its Composer packages, for C# a file of a test project, for
Swift a file of a test module. The C++ content rule (a test head or an include of a test framework, content_hash.
is_test_code) is not part of it: a person can hold a glob against a path, not against an include. The duplicate body
check (checkers.duplication_content) adds that rule to this one; init's proposal for test files
(config_proposal_marks) uses this one alone.
"""
from typing import Callable, Dict, Optional

from .base import is_test_path, language_for_path, normalize_rel_path
from ..language_table import family_row_of_language_or_family


def _declaring_family(path: str, language) -> Optional[str]:
    """The family of path (its language by checkers.base.language_for_path, language being the project's primary for
    an extension several languages share) when a project of the family declares test locations of its own (the family
    row's declared_test_locations); None otherwise"""
    row = family_row_of_language_or_family(language_for_path(path, language))
    return row.name if row is not None and row.declared_test_locations else None


def has_project_test_locations(path: str, language: Optional[str]) -> bool:
    """Whether in_project_test_location asks a project index for path (a file of a family whose projects declare test
    locations of their own), so that a caller reads the scan results for such a file only: asked of the table, which
    names the families"""
    return _declaring_family(path, language) is not None


def in_project_test_location(path: str, language: Optional[str], indexes) -> bool:
    """Whether path (project-relative) lies in a test location the project declares, for a file of a family whose row
    says declared_test_locations: its reader _in_<family>_test_location (below) asks the family's index, which indexes
    gives by a method named after the family (ProjectTestLocations, or the duplicate checker's own indexes), called
    only for a file of its family; language is the project's primary, for a path whose extension several languages
    share"""
    family = _declaring_family(path, language)
    if family is None:
        return False
    return globals()[f"_in_{family}_test_location"](indexes, path)


def _in_php_test_location(indexes, path: str) -> bool:
    """A PHP file in the autoload-dev paths of its Composer packages (php_packages.PhpPackageIndex)"""
    return indexes.php().in_test_directories(normalize_rel_path(path))


def _in_csharp_test_location(indexes, path: str) -> bool:
    """A C# file of a test project (csharp_projects.CsharpProjectIndex)"""
    return indexes.csharp().is_test(path)


def _in_swift_test_location(indexes, path: str) -> bool:
    """A Swift file of a test module (swift_packages.SwiftModuleIndex)"""
    return indexes.swift().is_test(path)


class ProjectTestLocations:
    """The indexes of a project's own test locations over one project_map (scan results), each built once when first
    asked for: one method per family whose row says declared_test_locations, named after the family
    (in_project_test_location)"""

    def __init__(self, project_map: Dict, project_root):
        self.project_map, self.project_root = project_map or {}, project_root
        self._built: Dict[str, object] = {}

    def _once(self, name: str, build: Callable):
        if name not in self._built:
            self._built[name] = build()
        return self._built[name]

    def php(self):
        from ..php_packages import PhpPackageIndex, project_php_packages
        return self._once("php", lambda: PhpPackageIndex(project_php_packages(self.project_map, self.project_root)))

    def csharp(self):
        from .. import csharp_projects
        return self._once("csharp", lambda: csharp_projects.CsharpProjectIndex(self.project_map.get("csharp_projects")))

    def swift(self):
        from .. import swift_packages
        model = self.project_map.get("swift_packages")
        files = self.project_map.get("files") or []

        def build():
            used = model if isinstance(model, dict) else swift_packages.project_swift_packages(self.project_map,
                                                                                              self.project_root)
            return swift_packages.SwiftModuleIndex(used, files, self.project_map.get("imports"))
        return self._once("swift", build)

    def is_test_file(self, path: str, language: Optional[str]) -> bool:
        """The predicate of this module: the path rule, or a test location of the project"""
        return is_test_path(path) or in_project_test_location(path, language, self)
