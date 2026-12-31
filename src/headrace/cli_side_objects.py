"""
CLI side objects - git's objects and the index's listing, read for the view of a side of git; nothing is written

The view of a side (cli_side_view) answers from git's own objects. This module is how they are read: Objects, the run's
one reader (a `git cat-file --batch` process for contents and a `git cat-file --batch-check` process for kinds and
sizes, each started at its first question and fed object ids alone, never a path), which keeps what it read by the
object's id, once for every view of the run; tree_entries, the entries of a tree object; index_entries, the whole
index as git lists it; asked_of_git, the one way the view asks git any other question, with the forms of an answer that
is whole (one_name, true_or_false, command, attributes); and the words of the limits a side states of what it holds. Every
question of git, the two processes' too, goes through the one runner of git (git_runs) and within its limits, and
what it does not answer is one sentence (_answered). Nothing here walks a path or decides what a name or a link
means: that is the view's one walk.
"""
import os
import subprocess
from typing import BinaryIO, Callable, Dict, List, Optional, Tuple, TypeVar

from headrace.budgets import limit
from headrace.cli_git import (CANNOT_READ, CANNOT_READ_INDEX, REGULAR_FILE_MODES, CannotRead, git_seconds, git_text,
                              run_git)
from headrace.cli_git_revision import QUIET
from headrace.git_runs import (ANSWER_CUT_SHORT, NOT_EVERY_CONTENT, NOT_EVERY_SIZE, Fed, list_cap, not_given,
                               whole_line, whole_list, whole_name)

T = TypeVar("T")

TREE, SUBMODULE = "040000", "160000"
# The empty tree (SHA-1, SHA-256): an entry of a tree that is no entry of a side (Objects.tree)
EMPTY_TREES = ("4b825dc642cb6eb9a060e54bf8d69288fbee4904",
               "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321")
# What the listing of the index gives for an entry being merged (a stage that is not 0), in the place of its mode
MERGING = "merging"
# Why what a submodule holds is not told on a side
SUBMODULE_ON_THE_WAY = "a submodule on the way"
# A name git holds only spelt otherwise, or beside a twin spelt otherwise (decided from git's tree alone)
SPELT_OTHERWISE = ("git holds it only as {other}, which a checkout on a disk that folds letter case and Unicode forms "
                   "would load in its place")
TWINS = ("git holds {name} beside {other}, which a checkout on a disk that folds letter case and Unicode forms would "
         "take for one")
# A tree on the way larger than this is not read: the side's stated limit (a tree's entries are read whole). The
# number and the words of the limit are a row of the table of limits (budgets.TABLE: the lead's ruling of 2026-12-22)
TREE_CAP = limit("tree objects of a side")
# Why an entry of the index that is being merged (a stage that is not 0) cannot be loaded on the index's side
MERGING_REASON = "an entry being merged"
# What stops the command when git cannot answer which rules judge the change (the rule of IT-3); the reason says itself
# whether git failed, was not started, or gave an answer that is not whole (git_runs.not_given)
CANNOT_COMPARE = "cannot read the rule sets this change is judged by: {reason}"
# What a listing of the index holds, in the words for one that is cut short
INDEX_FILES = "files of the index"


def _answered(question: Callable[[], T], absent: Optional[int] = None) -> Optional[T]:
    """What a question put to git gives; None only for the exit status absent, where the caller names one. CannotRead,
    with the reason in the runner's words, for every other end: git failed, was ended (for the limit of time too, an
    end that has no exit status), or cannot be started, or its answer is not whole: never the failure as it is, and
    never an answer made of nothing"""
    try:
        return question()
    except (subprocess.CalledProcessError, OSError, ValueError) as error:
        if absent is not None and isinstance(error, subprocess.CalledProcessError) and error.returncode == absent:
            return None
        raise CannotRead(CANNOT_COMPARE.format(reason=not_given(error))) from None


def asked_of_git(args: List[str], where, whole: Callable[[bytes], Optional[T]], what: str,
                 absent: Optional[int] = None, given: Optional[bytes] = None) -> Optional[T]:
    """What git answers to args, asked at where (given: what goes to it by standard input), as whole reads it: one of the
    forms below, or its caller's own, which gives None, or raises a ValueError, for an answer that ended with exit status 0
    and is not whole (what: what was asked for, in the words for it). None only for the exit status absent, where the caller names one (a key that is
    not set), and CannotRead for every other end (_answered)"""
    def read(out: bytes) -> T:
        said = whole(out)
        if said is None:
            raise ValueError(ANSWER_CUT_SHORT.format(what=what))
        return said
    return _answered(lambda: read(run_git(QUIET + args, where, given, seconds=git_seconds(), cap=list_cap())), absent)


one_name = whole_name  # the form of an answer that is one name of a directory


def true_or_false(out: bytes) -> Optional[bool]:
    """The form of `config --type=bool --get`: the line true or the line false, and nothing else"""
    return {"true": True, "false": False}.get(whole_line(out) or "")


def command(out: bytes) -> Optional[str]:
    """The form of `config --get` for a command: a value may be empty (the usual way to switch a filter off) or hold a line
    break, so that it ends with a line end is all that is held of it"""
    return git_text(out[:-1]) if out.endswith(b"\n") else None


def attributes(out: bytes, paths: List[str], names: Tuple[str, ...]) -> Optional[Dict[str, Dict[str, str]]]:
    """The form of `check-attr -z` for these paths and these attributes, {path: {attribute: value}}: for each path in turn, and
    each attribute of it, three fields (the path, the attribute, its value), each closed by NUL"""
    fields = git_text(out).split("\0")
    if fields.pop() or list(zip(fields[::3], fields[1::3])) != [(path, name) for path in paths for name in names] or \
            len(fields) % 3:
        return None
    found: Dict[str, Dict[str, str]] = {path: {} for path in paths}
    for path, name, value in zip(fields[::3], fields[1::3], fields[2::3]):
        found[path][name] = value
    return found


def _header(out: BinaryIO) -> Optional[List[bytes]]:
    """The fields of the line git cat-file answers a name with ("<id> <kind> <size>", or "<name> missing"); None for a line
    that did not come whole"""
    line = out.readline()
    return (line.split() or None) if line.endswith(b"\n") else None


def _object(out: BinaryIO, keep: int) -> Optional[Tuple[List[bytes], bytes]]:
    """(the fields of git's line, the first keep bytes of the object) of an answer of `git cat-file --batch`; None for one
    that is not whole. The rest of an object over what is kept is read and dropped, never held"""
    header = _header(out)
    if header is None or len(header) != 3 or not header[2].isdigit():
        return None if header is None else (header, b"")
    size = int(header[2])
    data, left = out.read(min(size, keep)), size - min(size, keep)
    while left > 0:
        chunk = out.read(min(left, 1 << 16))
        if not chunk:
            return None
        left -= len(chunk)
    return (header, data) if out.read(1) == b"\n" else None


class Objects:
    """The run's one reader of git's objects, for every view of a side: a `git cat-file --batch` process for contents
    and a `git cat-file --batch-check` process for kinds and sizes (so an object's size is learnt without its bytes
    crossing the pipe), each started at its first question and fed object ids (and a revision's name for its tree)
    alone, never a path. What is read is kept by the object's id, once for all views of the run: the bytes read of
    a blob (the longest part asked for), an object's kind and size, a tree's entries (parsed once; its bytes are not
    kept beside them), and the names of a tree that are spelt alike (alike: the view fills and reads it). Nothing is
    dropped before the run ends: how much a view may make it read is the view's bound (budgets.TABLE: the cap of one
    tree, the trees a side reads), and a file's own cap is its reader's, who asks a size first. Each question has the
    limit of time of a call of git; after a failure of one of the two, its later questions have the same failure
    (git_runs.Fed). close() ends the processes; used in a `with`, the reader ends them when the block is left, whatever
    left it"""

    def __init__(self, top):
        self.top = top
        self.contents = Fed(top, git_seconds(), QUIET + ["cat-file", "--batch"], NOT_EVERY_CONTENT)
        self.kinds = Fed(top, git_seconds(), QUIET + ["cat-file", "--batch-check"], NOT_EVERY_SIZE)  # kinds and sizes
        self.alike: Dict[str, Dict[str, List[str]]] = {}
        self._kept: Dict[str, Tuple[str, int, bytes]] = {}
        self._told: Dict[str, Tuple[str, int]] = {}
        self._trees: Dict[str, Optional[Dict[str, Tuple[str, str]]]] = {}

    def __enter__(self) -> "Objects":
        return self

    def __exit__(self, *raised) -> None:
        self.close()

    def tree_of(self, revision: str, shown: str) -> str:
        """The object id of a revision's tree; CannotRead when git holds none (the rule of IT-3)"""
        if "\n" in revision:
            raise CannotRead(CANNOT_READ.format(revision=shown, path=""))
        oid, kind, size = self._tell(revision + "^{tree}", shown, "")
        if kind != "tree":
            raise CannotRead(CANNOT_READ.format(revision=shown, path=""))
        self._told[oid] = (kind, size)
        return oid

    def size(self, oid: str, shown: str, path: str, index: bool = False, kind: str = "blob") -> int:
        """The size of an object by git's own word, its bytes not read; CannotRead for an object git does not hold
        and for one of another type than kind"""
        if oid not in self._told:
            _, found, size = self._tell(oid, shown, path, index)
            self._told[oid] = (found, size)
        if self._told[oid][0] != kind:
            raise CannotRead((CANNOT_READ_INDEX if index else CANNOT_READ).format(revision=shown, path=path))
        return self._told[oid][1]

    def read(self, oid: str, keep: int, shown: str, path: str, index: bool = False, kind: str = "blob") -> Tuple[
            str, int, bytes]:
        """(the object's type, its size, its first keep bytes); CannotRead for an object git does not hold, in the
        words of every side's read ("cannot read <revision>:<path>"), and for one of another type than kind (k1b7tree-10:
        git's answer is not taken on trust). The object is asked of git again only for more bytes than are kept"""
        held = self._kept.get(oid)
        if held is None or len(held[2]) < min(keep, held[1]):
            _, found, size, data = self._content(oid, keep, shown, path, index)
            held = self._kept[oid] = (found, size, data)
            self._told[oid] = (found, size)
        if held[0] != kind:
            raise CannotRead((CANNOT_READ_INDEX if index else CANNOT_READ).format(revision=shown, path=path))
        return held[0], held[1], held[2][:keep]

    def over_the_cap(self, oid: str, shown: str, path: str) -> bool:
        """Whether a tree object is over the cap of one tree, by its size alone: such a tree is not read"""
        return self.size(oid, shown, path, kind="tree") > TREE_CAP

    def tree(self, oid: str, shown: str, path: str) -> Optional[Dict[str, Tuple[str, str]]]:
        """{name: (mode, object id)} of a tree object, read and parsed once a run for every view of it; None for a
        tree over the cap, which is not read (its size alone is asked). An entry that is the empty tree is left
        out, whatever mode of a directory it has: a checkout makes no directory of it. CannotRead for an object that is no tree"""
        if oid not in self._trees:
            if self.over_the_cap(oid, shown, path):
                self._trees[oid] = None
            else:
                _, kind, _, data = self._content(oid, TREE_CAP, shown, path)
                try:
                    if kind != "tree":
                        raise ValueError("no tree")
                    entries = tree_entries(data, len(oid) // 2)
                except (ValueError, UnicodeDecodeError):
                    raise CannotRead(CANNOT_READ.format(revision=shown, path=path)) from None
                self._trees[oid] = {name: entry for name, entry in entries.items()
                                    if entry[1] not in EMPTY_TREES or not a_directory(entry[0])}
        return self._trees[oid]

    def _tell(self, name: str, shown: str, path: str, index: bool = False) -> Tuple[str, str, int]:
        """(the object's id, its type, its size) as `git cat-file --batch-check` gives them: no content is sent"""
        header = _answered(lambda: self.kinds.asked(os.fsencode(name), _header))
        try:
            if len(header) != 3:  # "<name> missing" (or ambiguous): git does not hold it
                raise ValueError("no object")
            return git_text(header[0]), git_text(header[1]), int(header[2])
        except ValueError:
            raise CannotRead((CANNOT_READ_INDEX if index else CANNOT_READ).format(revision=shown, path=path)) from None

    def _content(self, name: str, keep: int, shown: str, path: str, index: bool = False) -> Tuple[str, str, int, bytes]:
        header, data = _answered(lambda: self.contents.asked(os.fsencode(name), lambda out: _object(out, keep)))
        if len(header) != 3 or not header[2].isdigit():  # "<name> missing" (or ambiguous): git does not hold it
            raise CannotRead((CANNOT_READ_INDEX if index else CANNOT_READ).format(revision=shown, path=path))
        return header[0].decode("ascii"), header[1].decode("ascii"), int(header[2]), data

    def close(self) -> None:
        """End the two processes, the second also where the wait for the first was cut short (an interrupt, which goes on
        to the caller)"""
        try:
            self.contents.close()
        finally:
            self.kinds.close()


def a_directory(mode: str) -> bool:
    """Whether git takes the mode of an entry of a tree for a directory: by its kind alone, as git masks it, since a tree
    written by hand can hold any number (digits that are no octal number are the mode of no directory)"""
    try:
        return int(mode, 8) & 0o170000 == int(TREE, 8)
    except ValueError:
        return False


def tree_entries(data: bytes, width: int) -> Dict[str, Tuple[str, str]]:
    """{name: (mode, object id)} of a tree object's bytes (width: the bytes of an object id, 20 or 32); ValueError for
    bytes that are no tree (k1b7tree-10: the caller makes it a CannotRead)"""
    entries, at = {}, 0
    while at < len(data):
        space = data.index(b" ", at)
        nul = data.index(b"\0", space)
        mode = data[at:space].decode("ascii")
        if not mode.isdigit() or nul + 1 + width > len(data):
            raise ValueError("a malformed tree")
        entries[git_text(data[space + 1:nul])] = (mode.rjust(6, "0"), data[nul + 1:nul + 1 + width].hex())
        at = nul + 1 + width
    return entries


def regular(mode: str) -> bool:
    """Whether a mode of git's is a regular file's: 100644, 100755, and the legacy group-writable modes (100664) of
    old histories (k1b7tree-10)"""
    return mode in REGULAR_FILE_MODES or (len(mode) == 6 and mode.startswith("100") and mode.isdigit())


def index_entries(top) -> Dict[str, Dict[str, Tuple[str, str]]]:
    """{directory of the repository ("" for the top): {name: (mode, object id)}} of the whole index, as git lists it
    (git ls-files -s -z, no pathspec; honours GIT_INDEX_FILE, so the hook reads the index git hands it): nothing is
    written into the object store. A directory is (TREE, ""); an entry being merged (a stage that is not 0) is
    (MERGING, ""). CannotRead where git fails, and for a line that is no entry: what the index holds is then not
    told, and no entry is passed over in silence"""
    out = asked_of_git(["ls-files", "-s", "-z"], top, lambda listed: whole_list(listed, INDEX_FILES), "the index")
    found: Dict[str, Dict[str, Tuple[str, str]]] = {"": {}}
    for record in out.split(b"\0"):
        if not record:
            continue
        meta, _, name = record.partition(b"\t")
        fields = meta.decode("ascii", "replace").split()
        if not name or len(fields) < 3:
            raise CannotRead(CANNOT_COMPARE.format(reason="git ls-files gave a line that is no entry"))
        directory, _, base = git_text(name).rpartition("/")
        found.setdefault(directory, {})[base] = (MERGING, "") if fields[2] != "0" else (fields[0].rjust(6, "0"),
                                                                                         fields[1])
        while directory:  # every directory on the way is listed in its parent
            parent, _, child = directory.rpartition("/")
            found.setdefault(parent, {}).setdefault(child, (TREE, ""))
            directory = parent
    return found
