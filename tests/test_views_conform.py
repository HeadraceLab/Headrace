"""The conformance of the two views (design K1 line B, shape V, section 4.2; the designer's condition 2 of 2026-12-22:
"The checkout comparison table is green on every system of the matrix, including a case-folding system (macOS) and a
non-folding one (Linux)").

A view answers four questions about a path: what is at it (look), what a directory lists (names), where it really
lies (real), and its bytes (content). The working tree's view answers from the disk; the view of a side of git (a
revision, or the index) answers from git's objects and writes nothing. This file is the measure of the second. For
each layout a scratch repository is made at a place and the revision committed; the working tree is then put into
another state, twice (the same shape with other bytes and every link re-pointed; then every entry of the top turned
into another kind), and the view of the revision and of an index holding the same tree are asked in each; then the
place is emptied, git itself checks the revision out there (git checkout --force), and the disk is asked the same.
One answer is required to every question, for every entry of the layout, every entry with one more name after it,
the forms with `.`, `..` and a closing separator, and every link's chain; and one answer to which paths are one file
and one entry.

The disk is asked through Disk below: the four questions over os.stat, os.lstat, os.scandir, os.path.realpath and
os.open, as the design's section 2.4 lists them. Line L1 replaces it by the product's own disk view.

A row that exists on one road only (a limit the side states, a layout no checkout can hold, a system this machine is
not) is asserted as the design states it, never skipped; what the two roads answer there is printed, so a run with
`-rA` holds both answers in its log.
"""
import errno
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
from typing import Dict, List, NamedTuple, Tuple

import pytest

from headrace import budgets, cli_side_objects, cli_side_view, file_view, host
from headrace.cli_git import CannotRead
from headrace.cli_side_objects import (MERGING_REASON, SPELT_OTHERWISE, SUBMODULE_ON_THE_WAY, TREE_CAP, TWINS,
                                       Objects, index_entries)
from headrace.cli_side_view import SideView
from headrace.file_view import (DIRECTORY, EVERY_NAME, FAMILY_FILE_NAMES, FILE, LINK, OTHER, Listing, Look, Untold,
                                same_bytes)
from rule_set_repos import repo_maker

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links, and a real checkout that holds them "
                                "(POSIX); the rows of Windows are asserted on every other system by its constants")

MB = 1 << 20
RULES = b"layers: []\n"


@pytest.fixture
def make_repo(tmp_path, monkeypatch):
    return repo_maker(tmp_path, monkeypatch)


# ------------------------------------------------------------------------------------------- the disk, road 1

class Disk:
    """The disk asked the four questions, each by the calls the design's section 2.4 lists for it"""
    name = "the working tree"

    def look(self, path, follow, hint=None):
        try:
            status = os.stat(path) if follow else os.lstat(path)
        except (OSError, ValueError) as error:
            return Look(None, None, 0, (), error)
        mode = status.st_mode
        kind = DIRECTORY if stat.S_ISDIR(mode) else FILE if stat.S_ISREG(mode) else LINK if stat.S_ISLNK(mode) else OTHER
        return Look(kind, (status.st_dev, status.st_ino) if status.st_ino else None, status.st_size,
                    (status.st_ino, status.st_size, status.st_mtime_ns, status.st_ctime_ns), None)

    def names(self, directory, keep):
        try:
            with os.scandir(directory) as entries:
                return Listing(tuple(entry.name for entry in entries if keep.takes(entry.name)), None)
        except (OSError, ValueError) as error:
            return Listing((), error)

    def real(self, path):
        return os.path.realpath(path)

    def content(self, path, limit, nofollow, looked=None, judged=None):
        flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOCTTY", 0)
        fd = os.open(path, flags | (getattr(os, "O_NOFOLLOW", 0) if nofollow else 0))
        try:
            os.fstat(fd)
            chunks, size = [], 0
            while limit is None or size < limit:
                chunk = os.read(fd, 65536 if limit is None else min(65536, limit - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
        finally:
            os.close(fd)
        return b"".join(chunks)


# ---------------------------------------------------------------------------- the scratch repository, by git

class To(NamedTuple):
    """A symbolic link of a layout: its text as git stores it"""
    text: object


class Run(NamedTuple):
    """A file of a layout that may be run (mode 100755)"""
    data: bytes


SUBMODULE = "a submodule"


def _git(repo, *args, stdin=None, check=True):
    done = subprocess.run(["git", "-C", os.fspath(repo), *args], input=stdin, capture_output=True)
    assert not (check and done.returncode), f"git {args}: {done.stderr.decode(errors='replace')}"
    return done


def _bytes(text) -> bytes:
    return text if isinstance(text, bytes) else os.fsencode(text)


def _stage(repo, tree) -> None:
    """The layout put into the index by git's own commands, so that it holds exactly these names and texts whatever
    this disk could hold"""
    blobs, records = {}, []
    for path, entry in tree.items():
        if entry == SUBMODULE:
            mode, name = b"160000", b"1" * 40
        else:
            mode = b"120000" if isinstance(entry, To) else b"100755" if isinstance(entry, Run) else b"100644"
            data = _bytes(entry[0]) if isinstance(entry, (To, Run)) else entry
            if data not in blobs:
                blobs[data] = _git(repo, "hash-object", "-w", "--stdin", stdin=data).stdout.strip()
            name = blobs[data]
        records.append(mode + b" " + name + b"\t" + _bytes(path) + b"\0")
    _git(repo, "update-index", "-z", "--index-info", stdin=b"".join(records))


def _commit(repo, tree, message="the revision") -> str:
    _stage(repo, tree)
    _git(repo, "commit", "-qm", message)
    return _git(repo, "rev-parse", "HEAD").stdout.decode().strip()


def _empty(repo) -> None:
    """Everything of the place but the git directory, removed"""
    for name in os.listdir(os.fsencode(repo)):
        full = os.path.join(os.fsencode(repo), name)
        if name == b".git":
            continue
        if os.path.isdir(full) and not os.path.islink(full):
            shutil.rmtree(full)
        else:
            os.unlink(full)


def _same_shape(repo, tree) -> None:
    """Another state of the working tree: every file other bytes, every link re-pointed, a file no revision holds"""
    for path, entry in tree.items():
        full = os.path.join(os.fsencode(repo), _bytes(path))
        try:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            if isinstance(entry, To):
                os.symlink(b"../the-working-trees-own-target", full)
            elif entry == SUBMODULE:
                os.makedirs(os.path.join(full, b"filled"), exist_ok=True)
            else:
                with open(full, "wb") as out:
                    out.write(b"the working tree's own bytes\n")
        except OSError:
            pass  # a name or a kind this disk cannot hold beside the others
    with open(os.path.join(repo, "held-by-no-revision"), "wb") as out:
        out.write(b"untracked\n")


def _other_kinds(repo, tree) -> None:
    """Another state again: every entry of the top is of another kind (a directory where the revision holds a file
    or a link, a file where it holds a directory)"""
    for name in sorted({_bytes(path).split(b"/")[0] for path in tree}):
        full = os.path.join(os.fsencode(repo), name)
        try:
            if any(_bytes(path) == name for path in tree):
                os.makedirs(os.path.join(full, b"a-directory-here"), exist_ok=True)
            else:
                with open(full, "wb") as out:
                    out.write(b"a file here\n")
        except OSError:
            pass


def _checkout(repo, revision, may_fail=False) -> str:
    """git's own checkout of the revision into the emptied place; git's errors where it could not write an entry"""
    _empty(repo)
    done = _git(repo, "checkout", "--force", revision, check=not may_fail)
    return "\n".join(line for line in done.stderr.decode(errors="replace").splitlines() if line.startswith("error:"))


def _state_of(repo) -> dict:
    """Every entry under the place, the git directory included: its kind, size, time of change and number"""
    found = {}
    for directory, directories, files in os.walk(os.fsencode(repo)):
        for name in directories + files:
            status = os.lstat(os.path.join(directory, name))
            found[os.path.join(directory, name)] = (status.st_mode, status.st_size, status.st_mtime_ns, status.st_ino)
    return found


# -------------------------------------------------------------------------------------- what is asked, and how

def _directories(tree) -> set:
    found = {""}
    for path in tree:
        parts = os.fsdecode(_bytes(path)).split("/")
        found.update("/".join(parts[:count]) for count in range(1, len(parts)))
    return found


def asked(tree, more=()) -> List[str]:
    """The paths a layout is asked for, from the top: every entry and every directory, each with one more name after
    it, with `.`, `..` and a closing separator, and back through its own name; and every link's text from its place"""
    entries = _directories(tree) | {os.fsdecode(_bytes(path)) for path in tree}
    found = set(entries) | set(more)
    for entry in entries:
        lead = entry + "/" if entry else ""
        found.update({lead + "more", lead + "..", lead + ".", lead + "more/.."})
        if entry:
            found.update({entry + "/", lead + "../" + entry.rpartition("/")[2]})
    for path, entry in tree.items():
        if isinstance(entry, To):
            text = os.fsdecode(_bytes(entry.text))
            if text and "\0" not in text:
                place = os.fsdecode(_bytes(path)).rpartition("/")[0]
                found.add(text if text.startswith("/") else (place + "/" if place else "") + text)
    return sorted(found)


def _path(repo, rel) -> str:
    """The path asked: rel below the place; rel as it is where it is absolute, or where no place is given"""
    return rel if rel.startswith("/") or repo is None else os.path.join(repo, rel) if rel else os.fspath(repo)


_CLASSES = (FileNotFoundError, NotADirectoryError, IsADirectoryError, PermissionError)


def _told(error) -> tuple:
    """What an answer that is an error says: a view's limit by its reason; else the system's class and number"""
    if isinstance(error, Untold):
        return ("not told", error.reason)
    assert isinstance(error, OSError), repr(error)
    named = next((known.__name__ for known in _CLASSES if isinstance(error, known)), "OSError")
    return (named, errno.errorcode.get(error.errno, error.errno))


def _held(data: bytes) -> tuple:
    return ("bytes", data) if len(data) <= 256 else ("bytes", len(data), hashlib.sha256(data).hexdigest())


def _look(view, path, follow) -> tuple:
    told = view.look(path, follow)
    if told.error is not None:
        assert told.kind is None and told.identity is None
        return _told(told.error)
    return (told.kind, told.size) if told.kind in (FILE, LINK) else (told.kind,)


def _names(view, path, keep) -> tuple:
    listed = view.names(path, keep)
    if listed.error is not None:
        assert listed.names == ()
        return _told(listed.error)
    return tuple(sorted(name for name in listed.names if name != ".git"))


def _content(view, path, limit, nofollow) -> tuple:
    try:
        return _held(view.content(path, limit, nofollow, None, None))
    except OSError as error:
        return _told(error)


def _really(view, path):
    """Where `real` says path lies, or the limit it ends in"""
    try:
        return view.real(path)
    except Untold as error:
        return _told(error)


def answers(view, repo, rel) -> Dict[str, tuple]:
    """The four questions asked of a view for one path"""
    path = _path(repo, rel)
    return {"look": _look(view, path, True), "look, link not followed": _look(view, path, False),
            "names": _names(view, path, EVERY_NAME), "names of family files": _names(view, path, FAMILY_FILE_NAMES),
            "real": _really(view, path), "content": _content(view, path, None, False),
            "content, 5 bytes": _content(view, path, 5, False),
            "content, link not followed": _content(view, path, None, True)}


def _one(view, repo, rels, follow) -> List[List[str]]:
    """Which of the paths a view takes for one file (links followed) or for one entry: the groups of more than one"""
    groups: Dict[object, List[str]] = {}
    for rel in rels:
        identity = view.look(_path(repo, rel), follow).identity
        if identity is not None:
            groups.setdefault(identity, []).append(rel)
    return sorted(sorted(group) for group in groups.values() if len(group) > 1)


def whole(view, repo, rels) -> dict:
    told = {rel: answers(view, repo, rel) for rel in rels}
    told["one file"] = _one(view, repo, rels, True)
    told["one entry"] = _one(view, repo, rels, False)
    return told


def side_views(repo, revision, objects, places=None, **more) -> Dict[str, SideView]:
    """The view of the revision and the view of the index, as a run makes them"""
    places = places or cli_side_view.places(repo)
    return {"revision": SideView(objects, places, "HEAD", Disk(), revision=revision, **more),
            "index": SideView(objects, places, "the index", Disk(), index=index_entries(repo), **more)}


def sides(repo, revision, rels, **more) -> Dict[str, dict]:
    objects = Objects(repo)
    try:
        return {name: whole(view, repo, rels) for name, view in side_views(repo, revision, objects, **more).items()}
    finally:
        objects.close()


def differences(side: dict, disk: dict) -> Dict[tuple, tuple]:
    """{(path, question): (the side's answer, the disk's)} wherever the two roads do not give one answer"""
    found = {}
    for rel in side:
        if isinstance(side[rel], dict):
            found.update({(rel, question): (side[rel][question], disk[rel][question]) for question in side[rel]
                          if side[rel][question] != disk[rel][question]})
        elif side[rel] != disk[rel]:
            found[(rel, "")] = (side[rel], disk[rel])
    return found


def unexplained(found: Dict[tuple, tuple], names) -> Dict[tuple, tuple]:
    """The differences a row's stated entries do not explain: those at a path that does not pass through one of the
    names, in a listing whose two answers differ by none of them, or between groups of one file that hold none"""
    left = {}
    for (rel, question), (side, disk) in found.items():
        if rel in ("one file", "one entry"):  # the groups agree once the paths through the names are taken out
            without = [sorted(group for group in ([path for path in group if path.split("/")[0] not in names]
                                                  for group in groups) if len(group) > 1) for groups in (side, disk)]
            explained = without[0] == without[1]
        else:
            explained = rel.split("/")[0] in names or (
                question.startswith("names") and bool(set(names) & (set(side) ^ set(disk))))
        if not explained:
            left[(rel, question)] = (side, disk)
    return left


def _say(row: str, found: Dict[tuple, tuple]) -> None:
    for (rel, question), (side, disk) in sorted(found.items()):
        print(f"ONE ROAD | {row} | {rel!r} | {question} | the side: {side!r} | the checkout: {disk!r}")


def two_roads(repo, tree, revision, rels, may_fail=False, index_too=True, **more) -> Tuple[dict, dict, str]:
    """(what the revision's view answers, what the disk answers after git's checkout, what git said at the checkout).
    Held on the way: the side answers alike in two other states of the working tree, the index's view answers as the
    revision's, and asking a side changes no entry under the place, the git directory included"""
    told = []
    for state in (_same_shape, _other_kinds):
        _empty(repo)
        state(repo, tree)
        before = _state_of(repo)
        told.append(sides(repo, revision, rels, **more))
        assert _state_of(repo) == before, "asking a side of git changed an entry under the place"
    assert told[0] == told[1], "a state of the working tree decided an answer of a side of git"
    if index_too:
        assert not differences(told[0]["index"], told[0]["revision"]), "the index's view against the revision's"
    said = _checkout(repo, revision, may_fail)
    return told[0]["revision"], whole(Disk(), repo, rels), said


def conforms(repo, tree, more=(), **kinds) -> None:
    """One answer on both roads to every question, for every asked path of the layout"""
    revision = _commit(repo, tree)
    rels = asked(tree, more)
    side, disk, _ = two_roads(repo, tree, revision, rels, **kinds)
    found = differences(side, disk)
    assert not found, "\n".join(f"{key}: the side {side_s!r}, the checkout {disk_s!r}"
                                for key, (side_s, disk_s) in sorted(found.items())[:40])


# ------------------------------------------------------------------- the layouts on which both roads give one answer

def _plain(repo, tmp):
    return {".headrace/rules.yaml": RULES, ".headrace/rules.python.yaml": b"size: {}\n",
            ".headrace/enforcement.json": b"{}\n", ".headrace/notes.txt": b"n\n", ".gitignore": b"build/\n",
            "pyproject.toml": b"", "app/views/page.py": b"def page():\n    return 1\n", "bin/tool": Run(b"#!/bin/sh\n"),
            "empty": b""}


def _link_inside(repo, tmp):
    return {".headrace/rules.yaml": To("../shared/rules.yaml"), "shared/rules.yaml": RULES}


def _link_outside_the_project(repo, tmp):
    return {"svc/.headrace/rules.yaml": To("../../shared/rules.yaml"), "shared/rules.yaml": RULES,
            "svc/pyproject.toml": b""}


def _outside(tmp, present=True) -> str:
    os.makedirs(os.path.join(tmp, "outside"), exist_ok=True)
    if present:
        with open(os.path.join(tmp, "outside", "rules.yaml"), "wb") as out:
            out.write(b"this machine's\n")
    return os.path.join(tmp, "outside", "rules.yaml")


def _leaves_by_a_climbing_text(repo, tmp):
    _outside(tmp)
    return {".headrace/rules.yaml": To("../../outside/rules.yaml"), "up": To(".."), "far": To("../../../..")}


def _leaves_to_nothing(repo, tmp):
    _outside(tmp, present=False)
    return {".headrace/rules.yaml": To("../../outside/rules.yaml"), "abs": To(os.path.join(tmp, "outside/rules.yaml"))}


def _absolute_text_outside(repo, tmp):
    return {".headrace/rules.yaml": To(_outside(tmp)), "root": To("/"), "x": b"x"}


def _absolute_text_into_the_top(repo, tmp):
    return {".headrace/rules.yaml": To(os.path.join(repo, "shared/rules.yaml")), "shared/rules.yaml": RULES,
            "top": To(repo), "dots": To(os.path.join(repo, "shared/../shared/./rules.yaml"))}


def _dangling(repo, tmp):
    return {".headrace/rules.yaml": To("../shared/nothing.yaml"), "shared/rules.yaml": RULES, "deep": To("a/b/c"),
            "under-a-file": To("shared/rules.yaml/x")}


def _chain_of_two(repo, tmp):
    return {".headrace/rules.yaml": To("first.yaml"), ".headrace/first.yaml": To("../shared/rules.yaml"),
            "shared/rules.yaml": RULES}


def _loops(repo, tmp):
    return {"a": To("b"), "b": To("a"), "self": To("self"), "dir/in": To("../a"), "dir/round": To("../dir/round"),
            "dir/file": b"x", "through": To("a/more")}


def _a_directory_link_and_a_middle_link(repo, tmp):
    return {"conf": To("settings"), "settings/rules.yaml": RULES, ".headrace/rules.yaml": To("../conf/rules.yaml"),
            "a/mid": To("../b"), "b/c/file": b"x", "b/up": To("../a/mid/c")}, ["a/mid/c/file", "b/up/file", "a/mid/up"]


def _the_rules_directory_is_a_link(repo, tmp):
    return {".headrace": To("conf/hr"), "conf/hr/rules.yaml": To("../shared.yaml"), "conf/shared.yaml": RULES,
            "conf/hr/rules.go.yaml": b"go\n"}, [".headrace/rules.yaml", ".headrace/rules.go.yaml",
                                                ".headrace/rules.rust.yaml", ".headrace/..", ".headrace/../shared.yaml"]


def _a_link_to_a_directory_and_through_a_file(repo, tmp):
    return {"to-dir": To("dir"), "dir/f": b"x", "through": To("file/x"), "file": b"y", "into": To("dir/f")}, \
        ["to-dir/f", "to-dir/f/more", "through/more", "into/more"]


def _texts(repo, tmp):
    return {"slash-dir": To("dir/"), "slash-file": To("file/"), "slashes": To("dir///"), "gap": To("dir//f"),
            "dots": To("./dir/./f"), "back": To("dir/../file"), "here": To("."), "up-in": To("dir/.."),
            "dot-after-file": To("file/."), "up-after-file": To("file/.."), "up-after-nothing": To("nothing/../file"),
            "dir/f": b"x", "file": b"y"}, ["slash-dir/f", "here/file", "up-in/file"]


def _a_text_of_1023_bytes(repo, tmp):
    return {"long": To(b"./" * 509 + b"dir/f"), "dir/f": b"x"}


def _texts_at_the_bound_of_a_path(repo, tmp):
    """Texts of 1018 to 1021 bytes, each with one, two and three bytes after the link: macOS reads a link's text and
    what is left of the path as one text of at most 1,023 bytes; Linux reads the text by itself. What is left is counted
    as it stands: a last `..` is two bytes and `../` three, typed so or written by a link of this machine, which a
    path (`above-1020`) or a link of the side (`to-above`) leads to. A separator after a link is taken off when the link
    is read and asks for a directory without being a byte of what is left (`to-above/`, `into-ab/`)"""
    os.symlink(os.path.join(repo, "e1020", ".."), os.path.join(tmp, "above-1020"))
    os.symlink(os.path.join(repo, "e1020", "..", ""), os.path.join(tmp, "closed-1020"))
    tree = {"to-above": To("../above-1020"), "to-closed": To("../closed-1020"),
            "into-ab": To(os.path.join(repo, "e1020", "ab")),
            "d/a": b"1", "d/ab": b"2", "d/abc": b"3", "dd/a": b"1", "dd/ab": b"2", "dd/abc": b"3",
            "e1018": To(b"./" * 508 + b"dd"), "e1019": To(b"./" * 509 + b"d"), "e1020": To(b"./" * 509 + b"dd"),
            "e1021": To(b"./" * 510 + b"d"), "short": To("e1020/ab"), "over": To("e1020/abc")}
    return tree, [os.path.join(tmp, "above-1020"), os.path.join(tmp, "closed-1020"),
                  *(f"e{size}{gap}{name}{end}" for size in (1018, 1019, 1020, 1021) for gap in ("/", "//")
                    for name in ("a", "ab", "abc", "..") for end in ("", "/", "/."))]


def _names_and_paths_longer_than_the_system_takes(repo, tmp):
    return {"dir/f": b"x", "to-255": To("dir/" + "n" * 255), "to-256": To("dir/" + "n" * 256), "file": b"y",
            "dir/" + "m" * 255: b"z"}, ["n" * 255, "n" * 256, "dir/" + "n" * 256 + "/..", "dir/" + "m" * 255,
                                        "./" * 600 + "file", "./" * 2100 + "file", "dir/" * 1 + "../" * 400 + "file"]


def _back_through_the_tops_own_name(repo, tmp):
    name = os.path.basename(repo)
    return {"back": To(f"../{name}/shared/rules.yaml"), ".headrace/rules.yaml": To(f"../../{name}/shared/rules.yaml"),
            "shared/rules.yaml": RULES, "twice": To(f"../{name}/../{name}/shared")}


def _through_another_name_of_the_top(repo, tmp):
    os.symlink(repo, os.path.join(tmp, "alias"))
    os.symlink(os.path.basename(repo), os.path.join(tmp, "beside"))
    return {".headrace/rules.yaml": To(os.path.join(tmp, "alias/shared/rules.yaml")), "shared/rules.yaml": RULES,
            "climb": To("../beside/shared/rules.yaml"), "to-top": To(os.path.join(tmp, "alias"))}, \
        [os.path.join(tmp, "alias"), os.path.join(tmp, "alias/shared/rules.yaml"),
         os.path.join(tmp, "beside/.headrace/rules.yaml"), os.path.join(tmp, "alias/shared/../climb")]


def _a_link_of_this_machine_into_the_repository(repo, tmp):
    os.symlink(os.path.join(repo, "shared"), os.path.join(tmp, "deep"))
    os.symlink(os.path.join(repo, "shared", "rules.yaml"), os.path.join(tmp, "straight"))
    return {".headrace/rules.yaml": To(os.path.join(tmp, "deep/rules.yaml")), "shared/rules.yaml": RULES,
            "other": To("../straight"), "shared/inner": To("rules.yaml")}, [os.path.join(tmp, "deep/inner")]


def _a_link_of_this_machine_whose_text_ends_with_a_separator(repo, tmp):
    """Links of the side that lead out to a link of this machine, whose own text comes back in and ends with a
    separator: a directory is asked for there, so a file is "not a directory", as where the side's link says so
    itself (`slash-file` of the layout `_texts`)"""
    os.symlink(os.path.join(repo, "file") + os.sep, os.path.join(tmp, "closed-file"))
    os.symlink(os.path.join(repo, "to-dir") + os.sep, os.path.join(tmp, "closed-dir"))
    return {"file": b"x", "dir/f": b"y", "to-dir": To("dir"), "via-file": To("../closed-file"),
            "via-dir": To("../closed-dir"), "whole": To(os.path.join(tmp, "closed-file"))}, \
        [os.path.join(tmp, "closed-file"), os.path.join(tmp, "closed-dir"), os.path.join(tmp, "closed-dir/f"),
         "via-dir/f"]


def _a_family_file_that_is_a_link_to_the_shared_file(repo, tmp):
    return {".headrace/rules.yaml": RULES, ".headrace/rules.python.yaml": To("rules.yaml"),
            ".headrace/rules.go.yaml": To("./rules.yaml")}


def _two_entries_of_one_blob(repo, tmp):
    return {".headrace/rules.yaml": RULES, ".headrace/rules.python.yaml": RULES, "copy": RULES}


def _a_directory_at_a_files_place(repo, tmp):
    return {".headrace/rules.yaml/inner": b"x", ".headrace/enforcement.json/x/y": b"z", ".gitignore/z": b""}


def _files_at_and_over_the_caps(repo, tmp):
    return {"at-the-megabyte": b"a" * MB, "over-the-megabyte": b"a" * (MB + 1),
            "at-the-ignore-file": b"#" * ((64 << 10) + 1), "over-the-ignore-file": b"#" * ((64 << 10) + 2)}


def _a_top_of_31_entries(repo, tmp):
    return {f"f{number:02d}": b"x" for number in range(31)}


def _names_git_takes_as_they_are(repo, tmp):
    return {":rules.yaml": RULES, ":(glob)rules.yaml": RULES, ":svc/.headrace/rules.yaml": RULES, "a\\b": b"x",
            "to-backslash": To("a\\b"), "sp ace/ta\tb": b"x", "caf\u00e9": b"x", "-dash": b"x", "*star": b"x",
            "rules.*.yaml": b"x", "new\nline": b"x"}


def _a_baseline_and_an_ignore_file_behind_links(repo, tmp):
    return {".headrace/baseline.json": To("../elsewhere/baseline.json"), "elsewhere/baseline.json": b"{}\n",
            ".gitignore": To("config/gitignore"), "config/gitignore": b"*.log\n", ".headrace/rules.yaml": RULES}


def _texts_of_links_that_climb_out_of_a_name(repo, tmp):
    """A `name/..` in the TEXT of a link of the side is a name the walk itself meets, read as the checkout reads it,
    and so is that text asked as a path: the rule of a typed `name/..` is of a person's words alone (the lead's
    ruling of 2026-12-23, brief w120 section 11). The layout `_texts` holds such a text over a name that is not
    there, over a directory, and over a file with the climb at its end (`nothing/../file`, `dir/../file`,
    `file/..`). Here are the two forms it does not hold: a name AFTER the climb out of a file (not a directory),
    and a text that climbs first, from a directory below the top, and then out of a name that is not there"""
    return {"x": b"the file\n", "over-a-file": To("x/../x"), "deep/over-nothing": To("../missing/../x")}


LAYOUTS = [_plain, _link_inside, _link_outside_the_project, _leaves_by_a_climbing_text, _leaves_to_nothing,
           _absolute_text_outside, _absolute_text_into_the_top, _dangling, _chain_of_two, _loops,
           _a_directory_link_and_a_middle_link, _the_rules_directory_is_a_link,
           _a_link_to_a_directory_and_through_a_file, _texts, _a_text_of_1023_bytes, _texts_at_the_bound_of_a_path,
           _names_and_paths_longer_than_the_system_takes, _back_through_the_tops_own_name,
           _through_another_name_of_the_top, _a_link_of_this_machine_into_the_repository,
           _a_link_of_this_machine_whose_text_ends_with_a_separator,
           _a_family_file_that_is_a_link_to_the_shared_file, _two_entries_of_one_blob, _a_directory_at_a_files_place,
           _files_at_and_over_the_caps, _a_top_of_31_entries, _names_git_takes_as_they_are,
           _a_baseline_and_an_ignore_file_behind_links, _texts_of_links_that_climb_out_of_a_name]


def _layout(layout, repo, tmp) -> Tuple[dict, list]:
    made = layout(os.fspath(repo), os.fspath(tmp))
    return made if isinstance(made, tuple) else (made, [])


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.__name__.strip("_"))
def test_a_side_answers_as_the_checkout_of_its_revision_in_the_same_place(make_repo, tmp_path, layout):
    repo = os.fspath(make_repo({}, commit=False))
    tree, more = _layout(layout, repo, tmp_path)
    conforms(repo, tree, more)


# ---------------------------------------------------------------------------------- D1: the bounds of one walk

CHAIN = dict({"file": b"x", "c1": To("file")}, **{f"c{count}": To(f"c{count - 1}") for count in range(2, 65)},
             **{"via/at-32": To("../c31"), "via/at-33": To("../c32"), "via/at-40": To("../c39"),
                "via/at-41": To("../c40"), "turn": To("via/../via/at-32")})


def test_a_chain_of_links_is_cut_where_this_system_cuts_it(make_repo):
    """Chains of 2, 32, 33, 40, 41, 63 and 64 links: the bound is the platform's (Linux 40, macOS 32), counted over
    every link of one lookup, those of the directories on the way included"""
    bound = {"darwin": 32, "linux": 40}[sys.platform]
    assert host.PLATFORM.links == bound
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, CHAIN)
    side, disk, _ = two_roads(repo, CHAIN, revision, asked(CHAIN))
    assert not differences(side, disk)
    for count in (2, 32, 33, 40, 41, 63, 64):
        expected = (FILE, 1) if count <= bound else ("OSError", "ELOOP")
        assert side[f"c{count}"]["look"] == disk[f"c{count}"]["look"] == expected, count
        assert side[f"c{count}"]["real"] == os.path.join(repo, "file")  # no bound in os.path.realpath, nor here
    assert side["via/at-32"]["look"] == ((FILE, 1) if bound >= 32 else ("OSError", "ELOOP"))
    assert side["via/at-41"]["look"] == ("OSError", "ELOOP")


# How long a name of one entry may be: (the name, whether Linux takes it, whether macOS does). Linux counts bytes; macOS
# counts the UTF-16 units of the name as it is spelt, composed or not (measured on APFS and in the Linux container, by
# Python and by git's checkout, on 2026-12-26: the look's k1bsn-1)
NAMES_AT_THE_BOUND = {
    "255 of a": ("a" * 255, True, True), "256 of a": ("a" * 256, False, False),
    "85 of 3 bytes": ("\u65e5" * 85, True, True), "86 of 3 bytes": ("\u65e5" * 86, False, True),
    "90 of 3 bytes": ("\u65e5" * 90, False, True), "255 of 3 bytes": ("\u65e5" * 255, False, True),
    "256 of 3 bytes": ("\u65e5" * 256, False, False),
    "63 of 2 units": ("\U0001f600" * 63, True, True), "127 of 2 units": ("\U0001f600" * 127, False, True),
    "128 of 2 units": ("\U0001f600" * 128, False, False),
    "253 and one of 2 units": ("a" * 253 + "\U0001f600", False, True),
    "254 and one of 2 units": ("a" * 254 + "\U0001f600", False, False),
    "255 composed": ("\u00e9" * 255, False, True), "256 composed": ("\u00e9" * 256, False, False),
    "127 decomposed": ("e\u0301" * 127, False, True), "128 decomposed": ("e\u0301" * 128, False, False),
}


@pytest.mark.parametrize("name", sorted(NAMES_AT_THE_BOUND))
def test_a_name_is_as_long_as_the_system_takes(make_repo, name):
    """A name the system takes is an entry of the side as any other: it is looked at, listed, and followed where it is a
    link. One it does not take is "File name too long" to a lookup, is in no listing, and stands for `real`, as on the
    checkout, where git could not write it. Asked with the facts of both systems, and of the checkout on this one"""
    entry, on_linux, on_macos = NAMES_AT_THE_BOUND[name]
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {f"d/{entry}": b"x", "d/f": b"yy", f"l/{entry}": To("../d/f"), "l/g": b"z"})

    def said(view) -> tuple:
        return (_look(view, f"{repo}/d/{entry}", True), _look(view, f"{repo}/l/{entry}", True),
                _look(view, f"{repo}/{entry}", True), _names(view, f"{repo}/d", EVERY_NAME),
                os.path.relpath(view.real(f"{repo}/l/{entry}"), repo))
    too_long = ("OSError", "ENAMETOOLONG")
    expected = {True: ((FILE, 1), (FILE, 2), ABSENT, tuple(sorted((entry, "f"))), "d/f"),
                False: (too_long, too_long, too_long, ("f",), f"l/{entry}")}
    objects = Objects(repo)
    try:
        for system, takes in (("linux", on_linux), ("darwin", on_macos)):
            for view in side_views(repo, revision, objects, platform=host.platform_of(system)).values():
                assert said(view) == expected[takes], (system, view.name)
    finally:
        objects.close()
    _checkout(repo, revision, may_fail=True)
    assert said(Disk()) == expected[on_macos if sys.platform == "darwin" else on_linux]


def _answer(view, repo, rel, question="look"):
    return answers(view, repo, rel)[question]


def test_a_link_whose_text_is_no_path_on_every_system_is_not_told(make_repo):
    """An empty text, a text that holds NUL and one of 1024 bytes or more: whether a checkout
    makes a link of no text or of 1024 bytes turns on the file system, and git cuts a text at its NUL"""
    tree = {"empty": To(b""), "nul": To(b"file\0more"), "long": To(b"./" * 510 + b"file"), "file": b"x",
            "through": To("empty/x"), "dir/f": b"y"}
    assert len(tree["long"].text) == 1024
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    rels = asked(tree)
    side, disk, said = two_roads(repo, tree, revision, rels, may_fail=True)
    found = differences(side, disk)
    _say("a link whose text is no path on every system", found)
    not_told = ("not told", "a symbolic link whose text is no path on every system")
    for rel in ("empty", "nul", "long", "through", "empty/more", "nul/..", "long/"):
        for question in ("look", "content"):
            assert side[rel][question] == not_told, (rel, question)
    for rel in ("empty", "nul", "long"):
        assert side[rel]["look, link not followed"] == not_told, rel
    assert side["file"] == disk["file"] and side["dir/f"] == disk["dir/f"]
    # to `real` such a link stands, where os.path.realpath follows what the system made of it
    assert side["nul"]["real"] == os.path.join(repo, "nul") and disk["nul"]["real"] == os.path.join(repo, "file")
    assert side["empty"]["real"] == os.path.join(repo, "empty") and side["long"]["real"] == os.path.join(repo, "long")
    assert not unexplained(found, {"empty", "nul", "long", "through"})
    assert "unable to create symlink" in said  # each system refuses one of them: the reason no system is followed


def test_a_walk_of_more_than_4096_steps_is_not_told(make_repo):
    """Nine links, each of 505 steps of `.` and the next link's name: the checkout follows them (nine links are
    within every system's bound); the side stops at 4,096 steps with the limit's own reason"""
    tree = {f"l{count}": To(b"./" * 505 + f"l{count + 1}".encode()) for count in range(1, 9)}
    tree.update({"l9": To(b"./" * 505 + b"file"), "file": b"x", "short": To("l9")})
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    rels = ["l1", "l2", "l8", "l9", "short", "file", ""]
    side, disk, _ = two_roads(repo, tree, revision, rels)
    found = differences(side, disk)
    _say("a walk of more than 4,096 steps", found)
    assert side["l1"]["look"] == side["l1"]["content"] == ("not told", "more than 4096 steps on the way")
    assert side["l1"]["real"] == side["l1"]["look"] and side["l2"]["real"] == disk["l2"]["real"]  # one bound for each
    assert disk["l1"]["look"] == (FILE, 1)
    assert side["l2"]["look"] == disk["l2"]["look"] == (FILE, 1)  # eight links of 506 steps: 4,048
    assert found and not unexplained(found, {"l1"})
    # the bound is the package's own: a row of the table of limits, and the limit carries the record of its cut
    assert budgets.limit("steps of a side's walk") == cli_side_view.STEPS == 4096
    objects = Objects(repo)
    try:
        for name, view in side_views(repo, revision, objects).items():
            error = view.look(os.path.join(repo, "l1"), True).error
            assert isinstance(error, Untold) and error.cut.rule == "steps of a side's walk" and error.cut.limit == 4096
            assert error.cut.note() == f"l1: more than 4096 steps on the way; what {view.name} holds there is not told"
    finally:
        objects.close()


def test_a_directory_over_the_cap_in_git_is_not_told_on_a_revision(make_repo):
    """A tree object of more than 4 MiB (16,000 names of 255 bytes) is not read on a revision; the index lists
    every path and holds no tree object, so its view answers"""
    tree = {f"big/{number:05d}{'n' * 250}": b"" for number in range(16000)}
    tree.update({"small/f": b"x", "into": To("big")})
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    rels = ["", "big", "big/more", "big/" + "00000" + "n" * 250, "small/f", "into", "into/more", "big/.."]
    reason = ("not told", "a directory of more than 4194304 bytes in git on the way")
    assert budgets.limit("tree objects of a side") == TREE_CAP == 4 << 20  # the package's own bound: a row of the table
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        told = {name: whole(view, repo, rels) for name, view in views.items()}
        error = views["revision"].look(os.path.join(repo, "big/more"), True).error
        assert isinstance(error, Untold) and error.cut.rule == "tree objects of a side" and error.cut.limit == TREE_CAP
        assert error.cut.note() == ("big: a directory of more than 4194304 bytes in git on the way; what HEAD holds "
                                    "there is not told")
    finally:
        objects.close()
    _checkout(repo, revision)
    disk = whole(Disk(), repo, rels)
    found = differences(told["revision"], disk)
    _say("a directory of more than 4 MiB in git", found)
    assert not differences(told["index"], disk)
    assert told["revision"]["big"]["look"] == (DIRECTORY,)
    for rel in ("big/more", "into/more", "big/" + "00000" + "n" * 250):
        assert told["revision"][rel]["look"] == told["revision"][rel]["content"] == reason, rel
        assert told["revision"][rel]["real"] == reason, rel  # a budget reached is said by `real` too (ruling R19)
    assert told["revision"]["big"]["names"] == told["revision"]["into"]["names"] == reason
    for rel in ("small/f", "", "big/.."):  # going up out of it asks nothing of what it holds
        assert told["revision"][rel] == disk[rel], rel
    assert not unexplained(found, {"big", "into"})


# ------------------------------------------------------------------------------- D4, D9, D15: one road only

def test_a_submodule_is_a_directory_whose_inside_is_not_told(make_repo):
    tree = {"sub": SUBMODULE, "to-sub": To("sub"), ".headrace/rules.yaml": To("../sub/rules.yaml"), "file": b"x"}
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    side, disk, _ = two_roads(repo, tree, revision, asked(tree))
    found = differences(side, disk)
    _say("a submodule", found)
    not_told = ("not told", SUBMODULE_ON_THE_WAY)
    assert not_told[1] == "a submodule on the way"
    assert side["sub"]["look"] == disk["sub"]["look"] == side["to-sub"]["look"] == (DIRECTORY,)
    assert side["sub"]["names"] == side["to-sub"]["names"] == not_told and disk["sub"]["names"] == ()
    for rel in ("sub/more", "to-sub/more", ".headrace/rules.yaml"):
        assert side[rel]["look"] == side[rel]["content"] == not_told, rel
    assert disk["sub/more"]["look"] == ("FileNotFoundError", "ENOENT")
    for rel in ("sub/.", "sub/..", "sub/", "file"):  # the directory itself, and the way back out of it, are told
        assert side[rel]["look"] == disk[rel]["look"], rel
    assert not unexplained(found, {"sub", "to-sub", ".headrace"})


def _merging(repo) -> None:
    """An index that holds an entry being merged (two branches changed one file), and other entries beside it"""
    _commit(repo, {"f": b"base\n", "g": b"g\n", ".headrace/rules.yaml": RULES})
    _git(repo, "checkout", "-q", "--force", "-b", "theirs")
    _commit(repo, {"f": b"theirs\n"}, "theirs")
    _git(repo, "checkout", "-q", "--force", "-")
    _commit(repo, {"f": b"ours\n"}, "ours")
    _git(repo, "reset", "-q", "--hard")
    assert _git(repo, "merge", "theirs", check=False).returncode == 1
    assert b"\tf\n" in _git(repo, "ls-files", "-u").stdout


def test_an_entry_being_merged_is_not_told_and_the_others_are_answered(make_repo):
    repo = os.fspath(make_repo({}, commit=False))
    _merging(repo)
    objects = Objects(repo)
    try:
        index = side_views(repo, "HEAD", objects)["index"]
        not_told = ("not told", MERGING_REASON)
        assert not_told[1] == "an entry being merged"
        for question in ("look", "look, link not followed", "content"):
            assert _answer(index, repo, "f", question) == not_told, question
        assert _answer(index, repo, "f/more") == not_told
        assert _answer(index, repo, "g") == (FILE, 2) and _answer(index, repo, "g", "content") == ("bytes", b"g\n")
        assert _answer(index, repo, "", "names") == (".headrace", "f", "g")
        assert _answer(index, repo, ".headrace/rules.yaml", "content") == ("bytes", RULES)
    finally:
        objects.close()


@pytest.mark.parametrize("in_the_working_tree", ["there", "gone", "a directory"])
def test_an_entry_git_only_intends_to_add_is_absent_on_the_index(make_repo, in_the_working_tree):
    """`git add -N` lists the path with the empty blob and a commit does not record it: the index's view holds no
    entry there, whatever the working tree holds at the path (the design's form, `git status`, answers `.A` only
    while the working tree's file is there; the index's own flag is read)"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"kept": b"", ".headrace/rules.yaml": RULES, ".headrace/rules.go.yaml": b""})
    _checkout(repo, revision)
    for path in ("intended", ".headrace/rules.rust.yaml"):
        with open(os.path.join(repo, path), "wb") as out:
            out.write(b"not yet added\n")
    _git(repo, "add", "-N", "intended", ".headrace/rules.rust.yaml")
    if in_the_working_tree != "there":
        os.unlink(os.path.join(repo, "intended"))
        os.unlink(os.path.join(repo, ".headrace/rules.rust.yaml"))
    if in_the_working_tree == "a directory":
        os.makedirs(os.path.join(repo, "intended", "x"))
    objects = Objects(repo)
    try:
        index = side_views(repo, revision, objects)["index"]
        absent = ("FileNotFoundError", "ENOENT")
        for rel in ("intended", ".headrace/rules.rust.yaml"):
            assert _answer(index, repo, rel) == _answer(index, repo, rel, "content") == absent, rel
            assert _answer(index, repo, rel, "look, link not followed") == absent
        assert _answer(index, repo, "", "names") == (".headrace", "kept")
        assert _answer(index, repo, ".headrace", "names of family files") == ("rules.go.yaml",)
        assert _answer(index, repo, "kept") == (FILE, 0)  # an empty file git holds is a file
        assert _answer(index, repo, ".headrace/rules.go.yaml", "content") == ("bytes", b"")
    finally:
        objects.close()


def test_a_link_git_only_intends_to_add_is_absent_on_the_index(make_repo):
    """The check's k1bs-x1: `git add -N` of a symbolic link lists it with the mode of a link and the empty blob; a
    commit of that index holds nothing there, so the index's view answers that nothing is there (not a link whose
    text is no path), followed or not, and does not list it"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {".headrace/rules.go.yaml": b"", "kept": b"k"})
    _checkout(repo, revision)
    os.symlink("rules.go.yaml", os.path.join(repo, ".headrace", "rules.yaml"))
    _git(repo, "add", "-N", ".headrace/rules.yaml")
    listed = _git(repo, "ls-files", "-s", ".headrace/rules.yaml").stdout
    assert listed.startswith(b"120000 e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 0\t"), listed  # the fact of git
    objects = Objects(repo)
    try:
        index = side_views(repo, revision, objects)["index"]
        for question in ("look", "look, link not followed", "content"):
            assert _answer(index, repo, ".headrace/rules.yaml", question) == ABSENT, question
        assert _answer(index, repo, ".headrace", "names") == ("rules.go.yaml",)
        assert _answer(index, repo, ".headrace/rules.go.yaml") == (FILE, 0)
    finally:
        objects.close()


def test_an_object_git_does_not_hold_stops_with_cannot_read(make_repo):
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"kept": b"kept\n", "gone": b"an object that is removed\n", "dir/inner": b"i\n"}
    revision = _commit(repo, tree)
    name = _git(repo, "rev-parse", "HEAD:gone").stdout.decode().strip()
    os.unlink(os.path.join(repo, ".git", "objects", name[:2], name[2:]))
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _answer(view, repo, "kept", "content") == ("bytes", b"kept\n")
            with pytest.raises(CannotRead) as stopped:
                view.content(os.path.join(repo, "gone"), None, False, None, None)
            assert "gone" in str(stopped.value) and "cannot read" in str(stopped.value)
            with pytest.raises(CannotRead):
                view.look(os.path.join(repo, "gone"), True)
    finally:
        objects.close()


# -------------------------------------------------------------- D5: letter case and Unicode form, by git's record

NFC, NFD = "rules.\u00e9.yaml", "rules.e\u0301.yaml"


class Spelt(NamedTuple):
    """A layout of D5: the path asked, and what the side answers to `look` where this volume, by git's record, folds
    letter case alone (case), takes two Unicode forms for one alone (forms), does both, or neither"""
    tree: dict
    ask: str
    case: tuple
    forms: tuple
    both: tuple
    neither: tuple


ABSENT = ("FileNotFoundError", "ENOENT")
HELD = (FILE, len(RULES))
MAY = ("not told", "the readings of git's record differ")  # stands for a limit of the kinds MAY_BE_TWINS, MAY_BE_SPELT


def _twins(name, other) -> tuple:
    return ("not told", TWINS.format(name=name, other=other))


def _only_as(other) -> tuple:
    return ("not told", SPELT_OTHERWISE.format(other=other))


SPELLINGS = {
    "rules committed in another letter case": Spelt(
        {".headrace/Rules.yaml": RULES}, ".headrace/rules.yaml", HELD, ABSENT, HELD, ABSENT),
    "twins in letter case": Spelt(
        {".headrace/rules.yaml": RULES, ".headrace/RULES.yaml": b"other\n"}, ".headrace/rules.yaml",
        _twins(".headrace/rules.yaml", ".headrace/RULES.yaml"), HELD,
        _twins(".headrace/rules.yaml", ".headrace/RULES.yaml"), HELD),
    "another spelling of a letter that is not ASCII": Spelt(
        {".headrace/rules.\u00e9.yaml": RULES}, ".headrace/rules.\u00c9.yaml",
        _only_as(".headrace/rules.\u00e9.yaml"), ABSENT, _only_as(".headrace/rules.\u00e9.yaml"), ABSENT),
    "another Unicode form": Spelt(
        {".headrace/" + NFD: RULES}, ".headrace/" + NFC, ABSENT, _only_as(".headrace/" + NFD),
        _only_as(".headrace/" + NFD), ABSENT),
    "twins in Unicode form": Spelt(
        {".headrace/" + NFD: b"other\n", ".headrace/" + NFC: RULES}, ".headrace/" + NFC, HELD,
        _twins(".headrace/" + NFC, ".headrace/" + NFD), _twins(".headrace/" + NFC, ".headrace/" + NFD), HELD),
    # The fifth look's k1bse-2: a compatibility letter (U+212A KELVIN SIGN) is the same name as `K` by Unicode form
    # (NFC) AND by letter case (casefold), each alone: with neither key set, either key would fold the pair, and the
    # reason names both
    "a letter that each kind of folding alone takes for another": Spelt(
        {".headrace/rules.\u212a.yaml": RULES}, ".headrace/rules.K.yaml", _only_as(".headrace/rules.\u212a.yaml"),
        _only_as(".headrace/rules.\u212a.yaml"), _only_as(".headrace/rules.\u212a.yaml"), ABSENT),
    # The sixth look's k1bsf-3: the same letter where another reason is there too. (A) with a character HFS+ ignores in
    # the name, and (B) beside a second name that letter case alone folds: each other name is looked at by itself, so
    # both keys are named, whatever else the reason says
    "a letter each kind of folding alone takes for another, with a character HFS+ ignores": Spelt(
        {".headrace/rules.\u212a\u200c.yaml": RULES}, ".headrace/rules.K.yaml", MAY, MAY, MAY, ABSENT),
    "a letter each kind of folding alone takes for another, beside a name of another letter case": Spelt(
        {".headrace/rules.\u212a.yaml": RULES, ".headrace/rules.k.yaml": b"other\n"}, ".headrace/rules.K.yaml",
        _only_as(".headrace/rules.k.yaml, .headrace/rules.\u212a.yaml"), _only_as(".headrace/rules.\u212a.yaml"),
        _only_as(".headrace/rules.k.yaml, .headrace/rules.\u212a.yaml"), ABSENT),
    "a directory in another letter case": Spelt(
        {".HEADRACE/rules.yaml": RULES}, ".headrace/rules.yaml", HELD, ABSENT, HELD, ABSENT),
    "twin directories": Spelt(
        {".headrace/rules.yaml": RULES, ".HEADRACE/extra.yaml": b"x\n"}, ".headrace/rules.yaml",
        _twins(".headrace", ".HEADRACE"), HELD, _twins(".headrace", ".HEADRACE"), HELD),
    "a link's text in another letter case": Spelt(
        {".headrace/rules.yaml": To("../SHARED/rules.yaml"), "shared/rules.yaml": RULES}, ".headrace/rules.yaml",
        HELD, ABSENT, HELD, ABSENT),
    "two other spellings and no exact name": Spelt(
        {"Rules.yaml": RULES, "RULES.yaml": b"other\n"}, "rules.yaml", _only_as("RULES.yaml, Rules.yaml"), ABSENT,
        _only_as("RULES.yaml, Rules.yaml"), ABSENT),
    # The check's k1bs-x2: the key that FINDS the names spelt alike (safe_io._component_key) also drops a closing
    # period or space and every format character; a volume that folds letter case and Unicode forms holds such names
    # apart (APFS: the lane's own checkout is the judge in the second test below), so they are no twins to any record
    "a closing period beside the name": Spelt(
        {".headrace/rules.yaml": RULES, ".headrace/rules.yaml.": b"other\n"}, ".headrace/rules.yaml", HELD, HELD,
        HELD, HELD),
    "a closing space beside the name": Spelt(
        {".headrace/rules.yaml": RULES, ".headrace/rules.yaml ": b"other\n"}, ".headrace/rules.yaml", HELD, HELD,
        HELD, HELD),
    "a format character beside the name": Spelt(
        {".headrace/rules.yaml": RULES, ".headrace/rules\u200b.yaml": b"other\n"}, ".headrace/rules.yaml", HELD,
        HELD, HELD, HELD),
    "only a name with a closing period": Spelt(
        {".headrace/rules.yaml.": RULES}, ".headrace/rules.yaml", ABSENT, ABSENT, ABSENT, ABSENT),
    # The designer's letter 1 (c) of 2026-12-23: HFS+ ignores sixteen code points in a name (U+200C is one), APFS
    # holds such names apart, and no key of git's record tells the two volumes apart: whatever the record says, the
    # answer is not given, with the names
    "a character HFS+ ignores beside the name": Spelt(
        {".headrace/rules.yaml": RULES, ".headrace/rules\u200c.yaml": b"other\n"}, ".headrace/rules.yaml", MAY, MAY,
        MAY, MAY),
    "only a name with a character HFS+ ignores": Spelt(
        {".headrace/rules\u200c.yaml": RULES}, ".headrace/rules.yaml", MAY, MAY, MAY, MAY),
}
RECORDS = ("true", "false", None)
# The key of git's record that bears on each row whose answer it can change (the rows of HFS+'s code points: none)
BEARS = dict(**dict.fromkeys(("rules committed in another letter case", "twins in letter case",
                              "another spelling of a letter that is not ASCII", "a directory in another letter case",
                              "twin directories", "a link's text in another letter case",
                              "two other spellings and no exact name"), ("core.ignorecase",)),
             **dict.fromkeys(("another Unicode form", "twins in Unicode form"), ("core.precomposeunicode",)),
             **dict.fromkeys(("a letter that each kind of folding alone takes for another",
                              "a letter each kind of folding alone takes for another, with a character HFS+ ignores",
                              "a letter each kind of folding alone takes for another, beside a name of another letter "
                              "case"), ("core.ignorecase", "core.precomposeunicode")))
# The row whose ONE other name either key folds by itself, and which is open under every record (HFS+'s character):
# where the record states one key true, the other changes nothing for it and is not named
EITHER_KEY_IS_ENOUGH = "a letter each kind of folding alone takes for another, with a character HFS+ ignores"


def _expected(row: Spelt, case_record, forms_record) -> tuple:
    """What the side answers to `look` under a record of the two keys: a key that is not set is NOT KNOWN (the
    designer's letter 1 (c) of 2026-12-23), so the answer is given only where every reading of it gives the same;
    else MAY (not compared, with the names)"""
    cases = (True, False) if case_record is None else (case_record == "true",)
    forms = (True, False) if forms_record is None else (forms_record == "true",)
    found = {row.both if case and form else row.case if case else row.forms if form else row.neither
             for case in cases for form in forms}
    return found.pop() if len(found) == 1 else MAY


def _record(repo, key, value) -> None:
    if value is None:
        _git(repo, "config", "--unset", key, check=False)
    else:
        _git(repo, "config", key, value)


def _folds(value, default) -> bool:
    return default if value is None else value == "true"


@pytest.mark.parametrize("name", sorted(SPELLINGS))
def test_a_name_folding_could_change_is_answered_by_gits_record_of_the_volume(make_repo, name):
    """core.ignorecase and core.precomposeunicode true, false and UNSET, on every system. Unset is NOT KNOWN (the
    designer's letter 1 (c) of 2026-12-23; before, it was the platform's default): where the record says a kind of
    folding holds, a name spelt otherwise counts, a single entry that differs in ASCII letter case alone is the
    answer, and every other ambiguity is not told, with the names; where a key is not set, an answer that a folding
    and a non-folding volume would give differently is not given ("not compared", with the names and the key that
    is not set, never a pass), and the answer both would give alike is given. Names that differ only in a code
    point HFS+ ignores are not given under any record"""
    row = SPELLINGS[name]
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, row.tree)
    for case_record in RECORDS:
        for forms_record in RECORDS:
            _record(repo, "core.ignorecase", case_record)
            _record(repo, "core.precomposeunicode", forms_record)
            expected = _expected(row, case_record, forms_record)
            objects = Objects(repo)
            try:
                for view in side_views(repo, revision, objects).values():
                    told = view.look(os.path.join(repo, row.ask), True).error
                    if expected == MAY:
                        assert isinstance(told, Untold) and told.kind in (
                            cli_side_view.MAY_BE_TWINS, cli_side_view.MAY_BE_SPELT), (case_record, forms_record,
                                                                                       view.name, told)
                        # the reason names the keys not set that bear on the pair, and no other (the fourth look's
                        # k1bsd-10): letter case for the rows of case, the Unicode form for those of form
                        bearing = {key for key, value in (("core.ignorecase", case_record),
                                                          ("core.precomposeunicode", forms_record))
                                   if value is None and key in BEARS.get(name, ())}
                        if name == EITHER_KEY_IS_ENOUGH and "true" in (case_record, forms_record):
                            bearing = set()
                        named = {key for key in ("core.ignorecase", "core.precomposeunicode")
                                 if cli_side_view.UNSET_KEY.format(key=key) in told.reason}
                        assert named == bearing, (case_record, forms_record, told.reason)
                        ignored = any("\u200c" in path for path in row.tree)
                        assert ignored == (cli_side_view.IGNORED_CHARACTERS in told.reason), told.reason
                        assert named or ignored, ("a limit with no reason", told.reason)  # the list is never empty
                        assert any(path.startswith(shown) for path in row.tree for shown in told.names), told.names
                        assert _answer(view, repo, row.ask, "content")[0] == "not told"  # never a pass
                        continue
                    assert _answer(view, repo, row.ask) == expected, (case_record, forms_record, view.name)
                    if expected[0] == "not told":  # with the names, never a pass
                        assert _answer(view, repo, row.ask, "content") == expected
                        assert any(os.fsdecode(_bytes(path)).split("/")[0] in expected[1] for path in row.tree)
            finally:
                objects.close()


def _volume_folds(tmp) -> Tuple[bool, bool]:
    """(whether the scratch volume folds letter case, whether it takes the two Unicode forms of a name for one), asked
    of the volume by the test; the product never asks it"""
    with open(os.path.join(tmp, "Probe-\u00e9"), "wb"):
        pass
    return os.path.exists(os.path.join(tmp, "probe-\u00e9")), os.path.exists(os.path.join(tmp, "Probe-e\u0301"))


@pytest.mark.parametrize("name", sorted(SPELLINGS))
def test_where_gits_record_is_the_volumes_a_name_spelt_otherwise_is_as_the_checkout_or_not_told(make_repo, tmp_path,
                                                                                                name):
    """Against the real checkout, with the record git itself made for the scratch repository: every answer the side
    gives is the checkout's, and where the two differ the side has said a limit that names the names"""
    row = SPELLINGS[name]
    repo = os.fspath(make_repo({}, commit=False))
    case, forms = _volume_folds(os.fspath(tmp_path))
    keys = [_git(repo, "config", "--type=bool", key, check=False).stdout.strip()
            for key in ("core.ignorecase", "core.precomposeunicode")]
    recorded = (keys[0] == b"true", keys[1] == b"true")
    assert recorded == (case, forms), "git's own record of the scratch volume is not what the volume does"
    revision = _commit(repo, row.tree)
    rels = asked(row.tree, [row.ask, row.ask + "/more", row.ask.upper(), row.ask.lower()])
    side, disk, _ = two_roads(repo, row.tree, revision, rels, may_fail=True)
    found = differences(side, disk)
    _say(name, found)
    not_told = {rel for rel in rels if "not told" in (side[rel]["look"][0], side[rel]["look, link not followed"][0])}
    for (rel, question), (side_s, disk_s) in found.items():
        if rel in ("one file", "one entry"):  # the groups agree once the paths the side did not tell are taken out
            without = [sorted(group for group in ([path for path in group if path not in not_told]
                                                  for group in groups) if len(group) > 1) for groups in (side_s, disk_s)]
            assert without[0] == without[1], (rel, without)
        else:
            said = side[rel]["names" if question.startswith("names") else "look"]
            assert said[0] == "not told", (rel, question, side_s, disk_s)


def test_the_record_is_read_in_a_hooks_environment(make_repo, monkeypatch):
    """git config answers with GIT_DIR and GIT_INDEX_FILE set as a hook has them, relative to the top"""
    row = SPELLINGS["twins in letter case"]
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, row.tree)
    _record(repo, "core.ignorecase", "true")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("GIT_DIR", ".git")
    monkeypatch.setenv("GIT_INDEX_FILE", ".git/index")
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _answer(view, repo, row.ask) == row.case
    finally:
        objects.close()


# ------------------------------------------------------------------------ D2, D3: the roads that ask this machine

def test_a_text_that_leaves_the_repository_is_answered_by_this_machine_and_said(make_repo, tmp_path):
    """The second road to this machine: a path outside the repository, where no revision holds anything. The side
    records each question this machine answered, and the sentence of the design names the link and the side"""
    repo = os.fspath(make_repo({}, commit=False))
    there = _outside(os.fspath(tmp_path))
    tree = {".headrace/rules.yaml": To("../../outside/rules.yaml"), "inside": To("shared/rules.yaml"),
            "shared/rules.yaml": RULES}
    revision = _commit(repo, tree)
    _same_shape(repo, tree)
    objects = Objects(repo)
    try:
        view = side_views(repo, revision, objects)["revision"]
        assert view.content(os.path.join(repo, ".headrace/rules.yaml"), None, False, None, None) == b"this machine's\n"
        assert view.content(os.path.join(repo, "inside"), None, False, None, None) == RULES
        told = view.look(os.path.join(repo, ".headrace/rules.yaml"), True)
        assert told.kind == FILE and told.identity == Disk().look(there, True).identity
        assert [(asked_of.path, asked_of.reached, asked_of.link) for asked_of in view.outside] == [
            (os.path.join(repo, ".headrace/rules.yaml"), there, ".headrace/rules.yaml")]
        assert view.leads_outside() == [".headrace/rules.yaml on HEAD leads outside the repository, where nothing has "
                                        "a revision: read as this machine has it"]
        view.look(os.path.dirname(repo), True)  # a path above the top, asked with no link: this machine's, not said
        assert [asked_of.link for asked_of in view.outside] == [".headrace/rules.yaml", None]
        assert len(view.leads_outside()) == 1
    finally:
        objects.close()


def _is_read_outside(view, file) -> str:
    return (f"{file} lies outside the repository, where nothing has a revision: read as this machine has it, for {view.name} "
            f"as for every rule set, so a change of it is not compared")


@pytest.fixture
def beside(make_repo, tmp_path):
    """(the repository, its revision, a directory outside it that holds rules.yaml and rules.go.yaml): links of the side lead
    to the first by `.headrace/rules.yaml`"""
    repo = os.fspath(make_repo({}, commit=False))
    outside = os.path.dirname(os.path.realpath(_outside(os.fspath(tmp_path))))
    with open(os.path.join(outside, "rules.go.yaml"), "wb") as out:
        out.write(b"go\n")
    return repo, _commit(repo, {".headrace/rules.yaml": To("../../outside/rules.yaml"), "svc/f": b"x"}), outside


@pytest.fixture
def ask_each(beside):
    """ask_each(question, *typed, **more): the question asked of the view of the revision and of the index, each made anew"""
    repo, revision, _ = beside

    def ask(question, *typed, **more):
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *typed), **more).values():
                question(view)
        finally:
            objects.close()
    return ask


def test_a_file_outside_the_repository_that_no_link_leads_to_is_named_where_its_bytes_are_read(beside, ask_each):
    """P1, P2: the second road (the designer's condition 4 of 2026-12-22: "a path outside the repository through `--config`
    ... a named result"). One sentence for each file, by the path at which this machine was reached, however often and in
    whatever spelling it is read, and whether or not a person typed it; what leads_outside says stays as it is"""
    _, _, outside = beside
    shared, family = os.path.join(outside, "rules.yaml"), os.path.join(outside, "rules.go.yaml")
    spelt = os.path.join(outside, ".", "rules.yaml")
    climbing = os.path.join(outside, "..", os.path.basename(outside), "rules.yaml")

    def one(view):
        assert view.content(shared, None, False, None, None) == b"this machine's\n"
        assert view.leads_outside() == [] and view.outside == [cli_side_view.Outside(shared, shared, None)]
        assert view.read_outside() == [_is_read_outside(view, shared)]

    def more(view):
        for path in (shared, shared, spelt, climbing, family):
            view.content(path, None, False, None, None)
        assert view.leads_outside() == []
        assert view.read_outside() == [_is_read_outside(view, shared), _is_read_outside(view, family)]
    for typed in ((shared,), ()):
        ask_each(one, *typed)
        ask_each(more, *typed)


def test_a_file_a_link_of_the_side_leads_to_has_the_sentence_of_the_link_alone(beside, ask_each):
    """P3; and where the same file is read by its own path too, each reading has its own sentence"""
    repo, _, outside = beside
    shared, link = os.path.join(outside, "rules.yaml"), os.path.join(repo, ".headrace/rules.yaml")

    def by_the_link(view):
        said = [f".headrace/rules.yaml on {view.name} leads outside the repository, where nothing has a revision: read as this "
                f"machine has it"]
        assert view.content(link, None, False, None, None) == b"this machine's\n"
        assert view.leads_outside() == said and view.read_outside() == []
        view.content(shared, None, False, None, None)
        assert view.leads_outside() == said and view.read_outside() == [_is_read_outside(view, shared)]
    ask_each(by_the_link, shared)


def test_a_path_outside_that_is_asked_and_not_read_has_no_sentence(beside, ask_each):
    """P4, P5: what is there, a listing, a real path, whether a checkout converts it, and a read that failed: no byte was
    handed over"""
    _, _, outside = beside
    shared, missing = os.path.join(outside, "rules.yaml"), os.path.join(outside, "not-there.yaml")
    closed = os.path.join(outside, "closed.yaml")
    with open(closed, "wb") as out:
        out.write(b"closed\n")
    os.chmod(closed, 0)

    def asked_alone(view):
        assert _look(view, shared, True)[0] == _look(view, shared, False)[0] == FILE
        assert _names(view, outside, FAMILY_FILE_NAMES) == ("rules.go.yaml",)
        assert view.real(shared) == shared and view.converted(shared) is None
        assert _content(view, missing, None, False) == ABSENT
        assert _content(view, outside, None, False) == ("IsADirectoryError", "EISDIR")
        if os.geteuid():  # root reads it all the same
            assert _content(view, closed, None, False) == ("PermissionError", "EACCES")
        assert view.read_outside() == view.leads_outside() == []
    ask_each(asked_alone, shared, missing, closed)


def test_a_typed_path_that_comes_back_into_the_repository_is_no_file_outside(beside, ask_each):
    """P6: the words climb out of the top and enter it again: the side's own file is read"""
    repo, _, _ = beside
    back = os.path.join(repo, "..", os.path.basename(repo), "svc", "f")

    def returned(view):
        assert view.content(back, None, False, None, None) == b"x"
        assert view.outside == [] and view.read_outside() == []
    ask_each(returned, back)


def test_on_windows_no_file_outside_is_read_for_a_side(beside, ask_each):
    """P7: the one stated limit, and nothing read, so nothing named"""
    _, _, outside = beside
    shared = os.path.join(outside, "rules.yaml")

    def limited(view):
        assert _content(view, shared, None, False) == ("not told", cli_side_view.NOT_READ_ON_WINDOWS.format(side=view.name))
        assert view.read_outside() == [] and view.outside == []
    ask_each(limited, shared, platform=host.platform_of("win32"))


def test_a_path_through_another_name_of_the_top_enters_by_the_directories_above_it(make_repo, tmp_path):
    """The third road to this machine: where a path a person typed enters the repository when it is spelt through
    another name of the top. Only directories above the top are looked at: the working tree holds a link `conf -> .`
    the change brought, and the revision's own `conf/ci.yaml` is the answer all the same"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"conf/ci.yaml": b"the revision's\n", "ci.yaml": b"the top's\n"}
    revision = _commit(repo, tree)
    alias = os.path.join(tmp_path, "alias")
    os.symlink(repo, alias)
    typed = os.path.join(alias, "conf", "ci.yaml")
    with open(os.path.join(repo, "ci.yaml"), "wb") as out:
        out.write(b"the working tree's\n")
    os.symlink(".", os.path.join(repo, "conf"))  # the change's link: conf/ci.yaml is now the top's ci.yaml on disk
    assert Disk().content(typed, None, False) == b"the working tree's\n"
    places = cli_side_view.places(repo)
    entered = host.enter(places, typed, host.FOLLOWED, host.Links(host.PLATFORM))
    assert entered == host.Entered(host.INSIDE, "conf/ci.yaml", host.BY_THE_DIRECTORIES_ABOVE)
    assert host.enter(places, os.path.join(repo, "conf/ci.yaml"), host.FOLLOWED,
                      host.Links(host.PLATFORM)).by == host.BY_TEXT
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert view.content(typed, None, False, None, None) == b"the revision's\n"
            assert view.real(typed) == os.path.join(repo, "conf", "ci.yaml")
            assert view.outside == []
    finally:
        objects.close()
    _checkout(repo, revision)
    assert Disk().content(typed, None, False) == b"the revision's\n"


def test_a_project_named_through_another_name_of_the_top_is_entered_by_its_text(make_repo, tmp_path):
    """The project is named through a link above the top: this machine says at the question where that spelling enters
    the repository, by the directories above it, and every answer is the checkout's, asked under that spelling"""
    repo = os.fspath(make_repo({}, commit=False))
    alias = os.path.join(tmp_path, "named")
    os.symlink(repo, alias)
    tree = {".headrace/rules.yaml": To(os.path.join(alias, "shared/rules.yaml")), "shared/rules.yaml": RULES,
            "svc/f": b"x"}
    revision = _commit(repo, tree)
    places = cli_side_view.places(alias)
    assert (places.project, places.top, places.prefix) == (alias, repo, "")
    assert host.enter(places, os.path.join(alias, "svc/f"), host.FOLLOWED, host.Links(host.PLATFORM)) == host.Entered(
        host.INSIDE, "svc/f", host.BY_THE_DIRECTORIES_ABOVE)
    rels = [os.path.join(alias, rel) if rel else alias for rel in asked(tree)]
    side, disk, _ = two_roads(repo, tree, revision, rels, places=places)
    found = differences(side, disk)
    assert not found, "\n".join(f"{key}: the side {side_s!r}, the checkout {disk_s!r}"
                                for key, (side_s, disk_s) in sorted(found.items())[:40])


def test_a_project_below_the_top_is_asked_under_its_own_place(make_repo):
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"svc/.headrace/rules.yaml": To("../../shared/rules.yaml"), "shared/rules.yaml": RULES, "svc/f": b"x"}
    revision = _commit(repo, tree)
    os.makedirs(os.path.join(repo, "svc"))
    places = cli_side_view.places(os.path.join(repo, "svc"))
    assert (places.project, places.top, places.prefix) == (os.path.join(repo, "svc"), repo, "svc/")
    side, disk, _ = two_roads(repo, tree, revision, asked(tree), places=places)
    assert not differences(side, disk)


def test_a_link_of_the_working_tree_on_the_projects_own_path_decides_no_path_of_a_side(make_repo, monkeypatch):
    """The look's k1bs-1, and the lead's ruling of 2026-12-23: the path of a side is the path AS TYPED, read in the
    side's own tree. The revision holds `svc/.headrace/rules.yaml`; the change moves the code to `loose/` and leaves
    `svc -> loose`, a link the change writes. git's own prefix for the project is the physical directory's (`loose/`,
    asserted here as the fact the row rests on); the project's place in a side is `svc/`, the words that were typed:
    the revision's view answers its strict file at the asked path, as a checkout of that revision in this place holds
    it, and no entry of the working tree below the top is read on the side's behalf"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"svc/.headrace/rules.yaml": b"strict\n", "svc/f": b"x", "top": b"t"}
    revision = _commit(repo, tree)
    os.makedirs(os.path.join(repo, "loose", ".headrace"))
    with open(os.path.join(repo, "loose", ".headrace", "rules.yaml"), "wb") as out:
        out.write(b"loose\n")
    os.symlink("loose", os.path.join(repo, "svc"))
    typed = os.path.join(repo, "svc")
    asked_path = os.path.join(typed, ".headrace", "rules.yaml")
    assert _git(typed, "rev-parse", "--show-prefix").stdout == b"loose/\n"
    assert Disk().content(asked_path, None, False) == b"loose\n"  # the working tree's own file, link followed
    monkeypatch.chdir(repo)
    for project in (typed, "svc", "./svc/"):  # typed whole, and by its words from the current directory
        places = cli_side_view.places(project)
        objects = Objects(repo)
        try:
            view = SideView(objects, places, "main", Disk(), revision=revision)
            assert view.content(asked_path, None, False, None, None) == b"strict\n", project
            assert _look(view, asked_path, True) == (FILE, 7) and view.real(asked_path) == asked_path, project
            assert _look(view, typed, False) == (DIRECTORY,) and view.outside == [], project
        finally:
            objects.close()
        assert places.prefix in ("svc/", "./svc/"), places
    _checkout(repo, revision)
    assert Disk().content(asked_path, None, False) == b"strict\n" and os.path.realpath(asked_path) == asked_path


def test_a_name_the_side_does_not_hold_before_a_climb_means_nothing_in_the_projects_own_words(make_repo, monkeypatch):
    """The second look's k1bsb-1, and the lead's rulings of 2026-12-23 (made without the designer; the last, section
    12 of brief w120): in the project's own words a `name/..` means nothing, read by its text. A person stands in
    `tools`, a directory the change adds (or two directories down), and runs `check ../svc --base main`: main holds no `tools`,
    and main's strict rules at `svc/` answer, as they did when git's prefix placed the project. A checkout of main
    answers "nothing there" for the same text (it holds no `tools` to climb out of): the one place where the ruling
    leaves the checkout's answer, asserted at the end as the checkout's own. The last spelling ends with such a
    pair (`svc/new`, a directory the change adds, and a climb out of it): the project asked for itself, its last
    name not followed, is still all of the person's words"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"svc/.headrace/rules.yaml": b"strict\n", "svc/f": b"x", "top": b"t"})
    _checkout(repo, revision)
    for added in (("tools", "deep"), ("svc", "new")):
        os.makedirs(os.path.join(repo, *added))
    for standing, project in (("tools", "../svc"), ("tools/deep", "../../svc"), ("tools", "../svc/"),
                              ("tools", "../svc/new/..")):
        monkeypatch.chdir(os.path.join(repo, standing))
        assert _git(project, "rev-parse", "--show-prefix").stdout == b"svc/\n"  # git's own: the directory reached
        places = cli_side_view.places(project)
        asked_path = os.path.join(project, ".headrace", "rules.yaml")
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, places=places).values():
                assert _content(view, asked_path, None, False) == ("bytes", b"strict\n"), (project, view.name)
                assert _look(view, asked_path, True) == (FILE, 7), (project, view.name)
                assert _look(view, project, False) == _look(view, project, True) == (DIRECTORY,), (project, view.name)
                assert _names(view, project, EVERY_NAME) == (".headrace", "f"), (project, view.name)
                assert view.real(asked_path) == os.path.join(repo, "svc", ".headrace", "rules.yaml")
                assert view.outside == []
        finally:
            objects.close()
    monkeypatch.chdir(repo)
    _checkout(repo, revision)  # the place emptied and checked out again: `tools` is gone, as main holds none
    assert _look(Disk(), os.path.join(repo, "tools", "..", "svc", ".headrace", "rules.yaml"), True) == ABSENT
    assert _look(Disk(), os.path.join(repo, "svc", ".headrace", "rules.yaml"), True) == (FILE, 7)


def test_a_persons_words_are_read_by_their_text_where_the_side_holds_a_link_before_the_climb(make_repo, monkeypatch):
    """The twin of the row above, after the lead's ruling of 2026-12-23 (section 12 of brief w120, point 1: the
    exception for a name the side holds as a link is WITHDRAWN). Where the SIDE holds `tools` as a link (to `a/b`),
    the project's own words `tools/../svc` are still `svc`, read by their text, and nothing is looked up for the
    cancelled name: main's strict rules at `svc/` answer. The checkout of the revision reads the same text through
    the link (`a/svc`): the one place the rule leaves the checkout, asserted at the end as the checkout's own. The
    working tree holds a plain directory `tools` there, and decides nothing"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"tools": To("a/b"), "a/b/x": b"x", "a/svc/.headrace/rules.yaml": b"through the link\n",
            "svc/.headrace/rules.yaml": b"strict\n"}
    revision = _commit(repo, tree)
    for made in ("tools", "svc"):  # the working tree's own: two directories, for git to stand in
        os.makedirs(os.path.join(repo, made))
    monkeypatch.chdir(repo)
    project = os.path.join("tools", "..", "svc")
    places = cli_side_view.places(project)
    asked_path = os.path.join(repo, project, ".headrace", "rules.yaml")
    objects = Objects(repo)
    try:
        told = {name: (_look(view, asked_path, True), _content(view, asked_path, None, False), view.real(asked_path))
                for name, view in side_views(repo, revision, objects, places=places).items()}
    finally:
        objects.close()
    _checkout(repo, revision)
    disk = (_look(Disk(), asked_path, True), _content(Disk(), asked_path, None, False), os.path.realpath(asked_path))
    assert told["revision"] == told["index"] == ((FILE, 7), ("bytes", b"strict\n"),
                                                 os.path.join(repo, "svc", ".headrace", "rules.yaml"))
    assert places.prefix == "svc/"
    assert disk == ((FILE, 17), ("bytes", b"through the link\n"),
                    os.path.join(repo, "a", "svc", ".headrace", "rules.yaml"))


def test_every_path_a_person_gives_the_call_is_read_by_the_rule_of_its_own_words(make_repo, monkeypatch):
    """The lead's rulings of 2026-12-23 on the reach of the rule of a typed `name/..` (brief w120, sections 11 and
    12): it holds for the words a PERSON gives the call, all of them: the project's path and every other path
    argument that is placed in a side. A person stands in `tools`, a directory the change adds, and gives `--config
    ../conf/rules.yaml`: main holds no `tools`, and main's own file at `conf/rules.yaml` answers, links followed or
    not, whatever the project is (named by words that begin alike, or whole, with no word of its own below the
    top). The directory of that file is its text's directory (where its family files are listed, as
    config_files.rules_files takes it), and a family file beside it answers too. The same text asked of a view that
    was NOT told it is read as a checkout reads it, "nothing there": the rule is of a person's words, not of every
    path a view is asked, also where that path begins with the project's own words"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"conf/rules.yaml": b"strict\n", "conf/rules.go.yaml": b"size: {}\n", "svc/f": b"x"})
    _checkout(repo, revision)
    os.makedirs(os.path.join(repo, "tools"))
    monkeypatch.chdir(os.path.join(repo, "tools"))
    config, held = os.path.join("..", "conf", "rules.yaml"), os.path.join(repo, "conf", "rules.yaml")
    directory = os.path.dirname(config)
    beside = os.path.join(directory, "rules.go.yaml")
    objects = Objects(repo)
    try:
        for project in (os.path.join("..", "svc"), "..", repo):
            told = cli_side_view.places(project, config)
            for view in side_views(repo, revision, objects, places=told).values():
                assert _content(view, config, None, False) == ("bytes", b"strict\n"), (project, view.name)
                assert _content(view, config, None, True) == ("bytes", b"strict\n"), (project, view.name)
                assert _look(view, config, True) == _look(view, config, False) == (FILE, 7), (project, view.name)
                assert view.real(config) == held, (project, view.name)
                assert _names(view, directory, FAMILY_FILE_NAMES) == ("rules.go.yaml",), (project, view.name)
                assert _look(view, directory, False) == (DIRECTORY,), (project, view.name)
                assert _content(view, beside, None, False) == ("bytes", b"size: {}\n"), (project, view.name)
                assert view.outside == [], (project, view.name)
        # a path that was not told is no person's word, though it begins as the project's does (`tools/..`): it is
        # read as a checkout reads it (k1bsc-3 falls with section 12 of brief w120, point 1)
        begins_alike = cli_side_view.places(os.path.join("..", "svc"))
        for view in side_views(repo, revision, objects, places=begins_alike).values():
            assert _look(view, config, True) == ABSENT, view.name
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo)).values():
            assert _look(view, config, True) == _content(view, config, None, False) == ABSENT, view.name
            assert _names(view, directory, FAMILY_FILE_NAMES) == ABSENT, view.name
    finally:
        objects.close()
    monkeypatch.chdir(repo)
    _checkout(repo, revision)  # `tools` is gone, as main holds none: the checkout's own answer for the same text
    assert _look(Disk(), os.path.join(repo, "tools", "..", "conf", "rules.yaml"), True) == ABSENT
    assert _look(Disk(), held, True) == (FILE, 7)


def test_a_links_text_is_read_as_a_checkout_reads_it_where_a_persons_words_lead_to_it(make_repo, monkeypatch):
    """The twin of the row above, and the other half of the ruling: a name the walk itself meets inside a side is
    answered as a checkout answers it. A person's words (`tools/../through`, with `tools` a directory the side does
    not hold) are read by the rule and lead to a link of the side. The link's own text holds a `name/..` too
    (`missing/../x`), which is NOT taken out: nothing is there, as on the checkout, where the same link is asked
    without the person's pair. So it is for a link whose text leaves the repository and comes in again under the
    very spelling the person typed (`back`, an absolute text through `tools/..`): those words are the link's, not
    the person's. A link with a plain text, reached by the same words, is followed"""
    repo = os.fspath(make_repo({}, commit=False))
    texts = {"through": "missing/../x", "back": os.path.join(repo, "tools", "..", "x")}
    tree = {"x": b"the file\n", "plain": To("x")}
    tree.update({name: To(text) for name, text in texts.items()})
    revision = _commit(repo, tree)
    _checkout(repo, revision)
    os.makedirs(os.path.join(repo, "tools"))
    monkeypatch.chdir(repo)
    typed = {name: os.path.join("tools", "..", name) for name in ("plain", *texts)}
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *typed.values())).values():
            assert _look(view, typed["plain"], True) == (FILE, 9), view.name
            assert _look(view, typed["plain"], False) == (LINK, 1), view.name
            for name, text in texts.items():
                assert _look(view, typed[name], False) == (LINK, len(os.fsencode(text))), (view.name, name)
                assert _look(view, typed[name], True) == ABSENT, (view.name, name)
                assert _content(view, typed[name], None, False) == ABSENT, (view.name, name)
            assert view.outside == [], view.name
    finally:
        objects.close()
    _checkout(repo, revision)  # the checkout, each link asked without the person's pair: it holds no `tools` either
    for name, text in texts.items():
        assert _look(Disk(), os.path.join(repo, name), True) == ABSENT, name
        assert _look(Disk(), os.path.join(repo, name), False) == (LINK, len(os.fsencode(text))), name
    assert _look(Disk(), os.path.join(repo, "plain"), True) == (FILE, 9)


def test_a_project_typed_with_a_closing_separator_keeps_it_where_it_is_asked_for_itself(make_repo, monkeypatch):
    """The second look's k1bsb-7: the project typed as `svc/` and asked for itself is `svc/`, links followed or not.
    Where the side holds a FILE named `svc`, both looks answer that it is no directory, as a checkout does"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"svc": b"a file\n", "dir/f": b"x"})
    os.makedirs(os.path.join(repo, "svc"))  # the working tree's own: a directory, for git to stand in
    monkeypatch.chdir(repo)
    typed = "svc" + os.sep
    places = cli_side_view.places(typed)
    assert places.project == os.path.join(repo, "svc") + os.sep
    not_a_directory = ("NotADirectoryError", "ENOTDIR")
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=places).values():
            assert _look(view, typed, True) == _look(view, typed, False) == not_a_directory, view.name
            assert _look(view, "svc", True) == _look(view, "svc", False) == (FILE, 7), view.name
    finally:
        objects.close()
    _checkout(repo, revision)
    assert _look(Disk(), typed, True) == _look(Disk(), typed, False) == not_a_directory


def test_the_two_processes_of_git_end_with_their_reader_whatever_ended_its_use(make_repo):
    """The second look's k1bsb-8: the reader of git's objects is used in a `with`, and both of its processes have
    ended when the block is left, whatever left it: an object git does not hold (the command stops), an interrupt
    in the block, and an interrupt while the first of the two is waited for (the interrupt goes on to the caller;
    that process is ended, and the other is ended all the same)"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"kept": b"kept\n", "gone": b"an object that is removed\n"})
    name = _git(repo, "rev-parse", "HEAD:gone").stdout.decode().strip()
    os.unlink(os.path.join(repo, ".git", "objects", name[:2], name[2:]))
    kept, gone = os.path.join(repo, "kept"), os.path.join(repo, "gone")

    def both_started(objects):
        view = side_views(repo, revision, objects)["revision"]
        assert _look(view, kept, True) == (FILE, 5)  # the process of kinds and sizes
        assert view.content(kept, None, False, None, None) == b"kept\n"  # the process of contents
        assert objects.contents.process is not None and objects.kinds.process is not None
        return view, [objects.contents.process, objects.kinds.process]

    with pytest.raises(CannotRead):
        with Objects(repo) as objects:
            view, started = both_started(objects)
            view.content(gone, None, False, None, None)
    assert [process.poll() is not None for process in started] == [True, True]
    assert (objects.contents.process, objects.kinds.process) == (None, None)

    with pytest.raises(KeyboardInterrupt):
        with Objects(repo) as objects:
            view, started = both_started(objects)
            raise KeyboardInterrupt
    assert [process.poll() is not None for process in started] == [True, True]
    assert (objects.contents.process, objects.kinds.process) == (None, None)

    with pytest.raises(KeyboardInterrupt):
        with Objects(repo) as objects:
            view, started = both_started(objects)
            wait = started[0].wait

            def interrupted(*args, **named):
                started[0].wait = wait  # once: the interrupt of a person, while the first process is waited for
                raise KeyboardInterrupt
            started[0].wait = interrupted
    assert started[1].poll() is not None, "the second process was left un-waited by an interrupt in the first wait"
    assert started[0].poll() is not None, "the first process was left by the interrupt in its own wait"
    assert (objects.contents.process, objects.kinds.process) == (None, None)


def test_a_path_typed_in_another_spelling_of_the_top_is_one_path_to_every_question(make_repo, tmp_path):
    """The look's k1bs-2: where a path enters the repository is decided once (host.enter), for `real` as for `look`
    and `content`. The top's directory is typed in another letter case, and the working tree holds the change's link
    `conf -> .`: on a volume that folds letter case the path is the revision's `conf/ci.yaml` by the top's identity,
    to all three questions, and `real` is what os.path.realpath answers on the checkout (the name as it was typed);
    on a volume that tells letter case apart nothing is there, on both roads"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"conf/ci.yaml": b"the revision's\n", "ci.yaml": b"the top's\n"}
    revision = _commit(repo, tree)
    with open(os.path.join(repo, "ci.yaml"), "wb") as out:
        out.write(b"the working tree's\n")
    os.symlink(".", os.path.join(repo, "conf"))  # the change's link
    typed = os.path.join(os.path.dirname(repo), os.path.basename(repo).upper(), "conf", "ci.yaml")
    folds = _volume_folds(os.fspath(tmp_path))[0]
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        told = {name: (_look(view, typed, True), _content(view, typed, None, False), view.real(typed))
                for name, view in views.items()}
        recorded = [view.outside for view in views.values()]
    finally:
        objects.close()
    _checkout(repo, revision)
    disk = (_look(Disk(), typed, True), _content(Disk(), typed, None, False), os.path.realpath(typed))
    assert told["revision"] == disk and told["index"] == disk
    if folds:
        assert disk == ((FILE, 15), ("bytes", b"the revision's\n"), typed) and recorded == [[], []]
    else:
        assert disk == (ABSENT, ABSENT, typed)


def test_where_a_path_really_lies_begins_with_the_top_as_its_words_reached_it(make_repo, tmp_path):
    """`real` answers with the top as the reading reached it (the lead's ruling R1 of 2026-12-24): what
    os.path.realpath gives for the words up to the top, every link followed and a plain name spelt as it was typed;
    so too where the words climb out of the top and come in again, told to the run or not. The rows need two
    spellings of one directory, so they hold on a volume that folds letter case. On one that tells letter case apart
    they do not apply, since another letter case is another name there and no name of the top: that is asserted, and
    `real` and os.path.realpath still answer alike"""
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    capitals = os.path.join(parent, os.path.basename(repo).upper())
    above = os.path.join(os.path.dirname(parent), os.path.basename(parent).upper())
    assert capitals != repo and above != parent
    spelt, through = os.path.join(parent, "spelt"), os.path.join(parent, "through")
    os.symlink(capitals, spelt)
    os.symlink(parent, through)
    revision = _commit(repo, {"conf/ci.yaml": b"x", "near": To("conf"), "far": To(os.path.join(repo, "conf"))})
    held = os.path.join("conf", "ci.yaml")
    words = {os.path.join(capitals, held): os.path.join(capitals, held),
             capitals: capitals,
             os.path.join(capitals, "near", "ci.yaml"): os.path.join(capitals, held),
             os.path.join(capitals, "far", "ci.yaml"): os.path.join(repo, held),  # the link's own text spells the top
             os.path.join(spelt, held): os.path.join(capitals, held),
             os.path.join(through, "repo", held): os.path.join(repo, held),
             os.path.join(above, "repo", held): os.path.join(above, "repo", held),
             os.path.join(above, "repo", "..", "repo", held): os.path.join(above, "repo", held),
             os.path.join(above, "repo", "..", "REPO", held): os.path.join(above, "REPO", held)}
    objects = Objects(repo)
    try:
        told = {(name, known): {asked_path: view.real(asked_path) for asked_path in words}
                for known, places in (("told", cli_side_view.places(repo, *words)),
                                      ("not told", cli_side_view.places(repo)))
                for name, view in side_views(repo, revision, objects, places=places).items()}
    finally:
        objects.close()
    _checkout(repo, revision)
    disk = {asked_path: os.path.realpath(asked_path) for asked_path in words}
    for who, real in told.items():
        assert real == disk, who
    if _volume_folds(os.fspath(tmp_path))[0]:
        assert disk == words
        places = cli_side_view.places(repo)
        reached = {way: host.enter(places, os.path.join(capitals, held), way, host.Links(host.PLATFORM)).top
                   for way in (host.REAL, host.FOLLOWED, host.NOT_FOLLOWED)}
        assert reached == {host.REAL: capitals, host.FOLLOWED: "", host.NOT_FOLLOWED: ""}
    else:
        print(f"DOES NOT APPLY: this volume tells letter case apart, so {capitals} is no name of the top {repo}")
        assert _look(Disk(), capitals, True) == _look(Disk(), above, True) == ABSENT


def test_a_top_whose_path_holds_a_newline_is_taken_whole(make_repo):
    """The look's k1bs-7: git's answer is one path closed by one newline; a newline inside it is the path's own"""
    repo = os.fspath(make_repo({}, commit=False, name="a top\nof two lines"))
    revision = _commit(repo, {".headrace/rules.yaml": RULES})
    places = cli_side_view.places(repo)
    assert (places.top, places.prefix, places.identity is not None) == (repo, "", True)
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _answer(view, repo, ".headrace/rules.yaml", "content") == ("bytes", RULES)
    finally:
        objects.close()


def test_a_look_learns_a_size_from_git_without_the_bytes(make_repo, monkeypatch):
    """The look's k1bs-4 (3): `look` asks git for an object's kind and size alone (cat-file --batch-check), so that a
    file can be refused by its size before its bytes cross the pipe; only `content` asks for bytes. A link whose
    "text" is the same two megabytes is no path, said by its size alone: its bytes do not cross the pipe either"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"big": b"b" * (2 * MB), "to-big": To("big"), "huge": To(b"b" * (2 * MB)), "dir/f": b"x"})
    blob = _git(repo, "rev-parse", revision + ":big").stdout.decode().strip()
    sent, ask = [], Objects._content

    def counted(self, name, keep, *more, **named):
        sent.append(name)
        return ask(self, name, keep, *more, **named)
    monkeypatch.setattr(Objects, "_content", counted)
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _look(view, os.path.join(repo, "big"), True) == (FILE, 2 * MB)
            assert _look(view, os.path.join(repo, "to-big"), True) == (FILE, 2 * MB)
            assert _look(view, os.path.join(repo, "huge"), True) == ("not told", cli_side_view.NO_PATH)
            assert blob not in sent, "the bytes of a file crossed the pipe for a look"
        assert view.content(os.path.join(repo, "big"), 3, False, None, None) == b"bbb" and blob in sent
        assert len(view.content(os.path.join(repo, "big"), None, False, None, None)) == 2 * MB
        assert sum(1 for key in objects._kept if blob in key) == 1, "what is read of a blob is held once, by its id"
    finally:
        objects.close()


def test_the_trees_one_view_reads_in_a_run_are_bounded_together(make_repo, monkeypatch):
    """The look's k1bs-4 (1, 2): a row of the table of limits bounds the bytes of the trees ONE view reads in a run.
    Past it the view answers as it answers any limit, with the record of the cut, never "nothing there": a tree it
    has not read is not told; what it has read stays answered. The index's view reads no tree and is not bounded so"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {f"d{number}/f{number}": b"x" for number in range(4)})
    row = budgets._NAMED["trees a side reads"]
    assert row.limit == 64 * MB
    bound = sum(int(_git(repo, "cat-file", "-s", revision + name).stdout.decode().strip())
                for name in ("^{tree}", ":d0", ":d1"))
    monkeypatch.setitem(budgets._NAMED, "trees a side reads", row._replace(limit=bound))
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        view = views["revision"]
        assert [_answer(view, repo, f"d{number}/f{number}") for number in (0, 1)] == [(FILE, 1), (FILE, 1)]
        not_told = view.look(os.path.join(repo, "d2/f2"), True).error
        assert isinstance(not_told, Untold) and not_told.reason == f"more than {bound} bytes of directories read from git"
        assert (not_told.cut.rule, not_told.cut.limit) == ("trees a side reads", bound)
        assert not_told.cut.note() == f"d2: {not_told.reason}; what HEAD holds there is not told"
        assert _answer(view, repo, "d3/f3") == ("not told", not_told.reason)
        assert _answer(view, repo, "d0/f0") == (FILE, 1) and _answer(view, repo, "d2") == (DIRECTORY,)
        assert _answer(view, repo, "", "names") == ("d0", "d1", "d2", "d3")
        assert [_answer(views["index"], repo, f"d{number}/f{number}") for number in range(4)] == [(FILE, 1)] * 4
    finally:
        objects.close()


def test_a_tree_is_read_and_parsed_once_a_run_for_every_view_of_it(make_repo, monkeypatch):
    """The look's k1bs-4 (2): what is read is held by the object's id, once for all views of a run: two views of one
    revision parse each tree once between them, and the bytes of a tree are not kept beside its entries"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"dir/f": b"x", "dir/sub/g": b"y"})
    parsed, parse = [], cli_side_objects.tree_entries

    def counted(data, width):
        parsed.append(len(data))
        return parse(data, width)
    monkeypatch.setattr(cli_side_objects, "tree_entries", counted)
    monkeypatch.setattr(cli_side_view, "tree_entries", counted, raising=False)
    objects, places = Objects(repo), cli_side_view.places(repo)
    try:
        for shown in ("HEAD", "main"):
            view = SideView(objects, places, shown, Disk(), revision=revision)
            assert _look(view, os.path.join(repo, "dir/sub/g"), True) == (FILE, 1)
        assert len(parsed) == 3, parsed  # the top, dir and dir/sub: once each, for both views
        assert not [kind for kind, _, _ in objects._kept.values() if kind == "tree"]
    finally:
        objects.close()


def test_a_git_that_cannot_list_the_index_stops_with_cannot_read(tmp_path, monkeypatch):
    """The look's k1bs-12: the listing of the index says a failing git as every other question of the view does"""
    monkeypatch.setenv("GIT_DIR", os.path.join(tmp_path, "no git directory here"))
    with pytest.raises(CannotRead) as stopped:
        index_entries(os.fspath(tmp_path))
    assert "cannot read the rule sets this change is judged by: git failed: " in str(stopped.value)


def test_a_limit_says_which_limit_it_is_and_the_names_it_is_about(make_repo):
    """The look's k1bs-10: a limit carries its kind and the names its reason holds, set where it is raised, so that
    what a result says of the way forward does not turn on a sentence"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"sub": SUBMODULE, ".headrace/rules.yaml": RULES, ".headrace/RULES.yaml": b"other\n", "odd": To(b"")}
    revision = _commit(repo, tree)
    _record(repo, "core.ignorecase", "true")
    objects = Objects(repo)
    try:
        view = side_views(repo, revision, objects)["revision"]
        told = [view.look(os.path.join(repo, rel), True).error for rel in ("sub/f", ".headrace/rules.yaml", "odd")]
    finally:
        objects.close()
    assert [(type(limit), limit.kind, limit.names) for limit in told] == [
        (Untold, cli_side_view.IN_SUBMODULE, ("sub",)),
        (Untold, cli_side_view.TWIN, (".headrace/rules.yaml", ".headrace/RULES.yaml")),
        (Untold, cli_side_view.NOT_A_PATH, ("odd",))]


def test_where_a_path_really_lies_is_answered_for_a_path_no_system_takes(make_repo):
    """The look's k1bs-12: `real` never raises but for an object git does not hold. A name no file can have (a lone
    surrogate, which the system's encoding refuses) stands as it is, and what comes after it is still read"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"dir/f": b"x", "to-dir": To("dir")})
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert view.real(os.path.join(repo, "\ud800")) == os.path.join(repo, "\ud800")
            assert view.real(os.path.join(repo, "to-dir", "\ud800", "..", "f")) == os.path.join(repo, "dir", "f")
            assert isinstance(view.look(os.path.join(repo, "\ud800"), True).error, ValueError)  # as os.stat answers
    finally:
        objects.close()


def test_an_empty_directory_git_holds_is_no_directory_of_a_side(make_repo):
    """The look's k1bs-6 (a): a tree that holds the EMPTY tree as an entry (git can write one). A checkout makes no
    directory of it and an index read from the commit lists no such name: the revision's view holds nothing there, as
    its checkout and as the index's view do, whatever the working tree holds at the place"""
    repo = os.fspath(make_repo({}, commit=False))
    empty = _git(repo, "mktree", stdin=b"").stdout.strip()
    blob = _git(repo, "hash-object", "-w", "--stdin", stdin=b"x").stdout.strip()
    listed = b"040000 tree " + empty + b"\tdir" + NUL + b"100644 blob " + blob + b"\tfile" + NUL
    top = _git(repo, "mktree", "-z", stdin=listed).stdout.decode().strip()
    revision = _git(repo, "commit-tree", "-m", "an empty tree as an entry", top).stdout.decode().strip()
    _git(repo, "read-tree", revision)
    assert _git(repo, "ls-tree", revision).stdout.count(b"\n") == 2  # the fact of git: the commit holds both entries
    states = {"file": b"x", "dir/held-by-the-working-tree-alone": b"w"}
    rels = ["", "dir", "dir/", "dir/more", "dir/..", "file"]
    side, disk, _ = two_roads(repo, states, revision, rels)
    assert not differences(side, disk)
    assert side["dir"]["look"] == ABSENT and side[""]["names"] == ("file",)


def test_a_link_whose_target_the_side_does_not_hold_names_the_place_it_leads_to(make_repo):
    """D3, as far as the side's own answer goes: the revision's link leads to a place the revision does not hold and
    the index does. The revision's view says nothing is there, and names the link and the place its text leads to;
    a name missing in a directory the walk reached through a link is no such place"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {".headrace/rules.yaml": To("../conf/local-rules.yaml"), "hr": To("conf/hr"), "conf/hr/rules.yaml": RULES}
    revision = _commit(repo, tree)
    _stage(repo, {"conf/local-rules.yaml": b"staged by the change\n"})
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        told = views["revision"].look(os.path.join(repo, ".headrace/rules.yaml"), True)
        assert isinstance(told.error, FileNotFoundError) and told.error.errno == errno.ENOENT
        assert (told.error.link, told.error.place) == (".headrace/rules.yaml", "conf/local-rules.yaml")
        direct = views["revision"].look(os.path.join(repo, "hr/rules.go.yaml"), True)
        assert isinstance(direct.error, FileNotFoundError) and getattr(direct.error, "link", None) is None
        assert _answer(views["index"], repo, ".headrace/rules.yaml", "content") == ("bytes", b"staged by the change\n")
    finally:
        objects.close()


# ---------------- the first road to this machine (the designer's condition 4 of 2026-12-22): a file nobody in git holds.
# ---------------- Who holds the target of a link that a side does not hold (SideView.target_of)

NOBODY_HOLDS_IT = "not compared: a file nobody in git holds (the link's target)"  # the designer's words
TO_THE_LOCAL_RULES, LOCAL = {".headrace/rules.yaml": To("../conf/local-rules.yaml"), "x": b"x"}, "conf/local-rules.yaml"
STAGED = b"staged by the change\n"


def _revision_of(repo, tree) -> str:
    """A commit that holds the entries of tree and no other; the index is left holding the same"""
    _git(repo, "read-tree", "--empty")
    return _commit(repo, tree)


def _nothing_there(view, repo, rel=".headrace/rules.yaml", place=LOCAL):
    """The error of a question whose link leads to a place the side does not hold, as it was before anybody asked who
    does: nothing there, with the link and the place, and no question put to this machine"""
    error = view.look(os.path.join(repo, rel), True).error
    assert isinstance(error, cli_side_view.NothingThere) and (error.link, error.place) == (rel, place), error
    assert _content(view, os.path.join(repo, rel), None, False) == ABSENT and view.outside == []
    return error


def _target(repo, revision, rel=".headrace/rules.yaml", place=LOCAL, places=None):
    """What the revision's side says of the link's target, the index being the one other side of the run"""
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects, places=places)
        met = _nothing_there(views["revision"], repo, rel, place)
        told = views["revision"].target_of(met, [views["index"]])
        assert (told.link, told.place) == (rel, place)
        assert [view.outside for view in views.values()] == [[], []]  # asking who holds it is no question of a loader
        return told
    finally:
        objects.close()


def _is_nobodys(told) -> None:
    assert (told.holder, told.side, told.sentence) == (cli_side_view.NOBODY, None, NOBODY_HOLDS_IT), told


# Where the change holds the target. These words are ours, and depart from the designer's; he has accepted them
# by name, for the state in which they are true (correction 1 of the file of 2026-12-29, his letter of that day)
THE_CHANGE_HOLDS_IT = "not compared: the base does not hold the link's target, the change does"


def _is_the_changes(told, how, side="the index") -> None:
    """Another side holds it, and the sentence says so where that side is the index, asked for by a revision, and holds an entry
    at the place itself. Where something of it stands on the way, or a revision holds it, "the change does" is not true, and no
    sentence is given"""
    sentence = THE_CHANGE_HOLDS_IT if how == cli_side_view.HOLDS_AN_ENTRY and side == "the index" else None
    assert (told.holder, told.how, told.side, told.sentence) == (cli_side_view.ANOTHER, how, side, sentence), told


def _is_not_told(told, reason, side="the index") -> None:
    assert (told.holder, told.side) == (cli_side_view.CANNOT_BE_TOLD, side), told
    assert told.sentence == (f"not compared: whether git holds {told.place}, the target of {told.link}, cannot be told "
                             f"({reason})"), told


def _on_the_disk(repo, path=LOCAL, data=b"on the disk alone\n") -> None:
    full = os.path.join(repo, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as out:
        out.write(data)


@pytest.mark.parametrize("on_the_disk", ["ignored", "not ignored", "nowhere"])
def test_a_target_on_the_disk_alone_is_a_file_nobody_in_git_holds(make_repo, on_the_disk):
    """H1 and H2: the first road. The target lies on the disk and git holds it on no side, or it is nowhere: every side says
    "nothing there" with the link and the place, never the disk's bytes, and beside it the designer's own words"""
    repo = os.fspath(make_repo({}, commit=False))
    ignored = {".gitignore": b"conf/\n"} if on_the_disk == "ignored" else {}
    revision = _commit(repo, dict(TO_THE_LOCAL_RULES, **ignored))
    _checkout(repo, revision)
    if on_the_disk != "nowhere":
        _on_the_disk(repo)
        assert _content(Disk(), os.path.join(repo, ".headrace/rules.yaml"), None, False)[0] == "bytes"
        shown = _git(repo, "status", "--porcelain", "--untracked-files=all").stdout
        assert (LOCAL.encode() in shown) == (on_the_disk == "not ignored"), shown
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        for one, other in (("revision", "index"), ("index", "revision")):
            met = _nothing_there(views[one], repo)
            _is_nobodys(views[one].target_of(met, [views[other]]))
            assert views[one].outside == [] and views[one].leads_outside() == [], one
    finally:
        objects.close()


@pytest.mark.parametrize("on_the_disk", [True, False])
def test_a_target_the_change_holds_is_another_sides_and_never_nobodys(make_repo, on_the_disk):
    """H3: the change stages the target. The revision's side goes on saying "nothing there" and reads no byte of it"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _stage(repo, {LOCAL: STAGED})
    if on_the_disk:
        _on_the_disk(repo)
    _is_the_changes(_target(repo, revision), cli_side_view.HOLDS_AN_ENTRY)


@pytest.mark.parametrize("asked", ["main", "the index"])
def test_a_target_that_head_alone_holds_is_not_said_to_be_the_changes(make_repo, asked):
    """The look of 2026-12-29 at order w179, L-3: HEAD holds the link and its target, and the index has deleted the target. main
    holds the link alone. Whoever is asked, another side holds the target; and "the change does" would be untrue of main, and
    the reverse of the truth of the index"""
    repo = os.fspath(make_repo({}, commit=False))
    committed = _revision_of(repo, dict(TO_THE_LOCAL_RULES, **{LOCAL: STAGED}))
    main = _revision_of(repo, TO_THE_LOCAL_RULES)  # the index goes on holding this: the link, and not its target
    objects = Objects(repo)
    try:
        views = side_views(repo, main, objects)
        head = SideView(objects, cli_side_view.places(repo), "HEAD", Disk(), revision=committed)
        side, others = ((views["revision"], [views["index"], head]) if asked == "main" else (views["index"], [head]))
        met = _nothing_there(side, repo)
        for turned in (others, others[::-1]):
            _is_the_changes(side.target_of(met, turned), cli_side_view.HOLDS_AN_ENTRY, side="HEAD")
    finally:
        objects.close()


@pytest.mark.parametrize("turned", [False, True], ids=["the index first", "HEAD first"])
def test_a_target_that_the_index_and_head_hold_is_said_to_be_the_changes_in_either_order(make_repo, turned):
    """The look of 2026-12-29 at order w179's second sitting, R3: main holds the link alone, and HEAD and the index hold its
    target too. "The change does" is true, whichever of the two sides is handed in first"""
    repo = os.fspath(make_repo({}, commit=False))
    main = _revision_of(repo, TO_THE_LOCAL_RULES)
    committed = _commit(repo, dict(TO_THE_LOCAL_RULES, **{LOCAL: STAGED}))  # the index goes on holding this
    objects = Objects(repo)
    try:
        head, index = side_views(repo, committed, objects).values()
        side = SideView(objects, cli_side_view.places(repo), "main", Disk(), revision=main)
        others = [head, index] if turned else [index, head]
        _is_the_changes(side.target_of(_nothing_there(side, repo), others), cli_side_view.HOLDS_AN_ENTRY)
    finally:
        objects.close()


@pytest.mark.parametrize("entry", [To("nowhere"), {LOCAL + "/more": b"x"}, SUBMODULE],
                         ids=["a link", "a directory", "a submodule"])
def test_an_entry_of_any_kind_at_the_place_is_the_other_sides(make_repo, entry):
    """Rule 5: what stands there is asked with its last name not followed, and any kind of entry is one"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _stage(repo, entry if isinstance(entry, dict) else {LOCAL: entry})
    _is_the_changes(_target(repo, revision), cli_side_view.HOLDS_AN_ENTRY)


def test_a_target_only_announced_to_git_is_nobodys(make_repo):
    """H4: `git add -N` of the target. No commit records such an entry, so nobody in git holds the file"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _on_the_disk(repo)
    _git(repo, "add", "-N", LOCAL)
    assert LOCAL.encode() in _git(repo, "ls-files").stdout  # the fact of git: the index lists it
    _is_nobodys(_target(repo, revision))


# H5, H6: (what the change holds at `conf`, how the record says it)
ON_THE_WAY = {
    "a link that leads out": (To("../outside"), "LEAVES_THE_REPOSITORY"),
    "a link that leads out, to nothing": (To("../not-there"), "LEAVES_THE_REPOSITORY"),
    "a link that leads out, to a loop": (To("../round"), "LEAVES_THE_REPOSITORY"),
    "a link to nothing": (To("nowhere"), "STANDS_ON_THE_WAY"),
    "a link to itself": (To("conf"), "STANDS_ON_THE_WAY"),
    "a file": (b"a file\n", "STANDS_ON_THE_WAY"),
    "a link to a file": (To("x"), "STANDS_ON_THE_WAY"),
    "a link to a directory that holds the name": (To("settings"), "STANDS_ON_THE_WAY"),
    "a link to a directory without the name": (To("tools"), "STANDS_ON_THE_WAY"),
}


@pytest.mark.parametrize("name", list(ON_THE_WAY))
def test_what_the_change_puts_on_the_way_to_the_target_decides_what_is_found_there(make_repo, tmp_path, name):
    """H5 and H6: the change holds no entry at the place, but a link or a file of it stands on the way, so it decides what a
    reader of the disk would find there. That is never "nobody holds it" """
    repo = os.fspath(make_repo({}, commit=False))
    _outside(os.fspath(tmp_path))
    os.symlink("round", os.path.join(tmp_path, "round"))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    entry, how = ON_THE_WAY[name]
    _stage(repo, {"conf": entry, "settings/local-rules.yaml": STAGED, "tools/x": b"x"})
    _is_the_changes(_target(repo, revision), getattr(cli_side_view, how))


def test_a_target_in_a_submodule_of_the_change_is_not_told(make_repo):
    """H7: what a submodule holds, git does not say here; that is no "nobody holds it" """
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _stage(repo, {"conf": SUBMODULE})
    _is_not_told(_target(repo, revision), SUBMODULE_ON_THE_WAY)


def test_a_target_whose_name_the_system_does_not_take_is_not_told_in_the_systems_words(make_repo):
    """Rule 6: an error that is neither "nothing there" nor something on the way"""
    repo = os.fspath(make_repo({}, commit=False))
    place = "conf/" + "n" * 256
    revision = _commit(repo, {".headrace/rules.yaml": To("../" + place), "x": b"x"})
    _stage(repo, {"conf/other": b"x"})
    _is_not_told(_target(repo, revision, place=place), os.strerror(errno.ENAMETOOLONG))


def test_a_target_held_in_another_letter_case_is_judged_by_gits_record_of_the_volume(make_repo):
    """H8: the change holds the target in another letter case alone. With core.ignorecase true that entry is what a checkout
    loads; not set, it is not known whether the volume folds; false, the two are two names, and nobody holds the one asked.
    The last is right by git's record, and on a volume that folds all the same it is the ONE KNOWN BLIND SPOT of the
    designer's condition 3 (a repository moved to another volume): the disk then gives the change's file by that name"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _stage(repo, {"conf/Local-Rules.yaml": STAGED})
    _record(repo, "core.ignorecase", "true")
    _is_the_changes(_target(repo, revision), cli_side_view.HOLDS_AN_ENTRY)
    _record(repo, "core.ignorecase", None)
    _is_not_told(_target(repo, revision), cli_side_view.NOT_RECORDED_ONLY_AS.format(
        other="conf/Local-Rules.yaml", why=cli_side_view.UNSET_KEY.format(key="core.ignorecase")))
    _record(repo, "core.ignorecase", "false")
    _is_nobodys(_target(repo, revision))


CLIMBS = "its text climbs with .. over a name that git does not hold"


@pytest.mark.parametrize("typed", [False, True])
def test_a_text_that_climbs_over_a_name_git_does_not_hold_is_not_told(make_repo, typed):
    """H9, and the second half of H14: `through -> missing/../x`. No side holds `missing`, so every side says "nothing
    there"; but the disk reads `x`, a file the change can write, as soon as somebody makes a directory `missing`. So it is
    not told, and never "nobody". A link's text is no person's words: that a person typed the same path changes nothing"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"through": To("missing/../x"), "x": b"the file\n"})
    _checkout(repo, revision)
    os.makedirs(os.path.join(repo, "missing"))
    assert _content(Disk(), os.path.join(repo, "through"), None, False) == ("bytes", b"the file\n")  # the kernel
    words = os.path.join(repo, "missing/../x")
    places = cli_side_view.places(repo, words) if typed else None
    if typed:
        objects = Objects(repo)
        try:  # the same words as a person's: the entry x
            index = side_views(repo, revision, objects, places=places)["index"]
            assert _content(index, words, None, False) == ("bytes", b"the file\n")
        finally:
            objects.close()
    _is_not_told(_target(repo, revision, "through", "missing/../x", places=places), CLIMBS, side=None)


def test_a_target_a_person_typed_too_is_the_changes_where_the_change_holds_it(make_repo):
    """The first half of H14: the path of H3 typed by a person as well"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _stage(repo, {LOCAL: STAGED})
    places = cli_side_view.places(repo, os.path.join(repo, LOCAL))
    _is_the_changes(_target(repo, revision, places=places), cli_side_view.HOLDS_AN_ENTRY)


def test_a_climb_through_what_the_change_holds_is_the_changes(make_repo):
    """Rules 5 to 7 where the place holds a `..`: a side that holds the names before it is asked as its checkout reads them,
    and what it holds goes before "not told" """
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"through": To("missing/../x")})
    _stage(repo, {"missing/held": b"x", "x": b"the change's\n"})
    _is_the_changes(_target(repo, revision, "through", "missing/../x"), cli_side_view.HOLDS_AN_ENTRY)


# What another side can say of the target, and the tree of a revision that says it
OTHERS = {"holds it": {LOCAL: STAGED}, "nothing there": {"y": b"y"}, "cannot tell": {"conf": SUBMODULE},
          "a file on the way": {"conf": b"a file\n"}}


@pytest.mark.parametrize("one, two, due", [
    ("cannot tell", "holds it", "holds it"), ("nothing there", "holds it", "holds it"),
    ("nothing there", "cannot tell", "cannot tell"), ("a file on the way", "holds it", "holds it"),
    ("cannot tell", "a file on the way", "a file on the way")])
@pytest.mark.parametrize("turned", [False, True])
def test_of_several_sides_the_one_that_holds_it_is_said_before_the_one_that_cannot_tell(make_repo, one, two, due, turned):
    """H10: "another holds it" goes before "not told", and "not told" before "nobody", in whatever order the sides are asked;
    a side with an entry at the place itself is named before one with something on the way"""
    repo = os.fspath(make_repo({}, commit=False))
    revisions = {name: _revision_of(repo, OTHERS[name]) for name in (one, two)}
    revision = _revision_of(repo, TO_THE_LOCAL_RULES)
    objects = Objects(repo)
    try:
        places = cli_side_view.places(repo)
        side = side_views(repo, revision, objects)["revision"]
        others = [SideView(objects, places, name, Disk(), revision=revisions[name]) for name in (one, two)]
        met = _nothing_there(side, repo)
        told = side.target_of(met, others[::-1] if turned else others)
    finally:
        objects.close()
    if due == "cannot tell":
        _is_not_told(told, SUBMODULE_ON_THE_WAY, side=due)
    else:
        _is_the_changes(told, cli_side_view.HOLDS_AN_ENTRY if due == "holds it" else cli_side_view.STANDS_ON_THE_WAY, due)


def test_who_holds_a_target_is_asked_of_some_other_side_and_of_an_error_that_names_a_link(make_repo):
    """H11: "nobody" is no answer of somebody who asked nobody. H12: a name of the asked path itself is no link's target, and
    neither is a file of the side itself on the way to it, for which the side answers "not a directory" """
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, dict(TO_THE_LOCAL_RULES, behind=To("x/more")))
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        side, index = views["revision"], views["index"]
        met = _nothing_there(side, repo)
        for nobody in ([], (), [side], [side, side]):  # the side itself is no other side
            with pytest.raises(ValueError):
                side.target_of(met, nobody)
        assert side.target_of(met, [side, index]) == side.target_of(met, [index])
        plain = side.look(os.path.join(repo, "conf/not-there"), True).error
        assert isinstance(plain, cli_side_view.NothingThere) and plain.link is None
        assert side.target_of(plain, [index]) is None
        behind = side.look(os.path.join(repo, "behind"), True).error
        assert isinstance(behind, cli_side_view.NotADirectoryThere) and (behind.place, behind.link) == ("x", "behind")
        assert side.target_of(behind, [index]) is None
    finally:
        objects.close()


def test_another_view_of_the_same_commit_is_no_other_side(make_repo):
    """The look of 2026-12-29 at order w179, N-1: a second view of the commit that is asked holds what the first one holds, so
    "nobody" would be the answer of somebody who asked nobody; with the index beside it the answer is the index's"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, TO_THE_LOCAL_RULES)
    _stage(repo, {LOCAL: STAGED})
    objects = Objects(repo)
    try:
        side, index = side_views(repo, revision, objects).values()
        again = side_views(repo, revision, objects)["revision"]
        met = _nothing_there(side, repo)
        for others in ([index], [again, index], [index, again]):
            _is_the_changes(side.target_of(met, others), cli_side_view.HOLDS_AN_ENTRY)
        for others in ([again], [side, again]):
            with pytest.raises(ValueError):
                side.target_of(met, others)
    finally:
        objects.close()


# ---------------- Whether a side holds plainly nothing at a path (SideView.holds_nothing_at): what may be read there in its place
# ---------------- turns on it, so whatever lets the side decide what a reader of the disk would find is no "nothing"

# (what the side holds, the path asked, whether the answer is "plainly nothing", what `look` says of the same path)
PLAINLY_NOTHING = {
    "a link on the way, to a directory without the name": ({".headrace": To("tools"), "tools/x": b"x"},
                                                           ".headrace/rules.yaml", False, ABSENT),
    "two links on the way, to a directory without the name": (
        {".headrace": To("mid"), "mid": To("tools"), "tools/x": b"x"}, ".headrace/rules.yaml", False, ABSENT),
    "a link on the way, to the directory it stands in": ({".headrace": To(".")}, ".headrace/rules.yaml", False, ABSENT),
    "a link on the way, to nothing": ({".headrace": To("nowhere")}, ".headrace/rules.yaml", False, ABSENT),
    "a link at the place, to nothing": ({".headrace/rules.yaml": To("nowhere")}, ".headrace/rules.yaml", False, None),
    "a file at the place": ({".headrace/rules.yaml": RULES}, ".headrace/rules.yaml", False, None),
    "a directory at the place": ({".headrace/rules.yaml/x": b"x"}, ".headrace/rules.yaml", False, None),
    "a file on the way": ({".headrace": b"a file\n"}, ".headrace/rules.yaml", False, None),
    "a submodule on the way": ({".headrace": SUBMODULE}, ".headrace/rules.yaml", False, None),
    "a link on the way that leads out": ({".headrace": To("../outside")}, ".headrace/not-there", False, None),
    "a climb over a name that is not there": ({"y": b"y"}, "missing/../rules.yaml", False, ABSENT),
    "a name the system does not take": ({"y": b"y"}, "n" * 256, False, None),
    "a directory without the name": ({".headrace/other.yaml": RULES}, ".headrace/rules.yaml", True, ABSENT),
    "no directory": ({"y": b"y"}, ".headrace/rules.yaml", True, ABSENT),
    "a link beside the way": ({".headrace/other.yaml": To("../tools"), "tools/x": b"x"}, ".headrace/rules.yaml", True, ABSENT),
}


def _holds_nothing_at(repo, revision, rel) -> List[bool]:
    """What the two sides say of rel, the index holding what the revision holds. It is no question of a loader"""
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects).values()
        told = [view.holds_nothing_at(os.path.join(repo, rel)) for view in views]
        assert [view.outside for view in views] == [[], []]
        return told
    finally:
        objects.close()


@pytest.mark.parametrize("name", list(PLAINLY_NOTHING))
def test_a_side_holds_plainly_nothing_only_where_no_link_of_it_was_followed(make_repo, tmp_path, name):
    """The look of 2026-12-29 at order w179, W-1: a caller that took "nothing there" of `look` for "nobody holds it" let a
    link of the change on the way choose which untracked file is read. `look` answers alike with that link and without it"""
    held, rel, due, looked = PLAINLY_NOTHING[name]
    repo = os.fspath(make_repo({}, commit=False))
    _outside(os.fspath(tmp_path))
    revision = _commit(repo, dict(held, z=b"z"))
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():  # what a caller learns without the question
            assert looked is None or _look(view, os.path.join(repo, rel), False) == looked
    finally:
        objects.close()
    assert _holds_nothing_at(repo, revision, rel) == [due, due]


def test_a_letter_case_that_is_not_settled_is_never_plainly_nothing(make_repo):
    """The side holds the name in another letter case alone: by git's record of the volume it is that entry, or it is not
    told, or it is another name (on a volume that folds all the same, the one known blind spot)"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {".headrace/Rules.yaml": RULES})
    for key, due in (("true", False), (None, False), ("false", True)):
        _record(repo, "core.ignorecase", key)
        assert _holds_nothing_at(repo, revision, ".headrace/rules.yaml") == [due, due], key


def test_a_link_above_the_repository_is_no_link_of_the_side(make_repo, tmp_path):
    """The path is asked through a link of this machine that leads to the repository's top: that link is followed before the
    side is asked, and no change can write it"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {".headrace/other.yaml": RULES, "hr": To(".headrace")})
    alias = os.path.join(tmp_path, "alias-of-the-top")
    os.symlink(repo, alias)
    for rel, due in ((".headrace/rules.yaml", True), ("hr/rules.yaml", False), (".headrace/other.yaml", False)):
        assert _holds_nothing_at(repo, revision, os.path.join(alias, rel)) == [due, due], rel


def test_a_git_that_does_not_answer_is_never_plainly_nothing(make_repo, monkeypatch):
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"y": b"y"})

    def failed(*asked, **named):
        raise CannotRead("git failed")
    monkeypatch.setattr(Objects, "tree", failed)
    objects = Objects(repo)
    try:
        side = side_views(repo, revision, objects)["revision"]
        with pytest.raises(CannotRead):
            side.holds_nothing_at(os.path.join(repo, ".headrace/rules.yaml"))
    finally:
        objects.close()


# The mode of an entry of a tree written by hand, and the mode git itself takes it for: by its kind alone, and what is no file,
# no link and no directory is a submodule
ODD_MODES = {"140000": "160000", "10644": "160000", "120777": "120000", "40755": "040000", "100600": "100644", "104644": "100644"}


def _by_hand(repo, mode, on_the_way, oid=None) -> str:
    """A commit whose tree holds an entry of this mode at conf/local-rules.yaml, or at conf, written as it stands (oid: its
    object; None for one of the kind of the mode, which is not empty)"""
    def tree(entry_mode, name, oid):
        data = f"{entry_mode} {name}".encode() + NUL + bytes.fromhex(oid)
        return _git(repo, "hash-object", "-t", "tree", "-w", "--stdin", "--literally", stdin=data).stdout.decode().strip()
    blob = _git(repo, "hash-object", "-w", "--stdin", stdin=b"x").stdout.decode().strip()
    oid = oid or (tree("100644", "local-rules.yaml", blob) if mode.lstrip("0") in ("40755", "40000") else blob)
    top = tree(mode, "conf", oid) if on_the_way else tree("40000", "conf", tree(mode, "local-rules.yaml", oid))
    return _git(repo, "commit-tree", "-m", "by hand", top).stdout.decode().strip()


@pytest.mark.parametrize("on_the_way", [False, True], ids=["at the place", "on the way"])
@pytest.mark.parametrize("mode", list(ODD_MODES))
def test_an_entry_of_an_odd_mode_is_what_git_takes_it_for_and_never_nothing(make_repo, mode, on_the_way):
    """The lead's word of 2026-12-29 on stop 6 of order w179: "nobody holds it" lets the next step read the change's own file,
    so a side must not know less than git. Every answer about such an entry is the one that an entry of the mode git takes it
    for has at the same path; and where git takes it for a submodule, a link's target there is another side's at the place
    itself (rule 5: an entry of any kind), and not told behind it (rule 6: what a submodule holds is not told)"""
    repo = os.fspath(make_repo({}, commit=False))
    base = _commit(repo, TO_THE_LOCAL_RULES)  # the index goes on holding this: nothing at the place
    odd, plain = (_by_hand(repo, each, on_the_way) for each in (mode, ODD_MODES[mode]))
    shown = "conf" if on_the_way else LOCAL
    assert _git(repo, "ls-tree", odd, shown).stdout.startswith(ODD_MODES[mode].encode() + b" ")  # the fact of git
    objects = Objects(repo)
    try:
        places = cli_side_view.places(repo)
        side, index = side_views(repo, base, objects).values()
        head, twin = (SideView(objects, places, "HEAD", Disk(), revision=revision) for revision in (odd, plain))
        for rel in ("", "conf", "conf/", LOCAL, LOCAL + "/more", LOCAL + "/.."):
            assert answers(head, repo, rel) == answers(twin, repo, rel), rel
        assert _answer(head, repo, shown, "look, link not followed") != ABSENT
        met = _nothing_there(side, repo)
        for others in ([head], [index, head], [head, index]):
            told = side.target_of(met, others)
            assert told == side.target_of(met, [twin]) and told.holder != cli_side_view.NOBODY, told
            if ODD_MODES[mode] == "160000":
                if on_the_way:
                    _is_not_told(told, SUBMODULE_ON_THE_WAY, side="HEAD")
                else:
                    _is_the_changes(told, cli_side_view.HOLDS_AN_ENTRY, side="HEAD")
    finally:
        objects.close()


@pytest.mark.parametrize("on_the_way", [False, True], ids=["at the place", "on the way"])
@pytest.mark.parametrize("mode", ["40755", "47777", "240000", "1040000"])
def test_the_empty_tree_under_an_odd_mode_of_a_directory_is_nothing_there(make_repo, mode, on_the_way):
    """The look of 2026-12-29 at order w179, L-2: git takes each of these modes for a directory, and makes no directory of the
    empty tree, whatever number stands before it. Every answer is the one that the same entry has under git's own mode"""
    repo = os.fspath(make_repo({}, commit=False))
    base = _commit(repo, TO_THE_LOCAL_RULES)
    empty = _git(repo, "hash-object", "-t", "tree", "-w", "--stdin", stdin=b"").stdout.decode().strip()
    odd, plain = (_by_hand(repo, each, on_the_way, empty) for each in (mode, "40000"))
    shown = "conf" if on_the_way else LOCAL
    assert _git(repo, "ls-tree", odd, shown).stdout == f"040000 tree {empty}\t{shown}\n".encode()  # the fact of git
    objects = Objects(repo)
    try:
        places = cli_side_view.places(repo)
        side = side_views(repo, base, objects)["revision"]
        head, twin = (SideView(objects, places, "HEAD", Disk(), revision=revision) for revision in (odd, plain))
        met = _nothing_there(side, repo)
        _is_nobodys(side.target_of(met, [twin]))
        for rel in ("", "conf", "conf/", LOCAL, LOCAL + "/more", LOCAL + "/.."):
            assert answers(head, repo, rel) == answers(twin, repo, rel), rel
        assert _answer(head, repo, shown, "look, link not followed") == ABSENT
        assert head.holds_nothing_at(os.path.join(repo, shown))
        _is_nobodys(side.target_of(met, [head]))
    finally:
        objects.close()


def test_another_view_of_the_index_is_no_other_side(make_repo):
    """The look of 2026-12-29 at order w179's second sitting, R4: a second view of the index that is asked holds what the first
    one holds, like a second view of a commit; with HEAD beside it the answer is HEAD's, and for a revision the index is
    another side however many views of it there are"""
    repo = os.fspath(make_repo({}, commit=False))
    committed = _commit(repo, dict(TO_THE_LOCAL_RULES, **{LOCAL: STAGED}))
    main = _revision_of(repo, TO_THE_LOCAL_RULES)  # the index goes on holding this: the link, and not its target
    objects = Objects(repo)
    try:
        head, index = side_views(repo, committed, objects).values()
        base, again = side_views(repo, main, objects).values()
        met = _nothing_there(index, repo)
        for others in ([head], [again, head], [head, again]):
            _is_the_changes(index.target_of(met, others), cli_side_view.HOLDS_AN_ENTRY, side="HEAD")
        _is_nobodys(base.target_of(_nothing_there(base, repo), [index, again]))
        for others in ([again], [index, again]):
            with pytest.raises(ValueError):
                index.target_of(met, others)
    finally:
        objects.close()


def test_a_relative_path_starts_at_the_current_directory(make_repo, monkeypatch):
    repo = os.fspath(make_repo({}, commit=False))
    tree = {".headrace/rules.yaml": To("../shared/rules.yaml"), "shared/rules.yaml": RULES, "svc/f": b"x"}
    revision = _commit(repo, tree)
    _checkout(repo, revision)  # the process stands in a directory of the checkout
    monkeypatch.chdir(os.path.join(repo, "svc"))
    rels = ["f", ".", "..", "../.headrace/rules.yaml", "../shared/../svc/f", "../..", "nothing", "f/", "./f"]
    objects = Objects(repo)
    try:
        told = {name: {rel: answers(view, None, rel) for rel in rels}
                for name, view in side_views(repo, revision, objects).items()}
    finally:
        objects.close()
    disk = {rel: answers(Disk(), None, rel) for rel in rels}
    assert not differences(told["revision"], disk) and not differences(told["index"], disk)
    assert disk["../.headrace/rules.yaml"]["content"] == ("bytes", RULES)


def test_the_index_is_listed_whole_where_git_keeps_it_sparse(make_repo):
    """git may keep a directory outside the sparse checkout as one entry of the index; `git ls-files -s` lists the
    paths below it all the same, so the index's view answers for them as the revision's"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"in/f": b"1", "out/deep/g": b"2", "out/h": To("deep/g"), "top": b"4"}
    revision = _commit(repo, tree)
    _checkout(repo, revision)
    assert _git_at_least(2, 32), "a git without the sparse index: this row asks nothing of it"
    _git(repo, "sparse-checkout", "init", "--cone", "--sparse-index")
    _git(repo, "sparse-checkout", "set", "in")
    assert b"040000" in _git(repo, "ls-files", "-s", "--sparse").stdout, "the index is not sparse"
    told = sides(repo, revision, asked(tree))
    assert not differences(told["index"], told["revision"])
    assert told["index"]["out/h"]["content"] == ("bytes", b"2")


def test_the_index_git_hands_a_hook_is_the_one_read(make_repo, monkeypatch, tmp_path):
    """`git commit -a` and `git commit <path>` hand the hook another index file (GIT_INDEX_FILE): the index's view
    reads that one, its listing and its intents to add alike"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"old\n", "kept": b""})
    _checkout(repo, revision)
    handed = os.path.join(tmp_path, "next-index")
    shutil.copy(os.path.join(repo, ".git", "index"), handed)
    monkeypatch.setenv("GIT_INDEX_FILE", handed)
    _stage(repo, {"f": b"new\n", "added": b""})
    with open(os.path.join(repo, "intended"), "wb"):
        pass
    _git(repo, "add", "-N", "intended")
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects)
        assert _answer(views["index"], repo, "f", "content") == ("bytes", b"new\n")
        assert _answer(views["index"], repo, "", "names") == ("added", "f", "kept")
        assert _answer(views["index"], repo, "added") == (FILE, 0) and _answer(views["index"], repo, "intended") == ABSENT
        assert _answer(views["revision"], repo, "f", "content") == ("bytes", b"old\n")
        assert _answer(views["revision"], repo, "added") == ABSENT
    finally:
        objects.close()
    monkeypatch.delenv("GIT_INDEX_FILE")
    objects = Objects(repo)
    try:
        assert _answer(side_views(repo, revision, objects)["index"], repo, "", "names") == ("f", "kept")
    finally:
        objects.close()


def test_a_repository_of_sha256_objects_answers_alike(make_repo, tmp_path):
    """Object ids of 32 bytes: the trees are read by the width of the revision's own id, and the empty blob that an
    intent to add holds is known by both of its names"""
    make_repo({}, commit=False)  # the environment of the scratch repositories; this row makes its own
    repo = os.path.join(tmp_path, "wide")
    _git(tmp_path, "init", "-q", "--object-format=sha256", repo)
    tree = {".headrace/rules.yaml": To("../shared/rules.yaml"), "shared/rules.yaml": RULES, "empty": b"", "d/e/f": b"x"}
    revision = _commit(repo, tree)
    assert len(revision) == 64
    side, disk, _ = two_roads(repo, tree, revision, asked(tree))
    assert not differences(side, disk)
    with open(os.path.join(repo, "intended"), "wb"):
        pass
    _git(repo, "add", "-N", "intended")
    objects = Objects(repo)
    try:
        index = side_views(repo, revision, objects)["index"]
        assert _answer(index, repo, "intended") == ABSENT and _answer(index, repo, "empty") == (FILE, 0)
    finally:
        objects.close()


def test_git_packs_no_scratch_repository_by_itself(make_repo, tmp_path, monkeypatch):
    """The pictures of the place that two_roads compares hold the git directory, so git must not pack it in between.
    Here is a repository that git 2.54 packs after a commit (two loose objects whose ids begin with 17). The maintenance
    is asked to run in the foreground if it runs at all, so what it did is seen when the commit returns, and nothing is
    waited for; the trace says that the commit starts none, and that it does where the setting is turned round"""
    repo = os.fspath(make_repo({}, commit=False))
    assert _git(repo, "config", "--get", "maintenance.auto").stdout == b"false\n"
    assert _git(repo, "config", "--get", "gc.auto").stdout == b"0\n"
    numbered = (b"%d\n" % number for number in range(1 << 16))
    two = [data for data, _ in zip((data for data in numbered if hashlib.sha1(
        b"blob %d\0" % len(data) + data).hexdigest().startswith("17")), range(2))]
    _stage(repo, {f"f{number}": data for number, data in enumerate(two)})
    objects, trace = os.path.join(repo, ".git", "objects"), os.path.join(tmp_path, "trace")
    monkeypatch.setenv("GIT_TRACE", trace)
    foreground = ("-c", "maintenance.autoDetach=false", "-c", "gc.autoDetach=false")
    _git(repo, *foreground, "commit", "-qm", "with the setting")
    with open(trace, encoding="utf-8") as told:
        assert "maintenance run --auto" not in told.read()
    assert len(os.listdir(os.path.join(objects, "17"))) >= 2 and os.listdir(os.path.join(objects, "pack")) == []
    _git(repo, *foreground, "-c", "maintenance.auto=true", "commit", "--allow-empty", "-qm", "turned round")
    with open(trace, encoding="utf-8") as told:
        assert "maintenance run --auto" in told.read()


def test_the_git_directory_is_no_entry_of_a_side(make_repo):
    """What a checkout holds at its top and no revision does: a side answers that nothing is there by that name"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"x"})
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert view.look(os.path.join(repo, ".git"), True).error.errno == errno.ENOENT
            assert view.names(repo, EVERY_NAME) == Listing(("f",), None)
    finally:
        objects.close()
    assert Disk().look(os.path.join(repo, ".git"), True).kind == DIRECTORY
    assert sorted(Disk().names(repo, EVERY_NAME).names) == [".git"]  # the working tree was never written


NUL = b"\x00"
ALWAYS, BY_HFS, BY_NTFS = "always", "core.protectHFS", "core.protectNTFS"
# (the name of an entry, whether the entry is a link, what makes git refuse to check it out: None where git writes it).
# The judge of each row is git's own checkout, under the record of the two protections set, unset and mixed
NAMES_OF_GIT = [
    (".git", False, ALWAYS), (".GIT", False, ALWAYS), (".Git", False, ALWAYS),
    ("git~1", False, BY_NTFS), ("GIT~1", False, BY_NTFS), (".git ", False, BY_NTFS), (".git.", False, BY_NTFS),
    (".git . .", False, BY_NTFS), ("git~1 .", False, BY_NTFS), (".git:stream", False, BY_NTFS),
    (".GiT.", False, BY_NTFS), ("x\\.git", False, BY_NTFS), ("x\\git~1", False, BY_NTFS),
    (".g\u200cit", False, BY_HFS), ("\u200e.git", False, BY_HFS), (".GIT\ufeff", False, BY_HFS),
    (".gi\u202at", False, BY_HFS), (".\u206fg\u200di\u200ft", False, BY_HFS),
    (".g\u200bit", False, None), (".gitx", False, None), (".gi", False, None), ("git", False, None),
    ("git~2", False, None), ("git~1x", False, None), ("x.git", False, None), (".gitmodules", False, None),
    (".git-x", False, None), ("gitmod~1", False, None), ("x\\y", False, None), (".g\u00eft", False, None),
    (".gitmodules", True, ALWAYS), (".GITMODULES", True, ALWAYS), (".gitModules", True, ALWAYS),
    (".gitmodules ", True, BY_NTFS), (".gitmodules.", True, BY_NTFS), ("gitmod~1", True, BY_NTFS),
    ("GITMOD~4", True, BY_NTFS), ("gi7eba~1", True, BY_NTFS), ("gi7eb~10", True, BY_NTFS),
    (".gitmodule\u200cs", True, BY_HFS), ("\ufeff.GITMODULES", True, BY_HFS),
    ("gitmod~5", True, None), ("gitmod~", True, None), ("gi7eba~0", True, None), (".gitmodulesx", True, None),
    (".gitattributes", True, None), (".gitignore", True, None), ("plain", True, None),
]
PROTECTIONS = [(hfs, ntfs) for hfs in (None, "true", "false") for ntfs in (None, "true", "false")]


def _a_revision_holding(repo, odd: str, link: bool) -> str:
    """A commit whose tree holds, in a directory below the top, an entry of the name odd (a directory with a file,
    or a link to its sibling), a sibling file, and a file at the top: made with `git mktree`, since the index refuses
    a path git does not check out"""
    blob = _git(repo, "hash-object", "-w", "--stdin", stdin=b"x\n").stdout.strip()
    if link:
        entry = b"120000 blob " + _git(repo, "hash-object", "-w", "--stdin", stdin=b"f").stdout.strip()
    else:
        entry = b"040000 tree " + _git(repo, "mktree", "-z", stdin=b"100644 blob " + blob + b"\tconfig" + NUL).stdout.strip()
    outer = _git(repo, "mktree", "-z", stdin=entry + b"\t" + os.fsencode(odd) + NUL + b"100644 blob " + blob + b"\tf"
                 + NUL).stdout.strip()
    top = _git(repo, "mktree", "-z", stdin=b"040000 tree " + outer + b"\touter" + NUL + b"100644 blob " + blob + b"\tg"
               + NUL).stdout.strip()
    return _git(repo, "commit-tree", "-m", "a name of git's own", top.decode()).stdout.decode().strip()


@pytest.mark.parametrize("odd, link, refused_by", NAMES_OF_GIT,
                         ids=[f"{'link ' if link else ''}{odd.encode('unicode_escape').decode()}"
                              for odd, link, _ in NAMES_OF_GIT])
def test_a_name_git_refuses_to_check_out_is_not_told_and_every_other_path_is_answered(make_repo, odd, link, refused_by):
    """The lead's ruling of 2026-12-22 on line S. git checks out NO revision that holds a name it refuses (`.git` in
    any letter case; the forms HFS+ and NTFS take for it where core.protectHFS and core.protectNTFS apply; of a
    link, `.gitmodules` in the same forms): the checkout stops with "invalid path" and writes nothing. The side
    does not search a revision for such a name: where its walk meets one, as the entry looked at or on the way, the
    answer is the limit, with the name; a listing does not hand it over; every other path is answered. A name git
    does write is answered as its checkout holds it. git's own checkout is the judge of which names these are,
    under each of the nine records of the two protections (unset: true on macOS and false elsewhere for HFS;
    true for NTFS)"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _a_revision_holding(repo, odd, link)
    under = f"outer/{odd}/more" if link else f"outer/{odd}/config"
    rels = ["", "g", "outer", "outer/f", f"outer/{odd}", under]
    for hfs, ntfs in PROTECTIONS:
        _record(repo, BY_HFS, hfs)
        _record(repo, BY_NTFS, ntfs)
        refused = refused_by == ALWAYS or (refused_by == BY_HFS and _folds(hfs, sys.platform == "darwin")) or (
            refused_by == BY_NTFS and _folds(ntfs, True))
        _empty(repo)
        _git(repo, "read-tree", "--empty")  # a checkout from nothing: an index that holds the path already is another road
        done = _git(repo, "checkout", "--force", revision, check=False)
        assert (done.returncode != 0 and b"invalid path" in done.stderr and os.listdir(repo) == [".git"]) == refused, (
            hfs, ntfs, done.returncode, done.stderr[-200:])
        objects = Objects(repo)
        try:
            view = side_views(repo, revision, objects)["revision"]
            told = whole(view, repo, rels)
            listed = view.names(os.path.join(repo, "outer"), EVERY_NAME)
        finally:
            objects.close()
        if not refused:
            assert done.returncode == 0, done.stderr
            found = differences(told, whole(Disk(), repo, rels))
            assert not found, (hfs, ntfs, sorted(found.items())[:6])
            continue
        not_told = ("not told", f"a name git refuses to check out: outer/{odd}")
        for rel in (f"outer/{odd}", under):
            for question in ("look", "look, link not followed", "content", "names"):
                assert told[rel][question] == not_told, (hfs, ntfs, rel, question, told[rel][question])
        assert listed == Listing(("f",), None), (hfs, ntfs, listed)
        assert told["outer"]["look"] == (DIRECTORY,) and told["outer/f"]["look"] == told["g"]["look"] == (FILE, 2)
        assert told["outer/f"]["content"] == told["g"]["content"] == ("bytes", b"x\n")


def test_a_hard_link_of_the_working_tree_is_two_files_on_a_side(make_repo):
    """D6: two entries of one blob are two files, as a checkout writes two; a hard link the working tree holds
    between them is the working tree's alone"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {".headrace/rules.yaml": RULES, ".headrace/rules.python.yaml": RULES}
    revision = _commit(repo, tree)
    _checkout(repo, revision)
    os.unlink(os.path.join(repo, ".headrace/rules.python.yaml"))
    os.link(os.path.join(repo, ".headrace/rules.yaml"), os.path.join(repo, ".headrace/rules.python.yaml"))
    rels = sorted(tree)
    assert _one(Disk(), repo, rels, True) == [rels]
    assert sides(repo, revision, rels)["revision"]["one file"] == []
    _checkout(repo, revision)
    assert _one(Disk(), repo, rels, True) == []


# ------------------------------------------------------------------------------------ D7: sizes, caps, large tops

def test_a_file_of_the_baselines_cap_and_one_byte_more(make_repo):
    """64 MiB and 64 MiB and a byte: the size is the object's, and no more than the limit is given"""
    cap = 64 * MB
    tree = {"at": b"b" * cap, "over": b"b" * (cap + 1)}
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    objects = Objects(repo)
    try:
        view = side_views(repo, revision, objects)["revision"]
        assert _answer(view, repo, "at") == (FILE, cap) and _answer(view, repo, "over") == (FILE, cap + 1)
        assert len(view.content(os.path.join(repo, "over"), cap + 1, False, None, None)) == cap + 1
        assert view.content(os.path.join(repo, "over"), 3, False, None, None) == b"bbb"
    finally:
        objects.close()
    _checkout(repo, revision)
    assert _answer(Disk(), repo, "at") == (FILE, cap) and _answer(Disk(), repo, "over") == (FILE, cap + 1)


def test_a_top_of_10001_entries_lists_as_its_checkout(make_repo):
    tree = {f"f{number:05d}": b"x" for number in range(10001)}
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    rels = ["", "f00000", "f10000", "f10001", "f00000/more", "."]
    objects = Objects(repo)
    try:
        told = {name: whole(view, repo, rels) for name, view in side_views(repo, revision, objects).items()}
    finally:
        objects.close()
    _checkout(repo, revision)
    disk = whole(Disk(), repo, rels)
    assert len(disk[""]["names"]) == 10001
    assert not differences(told["revision"], disk) and not differences(told["index"], disk)


# ----------------------------------------------------------------------------------- D8: read as git stores it

def _git_at_least(*wanted) -> bool:
    words = subprocess.run(["git", "version"], capture_output=True, check=True).stdout.decode().split()
    return tuple(int(part) for part in words[2].split(".")[:2] if part.isdigit()) >= wanted


STORED = b"# $Id$\nlayers: []\n"
ATTRIBUTES = {
    "a filter with a command on this machine": (b"rules.yaml filter=upper\n",
                                                "git stores it through the filter upper"),
    "another encoding": (b"rules.yaml working-tree-encoding=UTF-16\n",
                         "git stores it in another encoding than the working tree's"),
    "a filter no command is configured for": (b"rules.yaml filter=nothing\n", None),
    "ident": (b"rules.yaml ident\n", None),
    "line ends": (b"rules.yaml text eol=crlf\n", None),
    "no attribute": (b"other.yaml filter=upper\n", None),
}


def _converted(repo, revision, rel) -> dict:
    """What each side answers to the question of its own attributes for the file: the limit's reason, or None"""
    objects = Objects(repo)
    try:
        found = {}
        for name, view in side_views(repo, revision, objects).items():
            limit = view.converted(os.path.join(repo, rel))
            assert limit is None or isinstance(limit, Untold)
            found[name] = (None if limit is None else limit.reason, view.attributes_not_asked)
        return found
    finally:
        objects.close()


@pytest.mark.parametrize("name", sorted(ATTRIBUTES))
def test_a_file_is_read_as_git_stores_it_and_its_side_says_whether_a_checkout_converts_it(make_repo, name):
    """No filter runs and nothing is converted: `content` gives the stored form, whatever the attributes. Whether
    that is what a checkout holds is a question of its own (SideView.converted), which the comparison of two rule
    sets asks where their bytes differ: where the SIDE's own attributes give the file a filter with a command on this
    machine, or another encoding, it answers a limit with its reason. The working tree's attributes are never
    asked: the answers stay under an attributes file of the working tree's own, and with none"""
    attributes, reason = ATTRIBUTES[name]
    repo = os.fspath(make_repo({}, commit=False))
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    _git(repo, "config", "filter.upper.clean", "tr A-Z a-z")
    tree = {".gitattributes": attributes, "rules.yaml": STORED, "plain.yaml": STORED}
    revision = _commit(repo, tree)
    rels = ["rules.yaml", "plain.yaml", ""]
    side, disk, _ = two_roads(repo, tree, revision, rels)
    found = differences(side, disk)
    _say("attributes: " + name, found)
    assert side["plain.yaml"] == disk["plain.yaml"]
    assert side["rules.yaml"]["content"] == ("bytes", STORED) and side["rules.yaml"]["content, 5 bytes"] == (
        "bytes", STORED[:5])
    asked = _git_at_least(2, 40)  # an older git cannot give a revision's attributes: the stored form, and said so
    expected = {"revision": (reason if asked else None, not asked), "index": (reason, False)}
    assert _converted(repo, revision, "rules.yaml") == expected
    assert _converted(repo, revision, "plain.yaml") == {"revision": (None, not asked), "index": (None, False)}
    with open(os.path.join(repo, ".gitattributes"), "wb") as out:
        out.write(b"* filter=upper working-tree-encoding=UTF-16\nrules.yaml -filter -working-tree-encoding\n")
    assert _converted(repo, revision, "rules.yaml") == expected
    os.unlink(os.path.join(repo, ".gitattributes"))
    assert _converted(repo, revision, "rules.yaml") == expected
    _checkout(repo, revision)
    working = Disk().content(os.path.join(repo, "rules.yaml"), None, False)
    if reason is not None:
        assert working != STORED and disk["rules.yaml"]["content"] != ("bytes", STORED)
    elif name == "line ends":
        assert working == STORED.replace(b"\n", b"\r\n") and same_bytes(working, STORED)
    elif name == "ident":
        assert working != STORED and working.startswith(b"# $Id: ") and not same_bytes(working, STORED)
    else:
        assert working == STORED and not found
    assert {rel for rel, _ in found} <= {"rules.yaml"}


def test_an_attribute_written_in_another_unicode_form_than_the_file_is_not_the_files(make_repo):
    """git holds the file's name decomposed, and .gitattributes writes it composed: a checkout does not convert the file, also
    where core.precomposeunicode is true and git composes the names that it is given as arguments on macOS. The file beside
    it, whose name git holds as it is written there, is converted"""
    repo, names = os.fspath(make_repo({}, commit=False)), (NFD, "plain.\u00e9.yaml")
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    lines = f"{NFC} filter=upper\n{names[1]} filter=upper\n"
    revision = _commit(repo, {".gitattributes": lines.encode(), **dict.fromkeys(names, STORED)})
    asked, upper = _git_at_least(2, 40), "git stores it through the filter upper"
    for forms_record in ("true", "false"):
        _record(repo, "core.precomposeunicode", forms_record)
        assert _converted(repo, revision, NFD) == {"revision": (None, not asked), "index": (None, False)}, forms_record
        assert _converted(repo, revision, names[1]) == {
            "revision": (upper if asked else None, not asked), "index": (upper, False)}, forms_record
        _empty(repo)
        _git(repo, "checkout-index", "-a", "-f")
        held = [Disk().content(os.path.join(repo, name), None, False) for name in names]
        assert held == [STORED, STORED.upper()], forms_record  # the fact of git


def test_the_working_trees_attributes_put_no_limit_on_a_side(make_repo):
    """An attributes file the change writes is the change's: the revision holds none, and its file is as stored"""
    repo = os.fspath(make_repo({}, commit=False))
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    revision = _commit(repo, {"rules.yaml": STORED})
    with open(os.path.join(repo, ".gitattributes"), "wb") as out:
        out.write(b"* filter=upper\n")
    assert {reason for reason, _ in _converted(repo, revision, "rules.yaml").values()} == {None}
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _answer(view, repo, "rules.yaml", "content") == ("bytes", STORED)
    finally:
        objects.close()


def test_a_revisions_attributes_that_git_cannot_give_are_said(make_repo, monkeypatch):
    """A git older than 2.40 has no `check-attr --source`: the question has no answer for a revision, and the side
    says that its attributes were not asked (the result then carries "(read as git stores it)")"""
    repo = os.fspath(make_repo({}, commit=False))
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    revision = _commit(repo, {".gitattributes": b"rules.yaml filter=upper\n", "rules.yaml": STORED})
    real = cli_side_objects.run_git  # the one place the view's questions of git go through (asked_of_git)

    def old_git(args, *more, **named):
        if "--source" in args:
            raise subprocess.CalledProcessError(129, ["git"], b"", b"error: unknown option `source'")
        return real(args, *more, **named)
    monkeypatch.setattr(cli_side_objects, "run_git", old_git)
    assert _converted(repo, revision, "rules.yaml") == {
        "revision": (None, True), "index": ("git stores it through the filter upper", False)}


@pytest.mark.parametrize("cut", [slice(0, 0), slice(0, 12)], ids=["the name HEAD", "an id cut short"])
def test_the_attributes_of_a_revision_are_asked_by_its_full_id_alone(make_repo, monkeypatch, cut):
    """git is given a commit by its full id, which it cannot read as an option (cli_git.full_id). A view that was made with
    another name of its commit is a fault of its caller: it is said at the call, and git is not asked"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {".gitattributes": b"rules.yaml filter=upper\n", "rules.yaml": STORED})
    objects, asked, real = Objects(repo), [], cli_side_objects.run_git

    def counted(args, *more, **named):
        asked.append(args)
        return real(args, *more, **named)
    try:
        view = SideView(objects, cli_side_view.places(repo), "HEAD", Disk(), revision=revision[cut] or "HEAD")
        assert _answer(view, repo, "rules.yaml", "content") == ("bytes", STORED)
        monkeypatch.setattr(cli_side_objects, "run_git", counted)
        with pytest.raises(ValueError, match="no full id"):
            view.converted(os.path.join(repo, "rules.yaml"))
        assert not [args for args in asked if "check-attr" in args], asked
    finally:
        objects.close()


def test_the_question_of_attributes_has_no_answer_where_the_side_holds_no_file(make_repo, tmp_path):
    """Nothing there, a directory, a link to nothing, a file of this machine outside the repository: no limit (what is
    at the path is the look's to say). Where what is at the path could not be TOLD, that limit is the answer, and
    not "no conversion" (the look's k1bs-5)"""
    repo = os.fspath(make_repo({}, commit=False))
    there = _outside(os.fspath(tmp_path))
    revision = _commit(repo, {".gitattributes": b"* filter=upper\n", "dir/f": b"x", "nowhere": To("nothing"),
                              "out": To(there), "to-f": To("dir/f"), "sub": SUBMODULE, "into": To("sub/f")})
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    for rel in ("nothing", "dir", "nowhere", "out", "dir/f/more"):
        assert {reason for reason, _ in _converted(repo, revision, rel).values()} == {None}, rel
    for rel in ("dir/f", "to-f"):  # asked of the file the path leads to
        assert {reason for reason, _ in _converted(repo, revision, rel).values()} == {
            "git stores it through the filter upper"}, rel
    for rel in ("sub/f", "into"):  # not told: a submodule on the way
        assert {reason for reason, _ in _converted(repo, revision, rel).values()} == {SUBMODULE_ON_THE_WAY}, rel


def _many_files(count) -> dict:
    """A tree of this many rules files; the first, a line break in its name too, goes through a filter with a command, and the
    second is stored in another encoding"""
    names = [f".headrace/rules.{number}\n.yaml" for number in range(count)]
    given = {0: "filter=upper", 1: "working-tree-encoding=UTF-16", 2: "filter=nothing"}
    lines = "".join(f".headrace/rules.{number}* {what}\n" for number, what in given.items())
    return {".gitattributes": lines.encode(), **{name: STORED for name in names}}


@pytest.mark.parametrize("count", [1, 3, 12])
def test_the_attributes_of_every_file_of_a_set_are_one_question_of_git(make_repo, monkeypatch, count):
    """The look of 2026-12-29 at order w180: one `git check-attr` for each rules file was most of what a comparison costs. The
    answers are those that each path has by itself, in the order asked"""
    repo = os.fspath(make_repo({}, commit=False))
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    tree = _many_files(count)
    revision = _commit(repo, tree)
    paths = [os.path.join(repo, rel) for rel in tree if rel != ".gitattributes"]
    starts, real = [], cli_side_objects.run_git

    def counted(args, *more, **named):
        starts.append([part for part in args if part in ("check-attr", "config", "ls-files", "rev-parse")])
        return real(args, *more, **named)
    objects, asked_once = Objects(repo), Objects(repo)
    try:
        for (name, view), alone in zip(side_views(repo, revision, objects).items(),
                                       side_views(repo, revision, asked_once).values()):
            each = [alone.converted(path) for path in paths]
            monkeypatch.setattr(cli_side_objects, "run_git", counted)
            starts.clear()
            told = view.converted_each(paths)
            assert starts.count(["check-attr"]) == 1, (name, starts)
            view.converted_each(paths[::-1])
            assert starts.count(["check-attr"]) == 1, (name, starts)  # kept
            monkeypatch.setattr(cli_side_objects, "run_git", real)
            assert [limit and (limit.reason, limit.kind, limit.names) for limit in told] == [
                limit and (limit.reason, limit.kind, limit.names) for limit in each], name
            if name == "index" or _git_at_least(2, 40):
                assert [limit and limit.reason for limit in told[:3]] == [
                    "git stores it through the filter upper",
                    "git stores it in another encoding than the working tree's", None][:count], name
            assert view.attributes_not_asked == alone.attributes_not_asked
    finally:
        objects.close()
        asked_once.close()


def test_the_question_for_several_paths_answers_each_as_it_is(make_repo, monkeypatch):
    """What is no file, what is not told, a link and the file it leads to, a path asked twice; and none at all asks nothing"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {".gitattributes": b"* filter=upper\n", "dir/f": b"x", "to-f": To("dir/f"), "sub": SUBMODULE})
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    rels, upper = ["nothing", "dir/f", "sub/f", "dir", "to-f", "dir/f"], "git stores it through the filter upper"
    objects = Objects(repo)
    try:
        index = side_views(repo, revision, objects)["index"]
        assert [limit and (limit.reason, limit.names) for limit in index.converted_each(
            [os.path.join(repo, rel) for rel in rels])] == [
                None, (upper, ("dir/f",)), (SUBMODULE_ON_THE_WAY, ("sub",)), None, (upper, ("dir/f",)), (upper, ("dir/f",))]
        monkeypatch.setattr(cli_side_objects, "run_git", None)
        assert index.converted_each([]) == [] and index.converted_each([os.path.join(repo, "nothing")]) == [None]
    finally:
        objects.close()


def test_an_older_git_gives_the_attributes_of_no_path_of_a_revision(make_repo, monkeypatch):
    repo = os.fspath(make_repo({}, commit=False))
    _git(repo, "config", "filter.upper.smudge", "tr a-z A-Z")
    tree = _many_files(3)
    revision = _commit(repo, tree)
    real = cli_side_objects.run_git

    def old_git(args, *more, **named):
        if "--source" in args:
            raise subprocess.CalledProcessError(129, ["git"], b"", b"error: unknown option `source'")
        return real(args, *more, **named)
    monkeypatch.setattr(cli_side_objects, "run_git", old_git)
    objects = Objects(repo)
    try:
        side = side_views(repo, revision, objects)["revision"]
        assert side.converted_each([os.path.join(repo, rel) for rel in tree]) == [None] * 4 and side.attributes_not_asked
    finally:
        objects.close()


# ------------------------------------------------------------------- D14, D16: names and links by the system

def test_a_name_that_is_not_utf8_is_one_name_of_the_side(make_repo):
    """One decode of what git gives (cli_git.git_text): the name is listed and found by it. A disk that takes only
    UTF-8 names (macOS) holds no such file after the checkout; one that takes any bytes (Linux) holds it"""
    name = os.fsdecode(b"caf\xe9.yaml")
    tree = {b"caf\xe9.yaml": b"x", "plain": b"y"}
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    rels = ["", name, name + "/more", "plain"]
    side, disk, said = two_roads(repo, tree, revision, rels, may_fail=True)
    found = differences(side, disk)
    _say("a name that is not UTF-8", found)
    assert side[name]["look"] == (FILE, 1) and side[""]["names"] == tuple(sorted([name, "plain"]))
    assert side["plain"] == disk["plain"]
    if not said:
        assert not found
    else:
        assert "unable to create file" in said and disk[name]["look"][0] != FILE


def test_links_git_writes_as_files_are_not_told(make_repo):
    """core.symlinks false (git's record that links cannot be made here): a checkout holds each link as a file of
    its text, so no link of the side is followed or told"""
    tree = {"l": To("file"), "file": b"x", "dir/in": To("../file"), "dir/f": b"y"}
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    _git(repo, "config", "core.symlinks", "false")
    side, disk, _ = two_roads(repo, tree, revision, asked(tree))
    found = differences(side, disk)
    _say("links cannot be made on this system", found)
    not_told = ("not told", "links cannot be made on this system")
    for rel in ("l", "dir/in", "l/more"):
        assert side[rel]["look"] == side[rel]["look, link not followed"] == side[rel]["content"] == not_told, rel
    assert disk["l"]["look"] == (FILE, 4) and disk["l"]["content"] == ("bytes", b"file")
    assert side["file"] == disk["file"] and side["dir/f"] == disk["dir/f"]
    assert not unexplained(found, {"l", "dir"})


WINDOWS = host.platform_of("win32")


def test_on_windows_every_question_of_a_side_is_one_stated_limit(make_repo, tmp_path):
    """The second look's k1bsb-2, and the lead's ruling of 2026-12-23: no lane runs this table on Windows, so until one
    does EVERY question of a side on Windows is one stated limit, said with its reason and its kind: never a file of
    the working tree as a side's answer, never "nothing there". Asserted through the platform the view is handed, on
    the lanes there are: for a file, a directory, a link, a link that leaves the repository, a name the side does not
    hold, the top, a path typed through another name of the top (which Windows' text alone places outside the
    repository) and for a project whose place below the top is not known. The working tree holds something at every
    path, and none of it answers"""
    there = _outside(os.fspath(tmp_path))
    tree = {"dir/f": b"y", "to-dir": To("dir"), "leaves": To("../outside/rules.yaml"), "absolute": To(there),
            "file": b"z", ".headrace/rules.yaml": RULES}
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, tree)
    _same_shape(repo, tree)
    os.symlink(repo, os.path.join(tmp_path, "alias"))
    typed = os.path.join(tmp_path, "alias", "file")
    assert WINDOWS.windows and not host.PLATFORM.windows
    objects = Objects(repo)
    try:
        places = cli_side_view.places(repo)
        for known in (places, places._replace(said=())):
            for view in side_views(repo, revision, objects, places=known, platform=WINDOWS).values():
                said = cli_side_view.NOT_READ_ON_WINDOWS.format(side=view.name)
                not_read = ("not told", said)
                # his Ruled 3 of 2026-12-23: WHICH side was not compared, and that no rule set was judged by it here
                assert said.startswith(f"the rules of {view.name} were not compared") and "no rule set" in said
                for rel in ("file", "dir", "dir/f", "to-dir/f", "leaves", "absolute", "missing", "",
                            ".headrace/rules.yaml", typed):
                    path = _path(repo, rel)
                    assert _look(view, path, True) == _look(view, path, False) == not_read, (view.name, rel)
                    assert _names(view, path, EVERY_NAME) == not_read, (view.name, rel)
                    assert _content(view, path, None, False) == not_read, (view.name, rel)
                    limit = view.converted(path)
                    assert isinstance(limit, Untold) and (limit.reason, limit.kind, limit.names) == (
                        said, cli_side_view.ON_WINDOWS, ()), (view.name, rel)
                    with pytest.raises(Untold) as real:  # the fourth question too (k1bsc-4): no path is answered
                        view.real(path)
                    assert (real.value.reason, real.value.kind) == (said, cli_side_view.ON_WINDOWS), (view.name, rel)
                assert view.outside == [], "a question of a side was handed to the working tree's view"
        # where a path enters is still placed by its text alone there (the project's place asks it so)
        assert host.enter(places, typed, host.FOLLOWED, host.Links(WINDOWS), WINDOWS) == host.Entered(
            host.OUTSIDE, typed, host.BY_TEXT)
        assert host.enter(places, typed, host.FOLLOWED, host.Links(host.PLATFORM)).where == host.INSIDE
    finally:
        objects.close()


def test_a_platform_this_table_does_not_name_takes_the_smaller_bound():
    assert host.platform_of("linux").links == 40 and host.platform_of("darwin").links == 32
    assert host.platform_of("freebsd14").links == 32 and not host.platform_of("freebsd14").case_folds
    assert (host.platform_of("darwin").case_folds, host.platform_of("darwin").forms_one) == (True, True)
    assert (host.platform_of("linux").case_folds, host.platform_of("linux").forms_one) == (False, False)


# ---------------- section 12 of brief w120 (the rule of a person's words, final form) and the designer's letters of
# ---------------- 2026-12-23 (questions 1 and 2 of the fifth file, his Ruled 2, 3 and R-11)

def test_a_persons_words_that_climb_out_of_the_top_are_this_machines_as_typed(make_repo, tmp_path, monkeypatch):
    """The third look's k1bsc-1, and section 12 of brief w120, point 2 (the first of the two edges the designer's
    Ruled 2 asks a scenario for: words that climb out of the top). Outside the top the words are this machine's, as
    typed, the same answer for every set: `--config ../shared/gone/../rules.yaml` with `gone` missing is "no such
    file" for the sides as for the working tree's reader, and with `gone` a file it is "not a directory"; no rule of
    `..` is applied to the part outside the top, and no such text is a place of a side. Where the words come back
    into the repository (`../<top>/tools/../svc`), this machine says where they enter, and from there on they are
    text: main's `svc` answers (a pin: so before the mend too)"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"svc/f": b"x", "shared/rules.yaml": b"the revision's\n"})
    above = os.path.dirname(repo)
    os.makedirs(os.path.join(above, "shared"))
    with open(os.path.join(above, "shared", "rules.yaml"), "wb") as out:
        out.write(b"this machine's\n")
    monkeypatch.chdir(repo)
    config = os.path.join("..", "shared", "gone", "..", "rules.yaml")
    for gone, expected in ((None, ABSENT), (b"a file\n", ("NotADirectoryError", "ENOTDIR"))):
        if gone is not None:
            with open(os.path.join(above, "shared", "gone"), "wb") as out:
                out.write(gone)
        assert _look(Disk(), config, True) == _content(Disk(), config, None, False) == expected  # the kernel
        places = cli_side_view.places(".", config)
        entered = host.enter(places, host.absolute(config), host.FOLLOWED, host.Links(host.PLATFORM))
        assert places.prefix == "" and entered.where == host.OUTSIDE, entered  # no such text is a place of a side
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, places=places).values():
                assert _look(view, config, True) == expected, (gone, view.name)
                assert _content(view, config, None, False) == expected, (gone, view.name)
        finally:
            objects.close()
    for made in ("tools", "svc"):  # the working tree's own, for git to stand in where the typed path leads
        os.makedirs(os.path.join(repo, made), exist_ok=True)
    back = os.path.join("..", os.path.basename(repo), "tools", "..", "svc")
    places = cli_side_view.places(back)
    assert places.prefix == "svc/"
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=places).values():
            assert _content(view, os.path.join(back, "f"), None, False) == ("bytes", b"x"), view.name
    finally:
        objects.close()


def test_a_name_a_link_above_the_top_wrote_and_a_climb_cancels_is_not_compared_where_two_readings_differ(make_repo,
                                                                                                      tmp_path):
    """The designer's letter (N) of 2026-12-24, on the second edge of his Ruled 2 (a name that a link above the
    repository writes below the top): "where the two readings agree, answer; where they differ, "not compared" with
    the names, never a pass". `/w/alias -> <top>/sub`, asked `/w/alias/../svc`: the place is `svc` by its text, one for
    every side, and the name the link wrote and the `..` cancels, `sub`, is asked of the side itself. Where the side
    holds nothing at `sub`, or holds a link to `a/b` there, its checkout does not come back to the top by `sub/..`: the
    side says "not compared", with the name, to `content` and to `real`. Where `sub` is a directory of the side the two
    readings agree, and the side answers for `svc`"""
    repo = os.fspath(make_repo({}, commit=False))
    os.makedirs(os.path.join(repo, "sub"))  # the working tree's own, so that the alias leads somewhere on this machine
    alias = os.path.join(os.path.dirname(repo), "alias")
    os.symlink(os.path.join(repo, "sub"), alias)
    typed = os.path.join(alias, "..", "svc")
    for name, tree, agree in (("no sub", {}, False),
                              ("sub a link of the side", {"sub": To("a/b"), "a/b/x": b"x",
                                                          "a/svc/.headrace/rules.yaml": b"through\n"}, False),
                              ("sub a directory of the side", {"sub/x": b"x"}, True)):
        revision = _commit(repo, dict(tree, **{"svc/.headrace/rules.yaml": b"strict\n", "svc/f": b"x"}), name)
        os.makedirs(os.path.join(repo, "svc"), exist_ok=True)  # for git to stand in, where the typed path leads
        places = cli_side_view.places(typed)
        assert places.prefix == "svc/", (name, places.said)  # the place, by the text: one for every side
        asked_path = os.path.join(typed, ".headrace", "rules.yaml")
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, places=places).values():
                if agree:
                    assert _content(view, asked_path, None, False) == ("bytes", b"strict\n"), (name, view.name)
                    assert view.real(asked_path) == os.path.join(repo, "svc", ".headrace", "rules.yaml"), (name,
                                                                                                           view.name)
                else:
                    for question in (lambda: view.content(asked_path, None, False, None, None),
                                     lambda: view.real(asked_path)):
                        with pytest.raises(Untold) as told:
                            question()
                        assert (told.value.kind, told.value.names) == (cli_side_view.READ_TWO_WAYS, ("sub",)), (
                            name, view.name)
                assert view.outside == [], (name, view.name)
        finally:
            objects.close()


def test_a_dangling_links_place_is_its_text_as_the_checkout_reads_it_and_never_the_working_trees_file(make_repo):
    """Section 12 of brief w120, point 4 (the third look's k1bsc-2), and the designer's objection to R-11 of
    2026-12-23. A link's text is no person's words: `through -> missing/../x` dangles on its checkout (the lookup
    stops at `missing`), and its place says `missing/../x`, a path the side does not hold, never `x`, which it holds;
    so does `deep/over-nothing -> ../missing/../x`. Where the change holds the link's target (the index, and the
    working tree, hold `conf/local-rules.yaml`), the revision's side NEVER reads the working tree's file: its own
    answer stands ("nothing there", with the link and the place), and the result's words beside it are his"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {".headrace/rules.yaml": To("../conf/local-rules.yaml"), "x": b"the file\n",
            "through": To("missing/../x"), "deep/over-nothing": To("../missing/../x")}
    revision = _commit(repo, tree)
    _stage(repo, {"conf/local-rules.yaml": b"staged by the change\n"})
    os.makedirs(os.path.join(repo, "conf"))
    with open(os.path.join(repo, "conf", "local-rules.yaml"), "wb") as out:
        out.write(b"the working tree's\n")
    objects = Objects(repo)
    try:
        view = side_views(repo, revision, objects)["revision"]
        for rel, place in (("through", "missing/../x"), ("deep/over-nothing", "missing/../x"),
                           (".headrace/rules.yaml", "conf/local-rules.yaml")):
            told = view.look(os.path.join(repo, rel), True).error
            assert isinstance(told, FileNotFoundError) and (told.link, told.place) == (rel, place), (rel, told)
            assert _look(view, os.path.join(repo, place), True) == ABSENT, rel  # the side holds nothing there
            assert _content(view, os.path.join(repo, rel), None, False) == ABSENT, rel
        assert view.outside == []
    finally:
        objects.close()
    _checkout(repo, revision)
    for rel in ("through", "deep/over-nothing"):
        assert _look(Disk(), os.path.join(repo, rel), True) == ABSENT, rel


def test_a_persons_own_path_asked_with_its_last_name_not_followed_is_the_place_its_words_name(make_repo, tmp_path,
                                                                                              monkeypatch):
    """The fifth look's k1bse-1: a person's path asked for ITSELF with its last name not followed is the place its
    words name, read by their text, as when it is followed: nothing is looked up for a cancelled name (section 12
    of brief w120, point 1; the designer's Ruled 2). A person stands in `tools`, a directory the change adds, and
    names the project `../svc` and `--config ../conf/rules.yaml`: the project and the directory of that file, each
    asked with its last name not followed, are main's directories. Twins: where the SIDE holds the place's last
    name as a link (`svc -> real-svc`), that link is the answer, not followed; and where the person's path enters the
    repository AT its last name (a link of this machine above the top, `named -> <top>`), that name is this
    machine's entry, a link, as before"""
    repo = os.fspath(make_repo({}, commit=False))
    named = os.path.join(os.path.dirname(repo), "named")
    os.symlink(repo, named)
    for layout, svc_kind in (({"svc/f": b"x"}, (DIRECTORY,)), ({"svc": To("real-svc"), "real-svc/f": b"x"}, (LINK, 8))):
        revision = _commit(repo, dict(layout, **{"conf/rules.yaml": b"strict\n"}), str(svc_kind))
        for made in ("tools", "svc", "conf"):
            os.makedirs(os.path.join(repo, made), exist_ok=True)  # the working tree's own, for git to stand in
        monkeypatch.chdir(os.path.join(repo, "tools"))
        project, config = os.path.join("..", "svc"), os.path.join("..", "conf", "rules.yaml")
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, places=cli_side_view.places(project, config)).values():
                assert _look(view, project, False) == svc_kind, (svc_kind, view.name)
                assert _look(view, os.path.dirname(config), False) == (DIRECTORY,), (svc_kind, view.name)
            for view in side_views(repo, revision, objects, places=cli_side_view.places(named)).values():
                assert _look(view, named, False) == (LINK, len(os.fsencode(repo))), view.name  # this machine's
                assert _look(view, named, True) == (DIRECTORY,), view.name
        finally:
            objects.close()


def _paired(repo, name, text) -> str:
    """A link of this machine above the top whose text comes into the repository at text, kept as it stands"""
    link = os.path.join(os.path.dirname(repo), name)
    os.symlink(repo + "/" + text, link)
    return link


def test_what_a_side_cannot_tell_before_a_name_read_two_ways_ends_every_question(make_repo):
    """The designer's letter (N), and the lead's ruling R18 of 2026-12-25: a link above the top writes
    `mod/inside/x/../f`, and the side cannot tell `mod/inside`, the inside of a submodule. Nobody has compared the two
    readings of `x`, so no question answers over it: `look` and `content` meet the limit at the place, and `real`, which
    reads the names before `x` by itself, ends with it at the first of them that cannot be told. The plain path is
    another thing: there no name is cancelled, and `real` lets stand what cannot be told"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"mod": SUBMODULE, "f": b"x"})
    paired, plain = _paired(repo, "paired", "mod/inside/x/../f"), os.path.join(repo, "mod", "inside", "f")
    places = cli_side_view.places(repo, paired)
    entered = host.enter(places, paired, host.FOLLOWED, host.Links(host.PLATFORM))
    assert (entered.path, entered.pairs) == ("mod/inside/f", ("mod/inside/x",))
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=places).values():
            with pytest.raises(Untold) as content:
                view.content(paired, None, False, None, None)
            with pytest.raises(Untold) as real:
                view.real(paired)
            for told in (view.look(paired, True).error, content.value, real.value):
                assert isinstance(told, Untold), (view.name, told)
                assert (told.kind, told.names, told.reason) == (cli_side_view.IN_SUBMODULE, ("mod",),
                                                                SUBMODULE_ON_THE_WAY), (view.name, told)
            assert _look(view, paired, True) == _look(view, plain, True), view.name
            assert view.real(plain) == plain and view.outside == [], view.name
    finally:
        objects.close()


@pytest.mark.parametrize("text", ["l1/x/../f", "d/../l1/x/../f", "l1/x/../y/../f", "l1/plain/../f"],
                         ids=["one name", "after a name that agreed", "two names after one directory",
                              "a plain directory"])
def test_a_name_that_the_bound_of_steps_keeps_from_being_compared_ends_every_question(make_repo, text):
    """The lead's ruling R16 of 2026-12-25 (the look's k1bsg-1): the steps of all the names a link above the top wrote
    and a `..` cancels are one count for the question, a bound of work that is one on every host. Past it (`l1`, nine
    links of 506 steps each, is past it by itself) the side cannot tell whether the two readings agree, and every
    question says that limit, whatever stands before or after the name, and also where the name is a plain directory.
    `real` too, which reads each name by itself"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {f"l{count}": To(b"./" * 505 + f"l{count + 1}".encode()) for count in range(1, 9)}
    tree.update({"l9": To(b"./" * 505 + b"d"), "d/f": b"x", "d/plain/g": b"y"})
    revision = _commit(repo, tree)
    paired = _paired(repo, "paired", text)
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired)).values():
            with pytest.raises(Untold) as plain:  # the same path with no name cancelled: its own count passes the bound
                view.real(os.path.join(repo, "l1", "f"))
            assert plain.value.kind == cli_side_view.OVER_A_BOUND, view.name
            with pytest.raises(Untold) as real:
                view.real(paired)
            with pytest.raises(Untold) as content:
                view.content(paired, None, False, None, None)
            for told in (real.value, content.value, view.look(paired, True).error, view.names(paired, EVERY_NAME).error,
                         view.converted(paired)):
                assert isinstance(told, Untold) and told.kind == cli_side_view.OVER_A_BOUND, (view.name, told)
            assert view.outside == [], view.name
    finally:
        objects.close()


def _real(view, path) -> tuple:
    """Where `real` says path lies, from the top; or the kind and the names of the limit it raises"""
    try:
        return ("lies at", os.path.relpath(view.real(path), view.places.real))
    except Untold as told:
        return (told.kind, told.names)


def _not_compared(name) -> tuple:
    return (cli_side_view.READ_TWO_WAYS, (name,))


def _reals(repo, tree, texts) -> List[Dict[str, tuple]]:
    """For each view of a side that holds tree: {text: what `real` says of a link above the top that writes it, told}.
    Nothing is recorded where the words end inside, whatever was read to compare a name"""
    revision = _commit(repo, tree)
    links = {text: _paired(repo, f"paired{number}", text) for number, text in enumerate(texts)}
    objects, told = Objects(repo), []
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *links.values())).values():
            told.append({text: _real(view, link) for text, link in links.items()})
            assert view.outside == [], view.name
    finally:
        objects.close()
    return told


def test_real_compares_each_name_with_a_count_of_links_of_its_own(make_repo):
    """R16, second form (the look's k1bsg-2): `real` has no bound of links, so the names a link above the top wrote do not
    use up one count together, which no lookup makes and which would move the answer by host. `s/..` over and over (`s` a
    link of the side to `d`, and each `s/..` is the top again), fewer times than a system follows links and more, and
    then a name: one that is not there is "not compared" each time, with its name, and one that is a plain directory
    agrees each time"""
    repo = os.fspath(make_repo({}, commit=False))
    expected = {}
    for repeats in (31, 32, 33, 41):
        expected["s/../" * repeats + "s/gone/../f"] = _not_compared("s/gone")
        expected["s/../" * repeats + "s/plain/../f"] = ("lies at", "d/f")
    for told in _reals(repo, {"s": To("d"), "d/f": b"x", "d/plain/g": b"y"}, expected):
        assert told == expected


def test_real_compares_a_name_from_the_directory_it_comes_to_itself(make_repo):
    """R16, second form: `real` reads past faults that stop one lookup, so where the lookup of the directory before the
    name fails, the name is compared from the directory `real` comes to; and always from there, with the name's own links
    alone, so that a longer way to the directory changes no answer. Here: chains of 20, 33 and 41 links to `d`, and in
    `d` a name that is not there, a link that leads elsewhere, a plain directory, and a chain of 13 links to that
    directory; and a link whose text passes a name that is not there (`l -> n0/../a`), where one lookup ends and
    os.path.realpath goes on"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"k1": To("d"), "d/m1": To("plain"), "d/f": b"x", "d/plain/g": b"y", "d/away": To("../a/b"), "a/b/g": b"z",
            "l": To("n0/../a"), "a/s": To("../d/plain"), "a/f": b"w"}
    tree.update({f"k{number}": To(f"k{number - 1}") for number in range(2, 42)})
    tree.update({f"d/m{number}": To(f"m{number - 1}") for number in range(2, 14)})
    expected = {}
    for chain in ("k20", "k33", "k41"):
        expected.update({f"{chain}/gone/../f": _not_compared(f"{chain}/gone"),
                         f"{chain}/away/../f": _not_compared(f"{chain}/away"),
                         f"{chain}/plain/../f": ("lies at", "d/f"), f"{chain}/m13/../f": ("lies at", "d/f")})
    expected.update({"l/s/../f": _not_compared("l/s"), "l/b/../f": ("lies at", "a/f")})
    for told in _reals(repo, tree, expected):
        assert told == expected
    _checkout(repo, _git(repo, "rev-parse", "HEAD").stdout.decode().strip())
    for text, (said, place) in expected.items():  # what is answered is what os.path.realpath gives on the checkout
        if said == "lies at":
            assert os.path.relpath(os.path.realpath(os.path.join(repo, text)), repo) == place, text


def test_a_link_text_at_the_bound_of_a_path_moves_no_answer_of_real(make_repo):
    """R16, second form, for bytes: macOS reads a link's text and what is left as one text of at most 1,023 bytes, so one
    lookup of `long/<30 letters>` (`long` a link of 1,000 bytes to `d`) fails there and not on Linux. `real` reads the
    directory by its names: its answers are one on both systems"""
    repo = os.fspath(make_repo({}, commit=False))
    deep, plain = "e" * 30, "p" * 30
    tree = {"long": To(b"./" * 498 + b".//d"), "d/f": b"x", f"d/{deep}/f": b"y", f"d/{deep}/{plain}/g": b"z",
            f"d/{plain}/g": b"z"}
    assert len(tree["long"].text) == 1000
    expected = {f"long/{plain}/../f": ("lies at", "d/f"), f"long/{deep}/{plain}/../f": ("lies at", f"d/{deep}/f"),
                f"long/{deep}/gone/../f": _not_compared(f"long/{deep}/gone")}
    for told in _reals(repo, tree, expected):
        assert told == expected


def test_a_loop_before_a_name_is_too_many_links_to_a_lookup_and_stands_for_real(make_repo):
    """R16, second form: nothing behind a loop can be looked up, so the two readings of a name behind it are one, and no
    limit is said at the name: `real` lets the loop stand, as os.path.realpath does, and the other questions meet it at
    the place, "too many links", recorded where it is met on this machine (`xloop`, a link of the side to a loop beside
    the top)"""
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    loop = os.path.join(parent, "loop")
    os.symlink("loop", loop)
    revision = _commit(repo, {"own": To("own"), "xloop": To("../loop"), "f": b"x"})
    inside, outside = _paired(repo, "inside", "own/x/../f"), _paired(repo, "outside", "xloop/x/../f")
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, inside, outside)).values():
            assert view.real(inside) == os.path.join(repo, "own", "f"), view.name
            assert view.real(outside) == os.path.join(loop, "f") and view.outside == [], view.name
            assert _look(view, inside, True) == TOO_MANY_LINKS and view.outside == [], view.name
            assert _look(view, outside, True) == TOO_MANY_LINKS, view.name
            assert view.outside == [cli_side_view.Outside(outside, loop, "xloop")], view.name
    finally:
        objects.close()


def test_a_loop_that_a_climb_cancels_is_not_compared_with_its_name_to_every_question(make_repo):
    """R16, second form: `alias -> <top>/own/x` with `own` a loop of the side, asked `alias/../../f`. By the text the place
    is `f`; a checkout stops at `own`. No limit is said at `own/x`, the first name that is cancelled, and `own`, the
    second, is read two ways: every question says so with its name, `converted` too"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"own": To("own"), "f": b"x"})
    asked_path = os.path.join(_paired(repo, "alias", "own/x"), "..", "..", "f")
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, asked_path)).values():
            with pytest.raises(Untold) as content:
                view.content(asked_path, None, False, None, None)
            for told in (view.look(asked_path, True).error, view.look(asked_path, False).error, content.value,
                         view.names(asked_path, EVERY_NAME).error, view.converted(asked_path)):
                assert isinstance(told, Untold) and (told.kind, told.names) == _not_compared("own"), (view.name, told)
            assert _real(view, asked_path) == _not_compared("own") and view.outside == [], view.name
    finally:
        objects.close()


def test_the_names_real_reads_to_compare_are_one_count_of_steps_for_the_question(make_repo, monkeypatch):
    """R16, second form: where one lookup of the directory before a name fails, `real` reads it name by name, and those
    names count with the question's steps. So many names, each behind a chain of 41 links, end in the limit of steps,
    never in "it is no directory", and the work has a bound. Counted: the names looked up in the side"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {f"k{number}": To(f"k{number - 1}") for number in range(2, 42)}
    tree.update({"k1": To("d"), "d/f": b"x", "d/p/g": b"y"})
    looked, find = [0], SideView._find

    def counted(self, parts, oid, name):
        looked[0] += 1
        return find(self, parts, oid, name)
    monkeypatch.setattr(SideView, "_find", counted)
    few, many = "k41/" + "p/../" * 3 + "f", "k41/" + "p/../" * 100 + "f"
    for told in _reals(repo, tree, (few, many)):
        assert told[few] == ("lies at", "d/f") and told[many][0] == cli_side_view.OVER_A_BOUND, told
    assert looked[0] <= 2 * 4 * cli_side_view.STEPS, looked


DARK = "e" * 30  # a name long enough that a link's text of 1,000 bytes and this name pass the bound of a path on macOS


def _chain(name, count, end) -> dict:
    """count links <name>1 to <name><count>, each to the one before it, and the first to end"""
    lead, _, last = name.rpartition("/")
    lead = lead + "/" if lead else ""
    return {f"{lead}{last}{number}": To(end if number == 1 else f"{last}{number - 1}")
            for number in range(1, count + 1)}


def _long_way(components, end) -> dict:
    """Links z1 to z9 that lead to end, whose texts hold components names together, each `.` counted: eight texts of
    506 names, and the rest"""
    tree = {f"z{number}": To("./" * 505 + f"z{number + 1}") for number in range(1, 9)}
    return dict(tree, z9=To("./" * (components - 8 * 506 - 1) + end))


class Real(NamedTuple):
    """A row of what `real` says of the words a link above the top writes: the side's tree; the words; the answer, a
    place from the top, or a limit, its kind and its names (None: any); beside: links of this machine beside the top;
    folds: git's record of letter case for the row (None: not set); answer_of: the answer on a system by its name, where
    it is not one on both"""
    tree: dict
    words: str
    answer: tuple
    beside: dict = {}
    folds: object = "true"
    answer_of: dict = {}


PLAIN = {"d/f": b"x", "d/p/g": b"y"}
LONG = {"long": To("./" * 498 + ".//d"), f"d/{DARK}/f": b"x", f"d/{DARK}/p/g": b"y"}
OUT = {"mod": SUBMODULE, "out": To("mod/inside/../../d"), "d/f": b"x", "d/plain/g": b"y"}
# loops whose texts are long: a lookup that follows one passes the bound of steps before or after the system's bound of
# links, as its text is 501 names, or 110 (then after 38 links on Linux, and never on macOS, which stops at 32)
LOOP_501 = {"own": To("./" * 500 + "own"), "to": To("own"), "f": b"x", **PLAIN}
LOOP_110 = {"own": To("./" * 109 + "own"), "to": To("own"), "f": b"x", **PLAIN}
LOOP_OF_TWO = {"one": To("./" * 300 + "two"), "two": To("./" * 300 + "one"), "f": b"x"}
AT_D = ("lies at", "d/f")
OVER = (cli_side_view.OVER_A_BOUND, None)
# "<top>" in a text stands for the name of the top's own directory
BY_ITS_OWN_NAME = {"xk": To("../<top>/" + "./" * 490 + "d"), **PLAIN}
BY_THE_NAME = {"d/n": To("../../<top>/" + "./" * 480 + "d/p"), **PLAIN}
REALS = {
    "a submodule": Real({"mod": SUBMODULE, "f": b"x"}, "mod/inside/x/../f", (cli_side_view.IN_SUBMODULE, ("mod",))),
    # what cannot be told is climbed over again inside the text of a link: the directory it comes to is a guess
    "a submodule climbed over, a plain name": Real(OUT, "out/plain/../f", (cli_side_view.IN_SUBMODULE, ("mod",))),
    "a submodule climbed over, a missing name": Real(OUT, "out/gone/../f", (cli_side_view.IN_SUBMODULE, ("mod",))),
    "a link's text that is no path": Real({"long": To("./" * 549 + "/d"), **PLAIN}, "long/gone/../f",
                                          (cli_side_view.NOT_A_PATH, ("long",))),
    "no twin yet": Real({"conf/x/g": b"x", "conf/f": b"y"}, "conf/gone/../f", _not_compared("conf/gone")),
    "a twin": Real({"conf/x/g": b"x", "conf/f": b"y", "Conf/y": b"z"}, "conf/gone/../f",
                   (cli_side_view.TWIN, ("conf", "Conf"))),
    "a twin that is itself the name": Real({"conf/x": b"x", "Conf/y": b"z", "f": b"w"}, "conf/../f",
                                           (cli_side_view.TWIN, ("conf", "Conf"))),
    # on a volume of either kind the path is one; at the name `conf` the readings of git's record differ, and the names
    # are reported (the designer's letter (c), and his condition 3)
    "a name spelt otherwise, the record silent": Real({"Conf/x/g": b"x", "Conf/f": b"y"}, "conf/x/../f",
                                                      (cli_side_view.MAY_BE_SPELT, ("Conf",)), folds=None),
    # each text is read once in one reading, as os.path.realpath reads it: the names double with each link, not the work
    "links that name the one before twice": Real(
        {"s": To("d"), "b1": To("s/../s"), **{f"b{n}": To(f"b{n - 1}/../b{n - 1}") for n in range(2, 12)}, **PLAIN},
        "b11/p/../f", AT_D),
    # the count of steps is a count of the text, one on every system (the look's k1bsh-x1, its inputs A and B)
    "bytes, eight names": Real(LONG, f"long/{DARK}/" + "p/../" * 8 + "f", ("lies at", f"d/{DARK}/f")),
    "bytes, nine names": Real(LONG, f"long/{DARK}/" + "p/../" * 9 + "f", OVER),
    "links, sixty names": Real({**_chain("k", 33, "d"), **PLAIN}, "k33/" + "p/../" * 60 + "f", AT_D),
    # one name of the words, 4,093 of the texts, the name and its `..`: 4,096 steps; and one more
    "at the bound of steps": Real({**_long_way(4093, "d"), **PLAIN}, "z1/p/../f", AT_D),
    "one past the bound of steps": Real({**_long_way(4094, "d"), **PLAIN}, "z1/p/../f", OVER),
    # a text that leaves the repository and comes back by the top's own name: this machine reads its names, and they
    # count all the same (the check of R18, its inputs C and D)
    "names this machine reads before a name, once": Real(BY_ITS_OWN_NAME, "xk/p/../f", AT_D),
    "names this machine reads before a name, nine times": Real(BY_ITS_OWN_NAME, "xk/" + "p/../" * 9 + "f", OVER),
    "names this machine reads at a name, once": Real(BY_THE_NAME, "d/n/../f", AT_D),
    "names this machine reads at a name, nine times": Real(BY_THE_NAME, "d/" + "n/../" * 9 + "f", OVER),
    # what the system itself answers is told: nothing behind it can be looked up, and it stands
    "a loop": Real({"own": To("own"), "f": b"x"}, "own/x/../f", ("lies at", "own/f")),
    "a loop of 501 names": Real(LOOP_501, "own/x/../f", ("lies at", "own/f")),
    "a loop of 110 names": Real(LOOP_110, "own/x/../f", ("lies at", "own/f")),
    "a name behind a loop of 501 names": Real(LOOP_501, "own/y/x/../f", ("lies at", "own/y/f")),
    "a loop of this machine": Real({"xloop": To("../loop"), "f": b"x"}, "xloop/x/../f", ("lies at", "../loop/f"),
                                   beside={"loop": "loop"}),
    # a climb leaves the loop, and the loop is forgotten: `l` comes to the plain directory `d`, and the missing name
    # there is compared. A reader that never forgot it would decide nothing at the name, and give `d/f` (the look's
    # k1bsk-3)
    "a missing name after a loop climbed out of": Real({"own": To("own"), "l": To("own/../d"), **PLAIN}, "l/gone/../f",
                                                       _not_compared("l/gone")),
    "nothing there": Real(PLAIN, "gone/x/../f", ("lies at", "gone/f")),
    "a missing name climbed over": Real({"l": To("n0/../a"), "a/s": To("../d/p"), "a/f": b"w", **PLAIN}, "l/s/../f",
                                        _not_compared("l/s")),
    # the name's own lookup is a true one, with the system's own bound (C18, 3): a difference between two checkouts
    "a name that is a chain of 36 links": Real({**_chain("d/m", 36, "p"), **PLAIN}, "d/m36/../f", AT_D,
                                               answer_of={"darwin": _not_compared("d/m36")}),
}


@pytest.mark.parametrize("name", sorted(REALS))
def test_what_real_says_over_a_name_a_link_above_the_top_wrote_is_one_on_every_system(make_repo, name):
    """The lead's ruling R18 of 2026-12-25 (the look's k1bsh-1 and k1bsh-x1), a row each. `real` reads the directory
    before the name by itself, once; the first name there that the side cannot tell ends the question with that
    limit; the steps are a count of the text. Two properties hold over the rows: asked with the facts of Linux and of
    macOS on one machine, `real` says one thing, but for a name that is itself past a system's bound; and where it ends
    in a limit, but for the name read two ways, the followed question of the same words ends in an error too, so a
    path is kept back only where the files behind it are not to be had from the side"""
    row = REALS[name]
    repo = os.fspath(make_repo({}, commit=False))
    own = os.path.basename(repo)
    revision = _commit(repo, {path: To(entry.text.replace("<top>", own)) if isinstance(entry, To) else entry
                              for path, entry in row.tree.items()})
    _record(repo, "core.ignorecase", row.folds)
    for link, text in row.beside.items():
        os.symlink(text, os.path.join(os.path.dirname(repo), link))
    paired = _paired(repo, "paired", row.words)
    objects = Objects(repo)
    try:
        for system in ("linux", "darwin"):
            for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired),
                                   platform=host.platform_of(system)).values():
                told, expected = _real(view, paired), row.answer_of.get(system, row.answer)
                assert told[0] == expected[0] and expected[1] in (None, told[1]), (system, view.name, told)
                assert view.outside == [], (system, view.name)
                looked = view.look(paired, True).error
                if told[0] not in ("lies at", cli_side_view.READ_TWO_WAYS):
                    assert looked is not None, (system, view.name, told)
    finally:
        objects.close()


class Plain(NamedTuple):
    """A row of what `real` says of a PLAIN path, in which no name is cancelled: the side's tree; the path asked, from the
    top; the answer, as in Real; found: what `look` finds there, links followed (None: an error)"""
    tree: dict
    asked: str
    answer: tuple
    found: object = None


TWICE = {"s": To("d"), "b1": To("s/../s"), **{f"b{n}": To(f"b{n - 1}/../b{n - 1}") for n in range(2, 12)}, **PLAIN}
PLAINS = {
    # the look's k1bsi-4: twenty-eight links a change can commit, each text 200 names there and back and the next link.
    # Past the bound the reader let a link stand, and gave its path, at which the side then answers for another file
    "a chain of long texts": Plain(
        {**{f"z{n}": To("d/../" * 200 + f"z{n + 1}") for n in range(1, 28)}, "z28": To("d/../" * 200 + "sub/deep/f"),
         "d/g": b"x", "sub/deep/f": b"y"}, "z1", OVER),
    # two names of the path and those of the texts: 4,556, 4,050, the bound itself, and one more
    "nine texts of 506 names": Plain({**_long_way(9 * 506, "d"), **PLAIN}, "z1/f", OVER),
    "eight texts of 506 names": Plain({**_long_way(9 * 506, "d"), **PLAIN}, "z2/f", AT_D, FILE),
    "a plain path, at the bound of steps": Plain({**_long_way(4094, "d"), **PLAIN}, "z1/f", AT_D, FILE),
    "a plain path, one past the bound of steps": Plain({**_long_way(4095, "d"), **PLAIN}, "z1/f", OVER),
    # a lookup ends at the missing name, and says so; `real` reads on, as os.path.realpath does, and meets the bound
    "a missing name climbed over, and then the bound": Plain({**_long_way(9 * 506, "d"), **PLAIN}, "gone/../z1/f", OVER),
    # a link met again is read once: some forty names, where a lookup follows more links than any system does
    "a plain path, links that name the one before twice": Plain(TWICE, "b11/f", AT_D),
    # behind a loop nothing can be looked up: the loop is read once and stands, and so does every name after it, till a
    # climb leaves it (the look's k1bsj-x1)
    "behind a loop of 501 names": Plain(LOOP_501, "own/x", ("lies at", "own/x")),
    "behind a loop of 110 names": Plain(LOOP_110, "own/x", ("lies at", "own/x")),
    "two names behind a loop": Plain(LOOP_501, "own/x/y", ("lies at", "own/x/y")),
    "behind a link to a loop": Plain(LOOP_501, "to/x", ("lies at", "own/x")),
    "behind a loop of two links": Plain(LOOP_OF_TWO, "two/x", ("lies at", "two/x")),
    "a loop climbed out of": Plain(LOOP_501, "own/x/../../d/f", AT_D),
    # what the side cannot tell for another reason than a budget stands, as it did
    # and a `..` climbs over it: the path is a guess, and here a checkout agrees, since nothing is in a submodule there
    "a submodule climbed over by a link's text": Plain(OUT, "out/f", AT_D),
    "a submodule's inside": Plain({"mod": SUBMODULE}, "mod/inside/f", ("lies at", "mod/inside/f")),
}


@pytest.mark.parametrize("name", sorted(PLAINS))
def test_real_says_a_budget_reached_on_a_plain_path_as_every_other_question_does(make_repo, name):
    """The lead's ruling R19 of 2026-12-25: `real` counts the place in the unit of every question, the components of the
    texts, from nought, and past the bound of steps it ends with that limit; no name stands for that reason, and no path
    is handed over (the designer: a budget reached is named in the result). One answer with the facts of Linux and of
    macOS on one machine; and no path is kept back where `look` finds a file or a directory"""
    row = PLAINS[name]
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, row.tree)
    asked_path = repo + "/" + row.asked
    objects = Objects(repo)
    try:
        for system in ("linux", "darwin"):
            for view in side_views(repo, revision, objects, platform=host.platform_of(system)).values():
                told = _real(view, asked_path)
                assert told[0] == row.answer[0] and row.answer[1] in (None, told[1]), (system, view.name, told)
                assert view.look(asked_path, True).kind == row.found, (system, view.name)
                if row.answer == OVER:
                    with pytest.raises(Untold) as limit:
                        view.real(asked_path)
                    assert limit.value.cut.rule == "steps of a side's walk", (system, view.name)
                    assert limit.value.names == (row.asked,), (system, view.name)  # the path asked, as for `look`
    finally:
        objects.close()
    _checkout(repo, revision)
    if row.answer[0] == "lies at":
        assert os.path.relpath(os.path.realpath(asked_path), repo) == row.answer[1]


@pytest.mark.parametrize("system", ["linux", "darwin"])
def test_a_bound_on_gits_trees_ends_real_of_a_plain_path_and_is_no_guess(make_repo, monkeypatch, system):
    """R19, its third clause (the check's input): the two bounds on git's trees are budgets as the steps are. `big` is a
    tree over the cap of one, and holds the link `l` to `a/b/c`; `out` leads through it and climbs. A name that stood for
    that bound was climbed over as if it were no link, and `real` gave `sub/f`, another file, for which the side answers.
    It ends with the bound now, and so does a plain path into a tree a view may not read. The index reads no tree, and
    gives what os.path.realpath gives on the checkout"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {"big/l": To("../a/b/c"), **{f"big/{number:03}": b"" for number in range(40)}, "a/b/c/g": b"g",
            "a/sub/f": b"right", "sub/f": b"wrong", "out": To("big/l/../../sub/f"), "d0/f": b"0", "d1/f": b"1"}
    revision = _commit(repo, tree)
    lies = {"out": "a/sub/f", "big/l": "a/b/c", "d1/f": "d1/f"}
    objects = Objects(repo)
    try:
        with monkeypatch.context() as capped:
            capped.setattr(cli_side_objects, "TREE_CAP", 1000)
            views = side_views(repo, revision, objects, platform=host.platform_of(system))
            for asked_path in ("out", "big/l"):
                with pytest.raises(Untold) as limit:
                    views["revision"].real(os.path.join(repo, asked_path))
                assert (limit.value.kind, limit.value.names, limit.value.cut.rule) == (
                    cli_side_view.OVER_A_BOUND, ("big",), "tree objects of a side"), asked_path
                assert isinstance(views["revision"].look(os.path.join(repo, asked_path), True).error, Untold)
            assert _real(views["revision"], os.path.join(repo, "big")) == ("lies at", "big")  # the entry itself is told
        row = budgets._NAMED["trees a side reads"]
        bound = sum(int(_git(repo, "cat-file", "-s", revision + name).stdout.decode().strip())
                    for name in ("^{tree}", ":d0"))
        monkeypatch.setitem(budgets._NAMED, "trees a side reads", row._replace(limit=bound))
        views = side_views(repo, revision, objects, platform=host.platform_of(system))
        assert _real(views["revision"], os.path.join(repo, "d0", "f")) == ("lies at", "d0/f")
        with pytest.raises(Untold) as limit:
            views["revision"].real(os.path.join(repo, "d1", "f"))
        assert (limit.value.names, limit.value.cut.rule) == (("d1",), "trees a side reads")
        for asked_path, place in lies.items():
            assert _real(views["index"], os.path.join(repo, asked_path)) == ("lies at", place), asked_path
    finally:
        objects.close()
    _checkout(repo, revision)
    for asked_path, place in lies.items():
        assert os.path.relpath(os.path.realpath(os.path.join(repo, asked_path)), repo) == place, asked_path


class Met(NamedTuple):
    """A row of what is said where a bound is met, or where the systems differ: the side's tree; the words asked, from
    the top; what `look` (links followed) and `real` say, with the facts of Linux and with those of macOS; above:
    whether a link above the top writes the words, so that a name a `..` cancels in them is compared; disk: what the
    lookup of the same words says on a checkout, on Linux and on macOS, asserted on the system the test runs on: where
    it is another answer than the side's, the row is where that is said; disk_real: what os.path.realpath gives there
    before Python 3.13 and from it on, where it is another path than the side's; beside: links of this machine beside
    the top; away: entries of a directory of this machine (<away> in a text and in an answer), some of whose paths are
    longer than macOS takes, asked with the facts of this system alone, since it is this system that is asked there;
    then: the words a loader puts after the link above the top; told: whether the words are a person's though no link
    above the top writes them"""
    tree: dict
    words: str
    linux: tuple
    macos: tuple
    disk: tuple
    above: bool = False
    disk_real: object = None
    beside: dict = {}
    away: dict = {}
    then: str = ""
    told: bool = False


STEPS, TOO_MANY, TOO_LONG = "the limit of steps", ("OSError", "ELOOP"), ("OSError", "ENAMETOOLONG")
MISSING = ("FileNotFoundError", "ENOENT")
# the kind of the limit of a place that cannot be asked for by the text of its path, which is longer than the system
# takes (the lead's ruling R20 of 2026-12-26): never the system's "File name too long", which is no answer to the words
NOT_BY_ITS_PATH = "a path longer than the system takes"
# four names of a directory of a side, 1,003 bytes together: a place in it is longer than a path macOS takes, wherever
# the repository lies, and shorter than one Linux takes; `j` leads there, so that the words asked are short
LONG_PLACE = "/".join(letter * 250 for letter in "abcd")
AWAY_LINK, TOO_LONG_A_NAME = "m" * 130, "n" * 256


def _own(before: str = "", after: str = "") -> dict:
    """A side with a loop of links, `own`, whose text is before, its own name, after; and plain files beside it"""
    return {"own": To(before + "own" + after), "f": b"x", **PLAIN}


def _written_there(repo, tree) -> None:
    """The checkout of tree where a place in it is too long for git on macOS, which writes by whole paths: the same
    entries, written by the test. The system's lookup is the judge all the same"""
    _empty(repo)
    _written_from_inside(repo, tree)


def _written_from_inside(base, tree) -> None:
    """The entries of tree below the directory base, each written from inside its directory, however long its path is"""
    for path, entry in tree.items():
        *directories, last = path.split("/")
        inside = os.open(base, os.O_RDONLY)
        try:
            for name in directories:
                try:
                    os.mkdir(name, dir_fd=inside)
                except FileExistsError:
                    pass
                inside, above = os.open(name, os.O_RDONLY, dir_fd=inside), inside
                os.close(above)
            if isinstance(entry, To):
                os.symlink(entry.text, last, dir_fd=inside)
            elif entry == SUBMODULE:
                os.mkdir(last, dir_fd=inside)
            else:
                file = os.open(last, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644, dir_fd=inside)
                os.write(file, entry)
                os.close(file)
        finally:
            os.close(inside)


def _there(tree: dict) -> dict:
    """tree in the long place, and the link that leads there"""
    return {"j": To(LONG_PLACE), **{f"{LONG_PLACE}/{path}": entry for path, entry in tree.items()}}


def _lies(*names) -> tuple:
    return ("lies at", "/".join(names))


def _far(end, first=1) -> dict:
    """Links of this machine beside the top, q<first> to q9, each to the next and the last to end, of 506 names each and
    those of end: all nine are past the bound of steps, and no text is too long for macOS"""
    return {f"q{number}": "./" * 505 + (f"q{number + 1}" if number < 9 else end) for number in range(first, 10)}


OWN_X, BOTH_TOO_MANY = _lies("own", "x"), (TOO_MANY, TOO_MANY)
MET = {
    # a loop that is followed. Its own name last in its text: nothing is left behind it, and a lookup meets the system's
    # bound of links or the package's bound of steps
    **{f"a loop of {names} names, its own last": Met(_own("./" * (names - 1)), "own/x", (on_linux, OWN_X),
                                                    (on_macos, OWN_X), disk=BOTH_TOO_MANY)
       for names, on_linux, on_macos in ((102, TOO_MANY, TOO_MANY), (103, STEPS, TOO_MANY), (127, STEPS, TOO_MANY),
                                         (128, STEPS, STEPS))},
    # its own name first: what is behind it is left each time the link is followed, and grows (the check's k1bsl-x1).
    # macOS reads a link's text and what is left as one text, and meets its bound of bytes
    **{f"a loop of {names} names, its own first": Met(_own(after="/." * (names - 1)), "own/x", (on_linux, OWN_X),
                                                     (on_macos, OWN_X), disk=(TOO_MANY, on_macos))
       for names, on_linux, on_macos in ((16, TOO_MANY, TOO_MANY), (17, TOO_MANY, TOO_LONG), (102, TOO_MANY, TOO_LONG),
                                         (103, STEPS, TOO_LONG), (110, STEPS, TOO_LONG))},
    # a loop that is itself the name a link above the top wrote and a `..` cancelled. `look` has followed that link too
    **{f"a loop of {names} names, its own last, cancelled": Met(
        _own("./" * (names - 1)), "own/../f", on_linux, on_macos, BOTH_TOO_MANY, above=True)
       for names, on_linux, on_macos in (
           (102, (_not_compared("own"),) * 2, (_not_compared("own"),) * 2),
           (103, (_not_compared("own"), STEPS), (_not_compared("own"),) * 2),
           (104, (_not_compared("own"), STEPS), (_not_compared("own"),) * 2),
           (105, (STEPS, STEPS), (_not_compared("own"),) * 2),
           (127, (STEPS, STEPS), (_not_compared("own"),) * 2),
           (128, (STEPS, STEPS), (_not_compared("own"), STEPS)),
           (132, (STEPS, STEPS), (_not_compared("own"), STEPS)),
           (133, (STEPS, STEPS), (STEPS, STEPS)))},
    "a loop of 110 names, its own first, cancelled": Met(
        _own(after="/." * 109), "own/../f", (STEPS, STEPS), (_not_compared("own"),) * 2, (TOO_MANY, TOO_LONG),
        above=True),
    # a place longer than a path macOS takes: a link there is not read by `real` with its facts, and stands; the lookup
    # of the directory before a cancelled name goes name by name, and follows it (k1bsl-1, and k1bsl-2)
    "a link at a long place": Met(_there({"s": To("d"), **PLAIN}), "j/s/f", ((FILE, 1), _lies(LONG_PLACE, "d/f")),
                                  ((FILE, 1), _lies(LONG_PLACE, "s/f")), ((FILE, 1), (FILE, 1))),
    "a missing name behind a link at a long place": Met(
        _there({"s": To("d"), **PLAIN}), "j/s/gone/../f", (_not_compared("j/s/gone"),) * 2,
        (_not_compared("j/s/gone"),) * 2, (MISSING, MISSING), above=True),
    **{f"a name behind a loop of {names} names at a long place": Met(
        _there(_own("./" * (names - 1))), "j/own/x/../f", (STEPS, _lies(LONG_PLACE, "own/f")), (STEPS, on_macos),
        BOTH_TOO_MANY, above=True) for names, on_macos in ((128, _lies(LONG_PLACE, "own/f")), (129, STEPS))},
    **{f"a missing name behind {links} links at a long place": Met(
        _there({**_chain("k", links, "d"), **PLAIN}), f"j/k{links}/gone/../f",
        (_not_compared(f"j/k{links}/gone"),) * 2, (TOO_MANY, on_macos), (MISSING, TOO_MANY), above=True)
       for links, on_macos in ((32, _not_compared("j/k32/gone")), (33, _lies(LONG_PLACE, "k33/f")))},
    "a missing name behind 33 links": Met(
        {**_chain("k", 33, "d"), **PLAIN}, "k33/gone/../f", (_not_compared("k33/gone"),) * 2,
        (TOO_MANY, _not_compared("k33/gone")), (MISSING, TOO_MANY), above=True),
    # the same place, where the lookup of the directory meets macOS's bound of bytes
    "a name behind a loop of 110 names, its own first, at a long place": Met(
        _there(_own(after="/." * 109)), "j/own/x/../f", (STEPS, _lies(LONG_PLACE, "own/f")),
        (TOO_LONG, _lies(LONG_PLACE, "own/f")), (TOO_MANY, TOO_LONG), above=True),
    # a loop whose text climbs out of it again, at such a place (the check's k1bsl-x2)
    **{f"a loop of {names} names that climbs out of itself at a long place": Met(
        _there({"own": To("own/../d" + "/." * (names - 3)), **PLAIN}), "j/own/x",
        (on_linux, _lies(LONG_PLACE, "d/x")), (on_macos, _lies(LONG_PLACE, "own/x")), (TOO_MANY, on_macos))
       for names, on_linux, on_macos in ((16, TOO_MANY, TOO_MANY), (17, TOO_MANY, TOO_LONG), (104, TOO_MANY, TOO_LONG),
                                         (105, STEPS, TOO_LONG), (110, STEPS, TOO_LONG))},
    # a place of THIS MACHINE, which the side's link `out` leads to, whose whole path macOS refuses, though it comes
    # there name by name: every question of what is there ends in one limit, also where a name behind it is to be
    # compared (R20)
    "a missing name behind a link of this machine at a long place": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/{AWAY_LINK}/gone/../f", (_not_compared(f"out/{AWAY_LINK}/gone"),) * 2,
        (NOT_BY_ITS_PATH, NOT_BY_ITS_PATH), (MISSING, MISSING), above=True, away={AWAY_LINK: To("d")}),
    # a file behind it, which macOS itself comes to. `real` of a plain path lets the name stand, as
    # os.path.realpath does
    "a file behind a link of this machine at a long place": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/{AWAY_LINK}/g", ((FILE, 1), _lies("<away>", "d/g")),
        (NOT_BY_ITS_PATH, _lies("<away>", AWAY_LINK, "g")), ((FILE, 1), (FILE, 1)), away={AWAY_LINK: To("d")}),
    # the same for words that come to such a place with no link of the side: one answer for each such place
    "a typed file that links lead to at a long place": Met(
        {"f": b"x"}, f"../typed/{AWAY_LINK}/g", ((FILE, 1), _lies("<away>", "d/g")),
        (NOT_BY_ITS_PATH, _lies("<away>", AWAY_LINK, "g")), ((FILE, 1), (FILE, 1)), beside={"typed": "<away>"},
        away={AWAY_LINK: To("d")}),
    # the climb of a loader leads back to a short place with a file: the name before it was never compared
    "a missing name behind a link of this machine at a long place, climbed over": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/{AWAY_LINK}/gone/..", (_not_compared(f"out/{AWAY_LINK}/gone"),) * 2,
        (NOT_BY_ITS_PATH,) * 2, (MISSING, MISSING), above=True, then="/../f", away={AWAY_LINK: To("d"), "f": b"x"}),
    # the name itself is at such a place, and the directory before it is not
    "a directory of this machine at a long place, cancelled": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/{AWAY_LINK}/../f", ((FILE, 1), _lies("<away>", "f")),
        (NOT_BY_ITS_PATH,) * 2, ((FILE, 1), (FILE, 1)), above=True, away={f"{AWAY_LINK}/z": b"z", "f": b"x"}),
    # the text of a link of the side climbs over a link at a long place, so the directory before the name is a guess:
    # of this machine, and of the side itself, whose own lookup goes name by name and can tell
    "a climb over a link of this machine at a long place, before a name": Met(
        {"out": To("<away>"), "v": To(f"out/{AWAY_LINK}/../d2")}, "v/n/..", (_not_compared("v/n"),) * 2,
        (NOT_BY_ITS_PATH,) * 2, (MISSING, MISSING), above=True, then="/f",
        away={AWAY_LINK: To("other/d"), "other/d/g": b"g", "other/d2/f": b"x", "d2/f": b"yy", "d2/n/z": b"z"}),
    "a climb over a link at a long place, before a name": Met(
        {**_there({"s": To("other/d"), "other/d/g": b"g", "other/d2/f": b"x", "d2/f": b"yy", "d2/n/z": b"z"}),
         "v": To("j/s/../d2")}, "v/n/..", (_not_compared("v/n"),) * 2, (_not_compared("v/n"), NOT_BY_ITS_PATH),
        (MISSING, MISSING), above=True, then="/f"),
    # the same climb on a plain path, where no name is compared: the name stands, and the path of `real` is a guess, as
    # that of os.path.realpath is
    "a climb over a link at a long place, on a plain path": Met(
        {**_there({"s": To("other/d"), "other/d/g": b"g", "other/d2/f": b"x", "d2/f": b"yy"}), "v": To("j/s/../d2")},
        "v/f", ((FILE, 1), _lies(LONG_PLACE, "other/d2/f")), ((FILE, 1), _lies(LONG_PLACE, "d2/f")),
        ((FILE, 1), (FILE, 1))),
    # by its length alone, whatever is there: nothing; a directory, of the side; names behind a loop
    "a climb over a missing name of this machine at a long place, before a name": Met(
        {"out": To("<away>"), "v": To(f"out/{AWAY_LINK}/../d2")}, "v/n/../f", (MISSING, _lies("<away>", "d2/f")),
        (NOT_BY_ITS_PATH,) * 2, (MISSING, MISSING), above=True, away={"d2/f": b"yy", "d2/n/z": b"z"}),
    "a climb over a directory at a long place, before a name": Met(
        {**_there({"e/g": b"g", "d2/f": b"yy", "d2/n/z": b"z"}), "v": To("j/e/../d2")}, "v/n/../f",
        ((FILE, 2), _lies(LONG_PLACE, "d2/f")), ((FILE, 2), NOT_BY_ITS_PATH), ((FILE, 2), (FILE, 2)), above=True),
    "a climb over names behind a loop, together too long": Met(
        {"own": To("own"), "v": To("own" + ("/" + "n" * 243) * 4 + "/.." * 4), "f": b"x"}, "v/gone/../f",
        (TOO_MANY, _lies("own/f")), (TOO_MANY, NOT_BY_ITS_PATH), BOTH_TOO_MANY, above=True),
    # names behind a loop at the END of the directory before a name are not climbed over: a lookup ends at the loop, so
    # no name is compared, whatever their length
    "a name behind a loop of this machine at a long place, before a name": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/r/{AWAY_LINK}/n/..", (TOO_MANY, _lies("<away>", "r", AWAY_LINK)),
        (TOO_MANY, _lies("<away>", "r", AWAY_LINK)), BOTH_TOO_MANY, above=True, away={"r": To("r")}),
    # a climb over a loop of this machine is what the system tells, and no refusal: the names stand, as before
    "a climb over a loop of this machine, before a name": Met(
        {"out": To("<away>"), "v": To("out/r/../d2")}, "v/n/../f", (TOO_MANY, _lies("<away>", "d2/f")),
        (TOO_MANY, _lies("<away>", "d2/f")), BOTH_TOO_MANY, above=True,
        away={"r": To("r"), "d2/f": b"yy", "d2/n/z": b"z"}),
    # what the side cannot tell where that directory's link leads is said, and not that its path is long
    "a link at a long place into a submodule, before a name": Met(
        {**_there({"s": To("../../../../mod/inside")}), "mod": SUBMODULE, "f": b"x"}, "j/s/n/../f",
        ((cli_side_view.IN_SUBMODULE, ("mod",)),) * 2, ((cli_side_view.IN_SUBMODULE, ("mod",)),) * 2,
        (MISSING, MISSING), above=True),
    # one NAME too long is the system's own error, though the text is too long as well: the system comes to the
    # directory before it, and refuses the name by its length. Behind a name that could not be asked for it is not
    # reached (R20a, 1)
    "a name too long at a place too long": Met(
        {"out": To("<away>"), "f": b"x"}, "out/t", (TOO_LONG, _lies("<away>", TOO_LONG_A_NAME, "g")),
        (TOO_LONG, _lies("<away>", TOO_LONG_A_NAME, "g")), (TOO_LONG, TOO_LONG),
        away={"t": To(f"{TOO_LONG_A_NAME}/g")}),
    "a name too long behind a place that could not be asked for": Met(
        {"out": To("<away>"), "f": b"x"}, "out/t", (TOO_LONG, _lies("<away>", "d", TOO_LONG_A_NAME, "g")),
        (NOT_BY_ITS_PATH, _lies("<away>", AWAY_LINK, TOO_LONG_A_NAME, "g")), (TOO_LONG, TOO_LONG),
        away={AWAY_LINK: To("d"), "t": To(f"{AWAY_LINK}/{TOO_LONG_A_NAME}/g")}),
    "a name too long behind a missing name of this machine, together too long": Met(
        {"out": To("<away>"), "f": b"x"}, "out/t", (MISSING, _lies("<away>", "gone", TOO_LONG_A_NAME, "g")),
        (NOT_BY_ITS_PATH, _lies("<away>", "gone", TOO_LONG_A_NAME, "g")), (MISSING, MISSING),
        away={"t": To(f"gone/{TOO_LONG_A_NAME}/g")}),
    "a climb over a name too long at a place too long, before a name": Met(
        {"out": To("<away>"), "v": To("out/c")}, "v/n/../f", (TOO_LONG, _lies("<away>", "d2/f")),
        (TOO_LONG, _lies("<away>", "d2/f")), (TOO_LONG, TOO_LONG), above=True,
        away={"c": To(f"{TOO_LONG_A_NAME}/../d2"), "d2/f": b"yy", "d2/n/z": b"z"}),
    "a climb over a name too long behind a place that could not be asked for, before a name": Met(
        {"out": To("<away>"), "v": To("out/c")}, "v/n/../f", (TOO_LONG, _lies("<away>", "d2/f")),
        (NOT_BY_ITS_PATH,) * 2, (TOO_LONG, TOO_LONG), above=True,
        away={AWAY_LINK: To("d"), "c": To(f"{AWAY_LINK}/{TOO_LONG_A_NAME}/../../d2"), "d2/f": b"yy", "d2/n/z": b"z"}),
    "a climb over a name behind a name too long, before a name": Met(
        {"out": To("<away>"), "v": To("out/c")}, "v/n/../f", (TOO_LONG, _lies("<away>", "d2/f")),
        (TOO_LONG, _lies("<away>", "d2/f")), (TOO_LONG, TOO_LONG), above=True,
        away={"c": To(f"{TOO_LONG_A_NAME}/b/../../d2"), "d2/f": b"yy", "d2/n/z": b"z"}),
    # the names left count as they stand, `.` and separators too, and nothing is added to them (R20a, 2): 901 bytes and
    # a name of 119 with `/..` are the longest path macOS takes
    "a missing name of this machine with many separators after it": Met(
        {"out": To("<away>"), "f": b"x"}, "out/t" + "/" * 130, (MISSING, _lies("<away>", "gone")),
        (NOT_BY_ITS_PATH, _lies("<away>", "gone")), (MISSING, MISSING), away={"t": To("gone")}),
    "a link of the side to a missing name of this machine, with many separators after it": Met(
        {"out": To("<away>/gone"), "f": b"x"}, "out" + "/" * 130, (MISSING, _lies("<away>", "gone")),
        (NOT_BY_ITS_PATH, _lies("<away>", "gone")), (MISSING, MISSING), away={"f": b"x"}),
    # but a person's words are read by their text first: their place is `out/gone`, closed, and one separator says so
    "a typed missing name of this machine with many separators after it": Met(
        {"out": To("<away>"), "f": b"x"}, "out/gone" + "/" * 130, (MISSING, _lies("<away>", "gone")),
        (MISSING, _lies("<away>", "gone")), (MISSING, MISSING), away={"f": b"x"}, told=True),
    # where the words end outside by themselves, they are this machine's as they were typed, each separator too: 905
    # bytes and 118 separators are the longest path macOS takes
    **{f"typed words outside the repository to a missing name, with {count} separators after it": Met(
        {"f": b"x"}, "../typed/gone" + "/" * count, (MISSING, _lies("<away>", "gone")),
        (on_macos, _lies("<away>", "gone")), (MISSING, MISSING), beside={"typed": "<away>"}, away={"f": b"x"},
        told=True)
       for count, on_macos in ((118, MISSING), (119, NOT_BY_ITS_PATH))},
    "a missing name of this machine with many names of `.` after it": Met(
        {"out": To("<away>"), "f": b"x"}, "out/t", (MISSING, _lies("<away>", "gone")),
        (NOT_BY_ITS_PATH, _lies("<away>", "gone")), (MISSING, MISSING), away={"t": To("gone" + "/." * 70)}),
    **{f"a missing name of this machine whose path with the climb after it has {903 + letters + 1} bytes": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/{'g' * letters}/..", (MISSING, _lies("<away>")),
        (on_macos, _lies("<away>")), (MISSING, MISSING), away={"f": b"x"})
       for letters, on_macos in ((119, MISSING), (120, NOT_BY_ITS_PATH))},
    "a directory before a name whose path is the longest macOS takes, and is not there": Met(
        {"out": To("<away>"), "f": b"x"}, f"out/{'g' * 122}/x/../f", (MISSING, _lies("<away>", "g" * 122, "f")),
        (NOT_BY_ITS_PATH, _lies("<away>", "g" * 122, "f")), (MISSING, MISSING), above=True, away={"f": b"x"}),
    # the question ends at the directory before the name, with the steps as counted up to there (R20a, 4): read once
    # more for the place, the texts would be past the bound
    "a missing name behind a long place and links of 2,530 names": Met(
        {"xo": To("../q5"), "f": b"x"}, "xo/n/../f", (_not_compared("xo/n"),) * 2, (NOT_BY_ITS_PATH,) * 2,
        (MISSING, MISSING), above=True, beside={**_far("q10", 5), "q10": "<away>/t"},
        away={"t": To(AWAY_LINK), AWAY_LINK: To("d")}),
    # a text macOS refuses with what is left behind it was never followed, so its names are no steps (R20a, 5)
    "a link of this machine that macOS refuses at the bound of steps": Met(
        {"xo": To("../q1"), "d/ffffff": b"x"}, "xo/ffffff", (STEPS, STEPS), (TOO_LONG, STEPS), ((FILE, 1), TOO_LONG),
        beside={**_far("q9"), "q9": "./" * 507 + "q10", "q10": "repo/d"}),
    # words that end outside by themselves count no steps (R20a, 6)
    "a typed loop of 128 names": Met(
        {"f": b"x"}, "../round/x", (TOO_MANY, _lies("../round/x")), (TOO_MANY, _lies("../round/x")), BOTH_TOO_MANY,
        beside={"round": "./" * 127 + "round"}),
    # the bound of steps where this machine reads the text: said also where the system's own error comes after it was
    # passed (Linux at the plain words; macOS where the names before a cancelled one are read a second time), where the
    # links lead somewhere, and before the limit of a long place
    "a loop of this machine of 128 names": Met(
        {"xo": To("../round"), "f": b"x"}, "xo/x", (STEPS, _lies("../round/x")), (TOO_MANY, _lies("../round/x")),
        BOTH_TOO_MANY, beside={"round": "./" * 127 + "round"}),
    "a name behind a loop of this machine of 128 names": Met(
        {"xo": To("../round"), "f": b"x"}, "xo/x/../f", (STEPS, _lies("../round/f")), (STEPS, _lies("../round/f")),
        BOTH_TOO_MANY, above=True, beside={"round": "./" * 127 + "round"}),
    "a file behind links of this machine of too many names": Met(
        {"xo": To("../q1"), "d/f": b"x"}, "xo/f", (STEPS, STEPS), (STEPS, STEPS), ((FILE, 1), (FILE, 1)),
        beside=_far("repo/d")),
    "a file at a long place behind links of this machine of too many names": Met(
        {"xo": To("../q1"), "f": b"x"}, "xo", (STEPS, STEPS), (STEPS, STEPS), ((FILE, 1), (FILE, 1)),
        beside={**_far("q10"), "q10": "<away>/t"}, away={"t": To(f"{AWAY_LINK}/g"), AWAY_LINK: To("d")}),
    # where os.path.realpath answers by interpreter, or otherwise than `real`
    "a link after a loop climbed out of": Met(
        {"own": To("own"), "s": To("a/b"), "a/b/g": b"g", "a/f": b"1", "f": b"2"}, "own/../s/../f",
        (TOO_MANY, _lies("a/f")), (TOO_MANY, _lies("a/f")), BOTH_TOO_MANY, disk_real=("f", "a/f")),
    "a loop of this machine and the side": Met(
        {"xo": To("../back"), "f": b"x"}, "../back", (TOO_MANY, _lies("xo")), (TOO_MANY, _lies("xo")),
        BOTH_TOO_MANY, disk_real=("../back", "../back"), beside={"back": "repo/xo"}),
}


def _met(told) -> object:
    """An answer of `look`, `real` or `converted` as a row of MET names it"""
    if isinstance(told, Untold):
        if told.cut is not None and told.cut.rule == "steps of a side's walk":
            return STEPS
        return NOT_BY_ITS_PATH if told.kind == NOT_BY_ITS_PATH else (told.kind, told.names)
    return _told(told)


def _away(repo, entries) -> str:
    """A directory of this machine beside the top, whose path has 900 bytes, with entries in it, whose own paths may be
    too long for macOS, and a directory `d` with a file, `g`"""
    base = os.path.join(os.path.dirname(repo), "away")
    left = 900 - len(os.fsencode(base))
    directory = base
    while left > 0:  # names of 200 letters, and one that leaves no single byte over
        taken = left if left <= 200 else min(200, left - 2)
        directory, left = directory + "/" + "w" * (taken - 1), left - taken
    assert len(os.fsencode(directory)) == 900
    os.makedirs(directory)
    _written_from_inside(directory, {"d/g": b"g", **entries})
    return directory


@pytest.mark.parametrize("name", sorted(MET))
def test_what_is_said_where_a_bound_is_met_or_the_systems_differ(make_repo, name):
    """What a side says at a limit, and where the systems differ: the modules of the view claim nothing of it, and point
    here. Each row is asked of the revision and of the index, with the facts of Linux and of macOS on one machine (a row
    with entries in <away> with those of this system alone); `converted` says the limit `look` ends in, and nothing
    (None) for every other answer. Beside every row stands a real checkout, asked by the system the test runs on: the
    lookup of the same words, and os.path.realpath where the side gives a path. git makes the checkout, but for a long
    place on macOS (_written_there)"""
    row = MET[name]
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    away = _away(repo, row.away) if row.away else ""
    revision = _commit(repo, {path: To(entry.text.replace("<away>", os.path.relpath(away, repo)))
                              if away and isinstance(entry, To) else entry for path, entry in row.tree.items()})
    for link, text in row.beside.items():
        os.symlink(text.replace("repo", os.path.basename(repo), 1).replace("<away>", os.path.relpath(
            away or parent, parent)), os.path.join(parent, link))
    asked_path = _paired(repo, "paired", row.words) if row.above else os.path.join(
        parent, row.words[3:]) if row.words.startswith("../") else repo + "/" + row.words
    typed, asked_path = [asked_path] if row.above or row.told else [], asked_path + row.then
    if any(LONG_PLACE in path for path in row.tree):
        assert 1024 <= len(os.fsencode(f"{repo}/{LONG_PLACE}/x")) < 4096 - 250
    if away:
        assert len(os.fsencode(away)) < 1024 <= len(os.fsencode(f"{away}/{AWAY_LINK}")) < 4096
        if sys.platform == "darwin":  # a link's text and what is left behind it (13 bytes at most) are one text there
            assert len(os.fsencode(os.path.relpath(away, repo))) + 1 + len(AWAY_LINK) + 13 + 1 <= 1024
    places = cli_side_view.places(repo, *typed)  # where no link above the top writes the words, they are a loader's
    objects, wrong = Objects(repo), []
    try:
        for system, (look, lies) in (("linux", row.linux), ("darwin", row.macos)):
            if away and system != sys.platform:
                continue
            if away and lies[0] == "lies at":
                lies = ("lies at", lies[1].replace("<away>", os.path.relpath(away, repo)))
            for view in side_views(repo, revision, objects, places=places,
                                   platform=host.platform_of(system)).values():
                looked = view.look(asked_path, True)
                told = _met(looked.error) if looked.error is not None else (looked.kind, looked.size)
                said = view.converted(asked_path)
                try:
                    real = ("lies at", os.path.relpath(view.real(asked_path), view.places.real))
                except Untold as limit:
                    real = _met(limit)
                limit = _met(looked.error) if isinstance(looked.error, Untold) else None
                got = (told, None if said is None else _met(said), real)
                if got != (look, limit, lies):
                    wrong.append((system, view.name, got))
        assert not wrong, wrong
    finally:
        objects.close()
    if sys.platform == "darwin" and "j" in row.tree:
        _written_there(repo, row.tree)
    else:
        _checkout(repo, revision)
    assert _look(Disk(), asked_path, True) == row.disk[sys.platform == "darwin"]
    lies = (row.macos if sys.platform == "darwin" else row.linux)[1]
    if row.disk_real is not None or lies[0] == "lies at":
        place = lies[1].replace("<away>", os.path.relpath(away, repo)) if away else lies[1]
        expected = place if row.disk_real is None else row.disk_real[sys.version_info >= (3, 13)]
        assert os.path.relpath(os.path.realpath(asked_path), os.path.realpath(repo)) == expected


def test_a_place_of_this_machine_that_its_path_cannot_ask_for_is_one_stated_limit(make_repo):
    """The lead's ruling R20 of 2026-12-26, on the system the test runs on, Linux too: a file of this machine whose
    whole path is longer than the system takes, reached through a link of the side, or by words that end outside by
    themselves (told to the run or not). The system opens it, link by link; the side does not ask for it, and every
    question that looks there says one limit, with its reason, the path asked and the side's link; nothing is recorded
    as answered by this machine, and it is not the system's error"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"out": To("../typed"), "f": b"x"})
    bound, parent = host.PLATFORM.path_bytes, os.path.dirname(repo)
    deep = "/".join(["x" * 150] * (1 if bound == 1024 else 22))
    away = _away(repo, {f"{deep}/f": b"x"})
    os.symlink(os.path.relpath(away, parent), os.path.join(parent, "typed"))
    whole = os.path.join(os.path.realpath(away), deep, "f")
    through, typed = f"{repo}/out/{deep}/f", f"{parent}/typed/{deep}/f"
    assert max(len(os.fsencode(words)) for words in (through, typed)) < bound <= len(os.fsencode(whole))
    objects = Objects(repo)
    try:
        for places in (cli_side_view.places(repo), cli_side_view.places(repo, typed)):
            for view in side_views(repo, revision, objects, places=places).values():
                for words, names in ((through, (f"out/{deep}/f", "out")), (typed, (typed,))):
                    with pytest.raises(OSError) as content:
                        view.content(words, None, False, None, None)
                    for told in (view.look(words, True).error, view.look(words, False).error,
                                 view.names(words, EVERY_NAME).error, content.value, view.converted(words)):
                        assert isinstance(told, Untold), (view.name, told)
                        assert (told.kind, told.names, told.cut) == (NOT_BY_ITS_PATH, names, None), (view.name, told)
                        assert f"a path of {len(os.fsencode(whole))} bytes" in told.reason, told.reason
                        assert f"{bound - 1} at most" in told.reason and view.name in told.reason, told.reason
                        assert "cannot be asked for by that path on this system" in told.reason, told.reason
                assert view.outside == [], view.name
    finally:
        objects.close()
    _checkout(repo, revision)
    assert _look(Disk(), through, True) == _look(Disk(), typed, True) == (FILE, 1)
    assert _look(Disk(), whole, True) == ("OSError", "ENAMETOOLONG")


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="a user the modes of a directory apply to")
@pytest.mark.parametrize("mode", [0o000, 0o600, 0o100])
def test_nothing_is_answered_past_a_directory_of_this_machine_that_may_not_be_entered(make_repo, mode):
    """The look's k1bso-x2. `closed` is a directory of this machine that the user may not search (or, with the last
    mode, may). The system refuses every name after it, `..` and `.` too: "Permission denied". The side never takes
    such a `..` by its text: `look`, `names` and `content` say the system's error; a name a link above the top wrote,
    whose own lookup is refused, is "not compared"; and where the names before it lead to such a directory, or climb
    over it, `real` says that this cannot be told. On a plain path `real` lets the names stand, as os.path.realpath does"""
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    os.makedirs(os.path.join(parent, "out", "closed", "x"))
    _written_from_inside(os.path.join(parent, "out"), {"f": b"x", "d2/f": b"x", "d2/n/z": b"z"})
    revision = _commit(repo, {"out": To("../out"), "v": To("out/closed/../d2"), "w": To("out/closed/x/../../d2"),
                              "u": To("out/closed/x/.."), "vd": To("out/closed"),
                              "vl": To(f"out/closed/{TOO_LONG_A_NAME}/../../d2"), "vdot": To("out/closed/.")})
    refused, shut = ("PermissionError", "EACCES"), "a directory that may not be entered"
    paired = {  # the words of a link above the top, and a loader's after it: what `look` and `real` say
        ("out/closed/..", "/f"): (_not_compared("out/closed"),) * 2,
        ("out/closed/../f", ""): (_not_compared("out/closed"),) * 2,
        ("out/closed/x/..", "/../f"): (_not_compared("out/closed/x"),) * 2,
        ("vd/n/..", ""): (_not_compared("vd/n"),) * 2,
        ("out/closed/x/y/..", "/../../f"): (refused, shut), ("v/n/..", "/f"): (refused, shut),
        ("w/n/..", "/f"): (refused, shut), ("u/n/..", "/f"): (refused, shut),
        # the length of a name is no knowledge of what lies in such a directory (R20c, 3)
        (f"out/closed/{TOO_LONG_A_NAME}/x/..", "/../../f"): (refused, shut), ("vl/n/..", "/f"): (refused, shut),
        # a refusal at the first of two names ends every question there (R20e, 4)
        ("out/closed/x/y/../..", "/f"): (refused, shut),
        # a last `.` in the text of a link of the side is refused to a lookup, and is no name to `real` (R20e, 5)
        ("vdot/n/..", "/f"): (refused, _not_compared("vdot/n"))}
    # the directory, or the name in it, that the sentence of the limit gives
    place = {"out/closed/x/y/..": "closed/x", "out/closed/x/y/../..": "closed/x", "v/n/..": "closed",
             "w/n/..": "closed/x", "u/n/..": "closed/x",
             f"out/closed/{TOO_LONG_A_NAME}/x/..": f"closed/{TOO_LONG_A_NAME}", "vl/n/..": f"closed/{TOO_LONG_A_NAME}"}
    plain = {"out/closed/../f": (refused, _lies("../out/f")), "v/f": (refused, _lies("../out/d2/f")),
             "out/closed": ((DIRECTORY, 0), _lies("../out/closed")),
             "out/closed//": ((DIRECTORY, 0), _lies("../out/closed")),
             "out/closed/.": (refused, _lies("../out/closed")), "vdot": (refused, _lies("../out/closed"))}
    links = {words: _paired(repo, f"paired{number}", words[0]) for number, words in enumerate(paired)}
    asked_paths = {**{links[words] + words[1]: said for words, said in paired.items()},
                   **{f"{repo}/{words}": said for words, said in plain.items()}}
    objects = Objects(repo)
    os.chmod(os.path.join(parent, "out", "closed"), mode)
    try:
        wrong, entered = [], []
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *links.values())).values():
            for asked_path, (look, real) in asked_paths.items():
                looked = view.look(asked_path, True)
                told = _met(looked.error) if looked.error is not None else (looked.kind, 0)
                if look != (DIRECTORY, 0) and mode != 0o100:
                    with pytest.raises(OSError) as content:
                        view.content(asked_path, None, False)
                    others = [_met(content.value), _met(view.names(asked_path, EVERY_NAME).error)]
                    if others != [look, look]:
                        wrong.append((view.name, asked_path, "content and names", others))
                    limit = view.converted(asked_path)
                    if (None if limit is None else _met(limit)) != (None if look == refused else look):
                        wrong.append((view.name, asked_path, "converted", limit))
                if mode == 0o100:
                    entered.append((view.name, asked_path, told))
                    continue
                kind, names = _real(view, asked_path)
                if (told, kind if kind == shut else (kind, names)) != (look, real):
                    wrong.append((view.name, asked_path, told, kind, names))
        assert not wrong, wrong
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *links.values())).values():
            for (words, then), (_, real) in paired.items():
                if mode == 0o100 or real != shut:
                    continue
                asked_path = links[(words, then)] + then
                with pytest.raises(Untold) as limit:
                    view.real(asked_path)
                assert (limit.value.names, limit.value.cut) == ((asked_path,), None)
                assert limit.value.reason == (
                    f"the lookup of {asked_path} on {view.name} leads through "
                    f"{os.path.join(os.path.realpath(parent), 'out', place[words])}, a directory of this machine that "
                    "may not be entered, or cannot be asked, or a place in one, so where it goes on from there cannot "
                    "be told")
        # words a person typed are read as text first: these name `out/f`, and the directory itself
        typed = [f"{repo}/out/closed/../f", f"{repo}/out/closed/."]
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *typed)).values():
            assert [_look(view, words, True) for words in typed] == [(FILE, 1), (DIRECTORY,)], view.name
            assert _real(view, typed[0]) == _lies("../out/f"), view.name
        _checkout(repo, revision)
        for asked_path, (look, _) in asked_paths.items():
            if mode != 0o100:
                expected = (DIRECTORY,) if look == (DIRECTORY, 0) else refused
                assert _look(Disk(), asked_path, True) == expected, asked_path
        for name, asked_path, told in entered:  # what may be entered is read as before
            system = _look(Disk(), asked_path, True)
            if system != ABSENT or told not in (_not_compared(name) for name in (
                    "out/closed/x/y", "u/n", "vd/n", "vdot/n")):
                assert told[0] == system[0], (name, asked_path)
    finally:
        os.chmod(os.path.join(parent, "out", "closed"), 0o700)
        objects.close()


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="a user the modes of a directory apply to")
def test_a_path_too_long_behind_a_directory_that_may_not_be_entered_is_the_limit_of_length(make_repo):
    """The lead's ruling R20c of 2026-12-26 (the look's k1bsp-1): the length is asked first, by itself, whatever lies on
    the way. So the limit is that of a path too long, and neither "Permission denied", nor "not compared", nor the limit
    of the directory: for the plain words, and for a name a link above the top wrote, whether the directory before it
    lies in `closed`, climbs over a name there, or is `closed` itself. The words count as they are written, so it is the
    same where a text is long only by the `..` after `closed`, or after a link that may not be read. The names are asked
    on macOS alone: with the bound of Linux the text would be longer than a link may hold on every file system"""
    repo = os.fspath(make_repo({}, commit=False))
    bound = host.PLATFORM.path_bytes
    deep = "/".join(["x" * 150] * (1 if bound == 1024 else 22))
    away = _away(repo, {"closed/z": b"z", "d2/n/z": b"z", "d2/f": b"x", "f": b"x"})
    closed = os.path.join(away, "closed")
    tree = {"out": To(os.path.relpath(away, repo)), "vd": To("out/closed"), "f": b"x"}
    words = {}
    if bound == 1024:
        tree["v"] = To(f"out/closed/{deep}/../../d2")
        words = {f"out/closed/{deep}/x/..": "/f", f"vd/{deep}/..": "/f", "v/n/..": "/f"}
        for name, over in (("c", "closed/.."), ("x", "closed/x/../.."), ("u", "unread/..")):
            tree[name] = To(f"out/{over}/{'d2/../' * 20}d2")
            words[f"{name}/n/.."] = "/f"
        unread = os.path.join(away, "unread")
        os.symlink("d2", unread)
        os.chmod(unread, 0, follow_symlinks=False)
    revision = _commit(repo, tree)
    links = {text: _paired(repo, f"paired{number}", text) for number, text in enumerate(words)}
    asked_paths = [f"{repo}/out/closed/{deep}/f", *(links[text] + then for text, then in words.items())]
    assert max(len(os.fsencode(path)) for path in asked_paths) < bound <= len(os.fsencode(f"{closed}/{deep}/f"))
    objects = Objects(repo)
    os.chmod(closed, 0)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *links.values())).values():
            for number, asked_path in enumerate(asked_paths):
                with pytest.raises(OSError) as content:
                    view.content(asked_path, None, False)
                told = [view.look(asked_path, True).error, view.names(asked_path, EVERY_NAME).error, content.value,
                        view.converted(asked_path)]
                if number:  # `real` compares a name; on the plain path the names stand
                    with pytest.raises(Untold) as real:
                        view.real(asked_path)
                    told.append(real.value)
                else:
                    assert view.real(asked_path) == os.path.join(os.path.realpath(away), "closed", deep, "f")
                assert [getattr(error, "kind", error) for error in told] == [NOT_BY_ITS_PATH] * len(told), asked_path
        _checkout(repo, revision)
        for asked_path in asked_paths:  # the system reads name by name, and follows a link that may not be read
            expected = (FILE, 1) if asked_path == links.get("u/n/..", "") + "/f" else ("PermissionError", "EACCES")
            assert _look(Disk(), asked_path, True) == expected, asked_path
    finally:
        os.chmod(closed, 0o700)
        objects.close()


ONLY_MACOS = pytest.mark.skipif(sys.platform != "darwin", reason="a text of a link this long, at the bound of macOS")
DOTS = "/." * 490


@ONLY_MACOS
@pytest.mark.parametrize("text", [f"out/closed/x{DOTS}", f"out/closed/x{DOTS}/..", f"out/closed{DOTS}", f"out/l{DOTS}",
                                  "out/l" + "/" * 980],
                         ids=["a name refused", "a name refused and climbed over", "the directory", "the link",
                              "the link, with separators alone"])
def test_the_length_is_asked_where_a_refusal_is_met_and_of_the_text_as_written(make_repo, text):
    """The lead's ruling R20e (5) of 2026-12-27 (the look's k1bsq-2). The text of a link of the side, `v`, leads to a
    place this machine refuses to show (a name in a directory that may not be entered, that directory, or a link that
    may not be read), and is too long only by the names `.` written behind it, or, for the link, by separators alone,
    which are left out of the count behind a directory only. A name is looked up in `v`: `real` says the limit of
    length, as every question does. On a plain path the names stand, and the link that may not be read is said"""
    if os.geteuid() == 0:
        pytest.skip("a user the modes of a directory and of a link apply to")
    repo = os.fspath(make_repo({}, commit=False))
    away = os.path.join(os.path.dirname(repo), "away")
    closed, link = os.path.join(away, "closed"), os.path.join(away, "l")
    os.makedirs(os.path.join(closed, "x"))
    os.symlink("closed", link)
    revision = _commit(repo, {"out": To("../away"), "v": To(text), "f": b"x"})
    for refused in (closed, link):
        assert len(os.fsencode(refused + DOTS)) >= 1024 > len(os.fsencode(text))
    paired = _paired(repo, "paired", "v/n/..")
    os.chmod(closed, 0)
    os.chmod(link, 0, follow_symlinks=False)
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired)).values():
            asked_path = paired + "/f"
            with pytest.raises(Untold) as content:
                view.content(asked_path, None, False)
            for told in (view.look(asked_path, True).error, view.names(asked_path, EVERY_NAME).error, content.value,
                         view.converted(asked_path)):
                assert isinstance(told, Untold) and told.kind == NOT_BY_ITS_PATH, (view.name, told)
            assert _real(view, asked_path)[0] == NOT_BY_ITS_PATH, view.name
            plain = {"out/closed/x": _lies("../away/closed/x"), "out/l": ("a link that may not be read", (link,))}
            assert _real(view, os.path.join(repo, "v")) == (
                _lies("../away/closed") if text.endswith("..") else next((
                    said for name, said in plain.items() if text.startswith(name)), _lies("../away/closed"))), view.name
    finally:
        os.chmod(closed, 0o700)
        objects.close()


@ONLY_MACOS
def test_separators_after_a_directory_that_may_not_be_entered_are_no_names_in_it(make_repo):
    """The lead's ruling R20e (5) of 2026-12-27 (the look's k1bsq-3): the directory is found, however many separators
    follow it, as one that may be entered is. A name looked up in it by way of that link is "not compared" """
    if os.geteuid() == 0:
        pytest.skip("a user the modes of a directory apply to")
    repo = os.fspath(make_repo({}, commit=False))
    closed = os.path.join(os.path.dirname(repo), "away", "closed")
    os.makedirs(closed)
    revision = _commit(repo, {"out": To("../away"), "v": To("out/closed" + "/" * 980), "f": b"x"})
    assert len(os.fsencode(closed)) + 980 >= 1024
    asked_path, paired = os.path.join(repo, "v"), _paired(repo, "paired", "v/n/..")
    os.chmod(closed, 0)
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired)).values():
            assert _look(view, asked_path, True) == (DIRECTORY,), view.name
            assert _names(view, asked_path, EVERY_NAME) == ("PermissionError", "EACCES"), view.name
            assert view.converted(asked_path) is None and _real(view, asked_path) == _lies("../away/closed"), view.name
            assert _real(view, paired + "/f") == _not_compared("v/n"), view.name
        _checkout(repo, revision)
        assert _look(Disk(), asked_path, True) == (DIRECTORY,)
    finally:
        os.chmod(closed, 0o700)
        objects.close()


@ONLY_MACOS
@pytest.mark.parametrize("there", ["nothing", "a file"])
def test_a_climb_over_a_name_the_system_tells_goes_on_however_long_its_text_is(make_repo, there):
    """The lead's ruling R20e (3) of 2026-12-27. The directory before a name climbs over `gone`, where nothing is, or a
    file, by a text that is too long only as it is written. Nothing was refused, and `gone` itself can be asked for:
    `real` goes on, and compares the name from where it comes to, while a lookup ends at `gone`, with the limit of
    length"""
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    away = _away(repo, {"d2/f": b"x", "d2/n/z": b"z", **({"gone": b"x"} if there == "a file" else {})})
    # the way there in two links, so that no text of a link and what is left behind it are too long together
    middle = os.path.join(parent, *os.path.relpath(away, parent).split(os.sep)[:3])
    os.symlink(os.path.relpath(middle, parent), os.path.join(parent, "first"))
    os.symlink(os.path.relpath(away, middle), os.path.join(middle, "second"))
    revision = _commit(repo, {"out": To("../first/second"), "f": b"x",
                              "p3gone": To("out/gone" + "/x/.." * 30 + "/../d2")})
    asked_path = _paired(repo, "paired", "p3gone/n/..") + "/f"
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, asked_path[:-2])).values():
            with pytest.raises(Untold) as content:
                view.content(asked_path, None, False)
            for told in (view.look(asked_path, True).error, view.names(asked_path, EVERY_NAME).error, content.value,
                         view.converted(asked_path)):
                assert isinstance(told, Untold) and told.kind == NOT_BY_ITS_PATH, (view.name, told)
            assert _real(view, asked_path) == _lies(os.path.relpath(away, repo), "d2/f"), view.name
        _checkout(repo, revision)
        assert _look(Disk(), asked_path, True) == (MISSING if there == "nothing" else ("NotADirectoryError", "ENOTDIR"))
    finally:
        objects.close()


@pytest.mark.skipif(sys.platform != "darwin", reason="a link has no mode of its own here: it can always be read")
@pytest.mark.parametrize("readable", [True, False])
def test_no_answer_goes_through_a_link_of_this_machine_that_may_not_be_read(make_repo, readable):
    """The lead's ruling R20d of 2026-12-26 (the look's k1bsp-x2). On macOS the system follows a link that the user may
    not read, while it refuses to give its text. Such a link may lead back into the repository, and the system, asked
    for a path through it, gives the working tree's file. So the side does not ask: what the link leads to cannot be
    told, one limit, for a link of this machine that a link of the side leads to, and for one above the top, and for
    `real` of a plain path as well. A name a link above the top wrote is "not compared" where it is that link, or is
    looked up in it; behind the link, or past a climb over it, `real` ends in the limit"""
    if os.geteuid() == 0:
        pytest.skip("a user the modes of a link apply to")
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    away = os.path.join(parent, "away")
    os.makedirs(away)
    _written_from_inside(away, {"d2/n/z": b"z", "d2/f": b"x"})
    link, above = os.path.join(away, "l"), os.path.join(parent, "top")
    os.symlink("../repo", link)
    os.symlink("repo", above)
    revision = _commit(repo, {"out": To("../away"), "v": To("out/l/../d2"), "vq": To("out/l/."), "f": b"x",
                              "d/g": b"y"})
    _checkout(repo, revision)
    for path in ("f", "d/g", "d/more"):  # the working tree: other bytes, and one file more
        with open(os.path.join(repo, path), "wb") as file:
            file.write(b"the working tree's")
    through = {f"{repo}/out/l/f": (FILE, 1), f"{repo}/out/l/d": (DIRECTORY,), f"{repo}/out/l": (DIRECTORY,),
               f"{repo}/out/l/": (DIRECTORY,), f"{above}/f": (FILE, 1), f"{above}/d": (DIRECTORY,)}
    paired = {text: _paired(repo, f"paired{number}", text) for number, text in enumerate(
        ("out/l/..", "out/l/x/..", "out/l/x/y/..", "v/n/..", "out/l/x/y/../..", "vq/n/..", "v/n/../.."))}
    kind = "a link that may not be read"
    said = {"out/l/..": _not_compared("out/l"), "out/l/x/..": _not_compared("out/l/x"),
            "out/l/x/y/..": (kind, (link,)), "v/n/..": (kind, (link,)), "out/l/x/y/../..": (kind, (link,)),
            # the first name ends the question, though the place, the top of the repository, is not reached through the
            # link at all
            "v/n/../..": (kind, (link,)),
            "vq/n/..": (kind, (link,))}  # to a lookup; `real` takes a last `.` for no name: the name is not compared
    if not readable:
        for path in (link, above):
            os.chmod(path, 0, follow_symlinks=False)
    objects = Objects(repo)
    try:
        assert _look(Disk(), f"{repo}/d/more", True) == (FILE, 18)
        for typed in ([], list(through)):
            places = cli_side_view.places(repo, *paired.values(), *typed)
            for view in side_views(repo, revision, objects, places=places).values():
                assert _look(view, f"{repo}/out/l", False)[0] == LINK, view.name  # the link itself is told
                view.outside.clear()
                for asked_path, there in through.items():
                    looked = view.look(asked_path, True)
                    if readable:
                        assert _look(view, asked_path, True) == there, (view.name, asked_path)
                        assert there != (DIRECTORY,) or "more" not in _names(view, asked_path, EVERY_NAME), asked_path
                        continue
                    with pytest.raises(OSError) as content:
                        view.content(asked_path, None, False)
                    read = above if asked_path.startswith(above) else link
                    for told in (looked.error, view.names(asked_path, EVERY_NAME).error, content.value,
                                 view.converted(asked_path)):
                        assert isinstance(told, Untold), (view.name, asked_path, told, looked)
                        assert (told.kind, told.names, told.cut) == (kind, (read,), None), (view.name, told)
                        shown = asked_path[len(repo) + 1:] if read == link else asked_path
                        assert told.reason == (
                            f"the lookup of {shown} on {view.name} comes to {read}, a link of this machine whose text "
                            "cannot be read, so where it leads cannot be told")
                    assert _real(view, asked_path) == (kind, (read,)), (view.name, asked_path)
                    assert view.outside == [], view.outside  # this machine answered nothing
                for text, asked_path in ({} if readable else paired).items():
                    with pytest.raises(Untold) as content:
                        view.content(asked_path, None, False)
                    for told in (view.look(asked_path, True).error, view.names(asked_path, EVERY_NAME).error,
                                 content.value, view.converted(asked_path)):
                        assert isinstance(told, Untold) and (told.kind, told.names) == said[text], (text, told)
                    real = _not_compared("vq/n") if text == "vq/n/.." else said[text]
                    assert _real(view, asked_path) == real, (view.name, text)
    finally:
        objects.close()


@pytest.mark.parametrize("system", ["linux", "darwin"])
def test_a_link_above_the_top_read_twice_in_one_question_leads_where_it_leads(make_repo, system):
    """The check of R19, its second point: `x -> <top>/e` beside the top, asked `x/m/../g`, and `e/g -> ../../x/h` in the
    side leads through `x` again. The first reading of `x`, above the top, is none of the reader's of the place: the
    path is `e/h`, as os.path.realpath gives it on the checkout"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"e/g": To("../../x/h"), "e/h": b"x", "e/m/z": b"z"})
    asked_path = os.path.join(os.path.dirname(repo), "x", "m", "..", "g")
    os.symlink(os.path.join(repo, "e"), os.path.join(os.path.dirname(repo), "x"))
    objects = Objects(repo)
    try:
        for places in (cli_side_view.places(repo, asked_path), cli_side_view.places(repo)):
            for view in side_views(repo, revision, objects, places=places, platform=host.platform_of(system)).values():
                assert _real(view, asked_path) == ("lies at", "e/h"), view.name
    finally:
        objects.close()
    _checkout(repo, revision)
    assert os.path.realpath(asked_path) == os.path.join(repo, "e", "h")


def test_the_followed_questions_count_the_text_as_real_does(make_repo):
    """R18, the one count (the check's input C): the names of a link's text that this machine reads, since the text
    leaves the repository and comes back, are steps of every question. Once, each question answers; nine times, each
    says the limit of steps"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {path: To(entry.text.replace("<top>", os.path.basename(repo))) if isinstance(entry, To) else entry
            for path, entry in BY_ITS_OWN_NAME.items()}
    revision = _commit(repo, tree)
    once, often = _paired(repo, "once", "xk/p/../f"), _paired(repo, "often", "xk/" + "p/../" * 9 + "f")
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, once, often)).values():
            assert _look(view, once, True) == (FILE, 1) and _content(view, once, None, False) == ("bytes", b"x")
            assert _real(view, once) == AT_D and view.converted(once) is None, view.name
            with pytest.raises(Untold) as content:
                view.content(often, None, False, None, None)
            with pytest.raises(Untold) as real:
                view.real(often)
            for told in (view.look(often, True).error, view.names(often, EVERY_NAME).error, view.converted(often),
                         content.value, real.value):
                assert isinstance(told, Untold) and told.kind == cli_side_view.OVER_A_BOUND, (view.name, told)
                assert told.cut.rule == "steps of a side's walk", (view.name, told.cut)
    finally:
        objects.close()


def test_a_pair_costs_its_text_once_to_every_question(make_repo):
    """R18 and the lead's word on it of 2026-12-25: a name a link above the top wrote and a `..` cancels costs the names
    of the directory before it, of the links followed for that, and its own, each once, to every question alike, however
    often the walk reads them. Here a pair is 496 steps (`xk`, the 493 names of its text, `p` and `..`), and the place
    `xk/f` another 495 to a question that looks it up. Seven pairs and the place are 3,967 steps, and `look` answers;
    eight are 4,463, the limit. `real`, which counts the place apart from the names before it, each against the bound,
    answers over eight, 3,968, and not over nine"""
    repo = os.fspath(make_repo({}, commit=False))
    tree = {path: To(entry.text.replace("<top>", os.path.basename(repo))) if isinstance(entry, To) else entry
            for path, entry in BY_ITS_OWN_NAME.items()}
    revision = _commit(repo, tree)
    links = {times: _paired(repo, f"times{times}", "xk/" + "p/../" * times + "f") for times in (7, 8, 9)}
    objects = Objects(repo)
    try:
        for system in ("linux", "darwin"):
            for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, *links.values()),
                                   platform=host.platform_of(system)).values():
                assert _look(view, links[7], True) == (FILE, 1), (system, view.name)
                assert _content(view, links[7], None, False) == ("bytes", b"x"), (system, view.name)
                for times in (8, 9):
                    error = view.look(links[times], True).error
                    assert isinstance(error, Untold) and error.cut.rule == "steps of a side's walk", (system, view.name)
                assert [_real(view, links[times])[0] for times in (7, 8, 9)] == ["lies at", "lies at", OVER[0]]
    finally:
        objects.close()


def _said_before_a_name(repo, revision, words) -> Dict[str, tuple]:
    """{view: what `real` says of a link above the top that writes words}; where that is a limit, `look` ends in the
    same one"""
    paired = _paired(repo, "paired", words)
    objects = Objects(repo)
    try:
        told = {}
        for which, view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired)).items():
            told[which] = _real(view, paired)
            if told[which][0] != "lies at":
                error = view.look(paired, True).error
                assert isinstance(error, Untold) and (error.kind, error.names) == told[which], (which, error)
        return told
    finally:
        objects.close()


def test_a_name_git_refuses_before_a_name_ends_real_with_that_limit(make_repo):
    """R18: the directory before the name is one no checkout holds, since git refuses to write it (`outer/.git`, in a
    revision made by `git mktree`: an index takes no such path, so the index's view has no such row)"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _a_revision_holding(repo, ".git", False)
    for last in ("gone", "config"):
        assert _said_before_a_name(repo, revision, f"outer/.git/{last}/../config")["revision"] == (
            cli_side_view.REFUSED_NAME, ("outer/.git",)), last
        os.unlink(os.path.join(os.path.dirname(repo), "paired"))


def test_links_that_are_not_made_here_before_a_name_end_real_with_that_limit(make_repo):
    """R18: git's record says that links cannot be made on this system (core.symlinks false), so a checkout holds a file
    where the side holds the link before the name. The side follows no link then, and says that limit"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"s": To("d"), **PLAIN})
    _git(repo, "config", "core.symlinks", "false")
    told = _said_before_a_name(repo, revision, "s/p/../f")
    assert told["revision"] == told["index"] == (cli_side_view.NO_LINKS_HERE, ("s",))


def test_an_entry_being_merged_before_a_name_ends_real_with_that_limit(make_repo):
    """R18: the entry before the name is being merged, so the index's side cannot tell what it is. The revision's side
    can: a file, where a lookup ends before the name, and `real` lets the names stand as os.path.realpath does"""
    repo = os.fspath(make_repo({}, commit=False))
    _merging(repo)
    told = _said_before_a_name(repo, "HEAD", "f/x/../g")
    assert told == {"index": (cli_side_view.MERGING_ENTRY, ("f",)), "revision": ("lies at", "f/g")}


def test_a_bound_on_gits_trees_before_a_name_ends_real_and_is_no_answer(make_repo, monkeypatch):
    """R18 (the look's k1bsh-1): harmless names use up the bytes of trees one view reads, and the directory before the
    last name can then not be read. Alone that name, which is not there, is "not compared"; behind the others `real`
    says the bound, never the place, and so it does for a plain directory there (its two readings would agree: the
    side cannot know). The harmless directories hold different bytes: a tree is counted once by its id. The index
    reads no tree"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"d0/x/f": b"0", "d1/x/f": b"1", "d2/x/f": b"2", "big/sub/f": b"x",
                              "big/sub/x/g": b"y"})
    bound = sum(int(_git(repo, "cat-file", "-s", revision + name).stdout.decode().strip())
                for name in ("^{tree}", ":big", ":big/sub"))
    row = budgets._NAMED["trees a side reads"]
    monkeypatch.setitem(budgets._NAMED, "trees a side reads", row._replace(limit=bound))
    harmless = "d0/x/../../d1/x/../../d2/x/../../"
    links = {words: _paired(repo, f"paired{number}", words) for number, words in enumerate(
        ("big/sub/gone/../f", harmless + "big/sub/gone/../f", harmless + "big/sub/x/../f"))}
    alone, behind, plain = links.values()
    objects = Objects(repo)
    try:
        for asked_path, said in ((alone, _not_compared("big/sub/gone")), (behind, None), (plain, None)):
            views = side_views(repo, revision, objects, places=cli_side_view.places(repo, *links.values()))
            told = _real(views["index"], asked_path)
            assert told == (("lies at", "big/sub/f") if asked_path == plain else _not_compared("big/sub/gone"))
            if said is not None:
                assert _real(views["revision"], asked_path) == said
                continue
            with pytest.raises(Untold) as limit:
                views["revision"].real(asked_path)
            assert (limit.value.kind, limit.value.cut.rule) == (cli_side_view.OVER_A_BOUND, "trees a side reads")
            assert isinstance(views["revision"].look(asked_path, True).error, Untold)
    finally:
        objects.close()


def test_a_tree_over_the_cap_before_a_name_ends_real_with_that_limit(make_repo, monkeypatch):
    """R18 (the look's k1bsh-1, its second input): one tree over the cap of a tree object, on the way to the directory
    before the name"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"huge/sub/f": b"x", **{f"huge/{number:03}": b"" for number in range(40)}})
    monkeypatch.setattr(cli_side_objects, "TREE_CAP", 1000)
    paired = _paired(repo, "paired", "huge/sub/gone/../f")
    objects = Objects(repo)
    try:
        views = side_views(repo, revision, objects, places=cli_side_view.places(repo, paired))
        with pytest.raises(Untold) as limit:
            views["revision"].real(paired)
        assert (limit.value.kind, limit.value.names, limit.value.cut.rule) == (
            cli_side_view.OVER_A_BOUND, ("huge",), "tree objects of a side")
        assert _real(views["index"], paired) == _not_compared("huge/sub/gone")
    finally:
        objects.close()


def test_the_reason_of_a_name_outside_the_repository_does_not_speak_of_a_link(make_repo):
    """The look's k1bsh-2: the directory before the name is a link of the side that leads out of the repository, and the
    name itself is a file there, or nothing: the reason says what is at the name, and not that a link is"""
    repo = os.fspath(make_repo({}, commit=False))
    out = os.path.join(os.path.dirname(repo), "out")
    os.makedirs(out)
    with open(os.path.join(out, "f"), "wb") as file:
        file.write(b"this machine's\n")
    revision = _commit(repo, {"xo": To("../out"), "d/f": b"x"})
    expected = {"xo/f": "outside the repository a file is there, or on its way",
                "xo/gone": "outside the repository nothing is there, or where it leads"}
    asked_paths = {name: os.path.join(_paired(repo, f"above-{number}", name), "..", "..", "d", "f")
                   for number, name in enumerate(expected)}
    objects = Objects(repo)
    try:
        places = cli_side_view.places(repo, *asked_paths.values())
        for view in side_views(repo, revision, objects, places=places).values():
            for name, asked_path in asked_paths.items():
                with pytest.raises(Untold) as real:
                    view.real(asked_path)
                for told in (real.value, view.look(asked_path, True).error):
                    assert isinstance(told, Untold), (view.name, told)
                    assert (told.kind, told.names) == _not_compared(name), (view.name, told)
                    assert told.reason.endswith(f"on {view.name} {expected[name]}"), (view.name, told.reason)
    finally:
        objects.close()


def test_the_names_left_when_a_walk_leaves_the_tree_are_read_once_and_bounded(make_repo, monkeypatch):
    """The look's k1bsg-4: a change commits a chain of links, each with 508 names of `.` after the next link's name,
    whose last one leaves the repository, on a system that reads a link's text by itself (Linux, stood in here by its
    facts). Every name left is this machine's to read; to read one must not look at all the others. Counted are the
    looks at a name, never the time. Eight links leave some 3,500 names: answered. Forty, all that Linux follows,
    leave 19,800: more than the steps of one walk, and the limit says so before this machine reads any"""
    repo = os.fspath(make_repo({}, commit=False))
    out = os.path.join(os.path.dirname(repo), "out")
    os.makedirs(out)
    looks, most = [0], 4 * cli_side_view.STEPS

    class Counted(host._Word):
        """A name on its way to be read that counts each look at it, and stops the test past the most"""
        @property
        def name(self):
            looks[0] += 1
            assert looks[0] <= most, "the names left are looked at over and over"
            return self[0]
    monkeypatch.setattr(host, "_Word", Counted)
    for count, answered in ((8, True), (40, False)):
        tree = {f"l{number}": To(f"l{number + 1}" + "/." * 508) for number in range(1, count)}
        revision = _commit(repo, dict(tree, **{f"l{count}": To(out), "f": b"x"}), str(count))
        asked_path = os.path.join(repo, "l1")
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, platform=host.platform_of("linux")).values():
                looks[0] = 0
                if answered:
                    assert _look(view, asked_path, True) == (DIRECTORY,), view.name
                    assert view.outside == [cli_side_view.Outside(asked_path, out, "l8")], view.name
                else:
                    error = view.look(asked_path, True).error
                    assert isinstance(error, Untold) and error.kind == cli_side_view.OVER_A_BOUND, (view.name, error)
                    assert error.cut.rule == "steps of a side's walk" and view.outside == [], view.name
        finally:
            objects.close()


def test_the_reason_of_a_name_read_two_ways_says_a_link_where_the_side_holds_one(make_repo):
    """The look's k1bsg-x3: the limit's reason says what the side has at the name: a file, or a link, with the file on
    its way; a link that leads to a file outside the repository is a link too"""
    repo = os.fspath(make_repo({}, commit=False))
    with open(os.path.join(os.path.dirname(repo), "beside"), "wb") as out:
        out.write(b"this machine's\n")
    revision = _commit(repo, {"notes": b"x", "to-notes": To("notes"), "out": To("../beside"), "d/f": b"x"})
    expected = {"notes": "a file is there", "to-notes": "a link is there, and a file, notes, is on its way",
                "out": "a link is there that leads out of the repository, and a file is on its way"}
    links = {name: _paired(repo, f"above-{name}", name) for name in expected}
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(
                repo, *(os.path.join(link, "..", "d", "f") for link in links.values()))).values():
            for name, link in links.items():
                error = view.look(os.path.join(link, "..", "d", "f"), True).error
                assert isinstance(error, Untold) and (error.kind, error.names) == (cli_side_view.READ_TWO_WAYS, (name,))
                assert error.reason.endswith(f"on {view.name} {expected[name]}"), (view.name, error.reason)
    finally:
        objects.close()


def test_a_name_a_person_typed_and_cancelled_is_never_looked_up_in_a_side(make_repo, monkeypatch):
    """C7 (the look's k1bsg-8): `name/..` typed by a person inside the top cancels by its text, and no question looks
    the name up in the side, not even to drop the answer: counted at the one place a side looks a name up. The names here
    would each stop a lookup: the inside of a submodule, a pair of twins, a name nobody holds"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"mod": SUBMODULE, "Twin/x": b"1", "twin/x": b"2", "d/f": b"x"})
    looked, find = set(), SideView._find

    def recorded(self, parts, oid, name):
        looked.add(name)
        return find(self, parts, oid, name)
    monkeypatch.setattr(SideView, "_find", recorded)
    for typed in ("mod/inside/../../d/f", "twin/../d/f", "nobody/../d/f", "d/nobody/../f"):
        asked_path = repo + "/" + typed
        objects = Objects(repo)
        try:
            for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, asked_path)).values():
                looked.clear()
                assert _asked_all(view, asked_path) == [(FILE, 1), (FILE, 1), ("NotADirectoryError", "ENOTDIR"),
                                                        ("bytes", b"x")], (view.name, typed)
                assert view.real(asked_path) == os.path.join(repo, "d", "f"), (view.name, typed)
                assert looked == {"d", "f"}, (view.name, typed, looked)
        finally:
            objects.close()


def _asked_all(view, path) -> list:
    """What `look` (followed and not), `names` and `content` answer for path; `converted` is asked beside them"""
    view.converted(path)
    return [_look(view, path, True), _look(view, path, False), _names(view, path, EVERY_NAME),
            _content(view, path, None, False)]


TOO_MANY_LINKS = ("OSError", "ELOOP")


def test_too_many_links_above_the_top_are_this_machines_answer_and_recorded_once(make_repo):
    """The lead's ruling R12 of 2026-12-25 (C16): where the words given to a question meet this machine's own error
    above the top, before a place is found, the answer is the system's error and the question is recorded like every
    other this machine answers, by each question alone and once for one path, told to the run or not. The record names
    the link at which the bound was passed"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"x"})
    loop = os.path.join(os.path.dirname(repo), "round")
    os.symlink("round", loop)
    asked_path = os.path.join(loop, "f")
    assert [_look(Disk(), asked_path, True), _look(Disk(), asked_path, False), _names(Disk(), asked_path, EVERY_NAME),
            _content(Disk(), asked_path, None, False)] == [TOO_MANY_LINKS] * 4  # the kernel
    record = cli_side_view.Outside(asked_path, loop, None)
    questions = {"look": lambda view: view.look(asked_path, True), "look, link not followed":
                 lambda view: view.look(asked_path, False), "names": lambda view: view.names(asked_path, EVERY_NAME),
                 "content": lambda view: _content(view, asked_path, None, False),
                 "converted": lambda view: view.converted(asked_path)}
    objects = Objects(repo)
    try:
        for places in (cli_side_view.places(repo), cli_side_view.places(repo, asked_path)):
            for question, ask in questions.items():
                for view in side_views(repo, revision, objects, places=places).values():
                    ask(view)
                    assert view.outside == [record], (question, view.name)
            for view in side_views(repo, revision, objects, places=places).values():
                assert _asked_all(view, asked_path) == [TOO_MANY_LINKS] * 4, view.name
                assert view.converted(asked_path) is None and view.outside == [record], view.name
                assert view.leads_outside() == [], view.name  # no link of the side led there
    finally:
        objects.close()


def test_too_many_links_met_on_this_machine_through_a_link_of_the_side_are_recorded_with_the_link(make_repo):
    """The other half of R12: a link of the side leaves the tree and then meets the bound on this machine, so the
    question is recorded with the link, as a link to a missing place outside is. Not recorded: the bound passed in the
    side's own tree; a step of `real`; and the reading of a name a link above the top wrote, which is "not compared" """
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"leaves": To("../round/f"), "own": To("own"), "f": b"x"})
    parent = os.path.dirname(repo)
    os.symlink("round", os.path.join(parent, "round"))
    paired = os.path.join(parent, "paired")
    os.symlink(os.path.join(repo, "leaves", "..", "f"), paired)
    leaves, own = os.path.join(repo, "leaves"), os.path.join(repo, "own")
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired)).values():
            assert _look(view, own, True) == _content(view, own, None, False) == TOO_MANY_LINKS, view.name
            assert view.converted(own) is None and view.outside == [], view.name
            view.real(leaves)
            assert view.outside == [], view.name
            told = view.look(paired, True).error
            assert isinstance(told, Untold) and (told.kind, told.names) == (cli_side_view.READ_TWO_WAYS, ("leaves",))
            assert view.outside == [], view.name
            assert _asked_all(view, leaves) == [TOO_MANY_LINKS, (LINK, len("../round/f")), TOO_MANY_LINKS,
                                                TOO_MANY_LINKS], view.name
            assert view.outside == [cli_side_view.Outside(leaves, os.path.join(parent, "round"), "leaves")], view.name
            assert view.leads_outside() == [cli_side_view.LEADS_OUTSIDE.format(file="leaves", side=view.name)]
    finally:
        objects.close()
    _checkout(repo, revision)
    assert _look(Disk(), leaves, True) == _look(Disk(), own, True) == TOO_MANY_LINKS


def test_a_text_too_long_for_this_machine_above_the_top_is_its_answer_and_recorded(make_repo):
    """R12 for "File name too long": macOS reads a link's text and what is left of the path as one text of at most
    1,023 bytes, so a link above the top of 1,000 bytes with forty more after it is refused there, before a place is
    found: the system's error, recorded. Linux reads the link's text by itself: the words end inside the repository,
    nothing is at the place, and nothing is recorded"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"x"})
    long = os.path.join(os.path.dirname(repo), "long")
    os.symlink("./" * 498 + "repo", long)
    asked_path = os.path.join(long, "n" * 40)
    refused = host.PLATFORM.text_joins
    expected = ("OSError", "ENAMETOOLONG") if refused else ABSENT
    assert _look(Disk(), asked_path, True) == _content(Disk(), asked_path, None, False) == expected  # the kernel
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _asked_all(view, asked_path) == [expected] * 4, view.name
            assert view.outside == ([cli_side_view.Outside(asked_path, long, None)] if refused else []), view.name
    finally:
        objects.close()


def test_whether_a_checkout_converts_a_file_outside_is_a_question_recorded_like_the_others(make_repo, tmp_path):
    """C16 for `converted` (the lead's word of 2026-12-25): asked of words that end outside the repository, or of a link
    of the side that leads there, it has no conversion to tell, and it is recorded as every question is"""
    repo = os.fspath(make_repo({}, commit=False))
    there = _outside(os.fspath(tmp_path))
    there = os.path.join(os.path.realpath(os.path.dirname(there)), os.path.basename(there))
    revision = _commit(repo, {"out": To("../outside/rules.yaml"), "f": b"x"})
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert view.converted(os.path.join(repo, "f")) is None and view.outside == [], view.name
            assert view.converted(there) is None and view.converted(os.path.join(repo, "out")) is None, view.name
            assert view.outside == [cli_side_view.Outside(there, there, None),
                                    cli_side_view.Outside(os.path.join(repo, "out"), there, "out")], view.name
    finally:
        objects.close()


def test_a_name_longer_than_the_system_takes_that_a_link_above_the_top_wrote_is_not_compared(make_repo):
    """The lead's ruling R4 of 2026-12-24 on the letter (N): a link above the top writes `<256 bytes>/../f`. By the
    text the place is `f`; a checkout's lookup fails at the name ("File name too long"). The two readings differ, so
    every question of the side is "not compared", with the name, and the reason holds the system's words"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"x"})
    name, paired = "n" * 256, os.path.join(os.path.dirname(repo), "paired")
    os.symlink(os.path.join(repo, name, "..", "f"), paired)
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=cli_side_view.places(repo, paired)).values():
            with pytest.raises(Untold) as content:
                view.content(paired, None, False, None, None)
            with pytest.raises(Untold) as real:
                view.real(paired)
            for told in (content.value, real.value, view.look(paired, True).error, view.names(paired, EVERY_NAME).error,
                         view.converted(paired)):
                assert isinstance(told, Untold), (view.name, told)
                assert (told.kind, told.names) == (cli_side_view.READ_TWO_WAYS, (name,)), (view.name, told)
                assert os.strerror(errno.ENAMETOOLONG) in told.reason, (view.name, told.reason)
            assert view.outside == [], view.name
    finally:
        objects.close()
    _checkout(repo, revision)
    assert _look(Disk(), paired, True) == ("OSError", "ENAMETOOLONG")


def test_enter_refuses_a_text_that_is_not_absolute(make_repo, monkeypatch):
    """The lead's ruling R8 of 2026-12-25: host.enter takes an absolute text, and the questions of a view and
    places_from make a person's relative words absolute (C1). A relative text is refused, for each way of asking, by an
    error no question takes for an answer of the system, since a place read from the root would be a wrong one in
    silence. The questions go on taking relative words"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"x"})
    monkeypatch.chdir(repo)
    places = cli_side_view.places(".")
    for way in (host.FOLLOWED, host.NOT_FOLLOWED, host.REAL):
        for relative in ("", ".", "f", "./f", "../repo/f"):
            with pytest.raises(host.NotAbsolute, match="must be absolute"):
                host.enter(places, relative, way, host.Links(host.PLATFORM))
    assert not issubclass(host.NotAbsolute, (OSError, ValueError))
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects, places=places).values():
            assert _look(view, "f", True) == _look(view, "../repo/f", True) == (FILE, 1), view.name
            assert view.real("f") == os.path.join(repo, "f"), view.name
    finally:
        objects.close()


def test_a_text_the_system_refuses_whole_is_this_machines_answer_and_recorded(make_repo, monkeypatch):
    """The lead's word of 2026-12-25 on R12: a text as long as the system's bound of a path is refused whole, before any
    name of it is looked at, so the answer is this machine's, the same for every side, and recorded once for one path,
    also where the text is spelt below the top. One byte less is a path like any other, and nothing is recorded"""
    repo = os.fspath(make_repo({}, commit=False))
    revision = _commit(repo, {"f": b"x"})
    monkeypatch.chdir(repo)
    bound = host.PLATFORM.path_bytes
    left = bound - 1 - len(os.fsencode(repo)) - 2
    longest = repo + "/" + "./" * (left // 2) + "/" * (left % 2) + "f"
    assert len(os.fsencode(longest)) == bound - 1
    whole_text, relative = longest[:-1] + "/f", "./" * (bound // 2) + "f"
    refused = [("OSError", "ENAMETOOLONG")] * 4
    objects = Objects(repo)
    try:
        for view in side_views(repo, revision, objects).values():
            assert _look(view, longest, True) == (FILE, 1) and view.converted(longest) is None, view.name
            assert view.outside == [], view.name
            assert _asked_all(view, whole_text) == _asked_all(view, whole_text) == refused, view.name
            assert view.real(whole_text) == os.path.join(repo, "f"), view.name  # os.path.realpath refuses no length
            assert view.outside == [cli_side_view.Outside(whole_text, whole_text, None)], view.name
            assert _asked_all(view, relative) == refused, view.name
            assert view.outside[1:] == [cli_side_view.Outside(relative, os.path.join(repo, relative), None)], view.name
            assert view.leads_outside() == [], view.name
    finally:
        objects.close()
    _checkout(repo, revision)
    assert _look(Disk(), longest, True) == (FILE, 1)
    for asked_path in (whole_text, relative):
        assert [_look(Disk(), asked_path, True), _look(Disk(), asked_path, False), _names(Disk(), asked_path, EVERY_NAME),
                _content(Disk(), asked_path, None, False)] == refused
        assert os.path.realpath(asked_path) == os.path.join(repo, "f")


# ------------------------------------------------- the rows the two modules name are rows of this file's tables

# How the texts of the two modules name what holds a sentence: row "<name>", rows "<name>", "<name>" and "<name>", or
# the name of a test of this file
_ROWS_NAMED = re.compile(r'\brows? ("[^"]+"(?:(?:, | and )"[^"]+")*)')
_TEST_NAMED = re.compile(r"\btest_\w+\b(?!\.py)")


def _named_in(source: str) -> Tuple[set, set]:
    """(the rows, the tests) a module's docstrings and comments name, whatever line a name is broken over"""
    text = " ".join(line.strip().lstrip("#").strip() for line in source.split("\n"))
    rows = {name for told in _ROWS_NAMED.findall(text) for name in re.findall(r'"([^"]+)"', told)}
    return rows, set(_TEST_NAMED.findall(text))


def test_the_names_are_found_however_they_are_written():
    assert _named_in('a (row "one, and\n    two").\n# rows "a", "b" and\n# "c"; test_x_y, tests/test_z.py') == (
        {"one, and two", "a", "b", "c"}, {"test_x_y"})


def test_a_row_name_stands_in_one_table():
    names = [name for table in (MET, REALS, PLAINS, SPELLINGS) for name in table]
    assert len(names) == len(set(names)), sorted(name for name in set(names) if names.count(name) > 1)


@pytest.mark.parametrize("module", [cli_side_view, file_view, host], ids=["cli_side_view", "file_view", "host"])
def test_every_row_and_test_the_docstrings_name_exists(module):
    """What is answered for which input is said by this file, and the texts of the view's modules point here: a row or a
    test they name that is renamed or taken out leaves such a pointer with nothing behind it, and turns this red"""
    with open(module.__file__, encoding="utf-8") as file:
        source = file.read()
    rows, tests = _named_in(source)
    assert "tests/test_views_conform.py" in source, "the module does not say where its cases are"
    assert not rows - {*MET, *REALS, *PLAINS, *SPELLINGS}, "rows that no table holds"
    assert not {name for name in tests if not callable(globals().get(name))}, "tests that this file does not hold"
