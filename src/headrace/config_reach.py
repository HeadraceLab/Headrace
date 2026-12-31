"""
Config reach - the reach of the shared rules file: the language whose family the shared keys of reach primary follow
(the designer's answer of 2026-11-28, item 7), read as init reads the project's families (Q11/Q12)

Moved out of config_infer_families (which re-exports every name), so that RuleUI's fallback without a rules file can
follow the reach without an import cycle (config_infer_families -> rule_ui -> config_infer_families; the lead's
ruling on designer10-fallback of 2026-11-29). No behaviour changes with the move.
"""

from typing import Dict, Optional, Tuple

from .languages import language_family


def tree_families(project_path, languages: Tuple[str, ...], gitignore) -> Dict[str, str]:
    """The families with a source file in the detection's view of the project, as init reads it (the lead's rulings H1,
    L2 and P1 on the reviews of Q11/Q12), each with the language of its first file: the whole tree with the .gitignore
    index (_tree_index), every source suffix, each path in the language of languages (the detected project
    languages); neither a language key, nor a scope, nor scan.gitignore takes part (R3-19). The reach of the shared
    file reads it the same way (reach_language)"""
    from .config_family import families_read
    from .languages import EXTENSION_MAP
    from .checkers.base import language_for_path
    from .source_walk import walk_source_files
    paths = walk_source_files(project_path, sorted({suffix for suffixes in EXTENSION_MAP.values()
                                                          for suffix in suffixes}), gitignore=gitignore)
    # No C++ roots: they decide only whether a .h is cpp, and .h is cpp's alone, so they never decide whether a family
    # has a file here (the second review's N1)
    return families_read(paths, lambda path: language_for_path(path, languages, ()))


def reach_language(project_path, languages: Tuple[str, ...], gitignore, counts: Optional[Dict[str, int]] = None) -> str:
    """The language whose family the reach of the shared rules file follows (the designer's answer of 2026-11-28, item
    7 (ii)): the shared keys of reach primary (the naming styles; test_presence.patterns with Python and JS/TS) reach
    the primary's family; since Q12 a primary whose family has no file is no family, so where exactly one other family
    of languages (primary first) is left and has files, that family's language; otherwise the primary (it has files;
    no other family is left, the fallback to Python among them, answer 7 (i); or several are, as before). Read as init
    reads Q12 (tree_families; gitignore: the scan's index, None for a fresh one), so that the check, rules check and
    init agree; counts: the detection walk's files per family, which spare the walk when the primary's family has one"""
    from .gitignore import GitignoreIndex
    family = language_family(languages[0])
    others = {language_family(name): name for name in reversed(languages[1:]) if language_family(name) != family}
    if len(others) != 1 or (counts or {}).get(family, 0):
        return languages[0]
    found = tree_families(project_path, languages, gitignore if gitignore is not None else GitignoreIndex(project_path))
    (other, language), = others.items()
    return language if family not in found and other in found else languages[0]


def scanning_reach(scanning) -> str:
    """reach_language of a ProjectScanning: its languages, its .gitignore index and its detection's counts; a primary
    the project names (the language key, an argument, HEADRACE_LANGUAGE) is its own word and keeps the reach, as on main
    (the lead's ruling on question 1 of the q7 stream)"""
    detected = scanning.detected
    if detected is None:
        return scanning.language
    return reach_by_files(scanning) or _reach_without_the_key(scanning)


def _reach_without_the_key(scanning) -> str:
    """reach_language over the languages without those scan.detect_by_files added (the lead's ruling H1: a family the
    key adds never takes part in the reach)"""
    detected = scanning.detected
    languages = tuple(name for name in scanning.languages if name not in detected.by_files)
    return reach_language(scanning.project_path, languages, scanning.gitignore, detected.file_counts)


def reach_by_files(scanning) -> Optional[str]:
    """With scan.detect_by_files true, the language the files give the reach of the shared rules where the reach
    without the key falls on a family with no source file (the lead's ruling H1): the project language whose family
    has the most evidence files (the first in the project's order at a tie); None otherwise"""
    detected = scanning.detected
    if detected is None or not detected.evidence:
        return None
    reach = _reach_without_the_key(scanning)
    family, evidence = language_family(reach), detected.evidence
    if detected.file_counts.get(family, 0) or family in tree_families(
            scanning.project_path, scanning.languages, scanning.gitignore if scanning.gitignore is not None else
            _fresh_index(scanning.project_path)):
        return None
    best = max((name for name in scanning.languages if evidence.get(language_family(name), 0)),
               key=lambda name: evidence[language_family(name)], default=None)
    return best


def _fresh_index(project_path):
    from .gitignore import GitignoreIndex
    return GitignoreIndex(project_path)
