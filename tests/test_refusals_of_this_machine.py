"""The invariant behind the lead's rulings R20, R20b and R20d of 2026-12-26 and R20e of 2026-12-27 (the view of a side
of git, cli_side_view). Where this machine refuses to show what a name is or leads to, for any cause but "there is
nothing of that name" and one name longer than the system takes for a name:

- `look`, `names` and `content` end in the system's own error or in a limit (or "not compared") with its true reason;
- `real` ends in a limit or "not compared" while the directory before a name that is to be compared, and that name, are
  read below the repository's top, and at any link that may not be read;
- `converted` gives a limit or None;
- everywhere else `real` may give a path, which is a guess.

Held here over every question the reader puts to this machine (QUESTIONS, which the first test compares with the source
of host and cli_side_view, so that a new one has to be entered here) and over every kind of refusal that can occur
there. A stand-in refuses at one place at a time, always or the first time only, while the system itself would go on:
that is the state in which a wrong answer is visible, since the side and the working tree hold different files at the
same words. An answer is accepted where it is the answer given without the refusal, a stated limit, or the error of the
refusal itself."""
import ast
import errno
import os
import sys
from pathlib import Path

import pytest

from headrace import cli_side_view, host, safe_io, unsearchable
from headrace.cli_side_objects import Objects, index_entries
from headrace.cli_side_view import SideView
from headrace.file_view import EVERY_NAME, FILE, Look, Listing, Untold
from rule_set_repos import repo_maker
from test_views_conform import Disk, To, _checkout, _commit, _paired

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links, and a side of git read (POSIX)")

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
REFUSALS = (errno.EACCES, errno.EPERM, errno.EIO, errno.ENAMETOOLONG, errno.ELOOP, errno.ESTALE, errno.EBUSY,
            errno.ENOTDIR)
# Every question the reader puts to this machine: (module, function, what it calls) -> the name by which the stand-in
# refuses it, or why it has none
QUESTIONS = {
    ("host", "_entry", "os.lstat"): "lstat",
    ("host", "_entry", "os.readlink"): "readlink",
    ("host", "_entry", "os.access"): "access",
    ("host", "places_from", "os.path.realpath"): "realpath",
    ("host", "places_from", "_identity"): "identity",
    ("host", "absolute", "here_or_refused"): "getcwd",
    ("cli_side_view", "look", "self.machine.look"): "look",
    ("cli_side_view", "names", "self.machine.names"): "names",
    ("cli_side_view", "content", "self.machine.content"): "content",
    ("cli_side_view", "_directory_at", "self.machine.look"): "look",
    ("cli_side_view", "_one_directory", "self.machine.look"): "look",
}
# The names the product gives to the kinds of limit at a refusal (cli_side_view.REFUSED_HERE, NOT_READ, NOT_ENTERED),
# written down here
KINDS = {"a place this machine refuses to show", "a link that may not be read", "a directory that may not be entered"}
OUTSIDE_NAMES = {"_identity", "here_or_refused"}  # functions of other modules that ask the system for host


def _questions_in(module: str) -> set:
    """(module, function, call) of every call in the module's source that reaches this machine"""
    pure = {"os.fspath", "os.fsencode", "os.fsdecode", "os.strerror", "os.path.join", "os.path.dirname",
            "os.path.basename", "os.path.isabs", "os.sep.join"}
    found = set()

    def dotted(node) -> str:
        if isinstance(node, ast.Attribute):
            lead = dotted(node.value)
            return f"{lead}.{node.attr}" if lead else ""
        return node.id if isinstance(node, ast.Name) else ""

    def visit(node, where):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            where = node.name
        if isinstance(node, ast.Call):
            name = dotted(node.func)
            if (name.startswith("os.") and name not in pure) or name in OUTSIDE_NAMES | {"open"} or name.startswith(
                    "self.machine."):
                found.add((module, where, name))
        for child in ast.iter_child_nodes(node):
            visit(child, where)
    visit(ast.parse((SRC / f"{module}.py").read_text(encoding="utf-8")), "")
    return found


def test_every_question_to_this_machine_is_in_the_list():
    """A new call of host or of cli_side_view that reaches this machine is entered in QUESTIONS, and refused below"""
    assert _questions_in("host") | _questions_in("cli_side_view") == set(QUESTIONS)


class Refusing:
    """Stands in for this machine: notes each question put to it, and refuses the one that is named (at: the name of the
    question and its path), always or the first time only"""

    def __init__(self):
        self.asked, self.at, self.number, self.once = [], None, 0, False

    def says(self, question: str, path) -> bool:
        """Whether the question is refused now"""
        place = (question, os.fspath(path))
        self.asked.append(place)
        if place != self.at or (self.once and self.asked.count(place) > 1):
            return False
        return True

    def ask(self, question: str, path, real):
        if self.says(question, path):
            raise OSError(self.number, os.strerror(self.number), os.fspath(path))
        return real()


class _Os:
    """The module os as host, safe_io or unsearchable sees it, with the questions of this machine put to refusing"""

    def __init__(self, refusing: Refusing, questions: tuple):
        self._refusing, self._questions, self.path = refusing, questions, _Path(refusing)

    def __getattr__(self, name):
        real, refusing = getattr(os, name), self._refusing
        if name not in self._questions:
            return real
        if name == "access":
            return lambda path, mode: not refusing.says("access", path) and real(path, mode)
        if name == "getcwd":
            return lambda: refusing.ask("getcwd", ".", real)
        asked_as = "identity" if name == "stat" else name
        return lambda path, *more, **named: refusing.ask(asked_as, path, lambda: real(path, *more, **named))


class _Path:
    def __init__(self, refusing: Refusing):
        self._refusing = refusing

    def __getattr__(self, name):
        real, refusing = getattr(os.path, name), self._refusing
        return real if name != "realpath" else lambda path, **named: refusing.ask("realpath", path, lambda: real(path))


class RefusingDisk(Disk):
    """The view of this machine that a side is handed, refusing in its turn"""

    def __init__(self, refusing: Refusing):
        self._refusing = refusing

    def look(self, path, follow, hint=None):
        try:
            return self._refusing.ask("look", path, lambda: Disk.look(self, path, follow))
        except OSError as error:
            return Look(None, None, 0, (), error)

    def names(self, directory, keep):
        try:
            return self._refusing.ask("names", directory, lambda: Disk.names(self, directory, keep))
        except OSError as error:
            return Listing((), error)

    def content(self, path, limit, nofollow, looked=None, judged=None):
        return self._refusing.ask("content", path, lambda: Disk.content(self, path, limit, nofollow))


def _looked(look: Look):
    if look.error is not None:
        raise look.error
    return look.kind, look.size


def _listed(listing: Listing):
    if listing.error is not None:
        raise listing.error
    return tuple(sorted(listing.names))


def _converted(view, path):
    """The limit that `converted` hands back, raised as every other question raises it"""
    limit = view.converted(path)
    if limit is not None:
        raise limit


ASKED = {"look": lambda view, path: _looked(view.look(path, True)),
         "look, the link itself": lambda view, path: _looked(view.look(path, False)),
         "names": lambda view, path: _listed(view.names(path, EVERY_NAME)),
         "content": lambda view, path: view.content(path, None, False),
         "converted": _converted,
         "real": lambda view, path: view.real(path)}


def _world(repo) -> tuple:
    """(the revision, the plain words, the words of links above the top and the names after them). Links of this machine
    that lead back into the repository stand beside the top and in `away`, where the side's `out` leads; every file and
    list of the working tree differs from the side's"""
    parent = os.path.dirname(repo)
    away = os.path.join(parent, "away")
    os.makedirs(os.path.join(away, "sub", "n"))
    os.makedirs(os.path.join(away, "plain", "n"))
    os.makedirs(os.path.join(parent, "deep"))
    for path, data in (("f", b"away"), ("plain/f", b"plain"), ("sub/f", b"a file")):
        Path(away, path).write_bytes(data)
    for link, text in (("away/l", "../repo"), ("away/sub/l", "../../repo"), ("top", "repo"), ("deep/top", "../repo"),
                       ("away/m", "sub")):
        os.symlink(text, os.path.join(parent, link))
    revision = _commit(repo, {"out": To("../away"), "f": b"x", "d/g": b"y", "d/n/z": b"z", "v": To("out/m/../plain"),
                              "w": To("out/l/../away/plain")})
    _checkout(repo, revision)
    for path in ("f", "d/g", "d/more"):
        Path(repo, path).write_bytes(b"the working tree's")
    plain = [os.path.join(repo, words) for words in (
        "out/l/f", "out/l/d", "out/l", "out/l/", "out/sub/l/f", "out/sub/../l/f", "out/m/l/d", "out/plain/f",
        "out/plain", "out/gone", "f", "v/f")]
    plain += [os.path.join(parent, words) for words in (
        "top", "top/f", "deep/top/d", "deep/../top/d/g", "deep/../repo/f")]
    if os.path.exists(os.path.join(parent, "REPO")):  # a volume that folds letter case: the top known by identity alone
        plain += [os.path.join(parent, "REPO", "f"), os.path.join(parent, "deep", "..", "REPO", "d")]
    pairs = {_paired(repo, f"paired{number}", text): then for number, (text, then) in enumerate((
        ("out/l/..", "/f"), ("out/l/n/..", "/f"), ("out/l/d/n/..", "/g"), ("out/plain/n/..", "/f"),
        ("out/plain/n/..", "/../f"), ("v/n/..", "/f"), ("w/n/..", "/f"), ("out/sub/n/..", "/../f"),
        ("out/m/n/..", "/../f"), ("d/n/..", "/g"), ("w/gone/..", "/f"), ("v/gone/..", "/f"), ("out/l/gone/..", "/f"),
        ("out/m/gone/..", "/../f")))}
    return revision, plain, pairs


def _answer(ask):
    try:
        return "answer", ask()
    except (OSError, ValueError) as error:
        return "error", error


def _accepted(got, usual, number: int, by_its_text: bool) -> bool:
    """Whether got is an answer that a refusal (number) may leave: usual, a limit, or the refusal's own error.
    by_its_text: any path is accepted from `real`, by the ruling R20e, 2: on a plain path, and for a place above the
    top, before a place is found, a name stands that this machine refuses to show, as with os.path.realpath; not so at a
    link that may not be read. The rule lets it stand for the place AFTER the names that are compared as well; the words
    asked here hold no name that only such a place would meet, so nothing is accepted for that"""
    if got[0] == "answer":
        return got == usual or by_its_text
    if isinstance(got[1], (Untold, unsearchable.CannotTell)) or got[1].errno == number:
        return True
    return usual[0] == "error" and type(got[1]) is type(usual[1]) and got[1].errno == usual[1].errno


def _of_the_refusal(got, asked: str, number: int) -> bool:
    """Whether a limit by which `real` says that this machine refuses to show a place is of the kind that belongs to the
    refusal (asked: the question refused): the text of a link, for want of permission, or any other. A name that is not
    compared, and an answer that is no such limit, are not judged here"""
    kinds = "a link that may not be read", "a directory that may not be entered", "a place this machine refuses to show"
    if got[0] != "error" or getattr(got[1], "kind", None) not in kinds:
        return True
    return got[1].kind == kinds[0 if asked == "readlink" else 1 if number == errno.EACCES else 2]


def _put_in_place(monkeypatch, refusing) -> None:
    monkeypatch.setattr(host, "os", _Os(refusing, ("lstat", "readlink", "access")))
    monkeypatch.setattr(safe_io, "os", _Os(refusing, ("stat",)))
    monkeypatch.setattr(unsearchable, "os", _Os(refusing, ("getcwd",)))


@pytest.fixture
def make_repo(tmp_path, monkeypatch):
    return repo_maker(tmp_path, monkeypatch)


@pytest.mark.parametrize("side", ["revision", "index"])
def test_no_answer_goes_through_or_past_a_refusal(make_repo, monkeypatch, side):
    """Each question, at each place it asks this machine about, with each refusal; each of KINDS is met"""
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    revision, plain, pairs = _world(repo)
    refusing, objects = Refusing(), Objects(repo)
    more = {"revision": revision} if side == "revision" else {"index": index_entries(repo)}
    monkeypatch.chdir(repo)
    wrong, seen, kinds = {}, set(), set()
    _put_in_place(monkeypatch, refusing)
    try:
        places = cli_side_view.places(repo, *pairs)
        words = [(path, False) for path in (*plain, "out/l/f")] + [(link + then, True) for link, then in pairs.items()]
        for path, compared in words:
            for question, ask in ASKED.items():
                view = SideView(objects, places, side, RefusingDisk(refusing), **more)
                refusing.asked, refusing.at = [], None
                usual = _answer(lambda: ask(view, path))
                assert usual[0] == "error" or question == "converted" or b"the working" not in repr(usual).encode()
                for place in dict.fromkeys(refusing.asked):
                    seen.add(place[0])
                    above = os.path.dirname(place[1]) in (parent, f"{parent}/deep") and not place[1].startswith(
                        f"{parent}/away")
                    for number in REFUSALS if place[0] != "access" else (errno.EACCES,):
                        for once in (False, True):
                            refusing.asked, refusing.at, refusing.number, refusing.once = [], place, number, once
                            got = _answer(lambda: ask(view, path))
                            refusing.at = None
                            kinds.add(getattr(got[1], "kind", None))
                            by_text = question == "real" and (not compared or above) and place[0] != "readlink"
                            if not (_accepted(got, usual, number, by_text) or (
                                    question == "converted" and got == ("answer", None))) or not (
                                    _of_the_refusal(got, place[0], number) or question != "real"):
                                key = (place[0], errno.errorcode[number], "once" if once else "always")
                                wrong.setdefault((question, path, place[1]), []).append((key, got))
    finally:
        objects.close()
    for (question, path, place), said in wrong.items():
        by_answer = {}
        for (asked, number, times), got in said:
            by_answer.setdefault((asked, repr(got)), []).append(f"{number} {times}")
        for (asked, got), numbers in by_answer.items():
            print(f"WRONG | {question} of {path} | {asked} of {place} refused ({', '.join(numbers)}) | {got}".replace(
                parent, "<parent>"))
    assert seen >= {"lstat", "readlink", "access", "look", "names", "content", "getcwd"}, seen
    assert kinds >= KINDS, KINDS - kinds
    assert not wrong, f"{len(wrong)} places where a refusal is taken for an answer; each is printed"


def test_the_repositorys_top_is_not_asked_whether_it_may_be_entered(make_repo, monkeypatch):
    """The lead's ruling R20e (6) of 2026-12-27 (the look's k1bsq-1). A link of this machine leads to the top of the
    repository, and the system says that the top may not be entered: once a place is the top, its own permission is not
    asked, for a `..` after it either. Every question has the side's answer, as without the refusal, and never the
    working tree's, whose link `v` leads elsewhere here than the side's"""
    repo = os.fspath(make_repo({}, commit=False))
    parent = os.path.dirname(repo)
    revision, _, pairs = _world(repo)
    os.unlink(os.path.join(repo, "v"))
    os.symlink("d", os.path.join(repo, "v"))
    refusing, objects = Refusing(), Objects(repo)
    _put_in_place(monkeypatch, refusing)
    wrong = []
    try:
        places = cli_side_view.places(repo, *pairs)
        for side, more in (("revision", {"revision": revision}), ("index", {"index": index_entries(repo)})):
            for path in ("repo/out/l", "repo/out/l/", "repo/out/l/f", "repo/out/l/d", "repo/out/l/../away/f", "top",
                         "top/", "top/f", "top/v/f", "top/../away/f"):
                for question, ask in ASKED.items():
                    view = SideView(objects, places, side, RefusingDisk(refusing), **more)
                    refusing.at, answers = None, []
                    for refusing.at in (None, ("access", os.path.realpath(repo))):
                        refusing.asked, refusing.once = [], False
                        answers.append(repr(_answer(lambda: ask(view, f"{parent}/{path}"))))
                    if answers[0] != answers[1]:
                        wrong.append((side, question, path, *answers))
    finally:
        objects.close()
    for one in wrong:
        print("WRONG |", *one)
    assert not wrong, f"{len(wrong)} answers that turn on the permission of the top; each is printed"


def test_a_place_that_is_refused_is_named_with_the_systems_words(make_repo, monkeypatch):
    """The sentence, and the names, of the limit by which `real` ends at a directory before a name that this machine
    refuses to show for another cause than a permission"""
    repo = os.fspath(make_repo({}, commit=False))
    revision, _, pairs = _world(repo)
    refusing, objects = Refusing(), Objects(repo)
    _put_in_place(monkeypatch, refusing)
    sub = os.path.join(os.path.realpath(os.path.dirname(repo)), "away", "sub")
    link = next(link for link in pairs if os.readlink(link) == f"{repo}/out/sub/n/..")
    try:
        view = SideView(objects, cli_side_view.places(repo, *pairs), "HEAD", RefusingDisk(refusing), revision=revision)
        for question in ("lstat", "look"):
            refusing.asked, refusing.at, refusing.number = [], (question, sub), errno.EIO
            with pytest.raises(Untold) as limit:
                view.real(link + "/f")
            assert (limit.value.kind, limit.value.names, limit.value.cut) == (
                "a place this machine refuses to show", (link + "/f",), None)
            assert limit.value.reason == (
                f"the lookup of {link}/f on HEAD comes to {sub}, which this machine refuses to show "
                f"({os.strerror(errno.EIO)}), so what is there cannot be told")
    finally:
        objects.close()


def test_a_place_that_may_be_the_top_is_not_passed_over_a_refusal(make_repo, monkeypatch):
    """A directory that a reading stands in without having looked at it (the root, where a reading begins) is asked for
    its identity, since it may be the repository's top. Here the top is the root, known by its identity alone: a refusal
    there is the answer, and the reading does not go on as if the root were another directory"""
    places = cli_side_view.places(os.fspath(make_repo({"f": "x"})))._replace(identity=safe_io._identity(os.sep))
    refusing = Refusing()
    _put_in_place(monkeypatch, refusing)

    def entered():
        return host.enter(places, "/nobody/f", host.FOLLOWED, host.Links(host.PLATFORM))
    assert (entered().where, entered().path) == (host.INSIDE, "nobody/f")
    for number in REFUSALS:
        refusing.asked, refusing.at, refusing.number = [], ("lstat", os.sep), number
        got = entered()
        assert (got.where, got.refused, got.ended.errno) == (host.OUTSIDE, True, number)


@pytest.mark.parametrize("first", ["told", "closed"])
def test_a_link_met_only_at_the_second_look_is_answered_as_the_first_look_found_it(make_repo, monkeypatch, first):
    """The review k1bsr of 2026-12-27. `real` reads the directory before a name that is to be compared, and looks at
    `away/m` twice: when it is met, and when a `..` climbs over it. The first look finds something else than the link
    that is there at the second. Where the first look was told that nothing is there, that is no refusal: the name
    stands, and the answer is the usual one. Where it was told of a directory that may not be entered, that refusal is
    said, and not that the text of a link cannot be read"""
    repo = os.fspath(make_repo({}, commit=False))
    revision, _, pairs = _world(repo)
    refusing, objects = Refusing(), Objects(repo)
    away = os.path.join(os.path.realpath(os.path.dirname(repo)), "away")
    name = os.path.join(away, "m")
    asked_path = next(link for link in pairs if os.readlink(link) == f"{repo}/v/n/..") + "/f"
    places = cli_side_view.places(repo, *pairs)
    view = SideView(objects, places, "HEAD", RefusingDisk(refusing), revision=revision)
    try:
        assert view.real(asked_path) == os.path.join(away, "plain", "f")
        if first == "told":
            _put_in_place(monkeypatch, refusing)
            refusing.asked, refusing.at, refusing.number, refusing.once = [], ("lstat", name), errno.ENOENT, True
            assert view.real(asked_path) == os.path.join(away, "plain", "f")
            assert refusing.asked.count(("lstat", name)) >= 2
            return
        looks, entry, identity = [], host._entry, safe_io._identity(os.path.join(away, "sub"))

        def looked(path):
            looks.append(path)
            return (host.CLOSED, identity, "") if path == name and looks.count(name) == 1 else entry(path)
        monkeypatch.setattr(host, "_entry", looked)
        with pytest.raises(Untold) as limit:
            view.real(asked_path)
        assert looks.count(name) >= 2
        assert (limit.value.kind, limit.value.names, limit.value.cut) == (
            "a directory that may not be entered", (asked_path,), None)
        assert limit.value.reason == (
            f"the lookup of {asked_path} on HEAD leads through {name}, a directory of this machine that may not be "
            "entered, or cannot be asked, or a place in one, so where it goes on from there cannot be told")
    finally:
        objects.close()


def test_the_top_known_by_its_identity_alone_and_not_to_be_entered(make_repo, monkeypatch):
    """The review k1bsr of 2026-12-27, and the ruling R20e, 6. The repository's top is `shut`, a directory that may
    not be entered, and nothing but its identity says that it is the top. Where the first look gives no identity and
    the second is refused, it is not known whether `shut` is the top: that refusal is the answer, also with no name
    behind `shut`. Where the identity is given, the reading goes on in the repository: by this spelling, and for a
    name that a link above the top wrote and a `..` cancelled"""
    repo = os.fspath(make_repo({"f": "x"}))
    parent = os.path.realpath(os.path.dirname(repo))
    shut, link = os.path.join(parent, "shut"), os.path.join(parent, "a")
    os.mkdir(shut)
    os.symlink("shut/d/n/..", link)
    entry, identity = host._entry, safe_io._identity(shut)
    places = cli_side_view.places(repo, link)._replace(identity=identity)

    def entered(path):
        return host.enter(places, path, host.FOLLOWED, host.Links(host.PLATFORM))
    for number in REFUSALS:
        for path in (shut, f"{shut}/f"):
            looks = []

            def refused(asked):
                looks.append(asked)
                if asked != shut:
                    return entry(asked)
                if looks.count(shut) == 1:
                    return host.CLOSED, None, ""
                raise OSError(number, os.strerror(number), asked)
            monkeypatch.setattr(host, "_entry", refused)
            got = entered(path)
            assert (got.where, got.refused, got.ended and got.ended.errno) == (host.OUTSIDE, True, number), path
            assert looks.count(shut) == 2, path
    monkeypatch.setattr(host, "_entry", lambda asked: (host.CLOSED, identity, "") if asked == shut else entry(asked))
    assert (entered(f"{shut}/f").where, entered(f"{shut}/f").path) == (host.INSIDE, "f")
    got = entered(f"{link}/g")
    assert (got.where, got.path, got.pairs) == (host.INSIDE, "d/g", ("d/n",))


class ReplacingDisk(Disk):
    """The view of this machine that a side is handed, where the directory at place becomes a file just before the first
    look at it, so that this look says FILE at a directory that the walk has passed a moment before"""

    def __init__(self, place: str):
        self.place, self.said = place, []

    def look(self, path, follow, hint=None):
        if os.fspath(path) != self.place:
            return Disk.look(self, path, follow)
        if not self.said:
            os.rename(self.place, self.place + "-before")
            Path(self.place).write_bytes(b"a file now")
        self.said.append(Disk.look(self, path, follow))
        return self.said[-1]


@pytest.mark.parametrize("side", ["revision", "index"])
def test_a_file_that_takes_the_place_of_a_directory_the_walk_has_passed_is_no_directory(make_repo, side):
    """A link above the top writes `out/plain/n/..`, and `out/plain` leads to a directory of this machine. It is one
    when the walk passes it, and a file when this machine's view is asked what is there. So the names before `n` lead
    to no directory: nothing is compared, and the reading goes on (_both_readings_agree). `look`, `names` and `content`
    then meet the system's own error at the place, `real` gives the path, as os.path.realpath does behind a file, and
    `converted` says nothing. Taken for a directory still, the place would be compared, and each question would end in
    the limit of a name that is read two ways"""
    repo = os.fspath(make_repo({}, commit=False))
    revision, _, pairs = _world(repo)
    plain = os.path.join(os.path.realpath(os.path.dirname(repo)), "away", "plain")
    link = next(link for link in pairs if os.readlink(link) == f"{repo}/out/plain/n/..")
    objects, more = Objects(repo), {"revision": revision} if side == "revision" else {"index": index_entries(repo)}
    not_there, answers = ("error", "NotADirectoryError", errno.ENOTDIR), {}
    try:
        places = cli_side_view.places(repo, *pairs)
        assert SideView(objects, places, side, Disk(), **more).content(link + "/f", None, False) == b"plain"
        for question, ask in ASKED.items():
            disk = ReplacingDisk(plain)
            how, got = _answer(lambda: ask(SideView(objects, places, side, disk, **more), link + "/f"))
            answers[question] = (how, got) if how == "answer" else (
                how, type(got).__name__, getattr(got, "kind", got.errno))
            assert disk.said and disk.said[0].kind == FILE, question
            os.unlink(plain)
            os.rename(plain + "-before", plain)
    finally:
        objects.close()
    assert answers == {"look": not_there, "look, the link itself": not_there, "names": not_there, "content": not_there,
                       "converted": ("answer", None), "real": ("answer", os.path.join(plain, "f"))}


@pytest.mark.parametrize("question", ["realpath", "identity"])
def test_the_places_of_a_run_are_not_made_over_a_refusal(make_repo, monkeypatch, question):
    """What a run asks once, of the repository's top: a refusal there is the error of making the places, or leaves
    places by which each question is answered as without it"""
    repo = os.fspath(make_repo({}, commit=False))
    revision, plain, _ = _world(repo)
    refusing, objects = Refusing(), Objects(repo)
    _put_in_place(monkeypatch, refusing)
    wrong = []
    try:
        usual_places = cli_side_view.places(repo)
        place = next(asked for asked in refusing.asked if asked[0] == question)
        for number in REFUSALS:
            refusing.asked, refusing.at, refusing.number = [], place, number
            made = _answer(lambda: cli_side_view.places(repo))
            refusing.at = None
            if made[0] == "error":
                if made[1].errno != number:
                    wrong.append((errno.errorcode[number], made))
                continue
            for path in plain:
                for name, ask in ASKED.items():
                    got, usual = (_answer(lambda: ask(SideView(
                        objects, places, "HEAD", RefusingDisk(refusing), revision=revision), path))
                        for places in (made[1], usual_places))
                    if repr(got) != repr(usual):
                        wrong.append((errno.errorcode[number], name, path, got, usual))
    finally:
        objects.close()
    for one in wrong:
        print("WRONG |", *one)
    assert not wrong, f"{len(wrong)} answers over a refusal; each is printed"
