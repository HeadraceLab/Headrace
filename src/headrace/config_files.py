"""
Config files - the set of rules files a configuration reads: the shared file and the family files beside it (step D2
of rules per language, ruling F1; design 0.3, section 4; CONFIG section "Rules per language")

rules_files is the one function that finds them. The shared file is the explicitly specified one when it exists, else
the project's .headrace/rules.yaml when it exists, else none. The family files are the files rules.<family>.yaml
(languages.FAMILY_NAMES) in the directory of the shared file in use, or in the project's .headrace/ when no shared file
is in use. A file rules.<x>.yaml there whose x is a language name that is not its family's is reserved, any other x
unknown; neither is a family file, both are kept so that they can be reported.
"""

import errno
import os
from typing import Dict, NamedTuple, Optional

from .file_view import FAMILY_FILE, family_name
from .visible import noun_for
from .languages import FAMILY_NAMES, RESERVED_FAMILY_NAMES


def family_path(family: str, beside: str = ".headrace") -> str:
    """The path of family's file beside the shared rules file in the directory beside (".headrace", where init writes it;
    "" for the name alone, as a message beside the shared file names it): the one spelling of FAMILY_FILE's path"""
    return f"{beside}/{FAMILY_FILE.format(family)}" if beside else FAMILY_FILE.format(family)


class RulesFiles(NamedTuple):
    """The rules files of a configuration: the shared file (None: none in use), the directory the family files are
    looked for in, and the files rules.<x>.yaml found there by x: family files (by family, in the order of the
    families), reserved names and unknown names (by name, sorted); the paths are joined to the directory as given;
    unlisted: why the directory cannot be listed (whether a family file is there cannot be told: the state "cannot be
    loaded" of every family file it may hold, the lead's ruling 2 of 2026-12-01), None when it was listed or is not there;
    given: the absolute path of the rules file a person named at launch for this configuration (--config,
    HEADRACE_CONFIG, the API's config_path) when it is the shared file in use, None when none was named: the one record
    every reader of a rules file asks (repository_files.read_rules_file, by the identity of the directory entry, not
    the text of the path: the lead's ruling 1 of w79) whether the file it reads is the named one,
    which is followed wherever its link leads (the designer's answer 3), for this configuration only (the lead's ruling
    3 of w74); and, as given is not None (ConfigManager.rules_named_at_launch), the origin of a path: the shared file
    named at launch and the files beside it are paths of the user's, not Headrace's own fixed names at their default
    place (.headrace/), decided here, where it is known, and asked wherever a path is written (the designer's answer 5
    of 2026-12-18: "a quote marks a word that did not come from Headrace itself ... while Headrace's own fixed names
    ... stand bare")"""
    shared: Optional[str]
    directory: str
    family: Dict[str, str]
    reserved: Dict[str, str]
    unknown: Dict[str, str]
    unlisted: Optional[str] = None
    given: Optional[str] = None


def named_at_launch(config_path) -> bool:
    """Whether a rules file named at launch is the one in use (shared_file_path takes it)"""
    from .config_loaded_files import present
    return bool(config_path) and present(config_path)


def shared_file_path(config_path, project_path) -> Optional[str]:
    """The shared rules file a configuration reads now: the explicitly specified one when it exists, else the project's
    .headrace/rules.yaml when it exists, else None. A .headrace/rules.yaml that is a symbolic link leading nowhere (to
    itself, a loop, a file that does not exist) is in use as well, so that it answers as a rules file that cannot be
    read rather than as none (a mistake in a gate setting never loosens the gate without a word); so is a specified
    file that is a symbolic link, also one that leads nowhere or loops (the designer's answer 1.3), while a specified
    file that does not exist and is no link is not there"""
    from .config_loaded_files import present  # the one function that says whether a loaded file is there
    if named_at_launch(config_path):
        return str(config_path)
    default_config = os.path.join(project_path, ".headrace", "rules.yaml")
    return default_config if present(default_config) else None


def link_loops(path) -> bool:
    """Whether looking up path fails on a loop of symbolic links (a link to itself, or a loop of two): such a path is
    there, and cannot be read, rather than missing"""
    try:
        os.stat(path)
    except OSError as e:
        return e.errno == errno.ELOOP
    return False


def unloaded_reason(message: str, path: str, *reason: str) -> str:
    """The reason in words of a warning of _load_yaml about the rules file at path: the parse reason when it is given,
    the words in the parentheses after the path (a read failure), or the words of a top level that is not a mapping"""
    if reason:
        return " ".join(str(reason[0]).split())  # on one line, as rules check gives it
    tail = message.split(str(path), 1)[-1].strip()
    if tail.startswith("(") and tail.endswith(")"):
        return " ".join(tail[1:-1].split())
    return "top level should be a mapping"


def rules_files(config_path, project_path) -> RulesFiles:
    """The set of rules files in use (see the module docstring)"""
    shared = shared_file_path(config_path, project_path)
    directory = os.path.dirname(shared) if shared is not None else os.path.join(project_path, ".headrace")
    found: Dict[str, str] = {}
    from .config_loaded_files import family_listing, listing_held  # a session's held names (mcp_retry)
    from .unsearchable import CANNOT_TELL, PRESENT, listing  # the one answer of a listing (the second look's L1)
    told = listing(directory, project_path)
    names = sorted(family_listing(directory, list(told.names), listed=told.answer == PRESENT))
    unlisted = told.reason if told.answer == CANNOT_TELL and not listing_held(directory) else None
    for name in names:
        x = family_name(name)
        path = os.path.join(directory, name)
        if x is not None and not (shared is not None and _same_file(path, shared)):
            found[x] = path
    return RulesFiles(shared, directory, {family: found[family] for family in FAMILY_NAMES if family in found},
                      {x: path for x, path in found.items() if x in RESERVED_FAMILY_NAMES},
                      {x: path for x, path in found.items() if x not in FAMILY_NAMES and x not in RESERVED_FAMILY_NAMES},
                      unlisted, os.path.abspath(os.fspath(config_path)) if named_at_launch(config_path) else None)


def _same_file(one: str, other: str) -> bool:
    from .project_place import same_file
    try:
        return same_file(one, other)
    except (OSError, ValueError):
        return os.path.abspath(one) == os.path.abspath(other)


def path_in_project(project_path, path) -> Optional[str]:
    """A rules file path as a project-relative POSIX path (for example ".headrace/rules.yaml") when it lies inside the
    project, also after resolving symlinks; None when it lies outside the project or cannot be resolved"""
    from pathlib import Path
    from .utils import PathOutsideProject, to_project_relpath
    # A relative path given with --config was opened relative to the current directory
    path = os.path.abspath(path)
    root = os.path.abspath(project_path)
    try:
        if os.path.commonpath([root, path]) == root:
            return Path(os.path.relpath(path, root)).as_posix()
        return to_project_relpath(project_path, path)
    except (PathOutsideProject, ValueError, OSError):
        return None


def shown_as_given(path, root) -> str:
    """A path as rules check shows it, and a note of a result (config_not_read): project-relative (POSIX) inside the
    project, otherwise as given; a relative path is read against the project, so that the current directory is never
    asked (it may be gone: IT-1)"""
    inside = relative_as_given(path, root)
    return inside if inside is not None else str(path)


def relative_as_given(path, root) -> Optional[str]:
    """path's project-relative (POSIX) path when, read against root as given (no link resolved), it lies in the
    project; None otherwise (shown_as_given; config_not_read.shared_shown)"""
    from pathlib import Path
    try:
        return Path(os.path.abspath(os.path.join(root, path))).relative_to(os.path.abspath(root)).as_posix()
    except ValueError:
        return None


def shown_path(project_path, path) -> str:
    """A rules file as the program prints paths: project-relative inside the project, otherwise as given"""
    inside = path_in_project(project_path, path)
    return inside if inside is not None else str(path)


def family_files_note(read_family, found: RulesFiles, shared: Optional[str], enforcement: bool, project_path,
                      reread: bool = False) -> Optional[str]:
    """The sentence that names the rules files that changed after a configuration read them when a family file is
    among them (None otherwise: the sentences of config_enforcement apply): read_family holds what was read of each
    family file in use ({family: ReadRules}), found the files now; a family file that appears or disappears counts as
    a change. shared names the shared file when it changed, enforcement whether the enforcement file did; reread gives
    the form of a worktree's guard built again (the brief of step D2, the list's line on the note)"""
    families = [family for family in FAMILY_NAMES if family in read_family or family in found.family]
    changed = [found.family.get(family) or read_family[family].stamp.path for family in families
               if (read_family[family].changed(found.family.get(family)) if family in read_family
                   else family in found.family)]
    if not changed:
        return None
    files = [shown_path(project_path, path) for path in ([shared] if shared else []) + changed]
    listed = files[0] if len(files) == 1 else f"{', '.join(files[:-1])} and {files[-1]}"
    subject = f"The {noun_for(max(len(files), 1), 'rules file', 'rules files')} {listed}"  # none named: the singular, as before
    subject += " and the enforcement file (.headrace/enforcement.json)" if enforcement else ""
    several = len(files) + enforcement > 1
    if reread:
        return (f"{subject} of this worktree changed during the session, and {'their' if several else 'its'} new "
                "content is applied to this worktree.")
    return (f"{subject} changed after this session read {'them' if several else 'it'}; the session applies the rules "
            f"as read at its start, and a restart of the MCP server applies the {'files' if several else 'file'}.")


# What rules check and the instructions say of the built-in defaults when family files are found and no shared rules
# file is read (the designer's Part B 2: the family files' rules lie over the defaults)
DEFAULTS_UNDER_FAMILY_FILES = "the built-in defaults apply wherever the family files set nothing"


def family_files_words(manager) -> Optional[str]:
    """"family files: go, js = JavaScript + TypeScript", the family files found in the order of the registry; None
    without family files"""
    from .languages import family_label
    found = manager.family_files.found.family if manager is not None else {}
    return f"family files: {', '.join(map(family_label, found))}" if found else None


def no_shared_file_words(manager) -> Optional[str]:
    """What rules check and the instructions say in place of "no rules file" when family files are found and no shared
    file (R3-11): "no shared rules file; family files: go, js = JavaScript + TypeScript"; None without family files
    (main's text)"""
    found = family_files_words(manager)
    return f"no shared rules file; {found}" if found else None
