"""
Config proposal marks - the marks init's path proposals name files by, in one place (generated code has no
proposal: the designer's answer 4.3 of reply 10) (design-init-proposals.md, section
3, the marks; the refresh of 2026-11-29, section 3, "The engine"; the lead's rulings 4 and L7)

- test file: the path rule and the project's own test locations (checkers.project_tests; ruling L7), not the C++
  content rule, and no C++ file of a test directory below a directory named include (public headers: the designer's
  note on reading 19);
- vendored: the scan entry's vendored (C++), and a directory named vendor, third_party, third-party or thirdparty at
  any depth none of whose files imports a project file outside it (ruling 4: the import rule, over the scan's own
  import edges, CoreChecker.file_import_edges), so that a project's own package with such a name is left alone.

project_marks takes the guard (a Headrace) as an argument, as layer_graph_infer.propose_layers does: the engine imports
no guard.
"""
from typing import Callable, Dict, FrozenSet, List, NamedTuple, Tuple

from .checkers.base import normalize_rel_path

# The names of a vendored directory at any depth (ruling 4 of the design)
VENDORED_NAMES = ("vendor", "third_party", "third-party", "thirdparty")


class Marks(NamedTuple):
    """The scanned files of a project (sorted project-relative paths) and the marked ones; vendored_dirs: the vendored
    directory of each file marked by the directory rule (the scan's mark has none); marks_tests and marks_vendored:
    whether a directory itself makes its files test files, or vendored (a file of any name in it would carry the
    mark): a proposal names a directory only then (the lead's ruling of 2026-11-30); header_forms: the name forms of
    the test files below a directory of public headers (header_name_forms)"""
    files: Tuple[str, ...]
    test: FrozenSet[str]
    vendored: FrozenSet[str]
    vendored_dirs: Dict[str, str]
    marks_tests: Callable[[str], bool] = lambda directory: True
    marks_vendored: Callable[[str], bool] = lambda directory: True
    header_forms: Tuple[str, ...] = ()


def _vendored_directory(path: str) -> str:
    """The outermost directory of path named one of VENDORED_NAMES ("" for none)"""
    parts = path.split("/")[:-1]
    for index, part in enumerate(parts):
        if part in VENDORED_NAMES:
            return "/".join(parts[:index + 1])
    return ""


def vendored_by_directory(files, edges) -> Dict[str, str]:
    """file -> its vendored directory, for the files of every directory named one of VENDORED_NAMES none of whose files
    imports a project file outside it (edges: the import edges (importer, imported file))"""
    candidates = {path: directory for path in files if (directory := _vendored_directory(path))}
    importing = {directory for importer, imported in edges
                 if (directory := candidates.get(importer)) and not imported.startswith(directory + "/")}
    return {path: directory for path, directory in candidates.items() if directory not in importing}


# The stem of the probe file that stands for a file of any name in a directory
_PROBE = "headraceprobe"


def _suffix(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    return name[name.rfind("."):] if "." in name else ""


def _marking(members, makes) -> Callable[[str], bool]:
    """directory -> whether makes(probe, member) holds for a probe file in it beside every marked member below it,
    each probe with the suffix of its member (members: the marked files)"""
    cache: Dict[Tuple[str, str], bool] = {}

    def marks(directory: str) -> bool:
        for path in members:
            if path.startswith(directory + "/"):
                key = (directory, _suffix(path))
                if key not in cache:
                    cache[key] = makes(f"{directory}/{_PROBE}{key[1]}", path)
                if not cache[key]:
                    return False
        return True
    return marks


def _vendored_marking(vendored, by_directory) -> Callable[[str], bool]:
    """A directory marks its files vendored when it is the vendored directory of each of them or lies below it; for a
    file the scan marks vendored (C++), when a file of any name in it would be scan-vendored too"""
    from .source_walk import is_cpp_vendored_path

    def makes(probe: str, member: str) -> bool:
        own = by_directory.get(member)
        directory = probe.rsplit("/", 1)[0]
        if own is not None:
            return directory == own or directory.startswith(own + "/")
        return is_cpp_vendored_path(f"{directory}/{_PROBE}.cc")
    return _marking(sorted(vendored), makes)


# The path element of a C++ directory of public headers (the designer's note on reading 19 of 2026-11-30): init's
# test-files proposal writes no entry for a test directory below it and leaves out the files that nothing but such a
# directory makes test files; a file that is a test by its own name keeps main's proposal. Compared as the C++ test
# rule compares the test directory's name (checkers.cpp_files: lower-cased). The mark of a check stays.
PUBLIC_HEADERS = "include"
# The directory a file's name is judged in alone, by the test rule (one that no test rule marks)
_NEUTRAL = "src/app/"


def below_public_headers(directory: str, language) -> bool:
    """Whether directory (project-relative), holding a file of language, is a C++ directory of public headers that
    the test rule marks by its name: an element include lies above its outermost element whose name makes the mark
    (googletest/include/gtest; not tests/abi/include/nlohmann, where include lies inside the test directory)"""
    from .languages import language_family
    if language_family(language) != "cpp":
        return False
    from .cpp_files import CPP_TEST_DIRS
    parts = [part.lower() for part in directory.split("/") if part]
    marking = next((index for index, part in enumerate(parts) if part in CPP_TEST_DIRS), None)
    return marking is not None and PUBLIC_HEADERS in parts[:marking]


def public_header(path: str, language) -> bool:
    """Whether path, a file of language, is a public header for init's test-files proposal: it lies below a directory
    of public headers (below_public_headers) and nothing but the directory makes it a test file, its name alone in a
    directory of no test rule does not (include/gtest/gtest.h; not include/gtest/a_unittest.cc)"""
    from .checkers.base import is_test_path
    directory, _, name = path.rpartition("/")
    return below_public_headers(directory, language) and not is_test_path(_NEUTRAL + name)


def header_name_forms(test_files: Dict[str, object]) -> Tuple[str, ...]:
    """The globs that name the files of test_files (path -> language; the files marked as tests) that lie below a
    directory of public headers, tests by their own names, as the C++ name rule does (M1b of the second look at
    answers-small: main named them by the directory, so they are named whatever their count):
    <outermost test directory>/**/<stem form><suffix>, for each such directory and each stem form and suffix of one of
    its files, in the order of the directories and of CPP_TEST_STEMS"""
    from fnmatch import fnmatchcase
    from .checkers.path_globs import literal_glob
    from .cpp_files import CPP_TEST_DIRS, CPP_TEST_STEMS
    found: List[str] = []
    for path in sorted(test_files):
        directory, _, name = path.rpartition("/")
        if not below_public_headers(directory, test_files[path]):
            continue
        parts = directory.split("/")
        outer = next(index for index, part in enumerate(parts) if part.lower() in CPP_TEST_DIRS)
        stem, suffix = (name[:name.rfind(".")], _suffix(name)) if "." in name else (name, "")
        head, tail = literal_glob("/".join(parts[:outer + 1])), literal_glob(suffix, at_start=False) if suffix else ""
        if head is None or tail is None:  # a directory or suffix no glob can name: no form names its files
            continue
        for form in (stem_form.replace("{stem}", "*") for stem_form in CPP_TEST_STEMS):
            glob = f"{head}/**/{form}{tail}"
            if fnmatchcase(stem, form) and glob not in found:
                found.append(glob)
    return tuple(found)


def _marks_tests(probe: str, language, locations) -> bool:
    """Whether the directory of probe makes a file of language in it a test file for a proposal's directory entry:
    the project's test rule says so, and it is no directory of public headers (below_public_headers)"""
    return not below_public_headers(probe.rpartition("/")[0], language) and locations.is_test_file(probe, language)


def project_marks(guard) -> Marks:
    """The marks of the scanned files of guard's project (one scan snapshot)"""
    from .checkers.project_tests import ProjectTestLocations
    with guard.scan_snapshot() as project_map:
        entries = [entry for entry in project_map.get("files", []) if isinstance(entry, dict)]
        files = tuple(sorted({normalize_rel_path(entry.get("path") or "") for entry in entries} - {""}))
        locations = ProjectTestLocations(project_map, guard.project_path)
        test = frozenset(path for path in files if locations.is_test_file(path, guard.language)
                         and not public_header(path, guard._checker.language_of(path)))
        scanned_vendored = {normalize_rel_path(entry["path"]) for entry in entries
                            if entry.get("path") and entry.get("vendored")}
        by_directory = vendored_by_directory(files, guard._checker.file_import_edges(project_map))
    vendored = frozenset(scanned_vendored | set(by_directory))
    marks_tests = _marking(sorted(test), lambda probe, member: _marks_tests(
        probe, guard._checker.language_of(member), locations))
    header_forms = header_name_forms({path: guard._checker.language_of(path) for path in test})
    return Marks(files, test, vendored, by_directory, marks_tests, _vendored_marking(vendored, by_directory),
                 header_forms)


def marked_lists(marks: Marks) -> Dict[str, List[str]]:
    """The marked files of each mark, sorted (for a report or a test)"""
    return {"test": sorted(marks.test), "vendored": sorted(marks.vendored)}
