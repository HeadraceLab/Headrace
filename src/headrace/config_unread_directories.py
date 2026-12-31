"""
Config unread directories - the hidden directories at the project root, other than the one the rules are read from,
that hold a file that looks like this tool's rules (the designer's reply of 2026-12-09, section 4, "A rules directory
that nobody reads": "The check is generic"), found once per load of the rules and said by the road of the facts not
read (config_not_read.unread_directory): a note of every result and a warning of rules check, in his sentence
(SENTENCE).

"Looks like" is decided from the table of keys (config_keys), never from a name: a rules.yaml whose top-level keys
include at least two keys the table knows; an enforcement.json that is a JSON object holding at least two keys the
enforcement table knows, counted at its top level and directly under a top-level key the table knows whose value is a
mapping (the lead's rulings of 2026-12-10). The directories looked at are the entries of the root whose name begins
with "." and that are directories (a symbolic link is not followed), other than .git, the tool's own directory and the
directory of the rules file in use; a file that is a link, too large, unreadable, not UTF-8, not parsed or not a
mapping does not look like rules and gives nothing. A directory's name is data found on disk: the code knows none.
"""

import os
from typing import Dict, List, Optional, Tuple

from .config_keys import ENFORCEMENT_FILE, RULES_FILE, children

# The designer's sentence, word for word (str.format with directory, file and reads)
SENTENCE = ("{directory}/{file} looks like rules for this tool, but the directory it reads is {reads}: nothing in "
            "{directory} was read")
# <directory it reads> for a rules file outside the project: no path of this machine in a note (the lead's answer 3 of
# 2026-12-10, by the rule on main for a rules file outside the project, config_not_read.OUTSIDE_SHARED)
OUTSIDE = "the directory of the rules file"
# Git's own directory, which is never looked at
GIT_DIRECTORY = ".git"


def say_unread_directories(manager) -> None:
    """Each hidden directory of manager's project that holds rules nobody reads, said by the road of the facts not
    read (config_not_read.unread_directory), each sentence's found file kept beside it on the manager (unread_files):
    rules check names that file by the sentence itself, never by reading the text back, so no character of a name
    found on disk can change what it recognises. Called once per load of the rules, after the rules files in use are
    found (manager._files)"""
    from .config_not_read import unread_directory
    for sentence, file in unread_directory_sentences(manager.project_path, manager._files.shared):
        manager.__dict__.setdefault("unread_files", {})[sentence] = file
        unread_directory(manager, sentence, file)


def unread_files(manager) -> Dict[str, str]:
    """{sentence: the file found (<directory>/<file>)} of manager's load ({} without one): rules check's warning names
    the file of a captured message that is one of these sentences, word for word"""
    return dict(getattr(manager, "unread_files", None) or {})


def unread_directory_sentences(project_path, shared: Optional[str]) -> List[Tuple[str, str]]:
    """(SENTENCE, the file found) for each hidden directory at project_path that holds a file that looks like rules,
    one per directory, sorted by name; shared: the rules file in use (None: none, and the tool's own directory is the
    one read)"""
    from .safe_io import GUARD_DIR
    from .unsearchable import PRESENT, listing
    told = listing(project_path, project_path)  # the one listing of the root; one it cannot list gives nothing
    if told.answer != PRESENT:
        return []
    root = str(project_path)
    own = os.path.join(root, GUARD_DIR)
    read = os.path.dirname(shared) if shared is not None else own
    sentences = []
    for name in sorted(told.names):
        if not name.startswith(".") or name in (os.curdir, os.pardir, GIT_DIRECTORY, GUARD_DIR):
            continue
        file = _rules_file_in(root, name)
        if file is None or _one_of(os.path.join(root, name), (own, read, os.path.join(root, GIT_DIRECTORY))):
            continue
        sentences.append((SENTENCE.format(directory=name, file=file, reads=_reads(read, root)), f"{name}/{file}"))
    return sentences


def _rules_file_in(root: str, name: str) -> Optional[str]:
    """The name of the file of the directory name that looks like rules: rules.yaml when it does, else
    enforcement.json when it does, else None"""
    for file, as_json in ((RULES_FILE, False), (ENFORCEMENT_FILE, True)):
        if _looks_like(_read(root, f"{name}/{file}", as_json), file, below=as_json):
            return file
    return None


def _looks_like(data, file: str, below: bool) -> bool:
    """Whether data holds at least two keys the table knows for file (_known_count): the designer's "at least two keys
    the table knows", and the lead's answer 1 of 2026-12-10 for an enforcement.json (below)"""
    return _known_count(data, file, below) >= 2


def _known_count(data, file: str, below: bool) -> int:
    """How many keys of data the table knows for file (config_keys.children) at the top level, and with below also
    directly under a known top-level key whose value is a mapping; 0 for no mapping"""
    if not isinstance(data, dict):
        return 0
    known = children("", file)
    count = 0
    for key, value in data.items():
        if key in known:
            count += 1
            if below and isinstance(value, dict):
                count += sum(1 for child in value if child in children(key, file))
    return count


def _read(root: str, path: str, as_json: bool):
    """The mapping the file at path (relative to root) holds, read without following a symbolic link and with the
    limit of a rules file (the one reader of repository files, as safe_io.read_small_file_within read it), parsed as a loaded file is (config_loaded_files); None when
    it cannot be read, decoded, parsed or is not a mapping"""
    from .config_loaded_files import parsed_configuration
    from .repository_files import FILE_KINDS, read_repository_file
    try:
        text = read_repository_file(root, path, FILE_KINDS["rules_like"]).raise_for_refusal().decode("utf-8-sig")
    except (OSError, ValueError):  # not there, a link, too large, unreadable, not UTF-8: it does not look like rules
        return None
    return parsed_configuration(text, as_json)[0]


def _one_of(directory: str, others) -> bool:
    """Whether directory is one of others (the same directory, by the file system: a name that differs in case only
    on a file system that ignores case is the same)"""
    from .config_files import _same_file
    return any(_same_file(directory, other) for other in others)


def _reads(read: str, root: str) -> str:
    """<directory it reads>: its project-relative path (POSIX), "." for the root; OUTSIDE outside the project"""
    from .config_files import relative_as_given
    inside = relative_as_given(read, root)
    return inside if inside is not None else OUTSIDE
