"""
Scan links - what the scan's walk did not enter, as the scan results and the checks read it: the directories it could
not read and the symbolic links it did not enter (queue row AZ14-2), in the scope of the rules file

The walk records both (source_walk.walk_source_files: unreadable, links); every reader takes them from here, so that
the scan's warnings, the counts of a check and its named links say the same links with the same words
(source_links.links_line), in one order (by path). The scan results carry them as the listing they were built over
gave them, and the freshness check of the results compares that with the last listing (scanning.project_map), so a
tool of a long-lived session never says what the walk did not enter from an older listing than another tool.
"""
from typing import List

from .checkers.path_globs import directory_in_scope
from .source_links import LinkNotEntered, link_counted, links_line, links_under, switched_off_lines
from .visible import count_noun, first_named, noun_for


def unreadable_dirs_warning(directories: List[str]) -> List[str]:
    """The scan warning of the directories that could not be read, the first five named (claim wo-27,
    visible.first_named), for the results built on the scan, while the walk reports them on stderr: [] when there are
    none"""
    if not directories:
        return []
    return [f"{count_noun(len(directories), 'directory')} cannot be read; the files in "
            f"{noun_for(len(directories), 'it', 'them')} were not scanned: {first_named(directories)}"]


def scanned_links(scanner, base: str = ".", walked=None) -> List[LinkNotEntered]:
    """The links the last listing of scanner (a ProjectScanner), or the listing whose record walked is (a
    source_links.WalkedLinks: a scan snapshot's, Headrace._walked_links), did not enter and counts
    (source_links.link_counted: unless the scan enters the target, which asks the walk's record of the directories it
    entered and the scope), under the project-relative directory base, without those outside the scope of the rules
    file (what the scope leaves out is not looked at), in the order of their paths"""
    walked, scope = scanner.walked_links if walked is None else walked, scanner.scope

    def enters(rel: str) -> bool:
        return rel in walked.entered and (not rel or directory_in_scope(scope, rel))

    return sorted(link for link in links_under(walked.found, base)
                  if directory_in_scope(scope, link.path) and link_counted(link, enters))


def switched_off_directories(scanner, base: str = ".", walked=None) -> list:
    """The reasons (source_walk.skip_reason, result_notes.Cut) of the directories the last listing of scanner, or the
    listing whose record walked is, did not enter because a file switched them off, at or under the project-relative
    directory base, without those outside the scope of the rules file, in the order of their paths (design K5, line
    L1: every directory a FILE switches off is named, with that file)"""
    walked, scope = scanner.walked_links if walked is None else walked, scanner.scope
    prefix = base.rstrip("/") + "/"
    return sorted((reason for reason in walked.switched_off
                   if (base in (".", "") or reason.covers == base or reason.covers.startswith(prefix))
                   and directory_in_scope(scope, reason.covers)), key=lambda reason: reason.covers)


def walk_warnings(scanner) -> List[str]:
    """The scan's warnings of what its walk did not enter: the unreadable directories, then the line that names the
    links it did not enter, then the lines that name the directories a file switched off (source_links.
    switched_off_lines) (beside the warning of an empty project, which comes before these)"""
    line = links_line(scanned_links(scanner))
    return (unreadable_dirs_warning(scanner.unreadable_dirs) + ([line] if line else [])
            + switched_off_lines(switched_off_directories(scanner)))
