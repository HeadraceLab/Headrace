"""
Layer sub-projects - the sub-projects of other language families that layer inference leaves alone

A directory below the project root that holds a build file the multi-language detection reads (the candidate build
files of detected_languages: go.mod, Cargo.toml, pom.xml, composer.json, a .csproj, Package.swift, CMakeLists.txt,
DESCRIPTION and the others, or an Xcode project directory), of a family that is a project language other than the
primary's, is the root of a sub-project of that family. headrace init's layer inference (config_infer.infer_layers)
writes no layer pattern of the primary language for such a root, for a directory that holds one, or for a directory
inside one, and the rules file names these sub-projects in a comment: their layers are added by hand (end-to-end
campaign 1, P-012). A layer directory left out because it holds such a root beside sources of the primary language is
named on a comment line of its own (left_out_layers, LEFT_OUT_COMMENT; final check K1), and so is a layer directory
that is itself such a root and holds sources of the primary language directly (left_out_roots, LEFT_OUT_ROOT_COMMENT;
last T1).
"""
import os
import posixpath
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Sequence, Set, Tuple

from .languages import language_family

# The comment init writes before the inferred layers when the project holds such sub-projects
SUBPROJECTS_COMMENT = "# The inferred layers are those of {primary}; add the layers of these sub-projects by hand: {roots}"
# The comment line init writes for each layer directory of the primary language left out because it holds a sub-project
# beside sources of the primary language
LEFT_OUT_COMMENT = "# {layer}: {directory} left out because it holds {roots}; add its {primary} layer by hand"
# The comment line init writes for each layer directory of the primary language that is itself the root of such a
# sub-project and holds sources of the primary language directly
LEFT_OUT_ROOT_COMMENT = "# {layer}: {directory} left out because it is {roots}; add its {primary} layer by hand"
# The note of Headrace.generate_rules when no layer was inferred because every layer directory found was left out
# (rework RN1 of 2026-11-12; config_infer.NO_LAYERS_INFERRED_NOTE when none was found)
# Why such a directory was left out, held once: the sentences that say it are built from it (this note, and
# config_infer.UNNAMED_AND_LEFT_OUT beside the directories no glob can name)
LEFT_OUT_REASON = "it holds a sub-project of another language or is one"
LEFT_OUT_NO_LAYERS_NOTE = ("no layers were inferred: each layer directory found ({directories}) was left out because "
                           + LEFT_OUT_REASON + ", so the layer dependency check stays off until layers are written in the "
                           "rules file; the layer syntax is in CONFIG.md, section 2 (Layers)")


def left_out_directories(left_out: Sequence[Tuple[str, str, Sequence[Tuple[str, str]]]], shown=str) -> str:
    """The directories of left_out (as left_out_layers and left_out_roots give them), each once, in order, comma-separated,
    each through shown (generate_rules' tool answer quotes them: design K12, line Q), the first five and the rest
    counted, bounded as a whole (visible.bounded_names: the one rule of a sentence that quotes the repository, the
    designer's 22 (c))"""
    from .visible import bounded_names
    return bounded_names(dict.fromkeys(directory for _, directory, _ in left_out), shown)


def _family_of_directory(entries: Sequence[str], families: Dict[str, str]) -> str:
    """The project language whose candidate build files (or Xcode directories) one of entries names, in the
    detection's order; "" for none. families maps each family that counts to the project language that names it"""
    from .detected_languages import _CANDIDATES
    from .build_file_patterns import matches_build_file
    for language, names, directories, _ in _CANDIDATES:
        named = families.get(language_family(language))
        if named and any(matches_build_file(entry, names) or any(entry.endswith(suffix) and entry != suffix
                                                                    for suffix in directories if suffix.startswith("."))
                         for entry in entries):
            return named
    return ""


def _walk_down(top: str) -> Iterator[Tuple[str, List[str], List[str]]]:
    """(directory, the names of its directories, the names of its other entries) of top and every directory below it,
    top-down in the order of os.walk(top): a directory the caller removes from the list is not entered, nor is a
    symbolic link to one, and a directory that cannot be listed is passed over. The walk keeps its own stack (os.walk
    recursed once a level before Python 3.12, so a tree deeper than the recursion limit raised RecursionError: C06-17)
    and lists a directory as the scan's walk does (source_walk._listing)"""
    from .source_walk import _listing
    stack = [top]
    while stack:
        directory = stack.pop()
        try:
            entries = _listing(directory, None)
        except OSError:
            continue
        dirs: List[str] = []
        files: List[str] = []
        own: Set[str] = set()  # the directories that are no symbolic link: the ones entered
        for entry in entries:
            try:
                is_dir = entry.is_dir()
                if is_dir and entry.is_dir(follow_symlinks=False):
                    own.add(entry.name)
            except OSError:
                is_dir = False
            (dirs if is_dir else files).append(entry.name)
        yield directory, dirs, files
        stack.extend(os.path.join(directory, name) for name in reversed(dirs) if name in own)


def other_family_subprojects(project_path, primary: str, languages: Sequence[str], *,
                             gitignore) -> List[Tuple[str, str]]:
    """The sub-projects of the project languages of another family than primary's: (language, project-relative
    root), in the order of languages and then of the paths, the outermost of nested ones only; the walk follows the scan's skip rules and the
    .gitignore index gitignore (None: the hard-coded rules only)"""
    from .scanner import should_skip_dir
    from .source_walk import begin_gitignore_listing, enter_directory
    own = language_family(primary)
    families = {language_family(language): language for language in reversed(tuple(languages))
                if language_family(language) != own}
    if not families:
        return []
    found: List[Tuple[str, str]] = []
    root_path = str(project_path)
    listing = begin_gitignore_listing(gitignore)
    for root, dirs, files in _walk_down(root_path):
        rel = Path(os.path.relpath(root, root_path)).as_posix()
        rel = "" if rel == "." else rel
        if gitignore is not None:
            enter_directory(gitignore, listing, rel)
        dirs[:] = sorted(d for d in dirs if not should_skip_dir(root, d, root=root_path, gitignore=gitignore))
        language = _family_of_directory(files + dirs, families) if rel else ""
        if language:
            found.append((language, rel))
            dirs[:] = []
    order = {language: index for index, language in enumerate(languages)}
    return sorted(found, key=lambda item: (order[item[0]], item[1]))


def outside_subprojects(found: Dict[str, List[str]], roots: Sequence[str], *, holders: bool = False
                        ) -> Dict[str, List[str]]:
    """The layer patterns of found (layer -> [<directory>/**]) whose directory neither is nor holds nor lies inside
    one of roots (with holders, the patterns whose directory holds one are kept as well); a layer left without patterns
    is dropped"""
    if not roots:
        return found

    def kept(pattern: str) -> bool:
        directory = pattern[:-3]
        return not any(directory == root or (not holders and root.startswith(directory + "/"))
                       or directory.startswith(root + "/") for root in roots)

    return {layer: patterns for layer, all_patterns in found.items()
            if (patterns := [pattern for pattern in all_patterns if kept(pattern)])}


def left_out_layers(candidates: Dict[str, List[str]], subprojects: Sequence[Tuple[str, str]],
                    sources: Sequence[str]) -> List[Tuple[str, str, List[Tuple[str, str]]]]:
    """The layer directories that outside_subprojects leaves out because each holds the root of one or more of
    subprojects ((language, root)) while it also holds, outside every sub-project, one of sources (the project-relative
    paths of the primary language's source files): (layer, directory, the sub-projects it holds), sorted by directory.
    candidates are the patterns the inference keeps when only the roots and the directories inside them are left out
    (layer -> [<directory>/**])"""
    roots = [root for _, root in subprojects]
    left: List[Tuple[str, str, List[Tuple[str, str]]]] = []
    for layer, patterns in candidates.items():
        for directory in (pattern[:-3] for pattern in patterns):
            held = [(language, root) for language, root in subprojects if root.startswith(directory + "/")]
            if held and any(path.startswith(directory + "/") and not any(path.startswith(root + "/") for root in roots)
                            for path in sources):
                left.append((layer, directory, held))
    return sorted(left, key=lambda item: item[1])


def left_out_roots(candidates: Dict[str, List[str]], subprojects: Sequence[Tuple[str, str]],
                   sources: Sequence[str]) -> List[Tuple[str, str, List[Tuple[str, str]]]]:
    """The layer directories that are themselves the root of one of subprojects ((language, root)) while they hold
    one of sources (the project-relative paths of the primary language's source files) directly: (layer, directory,
    [(language, root)]), in the order of candidates, the patterns the inference keeps when no sub-project is left
    out (layer -> [<directory>/**])"""
    directly = {posixpath.dirname(path) for path in sources}
    return [(layer, directory, [(language, root)]) for layer, patterns in candidates.items()
            for directory in (pattern[:-3] for pattern in patterns) if directory in directly
            for language, root in subprojects if root == directory]


def subprojects_comment(comment: Callable[..., str], primary: str, subprojects: Sequence[Tuple[str, str]],
                        left_out: Sequence[Tuple[str, str, Sequence[Tuple[str, str]]]] = ()) -> str:
    """The comment lines of the rules file that name the sub-projects and then each layer directory left out because
    it holds one or is one's root (left_out, as left_out_layers and left_out_roots give them; LEFT_OUT_ROOT_COMMENT for
    a directory that is the root it names), each written by comment (cli_init.rules_comment, which shows the names
    safely: rework R2-1 of 2026-11-13) ("" for no sub-project)"""
    if not subprojects:
        return ""
    named = lambda pairs: ", ".join(f"{language} {root}" for language, root in pairs)  # noqa: E731
    return "".join([comment(SUBPROJECTS_COMMENT, primary=primary, roots=named(subprojects))]
                   + [comment(LEFT_OUT_ROOT_COMMENT if [root for _, root in held] == [directory] else LEFT_OUT_COMMENT,
                              layer=layer, directory=directory, roots=named(held), primary=primary)
                      for layer, directory, held in left_out])
