"""The oracle of the one place that turns a person's words into a place (line S of K1 B; the clauses C1 to C18 of the
design), and the tables it is walked over (its section 6). Written from the rule and never from the product's lines;
this file imports nothing of the product, and nothing but `collections` and `itertools`: a test holds that.

A world is a table {absolute path: entry}. An entry is ("dir",), ("file",), ("link", text), or ("dir", path) for
another spelling of a directory; ("closed",), a directory of this machine nobody may search; ("link", None), a link of
it that may not be read; and in a side's own entries ("untold", why): what a checkout of the side holds there, the side
cannot tell (the inside of a submodule); a third part says that the reason is a bound of the package. `machine` holds
what lies outside the top, AND the top itself as a directory (without it no path ever enters). Each of `sides` holds
`machine` and that side's own entries: what a checkout of that side in this place would be. `told` is the list of the
told texts, absolute (told_texts makes it). `way` is "followed", "not followed" or "real". MAX is the system's bound of
links and STEPS the package's own bound of the components one question of a side reads: the test file writes both down
and hands them in."""
import collections
import itertools

MAX = STEPS = None  # handed in by the test file, which does not read them from the product
# The bytes a system takes where it joins a link's text with what is left of the path, the byte that ends it among them
# (macOS: 1,024); None where it reads each text by itself (Linux). Handed in too
JOINED = None
# The bytes a system takes for a whole path, that byte among them (macOS 1,024, Linux 4,096): `real` asks for each link
# by its whole path, as os.path.realpath does; and a place of this machine is asked for by its whole text (R20). And how
# long one name may be, on both, counted in what NAME_IN says: "bytes" (Linux), or "units", those of UTF-16 (macOS)
WHOLE, NAME, NAME_IN = None, 255, "bytes"
# R20: the limit of a side at a place of this machine that cannot be asked for by its text. Never "a name too long"
TOO_FAR = "a place too long to ask for"
# R20d: a link of this machine whose text the system refuses to show, and the limit of a side at what it leads to
UNREADABLE, NO_TEXT = ("link", None), "a link that may not be read"
LIMITS = ("too many links", "too many steps", TOO_FAR, NO_TEXT)
# A directory of this machine without search permission, and what a lookup of any name in it says
CLOSED, NO_PERMISSION = ("closed",), "no permission"
PERSON, LOADER = "person", "loader"
WAYS = FOLLOWED, NOT_FOLLOWED, REAL = "followed", "not followed", "real"
Name = collections.namedtuple("Name", "text writer by_a_link")


# ------------------------------------------------------------------------------------------------ the rule

def parent(path):
    return path.rsplit("/", 1)[0] or "/"


def below(directory, name):
    return directory.rstrip("/") + "/" + name


def plain(text):
    return [name for name in text.split("/") if name not in ("", ".")]


def read(told, asked):
    """C2: the names of the asked text, each with its writer: compared by names, and the most names count"""
    names = asked.split("/")
    spots = [at for at, name in enumerate(names) if name not in ("", ".")]
    persons = 0
    for words in map(plain, told):
        if words and [names[at] for at in spots[:len(words)]] == words:
            persons = max(persons, spots[len(words) - 1] + 1)
    return [Name(name, PERSON if at < persons else LOADER, False) for at, name in enumerate(names)]


class Lookup:
    """C15: one question, one count of links. pairs: the pairs of C13; cancelled: every name cancelled inside;
    shown: the directory the reader stands in, in the spelling a real reading answers with (C14: a link followed, a
    plain name as it was typed), where the tables know one spelling of it alone;
    at: the directory a reading ended in, as the tables spell it;
    steps: the components read so far, of the path and of the text of every link it follows, `.`, `..` and empty ones
    among them, whoever reads them, each text whole when it is begun or its link is followed; or None where they are
    not counted (a system has no such bound). The count is one on every system for one layout; a link's absolute text
    counts the path where the repository lies;
    compared: a real reading of the directory K of a pair, which what cannot be told ends, and a `..` over a name left
    unread for its length (R20); elsewhere the name stands, but for a bound of the package's own, which ends every
    reading;
    began: the links whose text THIS reader began to read; being_read may hold others too, handed down from the reading
    above the top to see a loop, whose numbers count the names of another text;
    known: where a link of `began` led, once read to its end by a counted real reading: met again, it is not read again;
    names_after_a_loop: a real reading passed a loop with names left, which systems do not answer alike"""

    def __init__(self, way, links=0, being_read=(), shown="/", steps=None, compared=False):
        self.way, self.links, self.being_read, self.shown = way, links, dict(being_read), shown
        self.pairs, self.cancelled, self.steps, self.at = [], [], steps, None
        self.unread = False                                         # `real` left a link unread for its length
        self.compared, self.began, self.known = compared, set(), {}
        self.names_after_a_loop = False

    def again(self, links, steps):
        return Lookup(self.way, links, self.being_read, self.shown, steps)


def system(world, at, left, lookup, top, stop):
    """How a system reads a row of names from the directory `at`; with `stop` it stops at the top. The place an answer
    names is spelt as the tables spell it, and for "real" as os.path.realpath does (lookup.shown)"""
    real, counted = lookup.way == "real", lookup.steps is not None
    if counted:                                                     # a text counts whole: here, and where a link is met
        lookup.steps += len(left)
    # The directories entered that nobody may search, each with the names that were left there. Each entry is asked of
    # the table once, when its name is read, as a system asks for it: what the table is asked is what a recorder may
    # note
    closed = {at: left} if world.get(at) == CLOSED else {}
    while True:
        if stop and at == top:                                      # C6: at the start, after a name, after a ".."
            return "TOP", at, left
        if counted and lookup.steps > STEPS:
            return "too many steps", at, left
        if not left:
            lookup.at = at
            return ("real", lookup.shown, left) if real else ("dir", at, left)
        if real and counted:
            ended = [link for link, rest in lookup.being_read.items() if len(left) <= rest and link in lookup.began]
            lookup.known.update((link, (at, lookup.shown)) for link in ended)
        lookup.being_read = {link: rest for link, rest in lookup.being_read.items() if len(left) > rest}
        name, left = left[0], left[1:]
        if (lookup.compared or not real) and name.text and at in closed:
            if too_far(at, closed[at], top):                        # R20c: by its length alone, whatever lies there
                return TOO_FAR, at, left
            if real and all(one.text in ("", ".") for one in (name, *left)):
                continue                                            # R20e (5): no name in it, so K is the directory
            # what cannot be entered cannot be told, whatever the name; a followed question gets the system's own words
            return "untold" if real else NO_PERMISSION, at, left
        if name.text in ("", "."):
            continue
        if name.text == "..":
            if real and lookup.compared and left_unread(lookup.shown):
                return TOO_FAR, at, left                            # R20 (2): nobody knows where that name led
            at = parent(at)
            lookup.shown = parent(lookup.shown)
            continue
        spot, spelt = below(at, name.text), below(lookup.shown, name.text)
        entry = world.get(spot)
        if real and behind(closed, at):
            entry, lookup.unread = None, True                       # nobody reads it: the name stands
        if not real and too_long(name.text):
            return "a name too long", spot, left
        ends = entry in (None, UNREADABLE) or entry[0] == "file"    # a reading ends here, whatever is left
        if not real and too_far(spot, left if ends else (), top):
            return TOO_FAR, spot, left                              # R20 (1) and (4)
        if real and entry and entry[0] == "link" and (
                too_long(name.text) or WHOLE and len(spelt.encode()) >= WHOLE):
            entry = None                                            # the system refuses the text: the name stands
            lookup.unread = True
        if entry == UNREADABLE and (left or lookup.way != "not followed"):
            if real and lookup.compared and too_far(spot, left, top):
                return TOO_FAR, spot, left                          # R20c: the length first; above, for the others
            return NO_TEXT, spot, left                              # R20d: what it leads to cannot be told, by no way
        if entry and entry[0] == "untold" and (not real or lookup.compared or entry[2:]):
            return "untold", spot, left                             # R18, R19: a limit of the side
        if real and spot in lookup.known:
            at, lookup.shown = lookup.known[spot]
            continue
        if entry and entry[0] == "link" and (left or lookup.way != "not followed"):
            if real and spot in lookup.being_read:                  # C14: a loop stands
                lookup.names_after_a_loop |= any(one.text not in ("", ".") for one in left)
                at, lookup.shown = spot, spelt
                continue
            lookup.links += 1
            if not real and lookup.links > MAX:
                return "too many links", spot, left
            if not real and JOINED and len((entry[1] + what_is_joined(left)).encode()) >= JOINED:
                return "a name too long", spot, left                # the system's own words
            lookup.being_read[spot] = len(left)
            lookup.began.add(spot)
            if entry[1].startswith("/"):
                at = lookup.shown = "/"
            written = [Name(text, name.writer, True) for text in entry[1].split("/")]          # C13: the mark
            lookup.steps = lookup.steps + len(written) if counted else None
            left = written + left
            continue
        if entry and entry[0] == "link":
            return "link", spot, left                               # C5
        if not real and entry is None:
            return "nothing", spot, left
        if not real and entry[0] == "file":
            return ("not a directory" if left else "file"), spot, left
        if entry == CLOSED:
            closed[spot] = left
        at = entry[1] if entry and entry[0] == "dir" and len(entry) > 1 else spot
        lookup.shown = spelt


def too_long(name):
    """R4 and R15: ONE name that the system takes nowhere, so that its refusal is its answer to the words"""
    return (len(name.encode("utf-16-le")) // 2 if NAME_IN == "units" else len(name.encode())) > NAME


def what_is_joined(left):
    """What macOS puts after a link's text: the names left. The separators right after the link are read with it: a run
    of them counts as one, and as none where nothing follows (measured)"""
    first = next((at for at, name in enumerate(left) if name.text), len(left))
    return "".join("/" + name.text for name in left[first:])


def behind(closed, at):
    """Whether the place is one of these directories, or a name in one"""
    return any((at + "/").startswith(directory + "/") for directory in closed)


def past_a_path(text):
    return bool(WHOLE) and len(text.encode()) >= WHOLE              # its closing byte counted


def too_far(spot, left, top):
    """R20 (1): whether a place of this machine, with the names left to read after it, cannot be asked for by its whole
    text. The side's own places are read name by name, whatever their length; and with no top a system reads, which has
    no such limit"""
    own = top is None or (spot + "/").startswith(top.rstrip("/") + "/")
    return not own and past_a_path("/".join([spot, *(name.text for name in left)]))


def left_unread(shown):
    """R20 (2): whether `real`, where it stands, has left a name unread for the length of the whole text, on this
    machine or in the side, whatever the name is. The first name that is refused decides (R20a): one that is too long
    by itself was refused for that, which is an answer, and what stands behind it is not reached"""
    at = ""
    for name in plain(shown):
        at = below(at, name)
        if too_long(name):
            return False
        if past_a_path(at):
            return True
    return False


def directory_at(side, path, top):
    """(the directory a lookup of the path arrives at, name by name, or None; what the lookup says; the names left). A
    link that `real` could not ask for by so long a path may still lead to one, and a loop leads to none. The rulings
    give this look no count (R18, clause 5: "Not counted ... the check that K* is a directory"), and its reader has the
    package's bound of steps for a work of its own. So past that many components of the texts it follows, what the
    question then says is NOT HELD here"""
    names = [Name(text, LOADER, False) for text in plain(path)]
    reader = Lookup("followed", steps=-len(names))
    what, _, left = system(side, "/", names, reader, top, False)
    return reader.at if what == "dir" else None, what, left


def read_pair(side, top, stem, gone, way, links, steps):
    """C18, R16 and R18: (what a pair makes of the question on this side: None, or the answer the question ends with;
    the counts of links and of steps after it). The pair is compared from the directory at which K arrives: as a system
    reads `K/`, and for `real` as `real` reads K, once, which goes on past a missing name and any number of links, and
    ends at the first name the side cannot tell: that limit is the answer. Where K arrives at no directory nothing is
    decided. What this machine refuses to show at K ends every question there, at the first pair that meets it (R20e,
    4): a directory nobody may search ends `real` with the limit of what the side cannot tell, and a followed question
    with the system's error; at N it is an error of the system, and the readings differ (R4). Where K or `K/N/..` comes
    to a place of this machine too long to be asked for, the question ends with that limit (R20), unless the steps have
    ended it. The steps are one count of the text for the question, and a pair costs its text once: the components of K
    (none where K is the top), of `N/..`, and of the links read for them. A second reading of K that a reader makes for
    itself is not counted again. Past the bound that is the answer, also while K is read. The links of N count with the
    question's and those of K do not (the walk that reads the place, or the next pair, counts them); `real` has no
    count of the question, and N begins at nought"""
    real = way == "real"
    here = Lookup("real" if real else "followed", links, shown=top, steps=steps, compared=True)
    before = system(side, top, list(stem), here, top, False)
    if before[0] == "too many steps":
        return before[:2], links, here.steps
    if real and before[0] == "untold":
        return before[:2], links, here.steps
    if not real and before[0] == NO_PERMISSION:
        return before[:2], links, here.steps                        # R20e (4): this machine refuses, and no later pair
    at = stands = here.at if before[0] in ("dir", "real") else None
    what, left = (before[0], before[2]) if before[0] in (TOO_FAR, NO_TEXT) else (None, [])
    unread = at and (here.unread or too_far(at, (), top))
    if at and (unread or side.get(at) not in (("dir",), CLOSED)):
        # `real` let names stand. The directory is asked there, and the first name a lookup stops at decides
        at, what, left = directory_at(side, at, top) if unread else (None, None, [])
        if what == "too many steps":
            return ("not held", "the steps of the look at " + "/".join(one.text for one in stem)), links, here.steps
    if what in ("untold", NO_PERMISSION):
        return ("untold", stands), links, here.steps
    names = [one.text for one in left if one.text and not (real and one.text == ".")]
    if what == NO_TEXT and not names:                               # K is the link itself: the pair's names are known
        return ("not compared", named(stem, gone)), links, here.steps
    if what == NO_TEXT:
        return (NO_TEXT, stands or before[1]), links, here.steps
    if what == TOO_FAR:
        return (TOO_FAR, stands or before[1]), links, here.steps
    if at and any(map(too_long, plain(at))):
        at = None                                                   # git holds the name, and no checkout can
    if at is None:
        return None, links, here.steps
    began = 0 if real else here.links
    climb = [gone, Name("..", LOADER, False)]
    if real:
        there = Lookup("followed", began, steps=here.steps)
        after = system(side, at, climb, there, top, False)
    else:                                                           # as the words stand: a text of K's before N
        there = Lookup("followed", links, steps=steps)
        after = system(side, top, list(stem) + climb, there, top, False)
    links = links + there.links - began
    if after[0] in ("too many steps", "untold", TOO_FAR):
        return after[:2], links, there.steps
    return None if after[:2] == ("dir", at) else ("not compared", named(stem, gone)), links, there.steps


def named(stem, gone):
    return "/".join([one.text for one in stem] + [gone.text])


def oracle(machine, sides, told, asked, way, top):
    """(the place: ("out", what, where) or ("in", names, closed); the answer of each side; the Lookup)"""
    left, at, lookup = read(told, asked), "/", Lookup(way)
    while True:
        what, at, left = system(machine, at, left, lookup, top, True)
        if what != "TOP":
            return ("out", what, at), [(what, at)] * len(sides), lookup                        # C16
        kept, closed, climbed = [], False, False
        told_here = bool(left) and left[0].writer == PERSON
        while left and left[0].writer == PERSON:                    # C7
            name, left = left[0], left[1:]
            closed = name.text in ("", ".", "..")                   # C9
            if name.text == "..":
                if not kept:
                    climbed = True                                  # C8
                    break
                gone = kept.pop()
                if gone.by_a_link:                                  # C13: a pair, a cell of O1
                    lookup.pairs.append((tuple(kept), gone))
                lookup.cancelled.append(named(kept, gone))
            elif name.text not in ("", "."):
                kept.append(name)
        if not climbed:
            while told_here and left and left[0].text in ("", "."):  # C7, C9: what closes the words typed is text too
                left, closed = left[1:], True
            break
        at = parent(top)
        lookup.shown = parent(lookup.shown)
    asked_of_a_side = kept + ([Name("", PERSON, False)] if closed and not left else []) + left  # C10, C12
    ends = bool(asked_of_a_side) and asked_of_a_side[-1].text in ("", ".", "..")
    place = ("in", tuple(name.text for name in asked_of_a_side if name.text not in ("", ".")), ends)
    answers = []
    for side in sides:                                              # C18: per side
        links, steps = 0 if way == "real" else lookup.links, 0
        for stem, gone in lookup.pairs:
            told, links, steps = read_pair(side, top, stem, gone, way, links, steps)
            if told:
                answers.append(told)
                break
        else:
            reader = lookup.again(links, 0 if way == "real" else steps)       # R19: the place of real by itself
            answers.append(system(side, top, asked_of_a_side, reader, top, False)[:2])
    return place, answers, lookup


# ------------------------------------------------------------------------------ the texts a call is given

def absolute(stands, words):
    """C1: relative words from the directory the process stands in; nothing is tidied; "" is that directory"""
    return words if words.startswith("/") else stands.rstrip("/") + "/" + words if words else stands


def told_texts(stands, project, typed):
    """C2 and C3: the project's words, every typed path's, and the typed path's names less the last one"""
    found = [absolute(stands, project)]
    for words in typed:
        text = absolute(stands, words)
        found += [text, "/" + "/".join(plain(text)[:-1])]
    return found


# ----------------------------------------------------------------------------------- the world (section 6.1)

SIDES = ("index", "revision")
WORKING, MACHINE = "working", "machine"
KINDS = {"n": None, "d": "dir", "f": "file", "l": "link"}
# The 64 holders: h, then what the index, the revision and the working tree hold at the name
HOLDERS = ["h" + "".join(kinds) for kinds in itertools.product(KINDS, repeat=3)]
OTHER_SPELLING = "/p/REPO"  # on a volume that folds letter case alone
# The links above the top: {path: text}; an absolute text is moved below the world's base with everything else
LINKS_ABOVE = {
    "/q": "/p", "/p/s": "d", "/p/x": "/p/out",
    # a link to the top
    "/p/alias": "/p/repo", "/p/dotted": "/p/repo/.", "/p/named": "repo", "/p/slashed": "/p/repo/", "/p/chain": "alias",
    "/p/out/far": "../repo", "/p/round": "repo/../repo", "/p/climbing": "repo/sub/..", "/p/climbing2": "repo/via/..",
    # a link to below the top
    "/p/sublink": "/p/repo/sub", "/p/vialink": "/p/repo/via", "/p/subclimb": "/p/repo/via/../d",
    "/p/intofile": "repo/f", "/p/tolink": "repo/s", "/p/todir": "/p/repo/d", "/p/chainbelow": "sublink",
    # in the middle, through and back, never in, in and out
    "/p/up": "/p", "/p/deep": "out/sub", "/p/aside": "/p/out", "/p/dangles": "gone", "/p/loop": "loop",
    "/p/outofend": "/p/repo/../out", "/p/outofnew": "repo/sub/../../out",
    # the single rows of table 9
    "/p/wander": "repo/../wander", "/p/ping": "pong", "/p/pong": "ping", "/p/swing": "repo/swung",
    "/p/pairgone": "/p/repo/d/gone/../f", "/p/stemgone": "/p/repo/gone/x/../f", "/p/stemlink": "/p/repo/s/d/../f",
    "/p/alone": "/p/repo/l1/x/../f", "/p/paired": "/p/repo/d/../l1/x/../f", "/p/doubled": "/p/repo/l1/x/../y/../f",
    "/p/throughlink": "/p/repo/through/xl/../f", "/p/throughdir": "/p/repo/through/d/../f",
    "/p/ownloop": "/p/repo/own/x/../f", "/p/outloop": "/p/repo/xloop/x/../f", "/p/a1": "/p/repo/own/x",
    "/p/20and13": "/p/repo/k20/m13/../f", "/p/33and13": "/p/repo/k33/m13/../f",
    "/p/ownpair501": "/p/repo/own501/x/../f", "/p/ownpair110": "/p/repo/own110/x/../f",
    "/p/xe": "repo/e", "/p/twopairs": "/p/repo/s/../via/..", "/p/pairout": "/p/repo/xo/../d",
    "/p/stemout": "/p/repo/xg/x/../f"}
# The links both sides hold
LINKS_OF_THE_SIDES = {"x": "/p/out", "via": "a/b", "xo": "/p/out", "xg": "/p/gone", "back": "../alias/sub/../d",
                      "same": "/p/repo/tools/../d", "swung": "../swing", "xloop": "/p/loop",
                      "own": "own", "through": "n0/../d",
                      "out": "mod/inside/../../d", "long": "./" * 498 + ".//d",
                      "xk": "../repo/" + "./" * 490 + "d", "d/n": "../../repo/" + "./" * 480 + "d/d",
                      "e/g": "../../xe/f"}
# What a side holds and cannot tell: {path: why}. `mod` is a submodule: a directory, of whose inside git says nothing
UNTOLD = {"mod/inside": "a submodule on the way"}
# A name of thirty letters, a directory below `d`: with `long` before it, more bytes than macOS joins to one text
THIRTY = "e" * 30
# Nine links of both sides, each of 506 steps: `l1` is the directory `d`, past the bound of steps (4,096) and within
# every system's bound of links
LONG_WAY = {f"l{at}": "./" * 505 + (f"l{at + 1}" if at < 9 else "d") for at in range(1, 10)}
# The names at which the working tree holds a link to another place
LED_AWAY = ("d", "f", "s", "a", "xl", "xw", "alias", "sublink", "climbing", "aside", "repo", "mod",
            *(name for name in LINKS_OF_THE_SIDES if "/" not in name))


class World:
    """The tables below one base. machine: outside the top, and the top; own: the entries of each side and of the
    working tree alone; full: each of them with `machine`, as a checkout in this place would be"""

    def __init__(self, base, folds):
        self.base, self.top = base, base + "/p/repo"
        self.machine, self.own = {}, {who: {} for who in (*SIDES, WORKING)}
        self._above_the_top(folds)
        for who in SIDES:
            self._a_side(who)
        self._the_working_tree()
        self.full = {who: dict(self.machine, **own) for who, own in self.own.items()}
        self.sides = [self.full[who] for who in SIDES]

    def text(self, text):
        """A text of the tables, moved below the base where it is absolute"""
        return self.base + text if text.startswith("/") else text

    def bytes_of(self, who, path):
        """What the file at the path says: whose it is, and its own path"""
        return f"{who if path.startswith(self.top + '/') else MACHINE}: {path[len(self.base):]}\n".encode()

    def names_in(self, who):
        """{directory: its names} of the full table"""
        found = {}
        for path, entry in self.full[who].items():
            if path != "/" and not (entry[0] == "dir" and len(entry) > 1):
                found.setdefault(parent(path), []).append(path.rsplit("/", 1)[1])
        return {directory: tuple(sorted(names)) for directory, names in found.items()}

    def _directory(self, table, who, path, *files):
        table[path] = ("dir",)
        for name in ("here-" + who + path[len(self.base):].replace("/", "+"), *files):
            table[path + "/" + name] = ("file",)

    def _filled(self, who, path):
        """A directory of a side: f, d/, s and xl of its own"""
        table = self.own[who]
        self._directory(table, who, path, "f")
        self._directory(table, who, path + "/d", "f")
        table[path + "/s"] = ("link", "d")
        table[path + "/xl"] = ("link", self.top + "/a/b")

    def _above_the_top(self, folds):
        path = self.base
        while path:
            self.machine[path] = ("dir",)
            path = path.rsplit("/", 1)[0]
        self.machine["/"] = ("dir",)
        for path, files in (("/p", ("f",)), ("/p/shared", ("f",)), ("/p/out", ("f",)), ("/p/out/d", ()),
                            ("/p/out/sub", ()), ("/p/d", ("f",))):
            self._directory(self.machine, MACHINE, self.base + path, *files)
        self.machine[self.top] = ("dir",)
        if folds:
            self.machine[self.base + OTHER_SPELLING] = ("dir", self.top)
        for path, text in {**LINKS_ABOVE, **chains(), **links_to_growing_links()}.items():
            self.machine[self.base + path] = ("link", self.text(text))

    def _a_side(self, who):
        table = self.own[who]
        for name in ("", "/d", "/a", "/a/b", "/xw", *(("/tools", "/sub", "/xi") if who == "index" else ("/xr",))):
            self._filled(who, self.top + name)
        self._filled(who, self.top + "/d/" + THIRTY)
        self._filled(who, self.top + "/e")
        del table[self.top]  # the top itself is of `machine`
        for path, why in UNTOLD.items():
            table[self.top + "/" + parent("/" + path)[1:]] = ("dir",)
            table[self.top + "/" + path] = ("untold", why)
        for name, text in {**LINKS_OF_THE_SIDES, **chains_of_the_sides(), **LONG_WAY, **counted_links(),
                           **growing_links()}.items():
            table[self.top + "/" + name] = ("link", self.text(text))
        self._holders(who, SIDES.index(who), "a/b")

    def _the_working_tree(self):
        table = self.own[WORKING]
        self._directory(table, WORKING, self.top + "/away", "f")
        for name in LED_AWAY:
            table[self.top + "/" + name] = ("link", "away/" + name)
            if name != "f":
                self._directory(table, WORKING, self.top + "/away/" + name, "f")
        for name in ("/tools", "/sub", "/xi", "/xd"):
            self._filled(WORKING, self.top + name)
        self._holders(WORKING, 2, "away/d")

    def _holders(self, who, at, leads_to):
        for name in HOLDERS:
            kind = KINDS[name[1 + at]]
            if kind == "dir":
                self._filled(who, self.top + "/" + name)
            elif kind:
                self.own[who][self.top + "/" + name] = ("file",) if kind == "file" else ("link", leads_to)


def counted_links():
    """The side's links whose components are counted by hand (group 14). `exact` leads to `d` over 4,093 components, and
    `over` over one more: with the name itself, a name after it and a `..`, 4,096 and 4,097. `b<n>` names `b<n-1>`
    twice: read once each, some forty components; read as often as they are named, `b11` has 8,190"""
    counted = {f"w{at}": "./" * 500 + (f"w{at + 1}" if at < 8 else "d") for at in range(1, 9)}
    counted.update({"exact": "./" * 84 + "w1", "over": "./" * 85 + "w1", "b1": "s/../s"})
    counted.update({f"b{at}": f"b{at - 1}/../b{at - 1}" for at in range(2, 12)})
    # 28 links of some 1,000 bytes each to the file `a/b/f`: 11,231 components
    counted.update({f"z{at}": "d/../" * 200 + (f"z{at + 1}" if at < 28 else "a/b/f") for at in range(1, 29)})
    # nine links, the last of which names a missing `gone` first: 4,010 components with it, and 4,111 in all
    counted.update({f"y{at}": "./" * 500 + f"y{at + 1}" for at in range(1, 9)}, y9="gone/" + "./" * 100 + "x")
    # loops of long texts: `own<n>` names itself over n components, and the two of `round` name each other
    counted.update({"own501": "./" * 500 + "own501", "own110": "./" * 109 + "own110",
                    "round1": "./" * 500 + "round2", "round2": "./" * 500 + "round1"})
    return counted


# ---- loops whose text grows: a link that names itself first and has more names after it. How many components it has
GROWS = (16, 17, 18, 102, 103, 104, 105, 110)


def growing_links():
    """`g<n>` is `g<n>/./.`, n components in all; `c<n>` is `c<n>/../d/./.`, n too, and climbs out of itself to `d`.
    `to_...` leads to one of them. `joined` leads to `d` by a text of 1,021 bytes"""
    found = {f"g{n}": f"g{n}" + "/." * (n - 1) for n in GROWS}
    found.update({f"c{n}": f"c{n}/../d" + "/." * (n - 3) for n in GROWS})
    return {**found, **{"to_" + name: name for name in found}, "joined": "./" * 510 + "d"}


def links_to_growing_links():
    """Above the top: `/p/a_...` leads to such a loop, `/p/n_...` has it as the name of a pair, and three as its K"""
    names = [letter + str(n) for letter in "gc" for n in GROWS]
    return {**{"/p/a_" + name: "repo/" + name for name in names},
            **{"/p/n_" + name: f"repo/{name}/../f" for name in names},
            "/p/k_g110": "repo/g110/x/../f", "/p/k_c110": "repo/c110/d/../f", "/p/k_gone": "repo/c110/gone/../f"}


Growing = collections.namedtuple("Growing", "words place followed unfollowed real")


def growing_rows(system):
    """The rows for the facts of one system, "linux" or "darwin": (the words; the place; what a followed question, one
    whose last link is not followed, and `real` answer). An answer without a place is (what,). By hand, from two rules
    of the systems and one of ours. A followed reading of such a loop goes round until a bound ends it:
    - Linux follows 40 links and refuses the 41st, and reads each text by itself. After k turns the question has read
      2 + n * k components: past 4,096 (ours) within 40 turns from n = 103 on, within 39, where another link was
      followed before, from n = 105 on.
    - macOS follows 32, and joins the text with all that is left, which has grown by the text at each turn but for the
      name: 1,024 bytes within 32 turns from n = 17 on. Within 31 the same for `c17`, and for `g` from n = 18 on.
    - `real` reads the text once; the name that is met again stands, and the names after it are read from there"""
    linux = system == "linux"
    links, steps, long = ("too many links",), ("too many steps",), ("a name too long",)

    def turns(name, more):
        """What ends the reading of the loop, `more` links having been followed before it"""
        n = int(name[1:])
        if linux:
            return steps if n >= (105 if more else 103) else links
        return long if n >= (18 if more and name[0] == "g" else 17) else links

    def end(name, last):
        return ("real", (name if name[0] == "g" else "d") + last)
    found = []
    for name in (letter + str(n) for letter in "gc" for n in GROWS):
        there, further = turns(name, 0), turns(name, 1)
        found += [Growing(f"/p/repo/{name}/x", name + "/x", there, there, end(name, "/x")),
                  Growing(f"/p/repo/to_{name}/x", f"to_{name}/x", further, further, end(name, "/x")),
                  Growing(f"/p/a_{name}/x", name + "/x", further, further, end(name, "/x"))]
        # the name of a pair: the system's bounds make the readings differ, and ours ends the question. `real` begins
        # its links from nought there, the others count the link above the top
        differs = ("not compared", name)
        found.append(Growing("/p/n_" + name, "f", steps if further == steps else differs, None,
                             steps if there == steps else differs))
    around = steps if linux else long
    return found + [
        Growing("/p/repo/g110", "g110", around, ("link", "g110"), ("real", "g110")),
        Growing("/p/repo/c110", "c110", around, ("link", "c110"), ("real", "d")),
        # the directory of a pair: `g110` stands, which is no directory; `c110` leads to `d`, and the pair is compared
        Growing("/p/k_g110", "g110/f", around, None, ("real", "g110/f")),
        Growing("/p/k_c110", "c110/f", around, None, ("real", "d/f")),
        Growing("/p/k_gone", "c110/f", around, None, ("not compared", "c110/gone")),
        # the separators right after a link are not joined
        Growing("/p/repo/joined//f", "joined/f", ("file", "d/f"), ("file", "d/f"), ("real", "d/f")),
        Growing("/p/repo/joined////f", "joined/f", ("file", "d/f"), ("file", "d/f"), ("real", "d/f")),
        Growing("/p/repo/joined/", "joined/", ("dir", "d"), ("dir", "d"), ("real", "d")),
        Growing("/p/repo/joined//////", "joined/", ("dir", "d"), ("dir", "d"), ("real", "d")),
        Growing("/p/repo/joined//xl", "joined/xl", ("dir", "a/b") if linux else long,
                ("link", "d/xl") if linux else long, ("real", "a/b")),
        # the bound of macOS itself, with no loop: 1,021 bytes, `/f` or `/xl`, and the byte that ends them
        Growing("/p/repo/joined/f", "joined/f", ("file", "d/f"), ("file", "d/f"), ("real", "d/f")),
        Growing("/p/repo/joined/xl", "joined/xl", ("dir", "a/b") if linux else long,
                ("link", "d/xl") if linux else long, ("real", "a/b"))]


# --------------------------------------------- long places: links that LIE at the bound of a path, and long names

def names_of(size):
    """Names of at most 200 letters, joined, of exactly so many bytes"""
    found = []
    while size:
        length = size if size <= 200 else 200 if size - 201 >= 1 else size - 2
        found.append("w" * length)
        size -= length + (size > length)
    return "/".join(found)


def the_way(size, most=900):
    """(links and directories below a top; the names, of so many bytes, that lead to the last directory; the short
    words that do). most: the bytes of one stretch"""
    pieces = size // most + 1
    each, more = divmod(size - (pieces - 1), pieces)
    found, at = {}, ""
    for number in range(pieces):
        piece = names_of(each + (number < more))
        found[at + "j"] = ("link", piece)
        at += piece + "/"
    return found, at, "j/" * pieces


def long_place(top, place):
    """(the entries of a side, from the top; the words that lead to the long place). Every link in the long place
    that has a name of one letter lies at a path of exactly `place` bytes. The words are short: a link `j` in each
    stretch of the way leads to the end of the next, by a text far below the bounds of a text"""
    found, at, lead = the_way(place - len(top.encode()) - 3)
    found.update({at + name: entry for name, entry in {
        "f": ("file",), "d/f": ("file",), "d/e/f": ("file",), "s": ("link", "d"), "u": ("link", "d/e"),
        "h": ("link", "./" * 101 + "h"), "i": ("link", "./" * 102 + "i"), "p": ("link", "./" * 127 + "p"),
        "q": ("link", "./" * 128 + "q"), "r": ("link", "r" + "/." * 109), "v": ("link", "v/../d" + "/." * 107),
        "k": ("link", "k31"), "y": ("link", "k32"),
        **{f"k{at}": ("link", f"k{at - 1}" if at > 1 else "d") for at in range(1, 33)},
        "t": ("link", "s"), "o": ("link", "o"), "c": ("link", "c/../d"), "g": ("link", "gone"), "x": ("link", "f")
    }.items()})
    return found, lead


# The words behind the long place, as a loader's; and those a link above the top writes, each with a pair in it
LONG_WORDS = ("", "s", "s/", "s/f", "s/gone", "s/e/f", "s/../f", "u", "u/f", "u/../f", "u/../../f", "t", "t/f",
              "t/../f", "o", "o/f", "o/../f", "c", "c/f", "c/gone", "c/e/../f", "g", "g/f", "g/../f", "x", "x/f", "d",
              "d/f", "d/e", "gone/f", "gone/../s/f")
LONG_PAIRS = ("s/../f", "u/../f", "t/../f", "o/../f", "c/../f", "g/../f", "x/../f", "d/../f", "gone/../f", "s/e/../f",
              "s/gone/../f", "s/f/../e/f", "t/e/../f", "t/gone/../f", "u/f/../f", "u/gone/../f", "o/gone/../f",
              "c/e/../f", "c/gone/../f", "g/gone/../f", "d/e/../f", "d/gone/../s/f", "s/e/../../f", "u/gone/../../f")
# Loops of 102, 103, 128 and 129 components, their own name last; two of 110, their own name first; chains of 32 and 33
LONG_LOOPS = "hipqrvky"
LONG_WORDS += tuple(name + more for name in LONG_LOOPS for more in ("", "/x", "/f"))
LONG_PAIRS += tuple(name + more for name in LONG_LOOPS for more in ("/../f", "/x/../f"))
AT_THE_BOUND, PAST_IT = "n" * NAME, "n" * (NAME + 1)


def long_names():
    """The entries of a side for the bound of one name, and for that of a link's text: 1,023 bytes, the longest that
    each system makes, and 1,024, which the side does not tell, since macOS makes no such link"""
    def text(size, to):
        return "./" * ((size - len(to)) // 2) + "/" * ((size - len(to)) % 2) + to
    return {"f": ("file",), "d/f": ("file",), "d/e/f": ("file",), "d/" + AT_THE_BOUND: ("file",),
            AT_THE_BOUND + "/f": ("file",), "t1021": ("link", text(1021, "d")),
            "to255": ("link", "d/" + AT_THE_BOUND), "to256": ("link", "d/" + PAST_IT),
            "in255": ("link", AT_THE_BOUND), "t1023": ("link", text(1023, "d")), "t1022": ("link", text(1022, "d")),
            "v1023": ("link", text(1023, "d/f")), "t1024": ("link", text(1024, "d"))}


NAMES_WORDS = ("d/" + AT_THE_BOUND, "d/" + PAST_IT, "to255", "to255/f", "to256", "to256/f", "to256/../f", "in255",
               "in255/f", "in255/../f", AT_THE_BOUND + "/f", PAST_IT, PAST_IT + "/f", PAST_IT + "/../f",
               "gone/" + PAST_IT, "f/" + PAST_IT, "d/" + PAST_IT + "/../f", "t1022", "t1022/f", "t1022/e/f", "t1023",
               "t1023/f", "v1023", "v1023/f", "t1024", "t1024/f", "t1024/../f",
               # separators right after a link, a loader's (k1bso-x3)
               "t1021/f", "t1021//f", "t1021/////f", "t1021/", "t1021///", "t1021//e", "t1021//e/f", "t1021/.//f",
               "t1023/", "t1023///")
NAMES_PAIRS = (AT_THE_BOUND + "/../f", PAST_IT + "/../f", PAST_IT + "/gone/../f", "d/" + PAST_IT + "/../f",
               "to256/../f", "to255/../f", "in255/../f", "in255/gone/../f", "t1022/../f", "t1023/../f",
               "t1022/e/../f", "t1023/e/../f", "t1023/gone/../f", "v1023/../f", "t1024/../f", "t1024/gone/../f")


# R20 and R20a. A directory whose path is 150 bytes under the bound holds `M`, a link to `other/d`, and `L`, a
# directory: names of 200 letters, whose own places are past the bound, and the directory's other names are not. `G`
# is such a name of nothing, and `N` one of 256 letters, which no system takes for one name. Links of the side climb
# over them; where the name is `M`, `other/d2` is where a checkout comes to, and holds no `n`, and `d2` is where
# os.path.realpath does, which lets the name stand. Two chains of nine links lead to `M` as well, over some 4,010
# components and, `past1`, over 150 more
# The names behind the loop `r` are not reached, whatever their length, unless a `..` climbs over them. `S` is a link
# to the inside of a submodule, which the side cannot tell
M, L, G, N, S = "M" * 200, "L" * 200, "G" * 200, "N" * 256, "S" * 200
CLIMBING = {"v": M + "/../d2", "vl": L + "/../d2", "vg": G + "/../d2", "vn": N + "/../d2", "vb": N + "/b/../../d2",
            "vmn": M + "/" + N + "/../../d2", "vm": M + "/" + N + "/..", "vr": "r/" + M,
            "vrm": "r/" + M + "/../../d2", "vs": S, "p3gone": "gone" + "/x/.." * 30 + "/../d2",
            "p3file": "f" + "/x/.." * 30 + "/../d2"}


def climbed_over(top, whole):
    """(the entries below a top; the names that lead to that directory; the short words that do). The stretches of the
    way are short: with two long names after it, a text stays under what macOS joins"""
    found, at, lead = the_way(whole - 150 - len(top.encode()) - 1, 400)
    held = {M: ("link", "other/d"), L + "/f": ("file",), "d2/f": ("file",), "d2/n/f": ("file",),
            "other/d2/f": ("file",), "other/d/f": ("file",), "f": ("file",), "r": ("link", "r"),
            S: ("link", "../" * at.count("/") + "mod/inside")}
    for name, last in (("past", "./" * 150 + M), ("under", M)):
        held.update({f"{name}{number}": ("link", "./" * 495 + f"{name}{number + 1}") for number in range(1, 9)})
        held[name + "9"] = ("link", last)
    found.update({at + name: entry for name, entry in held.items()})
    return found, at, lead


def climbing_links(lead):
    """The side's links that climb over the long names, by the words that lead to their directory"""
    return {name: ("link", lead + text) for name, text in CLIMBING.items()}


# {(the words behind the top, whether a link above the top writes them; then `/f` is asked after them): {whose entries
# the long names are: (what a followed question answers, what `real` does; None: not asked)}}. A path is told from the
# directory of the long names. Words that begin with no link of CLIMBING are read in that directory; TOLD: a person
# typed them; TOLD_OUTSIDE: typed as words that end outside by themselves, which are this machine's, as typed
TOLD, TOLD_OUTSIDE = "told", "told outside"
_LOOP, _UNTOLD = ("too many links",), ("untold",)
_FAR, _NAME, _GONE, _NO_DIRECTORY = (TOO_FAR,), ("a name too long",), ("nothing",), ("not a directory",)
_STANDS_AT_D2 = ("real", "d2/f")
CLIMBED_ROWS = {
    # `real` at K has climbed over a name left unread: a link, a directory, nothing (R20, 2; R20a, 3). A lookup of the
    # side tells its own names one by one
    ("v/n/..", True): {"machine": (_FAR, _FAR), "side": (("not compared", "v/n"), _FAR)},
    ("vl/n/..", True): {"machine": (_FAR, _FAR), "side": (("file", "d2/f"), _FAR)},
    ("vg/n/..", True): {"machine": (_FAR, _FAR), "side": (_GONE, _FAR)},
    # over a name the system takes for no name: its own error, and `real` goes on past the name as past a missing one,
    # and compares the pair from the directory it comes to (R18, clause 3; R20a)
    ("vn/n/..", True): dict.fromkeys(("machine", "side"), (_NAME, _STANDS_AT_D2)),
    ("vb/n/..", True): dict.fromkeys(("machine", "side"), (_NAME, _STANDS_AT_D2)),
    ("vn/gone/..", True): dict.fromkeys(("machine", "side"), (_NAME, ("not compared", "vn/gone"))),
    # over such a name behind one left unread: it is not reached
    ("vmn/n/..", True): {"machine": (_FAR, _FAR), "side": (_NAME, _FAR)},
    ("vm/n/..", True): {"machine": (_FAR, _FAR), "side": (_NAME, _FAR)},
    # K ends behind a loop: a lookup stops at the loop, K is no directory, and nothing is decided. Climbed over, the
    # long name behind it was left unread all the same
    ("vr/n/..", True): dict.fromkeys(("machine", "side"), (_LOOP, ("real", "r/" + M + "/f"))),
    ("vrm/n/..", True): dict.fromkeys(("machine", "side"), (_LOOP, _FAR)),
    # K climbs over a name that the system tells, by a text that is long only for its `..`: `real` goes on, and a
    # followed question ends at that name, with all that is left behind it (R20e, 3)
    ("p3gone/n/..", True): {"machine": (_FAR, _STANDS_AT_D2), "side": (_GONE, _STANDS_AT_D2)},
    ("p3file/n/..", True): {"machine": (_FAR, _STANDS_AT_D2), "side": (_NO_DIRECTORY, _STANDS_AT_D2)},
    # K is a long link of the side into a submodule: that limit, before any of length
    ("vs/n/..", True): {"machine": (_FAR, _FAR), "side": (_UNTOLD, _UNTOLD)},
    # no pair: the name stands, as os.path.realpath lets it (R20, 3)
    ("v/f", False): {"machine": (_FAR, _STANDS_AT_D2), "side": (("file", "other/d2/f"), _STANDS_AT_D2)},
    # the first name whose text cannot be asked: too long for one name itself; before such a name; and with none
    # (R20a, 1)
    (N, False): dict.fromkeys(("machine", "side"), (_NAME, ("real", N))),
    (M + "/" + N, False): {"machine": (_FAR, ("real", M + "/" + N)), "side": (_NAME, ("real", M + "/" + N))},
    (M, False): {"machine": (_FAR, ("real", M)), "side": (("dir", ("f",)), ("real", M))},
    # what is left counts as it is written (R20a, 2): one byte under the bound, and at it. `gone` is not there, and `f`
    # is a file
    **{(name + rest[:-1] + last, False): {"machine": (_FAR if last else under, None), "side": (under, None)}
       for name, under, rests in (("gone", _GONE, ("/" * 145, "/." * 72 + "/", "/.." * 48 + "/")),
                                  ("f", _NO_DIRECTORY, ("/" * 148, "/." * 73 + "//", "/.." * 49 + "/")))
       for rest in rests for last in ("", "/")},
    # but words a person typed are read as text first, and what closes them counts as one separator
    **{(words, TOLD): dict.fromkeys(("machine", "side"), (answer, None)) for words, answer in (
        ("gone" + "/" * 145, _GONE), ("gone" + "/." * 72 + "/", _GONE), ("f" + "/" * 148, _NO_DIRECTORY))},
    ("gone" + "/" * 144, TOLD_OUTSIDE): {"machine": (_GONE, ("real", "gone"))},
    ("gone" + "/" * 145, TOLD_OUTSIDE): {"machine": (_FAR, ("real", "gone"))},
    # both bounds passed: the steps are said (R20, 5); and the same chain under that bound
    ("past1", False): dict.fromkeys(("machine", "side"), (("too many steps",),) * 2),
    ("under1", False): {"machine": (_FAR, ("real", M)), "side": (("dir", ("f",)), ("real", M))}}
# The answers no judge gives, so that they rest on the hand alone: the bound of steps, which no system has; and `real`
# where it has climbed over a name left unread, since the judge starts from os.path.realpath, which guesses there.
# {(whose entries, the words, the way)}. This machine's `vm` ends at `M` itself, and that the judge sees
CLIMBED_BY_HAND = {(whose, words, way) for whose in ("machine", "side") for words, way in (
    ("past1", FOLLOWED), ("past1", REAL), ("v/n/..", REAL), ("vl/n/..", REAL), ("vg/n/..", REAL), ("vmn/n/..", REAL),
    ("vm/n/..", REAL), ("vrm/n/..", REAL), ("vs/n/..", FOLLOWED), ("vs/n/..", REAL))} - {
        ("machine", "vm/n/..", REAL), ("machine", "vs/n/..", FOLLOWED), ("machine", "vs/n/..", REAL)}


# A directory of this machine nobody may search, `closed`, beside `d`; and links of the side through it
BESIDE_CLOSED = {"closed/x/f": ("file",), "closed/f": ("file",), "d/f": ("file",), "d/n/f": ("file",), "f": ("file",),
                 "ldot": ("link", "closed/.")}
THROUGH_CLOSED = {"out": ("link", "../away"), "f": ("file",), "vc": ("link", "out/closed/../d"),
                  "vx": ("link", "out/closed/x/../../d"), "vd": ("link", "out/closed"),
                  "vu": ("link", "out/closed/x/.."), "vdot": ("link", "out/closed/.")}
# The directories K whose text ends in `.`: the system refuses to look them up
CLOSED_BY_A_DOT = ("vdot", "out/ldot")
_DENIED = (NO_PERMISSION,)
# {(the words behind the top, whether a link above the top writes them; then `/f` is asked): (what a followed question
# answers, what `real` does)}. Where a limit is due, the system says "Permission denied" of the pair's own lookup
CLOSED_ROWS = {
    # at N: K is a directory, and the lookup of `N/..` fails there: the readings differ
    ("out/closed/..", True): (("not compared", "out/closed"),) * 2,
    ("out/closed/x/..", True): (("not compared", "out/closed/x"),) * 2,
    ("vd/n/..", True): (("not compared", "vd/n"),) * 2,
    # at K: a followed question meets the system's error at the place; `real` cannot tell where K leads
    ("out/closed/x/n/..", True): (_DENIED, _UNTOLD), ("vc/n/..", True): (_DENIED, _UNTOLD),
    ("vx/n/..", True): (_DENIED, _UNTOLD),
    # two names cancelled: the refusal at the first ends every question, and the second is not asked (R20e, 4)
    ("out/closed/x/y/../..", True): (_DENIED, _UNTOLD), ("vu/n/../..", True): (_DENIED, _UNTOLD),
    # K ends in `.`: for `real` that is no name in the directory, and K is the directory itself (R20e, 5)
    ("vdot/n/..", True): (_DENIED, ("not compared", "vdot/n")),
    ("out/ldot/n/..", True): (_DENIED, ("not compared", "out/ldot/n")), ("vdot", False): (_DENIED, ("real", "closed")),
    # no pair: the names stand, as os.path.realpath lets them
    ("out/closed/f", False): (_DENIED, ("real", "closed/f")), ("out/closed/../f", False): (_DENIED, ("real", "f")),
    ("out/closed/.", False): (_DENIED, ("real", "closed")), ("vc/f", False): (_DENIED, ("real", "d/f")),
    # words a person typed inside the top are text first (C7, C9): the places `out/f` and `out/closed`, and the system
    # is not asked whether `closed` may be searched. What a directory without permission lists is not of this rule
    ("out/closed/../f", TOLD): (("file", "f"), ("real", "f")), ("out/closed/.", TOLD): (None, ("real", "closed"))}


# R20c: where the limit of length and a directory without permission meet, the length is asked first. In the directory D
# that `the_way` leads to, the path of `closed` has 500 bytes fewer than the system takes, and that of `near/closed` 156
def closed_far_away(top, whole):
    """(the entries below a top; the names that lead to D; the short words that do). `closed` and the directory behind
    `near` are the two that nobody may search (CLOSED_FAR_AWAY). The stretches of the way are short, as macOS joins
    them with the long names behind"""
    found, at, lead = the_way(whole - 507 - len(top.encode()) - 1, 150)
    held = {"closed/x/f": ("file",), "d/f": ("file",), "d/n/f": ("file",), "f": ("file",), "near": ("link", _NEAR),
            _NEAR + "/closed/x/f": ("file",), "t": ("link", f"closed/{L}/{L}/{L}/g")}
    found.update({at + name: entry for name, entry in held.items()})
    return found, at, lead


_NEAR = "p" * 200 + "/" + "q" * 142
CLOSED_FAR_AWAY = ("closed", _NEAR + "/closed")
# The side's links, by the words that lead to D
THROUGH_CLOSED_FAR_AWAY = {"vt": f"closed/{L}/{L}/{L}", "vk": f"closed/{L}/{L}/{L}/../../../../d", "vl": "closed/" + N,
                           "vz": "closed" + "/x/.." * 110 + "/../d", "vn": f"closed/{N}/../../d",
                           "vcd": "closed" + "/." * 300, "vxd": "closed/x" + "/." * 300,
                           "vxu": "closed/x" + "/." * 300 + "/..", "vsep": "closed" + "/" * 600}
# Words that begin with no such link are read in D, those a link above the top writes as well. Real paths are from D
CLOSED_FAR_ROWS = {
    # no pair: the text cannot be asked for, whatever lies on the way; and at the exact byte
    ("t", False): (_FAR, ("real", f"closed/{L}/{L}/{L}/g")),
    (f"closed/{L}/{L}/" + "e" * 97, False): (_FAR, ("real", f"closed/{L}/{L}/" + "e" * 97)),
    (f"closed/{L}/{L}/" + "e" * 96, False): (_DENIED, ("real", f"closed/{L}/{L}/" + "e" * 96)),
    # K ends in the directory; K climbs over it; the name lies in it, and beside it a name whose text can be asked
    ("vt/n/..", True): (_FAR, _FAR), ("vk/n/..", True): (_FAR, _FAR),
    (f"near/closed/{L}/..", True): (_FAR, _FAR),
    ("near/closed/x/..", True): (("not compared", "near/closed/x"),) * 2,
    # K lies in it by a name longer than a name may be, and K climbs over that: a length says nothing of what lies
    # there, and the system says "Permission denied" first (R20c, 3)
    ("vl/n/..", True): (_DENIED, _UNTOLD), ("vn/n/..", True): (_DENIED, _UNTOLD),
    # K climbs over it by a text that is long for its `..` alone: the text counts as written (R20a, 2)
    ("vz/n/..", True): (_FAR, _FAR),
    # the same for its `.`, behind the directory or behind a name in it (R20e, 5)
    ("vcd/n/..", True): (_FAR, _FAR), ("vxd/n/..", True): (_FAR, _FAR), ("vxu/n/..", True): (_FAR, _FAR),
    # separators alone after a directory that is found are not counted: it is a directory, and K of a pair for `real`.
    # A followed question reads the pair with them, and the rule leaves open what it says
    ("vsep", False): (("dir",), ("real", "closed")), ("vsep/n/..", True): (None, ("not compared", "vsep/n"))}

# R20d: `l`, a link of this machine back into the repository that may not be read. The system itself follows it, so
# these answers are written by hand and say more than the system does
BESIDE_UNREADABLE = {"l": ("link", "../repo"), "m": ("link", "l/d"), "d/f": ("file",), "d/n/f": ("file",),
                     "f": ("file",)}
THROUGH_UNREADABLE = {"out": ("link", "../away"), "f": ("file",), "d/f": ("file",), "d/n/f": ("file",),
                      "vt": ("link", "out/l/d"), "vk": ("link", "out/l/../d"), "vs": ("link", "out/l"),
                      "vq": ("link", "out/l/."), "vld": ("link", "out/l" + "/." * 490),
                      "vls": ("link", "out/l" + "/" * 980)}
ABOVE = "above the top"
_NO_TEXT = (NO_TEXT,)
# {(the words behind the top, whether a link above the top writes them; then `/f` is asked; or ABOVE: the words are read
# from the directory that holds the top, where `al`, such a link too, leads to it): (what a followed question answers,
# one whose last link is not followed, and `real`)}
UNREADABLE_ROWS = {
    ("out/l", False): (_NO_TEXT, ("link",), _NO_TEXT),
    ("out/l/f", False): (_NO_TEXT,) * 3, ("out/l/../f", False): (_NO_TEXT,) * 3, ("out/m/f", False): (_NO_TEXT,) * 3,
    ("al", ABOVE): (_NO_TEXT, ("link",), _NO_TEXT), ("al/f", ABOVE): (_NO_TEXT,) * 3,
    # the pair's own names are known: the link is the name, or K ends at it
    ("out/l/..", True): (("not compared", "out/l"), None, ("not compared", "out/l")),
    ("out/l/x/..", True): (("not compared", "out/l/x"), None, ("not compared", "out/l/x")),
    ("vs/n/..", True): (("not compared", "vs/n"), None, ("not compared", "vs/n")),
    # K leads through it, and climbs over it
    ("vt/n/..", True): (_NO_TEXT, None, _NO_TEXT), ("vk/n/..", True): (_NO_TEXT, None, _NO_TEXT),
    # two names cancelled: the limit at the first ends every question (R20e, 4)
    ("out/l/x/y/../..", True): (_NO_TEXT, None, _NO_TEXT),
    # K ends in `.`: no name for `real`, so K is the link itself; a text too long for its `.` or its separators, which
    # count after such a link, comes first (R20e, 5). The place lies behind more than 44 bytes, as the long texts need
    ("vq/n/..", True): (_NO_TEXT, None, ("not compared", "vq/n")),
    ("vld/n/..", True): (_FAR, None, _FAR), ("vls/n/..", True): (_FAR, None, _FAR)}


# Names whose bytes, letters and UTF-16 units are not one number. Three bytes a letter: 255 and 258 bytes, 270, and 255
# and 256 letters. A letter of two units: 254 and 256 units, and after `a`s 255 and 256. A letter with its accent, as
# one and as two: 255 units, 254 and 256. Which of them it takes, a system says
WIDE = {**{count: "\u65e5" * count for count in (85, 86, 90, 255, 256)},
        "pair127": "\U0001f600" * 127, "pair128": "\U0001f600" * 128, "a253": "a" * 253 + "\U0001f600",
        "a254": "a" * 254 + "\U0001f600", "one255": "\u00e9" * 255, "two127": "e\u0301" * 127,
        "two128": "e\u0301" * 128}
WIDE_LINKS = (85, 86, 90, "pair127", "pair128")  # those that a link has too


def wide_names():
    """The entries of a side for names whose bytes and letters are not one number: directories, links to them, and links
    that have such names themselves"""
    found = {"f": ("file",), "d/f": ("file",), "in/f": ("file",)}
    for count, name in WIDE.items():
        found.update({f"in/{name}/f": ("file",), f"to{count}": ("link", "in/" + name)})
    found.update({WIDE[count]: ("link", "d") for count in WIDE_LINKS})
    return found


WIDE_WORDS = ("in", "in/f", *(lead + more for count, name in WIDE.items() for lead in ("in/" + name, f"to{count}")
                              for more in ("", "/f", "/gone", "/../f")),
              *(WIDE[count] + more for count in WIDE_LINKS for more in ("", "/f", "/gone", "/../f")))
WIDE_PAIRS = tuple(lead + more for lead in (
    *("in/" + name for name in WIDE.values()), *(f"to{count}" for count in WIDE),
    *(WIDE[count] for count in WIDE_LINKS)) for more in ("/../f", "/gone/../f"))


def long_world(top, tree, away=None, beside=None):
    """(machine, side): the table of a side that holds such entries, below a top that lies at that path; and of this
    machine, which holds the entries `beside` in the directory `away`"""
    machine = {"/": ("dir",)}
    for path in (top, away or top):
        while path != "/":
            machine[path] = ("dir",)
            path = parent(path)
    for name, entry in (beside or {}).items():
        path = parent(away + "/" + name)
        while path != away:
            machine[path] = ("dir",)
            path = parent(path)
        machine[away + "/" + name] = entry
    side = dict(machine)
    for name, entry in tree.items():
        path = parent(top + "/" + name)
        while path != top:
            side[path] = ("dir",)
            path = parent(path)
        if entry[0] == "submodule":
            side.update({top + "/" + name: ("dir",), top + "/" + name + "/inside": ("untold", UNTOLD["mod/inside"])})
            continue
        told = entry[0] != "link" or len(entry[1].encode()) < 1024
        side[top + "/" + name] = entry if told else ("untold", "a symbolic link whose text is no path on every system")
    return machine, side


def _chain(letter, length, text):
    """{path: text}: `length` links above the top, each naming the one before it, the first one naming the text"""
    return {f"/p/{letter}{at}": f"{letter}{at - 1}" if at > 1 else text for at in range(1, length + 1)}


def chains():
    """The links above the top that meet the system's bound: chains (table 9, groups 2, 3 and 12), and one link that
    writes the pair `s/..`, `s` a link of both sides, that many times before `s/gone/..` or `s/d/..` (group 13)"""
    half = MAX // 2
    again = {f"/p/v{MAX - 1}": "/p/repo/" + "s/../" * (MAX - 1) + "s/gone/../../f"}
    for times in times_repeated():
        again[f"/p/r{times}"] = "/p/repo/" + "s/../" * times + "s/gone/../f"
        again[f"/p/q{times}"] = "/p/repo/" + "s/../" * times + "s/d/../f"
    for name, (stem, gone, times) in counted_pairs().items():
        again["/p/" + name] = "/p/repo/" + stem + f"{gone}/../" * times + "f"
    for name in ("gone", "xl", "d"):
        again["/p/far" + name] = f"/p/repo/k{MAX + 1}/{name}/../f"
    return {**again, **_chain("c", MAX + 1, "repo/d"), "/p/turn": f"repo/../c{MAX}",
            **_chain("h", half, f"repo/k{MAX - half}"), **_chain("j", half, f"repo/k{MAX - half + 1}"),
            **_chain("e", MAX, "/p/repo/s/../d"), **_chain("g", MAX - 1, "/p/repo/s/../s/f"),
            **_chain("t", MAX - 1, "/p/repo/s/d/../f")}


def counted_pairs():
    """{name: (the directory K of the pair, its name N, how often it stands)}: the pairs of group 14, each harmless
    but where its name says so. The count of steps of one pair is 505 for `long`, 36 for `k33`, 496 for `xk`, 488 for
    `d/n`, 1,005 for `w7`, whatever system asks"""
    chains = {f"steps{far}": (f"k{far}/", "d", 60) for far in sorted({33, MAX + 1})}
    return {"insidex": ("mod/inside/", "x", 1), "inside": ("mod/", "inside", 1), "outd": ("out/", "d", 1),
            "outgone": ("out/", "gone", 1), "again": ("b11/", "d", 1), "exactd": ("exact/", "d", 1),
            "overd": ("over/", "d", 1), "bytes8": (f"long/{THIRTY}/", "d", 8), "bytes9": (f"long/{THIRTY}/", "d", 9),
            **chains, "leaves1": ("xk/", "d", 1), "leaves8": ("xk/", "d", 8), "leaves9": ("xk/", "d", 9),
            "nleaves1": ("d/", "n", 1), "nleaves8": ("d/", "n", 8), "nleaves9": ("d/", "n", 9),
            "once2": ("w7/", "d", 2), "nchain": ("", "k33", 1)}


def times_repeated():
    """How often the harmless pair `s/..` stands first: about the system's bound, and 41 times on every system"""
    return sorted({MAX - 2, MAX - 1, MAX, MAX + 1, 41})


def chains_of_the_sides():
    """`k<n>`: n links that lead to the directory `d`, one more of them than the bound; `d/m13`: thirteen to `d/d`"""
    return {**{f"k{at}": f"k{at - 1}" if at > 1 else "d" for at in range(1, MAX + 2)},
            **{f"d/m{at}": f"m{at - 1}" if at > 1 else "d" for at in range(1, 14)}}


# ------------------------------------------------------------------------------ the dimensions (section 6.2)

Road = collections.namedtuple("Road", "name stands words")
_ABSOLUTE = ("/p/repo", "/q/repo", OTHER_SPELLING,
             "/p/alias", "/p/dotted", "/p/named", "/p/slashed", "/p/chain", "/p/out/far", "/p/round", "/p/climbing",
             "/p/climbing2",
             "/p/sublink", "/p/vialink", "/p/subclimb", "/p/intofile", "/p/tolink", "/p/todir", "/p/chainbelow",
             "/p/up/repo", "/p/up/alias", "/p/n0/../repo", "/p/deep/../repo",
             "/p/out", "/p/aside", "/p/dangles", "/p/loop", "/p/outofend", "/p/outofnew")
ROADS = [Road("/p/repo", "/", "/p/repo"), Road("from the top", "/p/repo", ""),
         Road("from tools", "/p/repo/tools", ".."), Road("from /p/out", "/p/out", "../repo"),
         *(Road(words, "/", words) for words in _ABSOLUTE[1:])]
PAIRS = ["", "n0/..", "xd/..", "xi/..", "xr/..", "xl/..", "xw/..", "f/..", "xo/..", "d/n0/..", "d/xl/..",
         "n0/n0/../..", "xl/xl/../.."]
CLIMBS = ["", "..", "../.."]
ENDS = ["", "d", "f", "s", "x", "n0", "s/f", "f/../f", "n0/../f", "alias", "sublink", "climbing", "aside", "repo/f",
        "repo/n0/../f", "alias/xl/../f"]
CLOSINGS = ["", "/", "/."]
LOADERS = ["f", "n0/../f", "xl/f", "xl/../f", "../climbing/f"]
STANDS = [Road(name, "/p/repo/" + name, "") for name in HOLDERS if name.endswith("d")]

# What the test may know of a road without the rule. Roads that end at the top or below it by their own names:
INSIDE = {road.name for road in ROADS} - {"/p/n0/../repo", "/p/deep/../repo", "/p/out", "/p/aside", "/p/dangles",
                                          "/p/loop", "/p/outofend", "/p/outofnew"}
# those that end at one name below it, which a link wrote; and every link of the walk that writes a name below the top
BELOW = {"/p/sublink", "/p/vialink", "/p/subclimb", "/p/intofile", "/p/tolink", "/p/todir", "/p/chainbelow"}
WRITERS = {path.rsplit("/", 1)[1] for path in (*BELOW, "/p/climbing", "/p/climbing2", "/p/outofnew")}

Row = collections.namedtuple("Row", "road pair climb end closing stands words")


def _row(road, pair="", climb="", end="", closing=""):
    """The words are the parts that are not empty; where none is, a person types `.`"""
    words = "/".join(part for part in (road.words, pair, climb, end) if part) or "."
    return Row(road.name, pair, climb, end, closing, road.stands, words + closing)


def roads(folds):
    return [road for road in ROADS if folds or road.name != OTHER_SPELLING]


def rows(*lists):
    return [_row(*parts) for parts in itertools.product(*lists)]


def different(found):
    """The first row of each absolute text"""
    kept = {}
    for row in found:
        kept.setdefault(absolute(row.stands, row.words), row)
    return list(kept.values())


# ---------------------------------------------------------------------------------- the tables (section 6.3)

def main_rows(some):
    return rows(some, PAIRS, CLIMBS, ENDS, CLOSINGS)


def holder_rows(some):
    return rows(some, [name + "/.." for name in HOLDERS], CLIMBS, ["f"])


def stand_rows(some):
    return rows(some, ["", "n0/.."], CLIMBS, ENDS, CLOSINGS)


def bases(some):
    return different(rows(some, ["", "n0/..", "xl/.."], CLIMBS, ENDS))


def spelt_rows(some, closings=CLOSINGS):
    return rows(some, ["", "n0/.."], CLIMBS, ["", "d", "s", "alias"], closings)


# The two repetitions the walk does not ask (10.5, the ruling R17). The judges read every row
ASKED_WITH_A_DOT = ("/p/repo", "/p/alias", "/p/sublink", "/p/out")


def walked(table, road, texts=True):
    """The rows of a table and a road the product is asked: the closing `/.`, which is one with `/`, on four roads
    alone; and, with `texts`, of the road "from the top" those whose absolute text the road `/p/repo` does not make"""
    made = set()
    if texts and road.name == "from the top":
        made = {absolute(row.stands, row.words) for row in table([ROADS[0]])}
    return [row for row in table([road]) if absolute(row.stands, row.words) not in made
            and (row.closing != "/." or road.name in ASKED_WITH_A_DOT)]


def typed_file_rows(some):
    return spelt_rows(some, [""])


def spelt_otherwise(words):
    """The words with `./` before them and `//` between them"""
    return ("/." if words.startswith("/") else "./") + words.replace("/", "//")


# -------------------------------------------------------- the single rows: the sample of section 7, and table 9

OUT = "out"  # a place outside the top
PAST_THE_BOUND_BY_A_LINK = "a side's link into a loop above the top"
SAME = "as followed"
Two = collections.namedtuple("Two", "index revision")
# place: OUT, or the kept names as a text, with a closing "/" where they are closed ("" is the top). An answer is
# (what, where): where is a path below the top, or an absolute one outside it; one answer for both sides, or Two.
# typed: None for the words themselves, () for words nobody told; loader: the names a loader puts after the words
Single = collections.namedtuple("Single", "label stands words place followed unfollowed real "
                                          "place_unfollowed place_real loader project typed")


def _single(label, stands, words, place, followed, unfollowed=SAME, real=None, place_unfollowed=None, place_real=None,
            loader="", project="/p/repo", typed=None):
    if isinstance(unfollowed, tuple) and unfollowed[0] == "link" and str(unfollowed[1]).startswith("/"):
        place_unfollowed = OUT
    return Single(label, stands, words, place, followed, followed if unfollowed == SAME else unfollowed, real,
                  place if place_unfollowed is None else place_unfollowed, place if place_real is None else place_real,
                  loader, project, typed)


def _dir(where):
    return ("dir", where)


def _file(where):
    return ("file", where)


def _link(where):
    return ("link", where)


def _real(where):
    return ("real", where)


def _nothing(where):
    return ("nothing", where)


def _differs(name):
    return ("not compared", name)


_TOP, _TOOLS = "/p/repo", "/p/repo/tools"
_D, _RD = _dir("d"), _real("d")
_SUB = Two(_dir("sub"), _nothing("sub"))
SAMPLE = [
    _single("1", _TOP, "d", "d", _D, SAME, _RD),
    _single("2", _TOP, "s", "s", _D, _link("s"), _RD),
    _single("3", _TOP, "s/", "s/", _D, SAME, _RD),
    _single("4", _TOP, "s/.", "s/", _D, SAME, _RD),
    _single("5", _TOP, "s/n0/..", "s/", _D, SAME, _RD),
    _single("6", _TOP, "f/.", "f/", ("not a directory", "f"), SAME, _real("f")),
    _single("7", _TOP, "s/f", "s/f", _file("d/f"), SAME, _real("d/f")),
    _single("8", _TOP, "x", "x", _dir("/p/out"), _link("x"), _real("/p/out")),
    _single("9", _TOOLS, "../d", "d", _D, SAME, _RD),
    _single("10", _TOOLS, "../s", "s", _D, _link("s"), _RD),
    _single("11", _TOP, "xl/../d", "d", _D, SAME, _RD),
    _single("12", _TOP, "xw/../d", "d", _D, SAME, _RD),
    _single("13", _TOP, "xo/../d", "d", _D, SAME, _RD),
    _single("14", _TOP, "xi/../d", "d", _D, SAME, _RD),
    _single("15", _TOP, "n0/xl/../../d", "d", _D, SAME, _RD),
    _single("16", _TOOLS, "../../shared/f", OUT, _file("/p/shared/f"), SAME, _real("/p/shared/f")),
    _single("17", _TOP, "xl/../../shared/f", OUT, _file("/p/shared/f"), SAME, _real("/p/shared/f")),
    _single("18", _TOP, "../shared/n0/../f", OUT, _nothing("/p/shared/n0"), SAME, _real("/p/shared/f")),
    _single("19", _TOP, "../f/../shared/f", OUT, ("not a directory", "/p/f"), SAME, _real("/p/shared/f")),
    _single("20", _TOOLS, "../../alias", "", _dir(""), _link("/p/alias"), _real("")),
    _single("21", _TOOLS, "../../sublink", "sub", _SUB, _link("/p/sublink"), _real("sub")),
    _single("22", "/", "/p/alias", "", _dir(""), _link("/p/alias"), _real("")),
    _single("23", "/", "/p/alias/", "", _dir(""), SAME, _real("")),
    _single("24", "/", "/p/alias/sub/../../alias", "", _dir(""), _link("/p/alias"), _real("")),
    _single("25", "/", "/p/dotted", "", _dir(""), _link("/p/dotted"), _real("")),
    _single("26", "/", "/p/round", "", _dir(""), _link("/p/round"), _real("")),
    _single("27", "/", "/p/sublink", "sub", _SUB, _link("/p/sublink"), _real("sub")),
    _single("28", "/", "/p/chainbelow", "sub", _SUB, _link("/p/chainbelow"), _real("sub")),
    _single("29", "/", "/p/vialink", "via", _dir("a/b"), _link("/p/vialink"), _real("a/b")),
    _single("30", "/", "/p/intofile", "f", _file("f"), _link("/p/intofile"), _real("f")),
    _single("31", "/", "/p/up/alias", "", _dir(""), _link("/p/alias"), _real("")),
    _single("32", "/", "/p/out/far/../f", OUT, _file("/p/f"), SAME, _real("/p/f")),
    _single("33", "/", "/p/deep/../repo/d", OUT, _nothing("/p/out/repo"), SAME, _real("/p/out/repo/d")),
    _single("34", "/", "/p/n0/../repo/xl/../d", OUT, _nothing("/p/n0"), SAME, _RD, place_real="d"),
    _single("35", "/", "/p/loop", OUT, ("too many links", "/p/loop"), _link("/p/loop"), _real("/p/loop")),
    _single("36", "/", "/p/outofend", OUT, _dir("/p/out"), _link("/p/outofend"), _real("/p/out")),
    _single("37", "/", "/q/repo/n0/../d", "d", _D, SAME, _RD),
    _single("38", _TOOLS, "../d", "d/f", _file("d/f"), SAME, _real("d/f"), loader="f"),
    _single("39", _TOOLS, "../d", "d/n0/../f", _nothing("d/n0"), SAME, _real("d/f"), loader="n0/../f"),
    _single("40", _TOOLS, "../d", "d/xl/../f", _file("a/f"), SAME, _real("a/f"), loader="xl/../f"),
    _single("41", "/", "/p/out", "sub/../f", Two(_file("f"), _nothing("sub")), SAME, _real("f"),
            loader="../climbing/f"),
    _single("42", _TOP, "back", "back", Two(_D, _nothing("sub")), _link("back"), _RD),
    _single("43", "/", "/p/climbing", "", Two(_dir(""), _differs("sub")), _link("/p/climbing"),
            Two(_real(""), _differs("sub"))),
    _single("44", "/", "/p/climbing2", "", _differs("via"), _link("/p/climbing2"), _differs("via")),
    _single("45", "/", "/p/subclimb", "d", _differs("via"), _link("/p/subclimb"), _differs("via")),
    _single("46", "/", "/p/outofnew", OUT, _dir("/p/out"), _link("/p/outofnew"), _real("/p/out")),
    _single("47", "/", "/p/sublink/../d", "d", Two(_D, _differs("sub")), SAME, Two(_RD, _differs("sub"))),
    _single("48", "/", "/p/vialink/../d", "d", _differs("via"), SAME, _differs("via")),
    _single("49", "/", "/p/intofile/..", "", _differs("f"), SAME, _differs("f")),
    _single("50", "/", "/p/climbing", "sub/../", Two(_dir(""), _nothing("sub")), _link("/p/climbing"), _real(""),
            typed=()),
    _single("51", "/", "/p/sublink/../d", "sub/../d", Two(_D, _nothing("sub")), SAME, _RD, typed=()),
    _single("52", "/", "/p/repo/tools/../d", "tools/../d", Two(_D, _nothing("tools")), SAME, _RD, typed=()),
    _single("53", "/", "/p/tolink/../d", "d", _D, SAME, _RD),
    _single("54", "/", "/p/sublink/n0/../../d", "d", Two(_D, _differs("sub")), SAME, Two(_RD, _differs("sub"))),
    _single("55", "/", "/p/sublink/../../f", OUT, _file("/p/f"), SAME, _real("/p/f")),
    _single("56", "/", "/p/sublink/../../repo/f", "f", Two(_file("f"), _differs("sub")), SAME,
            Two(_real("f"), _differs("sub"))),
    _single("57", "/", "/p/vialink/../../f", OUT, _file("/p/f"), SAME, _real("/p/f")),
    _single("58", "/", "/p/slashed/n0/../d", "d", _D, SAME, _RD)]


def _group_13():
    """The ruling R16 (its second form): the pairs whose directory K the system's bound of links, a loop, a missing name
    or the bound of steps keeps from being read as `K/`. Asked followed, C18 stands: nothing is decided at such a pair,
    and the next one or the place meets the fault. Asked `real`, the pair is compared from where `real` reads K to"""
    def row(name, place, followed, real, words=None):
        return _single("9.13 " + name, "/", words or "/p/" + name, place, followed, None, real)
    past, steps, found = ("too many links", "s"), ("too many steps", ""), []
    for times in times_repeated():
        # the link above the top is one more in the count of the words that are followed
        met = {MAX - 2: None, MAX - 1: past}.get(times, _differs("s"))
        found += [row(f"r{times}", "s/f", met or _differs("s/gone"), _differs("s/gone")),
                  row(f"q{times}", "s/f", met or _file("d/f"), _real("d/f"))]
    far, far_past = f"k{MAX + 1}", ("too many links", "k2")
    return [
        *found, row(f"v{MAX - 1}", "f", _differs("s"), _differs("s/gone")),
        row("fargone", far + "/f", far_past, _differs(far + "/gone")),
        row("farxl", far + "/f", far_past, _differs(far + "/xl")),
        row("fard", far + "/f", far_past, _real("d/f")),
        # K and N within the bound each, and not together: `real` adds nothing up
        row("20and13", "k20/f", _differs("k20/m13") if 1 + 20 + 13 > MAX else _file("d/f"), _real("d/f")),
        row("33and13", "k33/f", far_past if 1 + 33 > MAX else _differs("k33/m13"), _real("d/f")),
        # a missing name with a `..` after it in the side's link: `real` goes on to `d`
        row("throughlink", "through/f", _nothing("n0"), _differs("through/xl")),
        row("throughdir", "through/f", _nothing("n0"), _real("d/f")),
        # a loop at K, in the side and on this machine: nothing behind it can be looked up, and the name stands
        row("ownloop", "own/f", ("too many links", "own"), _real("own/f")),
        row("outloop", "xloop/f", ("too many links", "/p/loop"), _real("/p/loop/f")),
        row("a loop cancelled later", "f", _differs("own"), _differs("own"), "/p/a1/../../f"),
        # the bound of steps: one pair alone, after a pair that agreed, before a second of the same directory
        *(row(name, "l1/f", steps, steps) for name in ("alone", "paired", "doubled"))]


def _group_14():
    """The ruling R18: a name the side cannot tell, met while `real` reads the directory of a pair, ends the question,
    also where the text climbs over it; and the steps are one count of the text on every system. None for the followed
    answer where the design says none"""
    def row(name, place, followed, real, words=None):
        return _single("9.14 " + name, "/", words or "/p/" + name, place, followed, None, real)
    untold, there = ("untold", "mod/inside"), _real("d/f")
    steps, in_d = ("too many steps", ""), ("too many steps", "d")
    deep, more = f"d/{THIRTY}/f", f"long/{THIRTY}/f"
    return [
        row("insidex", "mod/inside/f", untold, untold),
        row("inside", "mod/f", untold, untold),
        row("outd", "out/f", untold, untold),
        row("outgone", "out/f", untold, untold),
        row("the inside cancelled later", "f", untold, untold, "/p/insidex/../../../f"),
        # no pair: the place, in which what cannot be told stands (C14)
        row("a plain place", "mod/inside/f", untold, _real("mod/inside/f"), "/p/repo/mod/inside/f"),
        row("again", "b11/f", None, there),
        row("exactd", "exact/f", steps, there), row("overd", "over/f", steps, in_d),
        row("bytes8", more, None, _real(deep)), row("bytes9", more, None, steps),
        *(row(f"steps{far}", f"k{far}/f", ("too many links", "k2") if 1 + far > MAX else _file("d/f"), there)
          for far in sorted({33, MAX + 1})),
        # a followed question, whose place counts too: 3,014 where K costs its text once a pair, 5,020 where twice
        row("once2", "w7/f", _file("d/f"), there),
        # the text of a link that leaves the tree is read by this machine, and counts all the same: of K, and of N
        row("leaves1", "xk/f", _file("d/f"), there), row("leaves8", "xk/f", steps, there),
        row("leaves9", "xk/f", steps, steps),
        row("nleaves1", "d/f", _file("d/f"), there), row("nleaves8", "d/f", _file("d/f"), there),
        row("nleaves9", "d/f", in_d, in_d),
        # N itself is a chain of 33 links: more than macOS follows and fewer than Linux does, as their checkouts do
        row("nchain", "f", _differs("k33") if 34 > MAX else _file("f"), _differs("k33") if 33 > MAX else _real("f"))]


def _group_15():
    """The ruling R19: the place of `real` has one count of the text, from nought, and past the bound that limit is
    the answer. Plain paths, which nobody told but for one; `leaves8` of group 14 holds that the pairs' count is not
    added"""
    def plain(words, followed, real, unfollowed=None):
        return _single("9.15 " + words, "/", "/p/repo/" + words, words, followed, unfollowed, real, typed=())
    steps = ("too many steps", "")
    return [
        plain("z1", steps, steps, _link("z1")),
        plain("l1/f", steps, steps), plain("l2/f", _file("d/f"), _real("d/f")),
        plain("over/d", _dir("d/d"), _real("d/d")), plain("over/d/gone", steps, steps),
        plain("b11/f", None, _real("d/f")),
        # a text counts when its link is followed, and not name by name: the bound is met before `gone` is looked up
        plain("y1", steps, steps, _link("y1")),
        # `look` ends at the missing name; `real` goes on past it, and to the bound
        plain("gone/../l1/f", _nothing("gone"), steps),
        # a loop: `real` reads its text once and lets the name stand, so it is far from the bound on every system. A
        # followed reading goes round until it meets a bound: that of steps, or that of links where it comes first
        plain("own501/x", steps, _real("own501/x")), plain("round1/x", steps, _real("round1/x")),
        plain("own110/x", steps if 2 + MAX * 110 > STEPS else ("too many links", "own110"), _real("own110/x")),
        # the same loop as the directory of a pair: nothing is decided there
        _single("9.15 ownpair501", "/", "/p/ownpair501", "own501/f", steps, None, _real("own501/f")),
        _single("9.15 ownpair110", "/", "/p/ownpair110", "own110/f", None, None, _real("own110/f")),
        # a link met above the top, and met again from the side's own link: its text is read anew, from where it stands
        _single("9.15 met above", "/", "/p/xe/m/../g", "e/g", _file("e/f"), None, _real("e/f"))]


# What a bound of the package on git's trees keeps a revision from telling, as a world of its own: the top's entries.
# `big` holds the link `l`; the third part of an entry says that the reason is such a bound
PAST_A_TREE = {"a": ("dir",), "a/b": ("dir",), "a/b/c": ("dir",), "a/b/c/f": ("file",), "a/sub": ("dir",),
               "a/sub/f": ("file",), "sub": ("dir",), "sub/f": ("file",), "big": ("dir",),
               "big/l": ("link", "../a/b/c"), "out": ("link", "big/l/../../sub/f")}
NOT_READ = ("untold", "the tree of `big` is past a bound", "a cut")
# {asked: (what the index answers followed, and for real)}: it reads no tree. The revision ends both in the limit
PAST_A_TREE_ASKED = {"out": (("file", "/p/repo/a/sub/f"), ("real", "/p/repo/a/sub/f")),
                     "big/l/f": (("file", "/p/repo/a/b/c/f"), ("real", "/p/repo/a/b/c/f"))}


def past_a_tree():
    """(machine, sides, top): the index holds the entries, and the revision cannot tell what `big` holds"""
    machine, top = {"/": ("dir",), "/p": ("dir",), "/p/repo": ("dir",)}, "/p/repo"
    index = dict(machine, **{top + "/" + name: entry for name, entry in PAST_A_TREE.items()})
    return machine, [index, dict(index, **{top + "/big/l": NOT_READ})], top


def table_nine():
    """The single rows of table 9 but for its groups 1 (the top is `/`), 4 (row 42 of the sample) and 10 (Windows).
    Where a way is None, the design asks nothing of it"""
    half, longest = MAX // 2, f"k{MAX - MAX // 2}"
    longer, typed_there = f"k{MAX - half + 1}", ("..", "../../shared/f")
    machine_file = (_file("/p/shared/f"), SAME, _real("/p/shared/f"))

    def bound(words, place, followed, **more):
        return _single("9.12 " + words, "/", words, place, followed, None, None, **more)

    def pair(name, place, followed, real):
        return _single("9.11 " + name, "/", "/p/" + name, place, followed, None, real)
    return [
        _single("9.2 at the bound", "/", f"/p/c{MAX}", "d", _D, _link(f"/p/c{MAX}"), _RD),
        _single("9.2 over it", "/", f"/p/c{MAX + 1}", OUT, ("too many links", "/p/c1"), _link(f"/p/c{MAX + 1}"), _RD,
                place_real="d"),
        _single("9.2 half in a side", "/", f"/p/h{half}", longest, _D, _link(f"/p/h{half}"), _RD),
        _single("9.2 half in a side, over it", "/", f"/p/j{half}", longer, ("too many links", "k1"),
                _link(f"/p/j{half}"), _RD),
        # not of the design's list: one count through an entry and a climb (C15), without a loop
        _single("9.2 a climb on the way, over it", "/", "/p/turn", OUT, ("too many links", "/p/c1"), _link("/p/turn"),
                _RD, place_real="d"),
        _single("9.3 through the top", "/", "/p/wander", OUT, ("too many links", "/p/wander"), _link("/p/wander"),
                _real("/p/wander")),
        _single("9.3 two links", "/", "/p/ping", OUT, ("too many links", "/p/pong" if MAX % 2 else "/p/ping"),
                _link("/p/ping"), _real("/p/ping")),
        _single("9.5", _TOP, "same", "same", Two(_D, _nothing("tools")), _link("same"), _RD,
                typed=("/p/repo/tools/../d",)),
        _single("9.6 one order", _TOOLS, "../../shared/f", OUT, *machine_file, project="..", typed=typed_there),
        _single("9.6 the other order", _TOOLS, "../../shared/f", OUT, *machine_file, project="..",
                typed=typed_there[::-1]),
        _single("9.7", _TOOLS, "../f", "tools/../f", Two(_file("f"), _nothing("tools")), SAME, _real("f"),
                project="../d", typed=()),
        _single("9.8 d//", _TOP, "d//", "d/", _D, SAME, _RD),
        _single("9.8 s//", _TOP, "s//", "s/", _D, SAME, _RD),
        _single("9.8 alias//", "/", "/p/alias//", "", _dir(""), SAME, _real("")),
        _single("9.9", "/", "/p/up/up/alias", "", _dir(""), _link("/p/alias"), _real("")),
        pair("pairgone", "d/f", _differs("d/gone"), _differs("d/gone")),
        pair("stemgone", "gone/f", _nothing("gone"), _real("gone/f")),
        pair("stemlink", "s/f", _file("d/f"), _real("d/f")),
        pair("twopairs", "", _differs("via"), _differs("via")),
        pair("pairout", "d", _differs("xo"), _differs("xo")),
        pair("stemout", "xg/f", _nothing("/p/gone"), _real("/p/gone/f")),
        bound(f"/p/e{MAX - 1}", "d", _D),
        bound(f"/p/e{MAX}", "d", _differs("s")),
        bound(f"/p/g{MAX - 1}", "s/f", ("too many links", "s")),
        # the pair is `d` after the link `s`: MAX - 1 links above the top, and `s`, counted once, is the last allowed
        bound(f"/p/t{MAX - 1}", "s/f", _file("d/f")),
        *_group_13(),
        *_group_14(),
        *_group_15(),
        # not of the design's list: a side's link that leaves the tree, and the bound is passed on this machine
        _single(PAST_THE_BOUND_BY_A_LINK, _TOP, "xloop", "xloop", ("too many links", "/p/loop"), _link("xloop"),
                _real("/p/loop")),
        # not of the design's list, a consequence section 2 names: the empty text is the directory stood in
        _single("the empty text", _TOP, "", "", _dir(""), SAME, _real(""))]


# Rows that are PRINTED and not asserted: names after a loop, and a loop that passes between this machine and a side
PRINTED = ["/p/ping/d", "/p/ping/../d", "/p/wander/d", "/p/swing", "/p/swing/d"]
# Table 9, group 1: the top is `/`: {asked: the kept names}. The answer is the place alone
THE_TOP_IS_THE_ROOT = {"/": (), "/a": ("a",), "/a/../b": ("b",), "/..": (), "/../a": ("a",)}
# C14, the spelling of the top in an answer of `real`: {asked: what os.path.realpath gives on a checkout of a side}. A
# link is followed and a plain name stands as it was typed. A row that types REPO is of a volume that folds
# letter case alone
SPELT_AS_TYPED = {
    "/p/REPO": "/p/REPO", "/p/REPO/": "/p/REPO", "/p/REPO/d": "/p/REPO/d", "/p/REPO/s": "/p/REPO/d",
    "/p/REPO/n0/../d": "/p/REPO/d", "/p/REPO/gone": "/p/REPO/gone", "/q/REPO/d": "/p/REPO/d",
    "/p/repo/../REPO/d": "/p/REPO/d", "/p/REPO/../repo/d": "/p/repo/d", "/p/REPO/xl/f": "/p/repo/a/b/f",
    "/p/REPO/back": "/p/repo/d", "/p/REPO/../f": "/p/f", "/q/repo/d": "/p/repo/d", "/p/alias/d": "/p/repo/d"}
