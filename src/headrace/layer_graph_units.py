"""
Layer graph units - the candidate layers of the graph inference (layer_graph_infer): the files it reads, the source
root, and the units below it (moved out of layer_graph_infer, which re-exports these names)

The files are the scanned sources of the family the shared rules reach that are no tests, outside the sub-projects of
other families (inference_files). The source root is found by descending from the project root while one child
directory holds at least ROOT_SHARE of the files below the current one (source_root). Each subdirectory of the source
root (followed down while it has no files of its own and one subdirectory) is a candidate layer, and so are the
root's own files together (candidate_units).
"""
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple, Union

# The share of the files a child directory must hold to become the source root
ROOT_SHARE = 0.8
# The clause the proposal's comment and note add after "below <root>" when its units are sub-projects (S3)
SUBPROJECT_UNITS_CLAUSE = ", with its sub-projects as layers"


def inference_files(guard, project_map: Dict) -> Tuple[List[str], List[str]]:
    """The files of ruling 3: the scanned sources of the family the shared rules reach (guard.reach_language: the
    primary's, or the one family with files where the primary has none; the lead's ruling L8 of 2026-11-29), no
    test paths, none inside a sub-project of another family (layer_subprojects.other_family_subprojects), sorted; and
    the roots of those sub-projects"""
    from .checkers.base import is_test_path
    from .languages import language_family
    from .layer_subprojects import other_family_subprojects
    reach = getattr(guard, "reach_language", None) or guard.language
    family = language_family(reach)
    roots = [root for _, root in other_family_subprojects(guard.project_path, reach, guard.languages,
                                                          gitignore=guard.gitignore_index)]
    files = []
    for entry in project_map.get("files") or ():
        path = entry.get("path") if isinstance(entry, dict) else None
        language = guard._checker.language_of(path) if path else None
        if (language and language_family(language) == family and not is_test_path(path)
                and not any(path.startswith(root + "/") for root in roots)):
            files.append(path)
    return sorted(set(files)), roots


def _children(directory: str, files: Sequence[str]) -> Tuple[Dict[str, int], int, int]:
    """The subdirectories of directory ("." for the project root) with the number of files below each, the number
    of files directly in it, and the number of files below it"""
    prefix = "" if directory == "." else directory + "/"
    below = [path[len(prefix):] for path in files if path.startswith(prefix)]
    subdirectories: Dict[str, int] = {}
    for rest in below:
        if "/" in rest:
            child = prefix + rest.split("/", 1)[0]
            subdirectories[child] = subdirectories.get(child, 0) + 1
    return subdirectories, sum(1 for rest in below if "/" not in rest), len(below)


def source_root(files: Sequence[str]) -> str:
    """Ruling 4: from ".", enter the child directory holding at least ROOT_SHARE of the files below the current
    directory; stop otherwise. The files the scan treats as vendored (source_walk.is_cpp_vendored_path: third_party/
    and the other CPP_VENDORED_DIRS at the top) take no part in the count, unless every file is vendored (ruling T4
    (c) of 2026-11-15)"""
    from .source_walk import is_cpp_vendored_path
    files = [path for path in files if not is_cpp_vendored_path(path)] or files
    root = "."
    while True:
        subdirectories, _, total = _children(root, files)
        if not subdirectories:
            return root
        child, count = max(subdirectories.items(), key=lambda item: (item[1], item[0]))
        if count < ROOT_SHARE * total:
            return root
        root = child


class Unit(NamedTuple):
    """A candidate layer: its name, its pattern (as a layer's pattern holds it: a string, or a list where the glob
    holds a comma, checkers.path_globs.pattern_value), its files, and whether it is the source root's own files
    (own_files, decided where candidate_units finds it)"""
    name: str
    pattern: Union[str, List[str]]
    files: Tuple[str, ...]
    own_files: bool = False

    def of_root_files(self) -> bool:
        """Whether the unit is the source root's own files (its glob <root>/* or *): the one answer its callers ask"""
        return self.own_files


class LeftOutUnit(NamedTuple):
    """A unit with files that is no candidate layer (GraphProposal.unnamed): its directory (the source root for its
    own files), why, and the answer of Unit.of_root_files for it"""
    directory: str
    why: str
    root_files: bool = False


class LeftOutNote(str):
    """The note that a directory of the project is left out of the layers written (design K12, line G: said, never
    dropped), and the one record of that fact: the sentence as generate_rules gives it, its template, the names from
    the project it holds (names: placeholder -> the name) and its other words (placeholder -> words of Headrace), and
    the inferred layer it was left out of (None for a unit of the import graph). Each road writes the sentence from
    the record with its own escape of the names (sentence)"""

    def __new__(cls, text: str, template: str = "", names: Optional[Dict[str, str]] = None,
                words: Optional[Dict[str, str]] = None, layer: Optional[str] = None):
        note = super().__new__(cls, text)
        note.template, note.names, note.words, note.layer = template, dict(names or {}), dict(words or {}), layer
        return note

    @classmethod
    def made(cls, template: str, names: Dict[str, str], words: Optional[Dict[str, str]] = None,
             layer: Optional[str] = None) -> "LeftOutNote":
        """The note of template with names and words, its text the names as they are, each bounded by the one rule of
        width (visible.bounded_names; the designer's 22 (c), in every output)"""
        from .visible import bounded_names
        return cls(template.format(**{key: bounded_names([value]) for key, value in names.items()}, **(words or {})),
                   template, names, words, layer)

    def sentence(self, shown=str) -> str:
        """The sentence with each name from the project written by shown, bounded by the one rule of width"""
        from .visible import bounded_names
        return self.template.format(**{key: bounded_names([value], shown) for key, value in self.names.items()},
                                    **self.words)

    def __reduce__(self):
        return LeftOutNote, (str(self), self.template, self.names, self.words, self.layer)


# Why a unit with files is no candidate layer although its directory holds them (said, never dropped: design K12,
# line G), and the note of generate_rules and init that names it (layer_graph_infer.unnamed_unit_notes)
NOT_READ_AS_ITS_FILES = "the layer check would not read its glob as these files alone"
NAME_NOT_READ_BACK = ("its name as a layer would be read back without the blank at its start or end, as the rules file "
                      "reads a name in forbidden_dependencies")
UNNAMED_UNIT_NOTE = "the directory {directory} below {root} is no candidate layer of the import graph: {why}"
# The same for the source root's own files (the unit <root>_files), so that the note says which files are left out
UNNAMED_ROOT_FILES_NOTE = "the files directly in {directory} are no candidate layer of the import graph: {why}"


def unnamed_glob(directory: str) -> str:
    """The why of UNNAMED_UNIT_NOTE for a directory no glob of the rules file can name"""
    from .checkers.path_globs import why_unnamed
    return f"no glob of the rules file can name it ({why_unnamed(directory)})"


def name_read_back(name: str) -> bool:
    """Whether the rules file reads the layer name back as written where another layer names it (forbidden_dependencies,
    read by the loader's config_enforcement._string_list, which strips each name): the one answer a unit's name asks"""
    from .config_enforcement import _string_list
    return _string_list([name]) == [name]


def _unit_pattern(directory: Optional[str], tail: str):
    """The pattern of a unit: directory (None: the project root) written by checkers.path_globs.literal_glob, then
    /tail, as pattern_value holds it; None where no glob can name the directory"""
    from .checkers.path_globs import literal_glob, pattern_value
    if directory is None:
        return tail
    glob = literal_glob(directory)
    return None if glob is None else pattern_value([f"{glob}/{tail}"])


def candidate_units(files: Sequence[str], root: str, subprojects: Sequence[str] = (),
                    own: Sequence[str] = (), unnamed: Optional[List["LeftOutUnit"]] = None) -> List[Unit]:
    """Rulings 5 and 6: each subdirectory of root (followed down while it has no files of its own and one
    subdirectory), pattern <dir>/**, named by its path relative to root as first found; root's own files as one unit,
    pattern <root>/* (* for "."), named <last component of root>_files (root_files for "."); a name the checker
    reserves (checkers.dependency.RESERVED_LAYER_NAMES) becomes <name>_layer (rework A7R-1); a clash gets _2, _3. A
    unit without files is dropped, and so is one whose directory is, holds or lies inside the root of one of
    subprojects (as infer_layers leaves them out). A directory is written by checkers.path_globs.literal_glob, a
    pattern holding a comma as a list (pattern_value). A unit with files whose directory no glob can name (a
    backslash, which the layer check reads as a separator, so its pattern would match another directory's files:
    rework A7R-3), whose pattern the layer check does not read as exactly its files, or whose name the rules file
    would not read back as written (name_read_back: a blank at its start or end), is no unit, and is appended to
    unnamed as a LeftOutUnit to be said, never dropped with no word (design K12, line G). own (unit_subprojects: the
    sub-projects of the reach family below root, at least two) come first, each a unit as a subdirectory is (followed
    down, named by its path relative to root, and left out as a directory is when it holds a root of subprojects, the
    other families' sub-projects, at any depth: the review's M1); the files outside them get the units above, and a
    directory that is, holds or lies inside one of own gets none (the lead's rulings Q1 to Q3 of 2026-12-01)"""
    from .checkers.dependency import RESERVED_LAYER_NAMES
    units, taken = [], set()
    for name, pattern, prefix in _found(files, root, subprojects, own):
        if prefix is not None:
            members = tuple(path for path in files if path.startswith(prefix))
        else:
            start = "" if root == "." else root + "/"
            members = tuple(path for path in files if path.startswith(start) and "/" not in path[len(start):])
        if not members:
            continue
        name = f"{name}_layer" if name in RESERVED_LAYER_NAMES else name
        directory = prefix[:-1] if prefix is not None else root
        unit = Unit(name, pattern, members, prefix is None)
        why = _why_no_unit(name, directory, pattern, members, files)
        if why is not None:
            if unnamed is not None:
                unnamed.append(LeftOutUnit(directory, why, unit.of_root_files()))
            continue
        unique, number = name, 1
        while unique in taken:
            number += 1
            unique = f"{name}_{number}"
        taken.add(unique)
        units.append(unit._replace(name=unique))
    return units


def _why_no_unit(name: str, directory: str, pattern, members: Sequence[str], files: Sequence[str]) -> Optional[str]:
    """Why the unit of directory, named name, with pattern (None: no glob names the directory) and members is no
    candidate layer, or None when it is one: no glob names it, the layer check would not read its glob as exactly its
    files, or its name would not be read back as written (name_read_back)"""
    if pattern is None:
        return unnamed_glob(directory)
    if not _matches_exactly(pattern, members, files):
        return NOT_READ_AS_ITS_FILES
    return None if name_read_back(name) else NAME_NOT_READ_BACK


def _followed(directory: str, files: Sequence[str]) -> str:
    """directory followed down while it has no files of its own (of files) and one subdirectory"""
    while True:
        below, own, _ = _children(directory, files)
        if own or len(below) != 1:
            return directory
        directory = next(iter(below))


def _found(files: Sequence[str], root: str, subprojects: Sequence[str], own: Sequence[str]
           ) -> List[Tuple[str, Optional[Union[str, List[str]]], Optional[str]]]:
    """The (name, pattern (None where no glob can name the directory), member prefix or None for root's own files) of
    candidate_units, before the members"""
    found: List[Tuple[str, Optional[Union[str, List[str]]], Optional[str]]] = []
    for sub in sorted(own):
        directory = _followed(sub, files)
        if not any(other.startswith(sub + "/") for other in subprojects):
            found.append((sub[len(root) + 1:] if root != "." else sub, _unit_pattern(directory, "**"), directory + "/"))
    rest = [path for path in files if not any(path.startswith(sub + "/") for sub in own)] if own else files
    subdirectories, direct, _ = _children(root, rest)
    left_out = tuple(subprojects) + tuple(own)
    for child in sorted(subdirectories):
        directory = _followed(child, rest)
        if any(directory == other or other.startswith(child + "/") or directory.startswith(other + "/")
               for other in left_out):
            continue
        found.append((child[len(root) + 1:] if root != "." else child, _unit_pattern(directory, "**"),
                      directory + "/"))
    found.sort(key=lambda item: item[0])  # the sub-projects among the directories, in today's order of paths
    if direct:
        last = "root" if root == "." else root.rsplit("/", 1)[-1]
        found.append((f"{last}_files", _unit_pattern(None if root == "." else root, "*"), None))
    return found


def unit_subprojects(guard, project_map: Dict, files: Sequence[str], root: str) -> List[str]:
    """The sub-projects of the reach family (subprojects_summary's roots of language_family(guard.reach_language))
    that lie below root and hold one of files (so none inside another family's sub-project: inference_files leaves
    those files out), the outermost of nested ones, sorted; [] when there are fewer than two (the rule of the design's
    "Layers inside a monorepo", ruled on its measurement on 2026-12-01)"""
    from .languages import language_family
    family = language_family(getattr(guard, "reach_language", None) or guard.language)
    entries = ((project_map.get("subprojects") or {}).get("roots") or {}).get(family) or ()
    held = {path.rsplit("/", depth)[0] for path in files for depth in range(1, path.count("/") + 1)}
    below = sorted({entry["root"] for entry in entries if isinstance(entry, dict) and entry.get("root") in held
                    and (root == "." or entry["root"].startswith(root + "/"))})
    outermost = [sub for sub in below if not any(sub.startswith(other + "/") for other in below)]
    return outermost if len(outermost) >= 2 else []


def _matches_exactly(pattern, members: Sequence[str], files: Sequence[str] = ()) -> bool:
    """Whether the layer check reads pattern (a string or a list) as one glob that matches every one of members and
    no other file of files: both ways"""
    from .checkers.dependency import DependencyChecker
    from .checkers.path_globs import split_patterns
    if len(split_patterns(pattern)) != 1:
        return False
    checker = DependencyChecker([{"name": "unit", "pattern": pattern}])
    inside = set(members)
    return all((checker.layer_of(path) == "unit") == (path in inside) for path in {*members, *files})
