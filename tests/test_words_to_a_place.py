"""The one place that turns a person's words into a place (line S of K1 B): the product against the oracle of the rule
(tests/words_to_a_place_oracle.py), over the tables of the design's section 6, and the judges that keep the oracle
honest (its section 10.3).

First the judges, which ask nothing of the product: the counts of the tables; the oracle's own source; the sample of
section 7 and table 9, whose answers are written by hand; the system on this disk, in the working tree and on git's own
checkout of each side, against the oracle's `system`, against the rule where a checkout can judge it, and on every
pair a link above the top wrote; git's own reading of a pathspec; the outcomes met; and the mutants of the rule.

Then the walk. One scratch repository holds the whole world, built from the tables of the oracle's file; every point
of the space is asked of the product, and compared are the place itself AND the answers. A recorder stands in front of
this machine: nothing below the top is looked at on it. The properties of the designer's sentences are held beside
the oracle's answers, without it. Last, his two scenarios, their expected values in words.

The walk does not compare the place at which "nothing there", "not a directory" or "too many links" was met: the rows
written by hand assert it for the oracle, and no answer of the product carries it.

The walk's views read git's configuration once for each key and keep the answer for the run (OneConfiguration below): a
process of git for every view was much of the walk's time, and this world's configuration does not change while it runs.
How that configuration is read is the matter of tests/test_views_conform.py; the scenarios keep nothing. The
long places have repositories of their own (LongPlaces), whose answers this system gives at run time. And the walk
leaves out two repetitions (rule.walked), which a judge holds to be repetitions.

On a head that has no one place yet (cli_side_view holds no READ_TWO_WAYS) the sides are asked through `look` and
`real` alone, so that such a head is red for its answers and not for a missing name."""
import ast
import collections
import contextlib
import errno
import inspect
import io
import os
import pathlib
import re
import shutil
import stat
import sys
import tokenize
import types

import pytest

import words_to_a_place_oracle as rule
from headrace import budgets, cli_side_view, host
from headrace.cli_side_objects import Objects, index_entries
from headrace.cli_side_view import SideView
from headrace.file_view import DIRECTORY, EVERY_NAME, FILE, LINK, Untold
from rule_set_repos import repo_maker
from test_views_conform import SUBMODULE, Disk, To, _checkout, _empty, _git, _stage

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links, and a real checkout that holds them "
                                "(POSIX); the row of Windows is asserted by tests/test_views_conform.py")

# The system's bound of links, written down here and never read from the product
rule.MAX = {"darwin": 32, "linux": 40}.get(sys.platform, 32)
# The package's own bound of the names one question of a side reads, written down here too
rule.STEPS = 4096
# What each system does with the links it follows: (their bound; the bytes of a link's text and what is left, joined,
# or None; the bytes of a whole path; what the 255 of one name counts: bytes, or the units of UTF-16). macOS: the text
# is put before the rest of the path in one buffer of 1,024 bytes; Linux keeps them apart
FACTS = {"linux": (40, None, 4096, "bytes"), "darwin": (32, 1024, 1024, "units")}
HERE = "darwin" if sys.platform == "darwin" else "linux"
rule.JOINED, rule.WHOLE, rule.NAME_IN = FACTS[HERE][1:]
FOLLOWED, NOT_FOLLOWED, REAL = rule.WAYS
MACHINE, WORKING, SIDES = rule.MACHINE, rule.WORKING, rule.SIDES
TOP = "/p/repo"
THE_ONE_PLACE = hasattr(cli_side_view, "READ_TWO_WAYS")
READ_TWO_WAYS = getattr(cli_side_view, "READ_TWO_WAYS", "a name read two ways")
NOT_COMPARED = "not compared"


# ------------------------------------------------------------------------------------- the world on this disk

class Built:
    """The world of section 6.1 on this disk: the links above the top, the revision committed, the index staged (its
    tree kept by name), and the working tree"""

    def __init__(self, tmp, patch):
        self.repo = os.fspath(repo_maker(tmp, patch)({}, commit=False, name="world/p/repo"))
        base = self.repo[:-len(TOP)]
        self.folds = os.path.exists(base + rule.OTHER_SPELLING)
        self.world = world = rule.World(base, self.folds)
        self.lay(world.machine, MACHINE)
        self.stage("revision")
        _git(self.repo, "commit", "-qm", "the revision")
        self.revision = _git(self.repo, "rev-parse", "HEAD").stdout.decode().strip()
        self.stage("index")
        self.tree_of_the_index = _git(self.repo, "write-tree").stdout.decode().strip()
        self.lay(world.own[WORKING], WORKING)

    def lay(self, table, who):
        for path in sorted(table):
            entry = table[path]
            if entry[0] == "link":
                os.symlink(entry[1], path)
            elif entry[0] == "file":
                with open(path, "wb") as out:
                    out.write(self.world.bytes_of(who, path))
            elif len(entry) == 1:
                os.makedirs(path, exist_ok=True)

    def stage(self, who):
        """The index emptied, and the side's entries put into it by git's own commands"""
        _git(self.repo, "read-tree", "--empty")
        _stage(self.repo, _tracked(self.world, who))

    def check_out(self, who):
        """git's own checkout of a side into the emptied place"""
        if who == "revision":
            _checkout(self.repo, self.revision)
        else:
            _empty(self.repo)
            _git(self.repo, "read-tree", self.tree_of_the_index)
            _git(self.repo, "checkout-index", "--all", "--force")


def _tracked(world, who):
    """{path below the top: what git keeps of it} of a side; what the side cannot tell is a submodule's inside"""
    found, lead = {}, len(world.top) + 1
    for path, entry in world.own[who].items():
        if entry[0] == "untold":
            found[os.path.dirname(path)[lead:]] = SUBMODULE
        elif entry[0] != "dir":
            found[path[lead:]] = To(entry[1]) if entry[0] == "link" else world.bytes_of(who, path)
    return found


def _built(tmp_path_factory, patch):
    return Built(pathlib.Path(os.path.realpath(tmp_path_factory.mktemp("words"))), patch)


def _canonical(world, path):
    """The path with the top in git's spelling, where a volume that folds letter case was asked by another one: to tell
    WHERE a path lies. An answer of `real` is compared as it stands, in the spelling that was typed"""
    other = world.base + rule.OTHER_SPELLING
    return world.top + path[len(other):] if path == other or path.startswith(other + "/") else path


def _by_the_rule(world, stands, project, typed, asked, way):
    return rule.oracle(world.machine, world.sides, rule.told_texts(stands, project, typed),
                       rule.absolute(stands, asked), way, world.top)


def _brief(answer):
    """An answer without the place an error met: no system says that place"""
    return answer[:1] if answer[0] in (
        "nothing", "not a directory", "untold", "a name too long", rule.NO_PERMISSION, *rule.LIMITS) else tuple(answer)


def _text_of(world, row):
    return world.text(rule.absolute(row.stands, row.words))


def _of_the_row(world, row, way, typed=None):
    """The oracle's answer for a row, its words told as a person typed them (typed: other words told)"""
    words = world.text(row.words)
    return _by_the_rule(world, world.text(row.stands), world.top, (words,) if typed is None else typed, words, way)


# -------------------------------------------------------------------------- the judges that need no product

def test_the_tables_have_the_counts_of_the_design():
    """Section 6.3. Another count is a finding for the lead; no number is changed here quietly"""
    texts = {}
    for folds in (True, False):
        some = rule.roads(folds)
        main = rule.main_rows(some)
        assert len(some) == (32 if folds else 31)
        texts[folds] = (len(main), len({(row.stands, row.words) for row in main}), len(rule.different(main)))
        assert len(rule.holder_rows(some)) == len(some) * 64 * 3
        # 4,432 is the design's (its model); 4,289, without the folding road, is derived by the writer of this test from
        # the design's lists and was not counted by the model
        assert len(rule.bases(some)) == (4432 if folds else 4289)
        assert len(rule.spelt_rows(some)) == len(some) * 72 and len(rule.typed_file_rows(some)) == len(some) * 24
        # what the walk asks of them, the two repetitions of 10.5 left out: derived by the writer of this test. The road
        # "from the top" keeps the one row whose text no other road makes (`./`, and in table 7 `.`)
        asked = {name: sum(len(rule.walked(table, road)) for road in some) for name, table in (
            ("1", rule.main_rows), ("2", rule.holder_rows), ("7", rule.typed_file_rows))}
        assert asked == {"1": 41185 if folds else 39937, "2": 5952 if folds else 5760, "7": 745 if folds else 721}
        assert sum(len(rule.walked(rule.spelt_rows, road, False)) for road in some) == (1632 if folds else 1584)
    assert texts == {True: (59904, 59712, 57842), False: (58032, 57846, 55976)}
    stands = rule.stand_rows(rule.STANDS)
    assert sum(len(rule.walked(rule.stand_rows, stand)) for stand in rule.STANDS) == 3072
    assert (len(rule.STANDS), len(stands), len({(row.stands, row.words) for row in stands})) == (16, 4608, 4560)
    assert [len(values) for values in (rule.PAIRS, rule.CLIMBS, rule.ENDS, rule.CLOSINGS, rule.HOLDERS,
                                       rule.LOADERS)] == [13, 3, 16, 3, 64, 5]
    assert len(rule.SAMPLE) == 58


def test_the_oracle_imports_nothing_but_two_modules_of_the_standard_library():
    tree = ast.parse(pathlib.Path(rule.__file__).read_text(encoding="utf-8"))
    imported = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert all(isinstance(node, ast.Import) for node in imported)
    assert {alias.name for node in imported for alias in node.names} == {"collections", "itertools"}
    named = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    assert not named & {"__import__", "exec", "eval", "open"}


SINGLES = rule.SAMPLE + rule.table_nine()


def _place_in_words(text):
    """What a single row writes for a place, in the form _place gives"""
    if text == rule.OUT:
        return (rule.OUT,)
    names = tuple(rule.plain(text))
    return ("in", names, text.rsplit("/", 1)[-1] in ("", ".", "..") if names else None)


def _place(place):
    """The oracle's place, as it is compared: the top itself is a directory, so its closing says nothing"""
    return (rule.OUT,) if place[0] == "out" else ("in", place[1], place[2] if place[1] else None)


def _expected(world, single, way):
    """(the place, {side: the answer}) a single row writes; None where it writes nothing for the way"""
    place, answer = {FOLLOWED: (single.place, single.followed), REAL: (single.place_real, single.real),
                     NOT_FOLLOWED: (single.place_unfollowed, single.unfollowed)}[way]
    if answer is None:
        return None

    def moved(told):
        what, where = told
        if what == NOT_COMPARED:
            return told
        return what, world.base + where if where.startswith("/") else world.top + ("/" + where if where else "")
    each = answer if isinstance(answer, rule.Two) else rule.Two(answer, answer)
    return _place_in_words(place), {side: moved(getattr(each, side)) for side in SIDES}


def _call(world, single):
    """(where the process stands, the project, the typed paths, the path asked), below the world's base"""
    words = world.text(single.words)
    typed = (words,) if single.typed is None else tuple(map(world.text, single.typed))
    asked = words + "/" + single.loader if single.loader else words
    return world.text(single.stands), world.text(single.project), typed, asked


@pytest.mark.parametrize("single", SINGLES, ids=lambda single: f"{single.label}: {single.words}")
def test_the_oracle_gives_the_answers_written_by_hand(single):
    world = rule.World("", True)
    for way in rule.WAYS:
        expected = _expected(world, single, way)
        if expected is not None:
            place, answers, _ = _by_the_rule(world, *_call(world, single), way)
            assert (_place(place), dict(zip(SIDES, answers))) == expected, way


@pytest.mark.parametrize("asked", rule.SPELT_AS_TYPED)
def test_the_oracle_gives_for_real_the_top_as_it_was_typed(asked):
    """C14: as os.path.realpath spells it, on both sides; the place itself is git's"""
    world = rule.World("", True)
    _, answers, _ = _by_the_rule(world, "/", TOP, (asked,), asked, REAL)
    assert answers == [("real", rule.SPELT_AS_TYPED[asked])] * 2


def _root():
    """(machine, sides, top): the world whose top is `/`"""
    table = {"/": ("dir",), "/a": ("dir",), "/b": ("dir",)}
    return {"/": ("dir",)}, [table, table], "/"


def test_the_oracle_is_at_the_top_from_the_start_where_the_top_is_the_root():
    machine, sides, top = _root()
    for asked, names in rule.THE_TOP_IS_THE_ROOT.items():
        for way in rule.WAYS:
            place, answers, _ = rule.oracle(machine, sides, ["/", asked], asked, way, top)
            assert place[:2] == ("in", names), (asked, way)
            assert answers == [("real" if way == REAL else "dir", "/" + "/".join(names))] * 2, (asked, way)


class Judged:
    """The judges' own copy of the world. rows: every row of tables 1 to 3 by its absolute text; ruled: the oracle's
    answer for each and each way; on_disk[state]: this system's answer for the same texts in the working tree and on
    git's checkout of each side; pairs_read[side]: for each pair of words that end inside, and each way that reads it
    by itself, what this system says of the two readings (ALIKE, DIFFERS, or UNDECIDED);
    untold[side]: the system's answers for table 5"""

    def __init__(self, built):
        self.built, self.world = built, built.world
        some = rule.roads(built.folds)
        self.main = rule.main_rows(some)
        others = rule.holder_rows(some) + rule.stand_rows(rule.STANDS)
        self.rows = {_text_of(self.world, row): row for row in reversed(rule.different(self.main + others))}
        self.main_texts = {_text_of(self.world, row) for row in self.main}
        self.ruled = {(text, way): _of_the_row(self.world, row, way) for text, row in self.rows.items()
                      for way in rule.WAYS}
        self.pairs = {pair for place, _, lookup in self.ruled.values() if place[0] == "in" for pair in lookup.pairs}
        self.untold_texts = [_text_of(self.world, row) for row in rule.bases(some)]
        self.on_disk, self.pairs_read, self.untold = {}, {}, {}
        for state in (WORKING, "revision", "index"):  # last the index: git judges the pathspecs on it
            if state != WORKING:
                built.check_out(state)
                self.pairs_read[state] = {
                    (pair, way): self.read_pair(*pair, way) for pair in self.pairs for way in (FOLLOWED, REAL)}
            spots = self._spots(state)
            self.on_disk[state] = {(text, way): self._ask(spots, text, way) for text in self.rows for way in rule.WAYS}
            self.untold[state] = {(text, way): self._ask(spots, text, way) for text in self.untold_texts
                                  for way in (FOLLOWED, REAL)}

    def _spots(self, state):
        found = {}
        for path, entry in self.world.full[state].items():
            if len(entry) == 1 or entry[0] == "link":
                status = os.lstat(path)
                found[status.st_dev, status.st_ino] = path
        return found

    def _ask(self, spots, text, way):
        if way == REAL:
            return "real", os.path.realpath(text)
        try:
            status = os.stat(text) if way == FOLLOWED else os.lstat(text)
        except OSError as error:
            return (_ERRORS.get(error.errno, error.errno),)
        kind = "dir" if stat.S_ISDIR(status.st_mode) else "link" if stat.S_ISLNK(status.st_mode) else "file"
        return kind, spots.get((status.st_dev, status.st_ino), "an entry of no table")

    def read_pair(self, stem, gone, way, before=""):
        """C18 and R16 by the system alone. K is reached by os.stat of `K/`, and for `real` by os.path.realpath; where
        that is no directory nothing is decided; else the readings agree where N/.. from there is that directory.
        before: names that lead from the top back to it, whose links count with those of a followed reading"""
        above = "/".join([self.world.top + "/" + before.rstrip("/"), *(name.text for name in stem)]) + "/"
        if way == REAL:
            above = os.path.realpath(above) + "/"
        try:
            here = os.stat(above)
        except OSError:
            return UNDECIDED
        try:
            return ALIKE if os.path.samestat(here, os.stat(above + gone.text + "/..")) else DIFFERS
        except OSError:
            return DIFFERS


ALIKE, DIFFERS, UNDECIDED = "alike", "differs", "undecided"
_ERRORS = {errno.ENOENT: "nothing", errno.ENOTDIR: "not a directory", errno.ELOOP: "too many links",
           errno.EISDIR: "a directory", errno.ENAMETOOLONG: "a name too long",
           errno.EACCES: rule.NO_PERMISSION}


@pytest.fixture(scope="module")
def judged(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        yield Judged(_built(tmp_path_factory, patch))


def _raw(text):
    return [rule.Name(name, rule.LOADER, False) for name in text.split("/")]


@pytest.mark.parametrize("state", [WORKING, "revision", "index"])
def test_the_system_judges_how_the_oracle_reads_a_path(judged, state):
    """No product and no rule: the oracle's `system` on a table against os.stat, os.lstat and os.path.realpath on the
    disk that table built. Not asserted: `real` for names after a loop, which systems do not answer alike"""
    wrong, not_asserted = [], 0
    for (text, way), told in judged.on_disk[state].items():
        lookup = rule.Lookup(way)
        answer = rule.system(judged.world.full[state], "/", _raw(text), lookup, None, False)[:2]
        if lookup.names_after_a_loop:
            not_asserted += 1
        elif _brief(answer) != told:
            wrong.append((text, way, answer, told))
    print(f"{state}: {len(judged.on_disk[state])} cells, {not_asserted} not asserted (names after a loop)")
    assert not wrong, _some(wrong)
    assert not_asserted < len(judged.on_disk[state]) / 20


def _some(wrong, most=20):
    return f"{len(wrong)} cells:\n" + "\n".join(map(str, wrong[:most]))


# The cells of the main table a checkout can judge, by texts and the three ways, with the folding road: MEASURED on
# 2026-12-25 (macOS 27.3), with no cell differing. The design's first model gave another figure, 47,434; its unit and
# its world were not kept, so it cannot be made again and is not asserted (the lead's ruling R13)
CELLS_MEASURED = 45580
# The same without the texts of the folding road, which a volume that does not fold letter case has not
CELLS_WITHOUT_THE_FOLDING_ROAD = 44840


def test_a_checkout_judges_the_rule_where_it_can(judged):
    """Wherever every name the words cancel inside the top is a plain directory on both sides, or none is cancelled,
    the rule is a checkout's reading of the whole text. Pinned is the count of the main table's texts that were judged;
    printed beside it are the words and the rows, and each with the names after a loop, which no system judges. The
    counts are printed before anything is asserted"""
    world, wrong = judged.world, []
    judging, after_a_loop = set(), set()
    for (text, way), (_, answers, lookup) in judged.ruled.items():
        if not all(side.get(world.top + "/" + name) == ("dir",) for name in lookup.cancelled for side in world.sides):
            continue
        if lookup.names_after_a_loop:
            after_a_loop.add((text, way))
            continue
        judging.add((text, way))
        for side, answer in zip(SIDES, answers):
            if _brief(answer) != judged.on_disk[side][text, way]:
                wrong.append((text, way, side, answer, judged.on_disk[side][text, way]))
    words = {(row.stands, row.words): _text_of(world, row) for row in judged.main}
    units = {"texts": judged.main_texts, "words": words.values(), "rows": [_text_of(world, row) for row in judged.main]}
    counts = {}
    for name, texts in units.items():
        for which, taken in (("judged", judging), ("with the names after a loop", judging | after_a_loop)):
            by_way = {way: sum((text, way) in taken for text in texts) for way in rule.WAYS}
            counts[name, which] = sum(by_way.values())
            print(f"the main table, cells a checkout judges | {name}, {which} | {counts[name, which]} | {by_way}")
    folding = {_text_of(world, row) for row in judged.main if row.road == rule.OTHER_SPELLING}
    without = sum((text, way) in judging for text in judged.main_texts - folding for way in rule.WAYS)
    print(f"cells a checkout judges | texts, judged, without the folding road | {without}")
    print(f"cells a checkout judges | {len(judging)} in tables 1 to 3, by texts | {len(wrong)} differ")
    assert not wrong, _some(wrong)
    assert all(counts.values())
    assert without == CELLS_WITHOUT_THE_FOLDING_ROAD, f"a finding for the lead, not a number to change: {without}"
    if judged.built.folds:
        assert counts["texts", "judged"] == CELLS_MEASURED, f"a finding for the lead, not a number to change: {counts}"


def test_a_checkout_judges_every_path_nobody_told(judged):
    """Table 5: a text nobody told is read as a checkout reads it, whatever it cancels (C12)"""
    wrong = []
    for text in judged.untold_texts:
        for way in (FOLLOWED, REAL):
            _, answers, lookup = _by_the_rule(judged.world, "/", judged.world.top, (), text, way)
            wrong += [(text, way, side, answer, judged.untold[side][text, way]) for side, answer in zip(SIDES, answers)
                      if not lookup.names_after_a_loop and _brief(answer) != judged.untold[side][text, way]]
    assert not wrong, _some(wrong)


def test_the_system_judges_every_pair_a_link_above_the_top_wrote(judged):
    """C18 by os.stat alone: a side is "not compared" exactly where one pair of the words does not lead back to the
    directory it left, and the first such pair is the one named; never for words that end outside"""
    wrong, met = [], collections.Counter()
    for (text, way), (place, answers, lookup) in judged.ruled.items():
        for side, answer in zip(SIDES, answers):
            by = REAL if way == REAL else FOLLOWED
            read = [(pair, judged.pairs_read[side][pair, by]) for pair in lookup.pairs] if place[0] == "in" else []
            expected = _of_the_pairs(read)
            if (answer if answer[0] == NOT_COMPARED else None) != expected:
                wrong.append((text, way, side, answer, expected))
            met[side, bool(expected)] += bool(read)
    assert not wrong, _some(wrong)
    assert all(met[side, differs] for side in SIDES for differs in (True, False)), met


def _of_the_pairs(read):
    """What the first pair that differs makes of the question; None where none does"""
    return next(((NOT_COMPARED, rule.named(*pair)) for pair, said in read if said == DIFFERS), None)


def test_the_system_judges_the_count_of_links_over_the_pairs_of_a_question(judged):
    """R16 by the system alone, on git's checkout of the index: every single row with a pair. Followed, the links are
    counted by the system in ONE text: those met above the top stand first as so many `s/..`, then the pairs that
    agreed, then the pair that is asked. For `real` each pair is read by itself, from where os.path.realpath takes K.
    Left out are the rows of the bound of steps, which no system has, and of what a side cannot tell, which a checkout
    can; and, followed, the pairs that repeat a directory, whose links are not the count's"""
    world, wrong, met = judged.world, [], collections.Counter()
    for single in SINGLES:
        for way in (FOLLOWED, REAL):
            stands, project, typed, asked = _call(world, single)
            place, answers, lookup = _by_the_rule(world, stands, project, typed, asked, way)
            if place[0] == "out" or not lookup.pairs or answers[0][0] in ("too many steps", "untold"):
                continue
            if way == FOLLOWED and len({stem for stem, _ in lookup.pairs if stem}) < sum(
                    1 for stem, _ in lookup.pairs if stem):
                continue
            before, read = "" if way == REAL else "s/../" * lookup.links, []
            for at, (stem, gone) in enumerate(lookup.pairs):
                said = judged.read_pair(stem, gone, way, before)
                read.append(((stem, gone), said))
                if said == DIFFERS:
                    break
                if way == FOLLOWED and said == ALIKE:
                    assert not stem or at == len(lookup.pairs) - 1, "a pair below a directory stands last here"
                    before += gone.text + "/../"
            met[way, read[-1][1]] += 1
            expected = _of_the_pairs(read)
            if (answers[0] if answers[0][0] == NOT_COMPARED else None) != expected:
                wrong.append((single.label, way, answers[0], expected))
    print(f"the pairs of the single rows, by the system: {dict(met)}")
    assert not wrong, _some(wrong)
    assert len(met) == 6, met


def test_the_oracle_gives_real_one_answer_on_both_systems(monkeypatch):
    """R18: what a system's bound of links does to a lookup decides nothing for `real`: every single row asked with the
    bound of macOS and with that of Linux, on one machine; it covers the rows of steps, which no system judges. The one
    row that differs has a chain of 33 links as the NAME of its pair, and there the two checkouts differ. And wherever
    `real` ends in a limit of the side, the followed question of the same words has no answer either"""
    world, found = rule.World("", True), {}
    for bound in (32, 40):
        monkeypatch.setattr(rule, "MAX", bound)
        monkeypatch.setattr(rule, "JOINED", 1024 if bound == 32 else None)
        for single in SINGLES:
            found.setdefault(single.label, []).append(_by_the_rule(world, *_call(world, single), REAL)[1])
            if found[single.label][-1][0][0] in ("too many steps", "untold"):
                followed = _by_the_rule(world, *_call(world, single), FOLLOWED)[1]
                assert not {"file", "dir", "link"} & {answer[0] for answer in followed}, (single.label, bound, followed)
    assert {label for label, (one, other) in found.items() if one != other} == {"9.14 nchain"}


def test_the_system_judges_the_place_of_real(judged):
    """C14: where `real` of a single row gives a path, it is what os.path.realpath gives for the place on git's checkout
    of the index, the place read as it is left once the pairs are dealt with. Where it gives a limit of steps the system
    has none: what it says there is printed"""
    world, wrong, counted = judged.world, [], collections.Counter()
    for single in SINGLES:
        place, answers, _ = _by_the_rule(world, *_call(world, single), REAL)
        if place[0] == "out" or answers[0][0] not in ("real", "too many steps"):
            continue
        on_disk = "real", os.path.realpath("/".join([world.top, *place[1]]))
        counted[answers[0][0]] += 1
        if answers[0][0] != "real":
            print(f"past the bound of steps | {single.label} | the system: {on_disk[1][len(world.base):]}")
        elif answers[0] != on_disk:
            wrong.append((single.label, answers[0], on_disk))
    print(f"the place of real, the single rows: {dict(counted)}")
    assert not wrong, _some(wrong)
    assert len(counted) == 2


def test_the_oracle_gives_the_limit_of_a_tree_that_was_not_read():
    """R19: a bound of the package's own ends `real` at the place too; a name that stood would be climbed over, and the
    path another file's (`<top>/sub/f`)"""
    machine, sides, top = rule.past_a_tree()
    for asked, (followed, real) in rule.PAST_A_TREE_ASKED.items():
        for way, answer in ((FOLLOWED, followed), (REAL, real)):
            _, answers, _ = rule.oracle(machine, sides, [top], top + "/" + asked, way, top)
            assert answers == [answer, ("untold", top + "/big/l")], (asked, way)


def _grown(world, row):
    """{way: the answer of a row of the loops that grow, its place below the world's top}; no way that says nothing"""
    def moved(answer):
        return answer if len(answer) == 1 or answer[0] == NOT_COMPARED else (answer[0], world.top + "/" + answer[1])
    ways = {FOLLOWED: row.followed, NOT_FOLLOWED: row.unfollowed, REAL: row.real}
    return {way: moved(answer) for way, answer in ways.items() if answer is not None}


@pytest.mark.parametrize("system", FACTS)
def test_the_oracle_gives_the_answers_of_the_loops_that_grow(monkeypatch, system):
    """The rows written by hand for each system's facts, asked on this one machine"""
    world, wrong = rule.World("", True), []
    monkeypatch.setattr(rule, "MAX", FACTS[system][0])
    monkeypatch.setattr(rule, "JOINED", FACTS[system][1])
    met = collections.Counter()
    for row in rule.growing_rows(system):
        for way, due in _grown(world, row).items():
            place, answers, _ = _by_the_rule(world, "/", TOP, (row.words,), row.words, way)
            met[way, due[0]] += 1
            inside = way != NOT_FOLLOWED or due[0] != "link" or not row.words.startswith("/p/a_")
            if [_brief(answer) for answer in answers] != [due] * 2 or (
                    inside and _place(place) != _place_in_words(row.place)):
                wrong.append((row.words, way, place, answers, due, row.place))
    print(f"loops that grow, by {system}'s facts: {dict(met)}")
    assert not wrong, _some(wrong, 60)
    if system == "darwin":  # the bytes decide rows here: read without that bound, the oracle parts from them
        monkeypatch.setattr(rule, "JOINED", None)
        parts = [row.words for row in rule.growing_rows(system)
                 if _brief(_by_the_rule(world, "/", TOP, (row.words,), row.words, FOLLOWED)[1][0]) != _grown(
                     world, row)[FOLLOWED]]
        print(f"loops that grow, without the bound of bytes: {len(parts)} rows part")
        assert "/p/repo/g17/x" in parts and "/p/repo/joined/xl" in parts and "/p/repo/g16/x" not in parts


def test_the_system_judges_the_loops_that_grow(judged, monkeypatch):
    """The same rows on git's checkout of the index, by os.stat, os.lstat and os.path.realpath of this system. Its
    bounds of links and of bytes are the rule's; it has no bound of steps, so the oracle is asked without ours. A
    pair is asked as every pair is: its two readings"""
    world, wrong, met = judged.world, [], collections.Counter()
    spots = judged._spots("index")
    monkeypatch.setattr(rule, "STEPS", 10 ** 9)
    for row in rule.growing_rows(HERE):
        words = world.text(row.words)
        for way in _grown(world, row):
            _, answers, lookup = _by_the_rule(world, "/", world.top, (words,), words, way)
            if lookup.pairs:
                before = "" if way == REAL else "s/../" * lookup.links
                said = _of_the_pairs([(pair, judged.read_pair(*pair, way, before)) for pair in lookup.pairs])
                answer = answers[0] if answers[0][0] == NOT_COMPARED else None
            else:
                said, answer = judged._ask(spots, words, way), _brief(answers[0])
            met[way, said and said[0]] += 1
            if said != answer:
                wrong.append((row.words, way, answer, said))
    print(f"loops that grow, by this system: {dict(met)}")
    assert not wrong, _some(wrong, 60)


def _of_length(world, link, length):
    """The path of a name far behind a link, of exactly so many bytes: (it, the names after the link)"""
    lead = world.text(link)
    tail, left = [], length - len(os.fsencode(lead))
    while left:
        size = min(left - 1, 200) if left - 1 <= 200 or left - 202 >= 1 else left - 3
        tail.append("n" * size)
        left -= size + 1
    path = "/".join([lead, *tail])
    assert len(os.fsencode(path)) == length and all(tail)
    return path, "/" + "/".join(tail)


# {a loop that grows, by itself, through a side's link and through a link above the top: where `real` reads it to}
LOOPS = {"/p/repo/g110": "/g110", "/p/repo/c110": "/d", "/p/repo/to_g110": "/g110", "/p/repo/to_c110": "/d",
         "/p/a_g110": "/g110", "/p/a_c110": "/d"}
LENGTHS = (600, 1023, 1024, 2500, 4095, 4096, 6000)
WHOLE = {system: facts[2] for system, facts in FACTS.items()}  # the byte that ends the path among them


def test_the_system_judges_a_loop_that_grows_before_a_place_of_every_length(judged):
    """`real` has no bound of bytes: the loop's name stands (`g110`) or is climbed out of (`c110`), and the missing
    names after it stand. A followed question ends in the loop, or before it where the system refuses the whole text"""
    world = judged.world
    for link, leads_to in LOOPS.items():
        for length in LENGTHS:
            path, tail = _of_length(world, link, length)
            assert os.path.realpath(path) == world.top + leads_to + tail, (link, length)
            with pytest.raises(OSError) as refused:
                os.stat(path)
            due = errno.ELOOP if HERE == "linux" and length < WHOLE[HERE] else errno.ENAMETOOLONG
            assert refused.value.errno == due, (link, length)


def _stand_ins(names):
    """What a submodule's inside may be on a checkout: {what: a function that puts it at a path}"""
    def holds(path, held):
        for name in ("", *held):
            os.mkdir(os.path.join(path, name))
    return {"nothing": lambda path: None, "a directory with the names": lambda path: holds(path, names),
            "a directory without them": lambda path: holds(path, ()),
            "a link elsewhere": lambda path: os.symlink("../d", path)}


def test_the_system_judges_a_pair_behind_what_a_side_cannot_tell(judged):
    """R18: a checkout can tell what the side cannot. On git's checkout of the index each stand-in is put at the
    inside of the submodule and the system is asked for the pairs of `real`: where ANY says that the readings
    differ, the oracle must not answer. Where none does, the limit is the rule's own choice: printed and counted.
    That the judge can fail is held by the mutant for which such a name stands"""
    world, wrong, fooled, kinds = judged.world, [], 0, collections.Counter()
    lets_it_stand = _changed(MUTANTS[_STANDS][1])
    for single in SINGLES:
        if not single.label.startswith("9.14 "):
            continue
        stands, project, typed, asked = _call(world, single)
        call = (world.machine, world.sides, rule.told_texts(stands, project, typed), rule.absolute(stands, asked), REAL,
                world.top)
        _, answers, lookup = rule.oracle(*call)
        said = {}
        for what, put in _stand_ins({gone.text for _, gone in lookup.pairs}).items():
            for path in rule.UNTOLD:
                put(world.top + "/" + path)
            try:
                said[what] = {judged.read_pair(stem, gone, REAL) for stem, gone in lookup.pairs}
            finally:
                for path in rule.UNTOLD:
                    path = world.top + "/" + path
                    if os.path.islink(path):
                        os.unlink(path)
                    elif os.path.isdir(path):
                        shutil.rmtree(path)
        differs = [what for what, read in said.items() if DIFFERS in read]
        kinds[bool(differs), answers[0][0]] += 1
        print(f"stand-ins | {single.label} | {answers[0][0]} | differs with: {differs}")
        if differs and answers[0][0] == "real":
            wrong.append((single.label, answers[0], said))
        fooled += bool(differs) and lets_it_stand.oracle(*call)[1][0][0] == "real"
    print(f"stand-ins | (one of them differs, the oracle's answer): {dict(kinds)}; the mutant: {fooled} rows")
    assert not wrong, _some(wrong)
    assert kinds[True, "untold"] and fooled


def test_the_oracle_gives_a_row_the_walk_leaves_out_the_answer_of_one_it_asks(judged):
    """R17: what is cut are repetitions. A row with the closing `/.` has the place and the answers of its twin with `/`,
    and a text of the road "from the top" is one the road `/p/repo` is asked"""
    world, left_out = judged.world, collections.Counter()

    def same(row, twin, ruled):
        for way in rule.WAYS:
            (place, answers, one), (other_place, other_answers, other) = ruled(row, way), ruled(twin, way)
            assert (_place(place), answers, one.pairs) == (_place(other_place), other_answers, other.pairs), (row, way)

    def told_otherwise(row, way):
        typed = rule.spelt_otherwise(world.text(row.words))
        return _by_the_rule(world, world.text(row.stands), world.top, (typed,), typed, way)
    asked_there = {_text_of(world, row) for table in (rule.main_rows, rule.holder_rows, rule.typed_file_rows)
                   for row in rule.walked(table, rule.ROADS[0])}
    some = rule.roads(judged.built.folds)
    for table, name, roads, texts in ((rule.main_rows, "1", some, True), (rule.holder_rows, "2", some, True),
                                      (rule.stand_rows, "3", rule.STANDS, True), (rule.spelt_rows, "6", some, False),
                                      (rule.typed_file_rows, "7", some, True)):
        for road in roads:
            asked = set(rule.walked(table, road, texts))
            for row in table([road]):
                if row in asked:
                    continue
                left_out[name] += 1
                if row.closing == "/.":
                    twin = row._replace(closing="/", words=row.words[:-1])
                    same(row, twin, told_otherwise if name == "6" else (
                        lambda one, way: judged.ruled[_text_of(world, one), way]))
                else:
                    assert _text_of(world, row) in asked_there, row
    print(f"left out of the walk, by table: {dict(left_out)}")
    assert set(left_out) == {"1", "2", "3", "6", "7"}


def test_the_cells_of_o1_are_of_all_three_kinds_on_both_sides(judged):
    """Printed by road and side; asserted is only that no kind is nought on a side"""
    counts, on_side = collections.Counter(), collections.Counter()
    for (text, way), (place, answers, lookup) in judged.ruled.items():
        if lookup.pairs:
            for side, answer in zip(SIDES, answers):
                kind = "ends outside" if place[0] == "out" else "differ" if answer[0] == NOT_COMPARED else "agree"
                counts[judged.rows[text].road, side, kind] += 1
                on_side[side, kind] += 1
    for key, count in sorted(counts.items()):
        print("O1 |", *key, "|", count)
    print("O1 | together |", dict(on_side))
    assert len(on_side) == 6 and all(on_side.values())


def test_every_outcome_is_met(judged):
    """A world built wrong cannot pass as a table of "nothing there" """
    met = {(MACHINE if place[0] == "out" else side, answer[0]) for place, answers, _ in judged.ruled.values()
           for side, answer in zip(SIDES, answers)}
    six = ("dir", "file", "link", "nothing", "not a directory", "real")
    expected = {(who, what) for who in (*SIDES, MACHINE) for what in six}
    expected |= {(side, NOT_COMPARED) for side in SIDES} | {(MACHINE, "too many links")}
    assert len(expected) == 21 and met == expected


def test_git_judges_the_cancelled_pairs(judged):
    """A third judge, on the index: `git ls-files --full-name -- <words>` from the top and from `tools`, for words that
    stay inside. git answers with every entry at or below the place; with none for a file or a link asked for as a
    directory (C7, C9)"""
    world, repo = judged.world, judged.built.repo
    entries = set(_tracked(world, "index"))
    wrong = []
    some = [road for road in rule.ROADS if road.name in ("from the top", "from tools")]
    assert len(some) == 2
    for row in (rule.rows(some, rule.PAIRS, [""], rule.ENDS, [""])
                + rule.rows(some, ["", "n0/.."], [""], rule.ENDS, ["/", "/."])):
        place, _, _ = _of_the_row(world, row, FOLLOWED)
        assert place[0] == "in", row
        name = "/".join(place[1])
        expected = {entry for entry in entries if not name or entry.startswith(name + "/")
                    or (entry == name and not place[2])}
        stands = row.stands[len(TOP):].lstrip("/")
        done = _git(os.path.join(repo, stands), "--literal-pathspecs", "ls-files", "--full-name", "-z", "--", row.words)
        said = {os.fsdecode(entry) for entry in done.stdout.split(b"\0") if entry}
        if said != expected:
            wrong.append((row.stands, row.words, sorted(expected)[:3], sorted(said)[:3]))
    assert not wrong, _some(wrong)


# ------------------------------------------------------------------------------------ the mutants of the rule

_TOLD = "persons = max(persons, spots[len(words) - 1] + 1)"
_READ = 'left, at, lookup = read(told, asked), "/", Lookup(way)'
_ENDED = 'if what != "TOP":'
_ABOVE = "at = parent(top)"
_PERSONS = "while left and left[0].writer == PERSON:"
_OUTSIDE = 'return ("out", what, at), [(what, at)] * len(sides), lookup'
_RETURN = "return place, answers, lookup"
_TAKEN = "name, left = left[0], left[1:]\n            closed"
_PAIR = "lookup.pairs.append((tuple(kept), gone))"
_ASKED = "told, links, steps = read_pair(side, top, stem, gone, way, links, steps)"
_STANDS = "what cannot be told at K stands"
_HERE = 'here = Lookup("real" if real else "followed", links,'
_TELLS = "not real or lookup.compared"
_OWN_COUNT = 'reader = lookup.again(links, 0 if way == "real" else steps)'
_BEGAN = "began = 0 if real else here.links"
_COUNTED_TWICE = "K's links counted in the pair as well"
_FAR_AT_K = "a place too long at K is no directory"
_CLIMBED = "a name left unread for its length is climbed over at K"
_UNREAD_TOO = "a name too long for one name is left unread, too"
_BY_LENGTH = "K behind a loop is told by its length"
_SUBMODULE = "a long link of the side into a submodule is no directory"
_CANCELLED = "a directory nobody may search is climbed over by text"
_EACH = "each separator that closes the words typed is counted"
_REFUSED_FIRST = "a directory nobody may search is told before the length"
_NOTHING_THERE = "a link that may not be read is nothing there"
# name: (the clause, the changes of the oracle's source). Each old text stands exactly once in it
MUTANTS = {
    "nothing told: a checkout's reading": ("C7", [(_TOLD, "persons = 0")]),
    "not followed: the raw words (bf848e8a3)": ("C7, C14", [
        (_READ, _READ.replace("told, asked", '[] if way == "not followed" else told, asked'))]),
    "real: the raw words (d9433ebd1)": ("C7, C14", [
        (_READ, _READ.replace("told, asked", '[] if way == "real" else told, asked'))]),
    "not followed is this machine's only where the followed reading leaves nothing (25faf0d78)": ("C5", [
        (_ENDED, 'if what == "link":\n'
                 '            other = oracle(machine, sides, told, asked, "followed", top)\n'
                 '            if other[0][0] == "in" and other[0][1]:\n'
                 "                return other\n"
                 "        " + _ENDED)]),
    "words that end outside: the raw words (N1)": ("C8", [
        (_ENDED, _ENDED + '\n            what, at, left = system(machine, "/", read([], asked), Lookup(way), None, '
                          "False)")]),
    "text only until the first climb": ("C8", [
        (_ABOVE, _ABOVE + "\n        left = [Name(one.text, LOADER, False) for one in left]")]),
    "`..` cancels by text outside the top too (abspath)": ("C4", [
        ('names = asked.split("/")',
         "names = []\n"
         '    for one in asked.split("/"):\n'
         '        names = names[:-1] if one == ".." and len(names) > 1 else names + [one]')]),
    "a climb goes to the directory above the spelling that was typed": ("C8", [
        (_ABOVE, 'typed = asked.split("/")\n'
                 '        at = parent("/".join(typed[:len(typed) - len(left) - 1]))')]),
    "a closing `.` or `..` is forgotten": ("C9", [('closed = name.text in ("", ".", "..")',
                                                   'closed = name.text == ""')]),
    "real stops at a missing name outside": ("C14", [
        ("if not real and entry is None:", "if entry is None and (not real or stop):")]),
    "the loader's names read as text": ("C12", [(_PERSONS, "while left:")]),
    "a link's names are text, whoever named the link (draft B)": ("C13", [
        ("Name(text, name.writer, True)", "Name(text, PERSON, True)")]),
    "the person's names found by a text prefix (P1)": ("C2", [
        ("for words in map(plain, told):", "for text in told:"),
        ("if words and [names[at] for at in spots[:len(words)]] == words:",
         'if (asked + "/").startswith(text.rstrip("/") + "/"):'),
        (_TOLD, 'persons = max(persons, text.rstrip("/").count("/") + 1)')]),
    "the shortest told path counts": ("C2", [
        (_TOLD, "persons = min(persons or len(names), spots[len(words) - 1] + 1)")]),
    "the top tested after a name alone (P2)": ("C6", [
        ("while True:\n        if stop and at == top:",
         "after_a_name = False\n    while True:\n        if stop and after_a_name and at == top:"),
        ("at = parent(at)\n", "at, after_a_name = parent(at), False\n"),
        ('at = entry[1] if entry and entry[0] == "dir" and len(entry) > 1 else spot',
         'at, after_a_name = entry[1] if entry and entry[0] == "dir" and len(entry) > 1 else spot, True')]),
    "the count of links begun again at each entry": ("C15", [(_ABOVE, _ABOVE + "\n        lookup.links = 0")]),
    "T: the pairs are not asked about": ("C18", [("for stem, gone in lookup.pairs:", "for stem, gone in ():")]),
    "K: a checkout's reading always": ("C18", [
        (_PERSONS, 'while left and left[0].writer == PERSON and not (left[0].by_a_link and left[0].text not in ("", '
                   '".")):')]),
    "P: not compared for every pair of words that end inside": ("C18, 1", [
        ("if told:", 'told = "not compared", named(stem, gone)\n            if told:')]),
    "(N) reaches words that end outside": ("C16", [
        (_OUTSIDE, 'answer = ("not compared", named(*lookup.pairs[0])) if lookup.pairs else (what, at)\n'
                   '            return ("out", what, at), [answer] * len(sides), lookup')]),
    "one side differs, so every side is not compared": ("C18, per side", [
        (_RETURN, 'differs = [one for one in answers if one[0] == "not compared"]\n'
                  "    return place, differs[:1] * len(sides) or answers, lookup")]),
    "a pair is read by the raw words, a person's own pair after it looked up": ("C7, C13", [
        ("kept, closed, climbed = [], False, False", "kept, closed, climbed, raw = [], False, False, []"),
        (_TAKEN, "name, left = left[0], left[1:]\n            raw.append(name)\n            closed"),
        (_PAIR, _PAIR + '\n                    lookup.raw = [*getattr(lookup, "raw", []), list(raw)]'),
        (_ASKED,
         "words = lookup.raw[lookup.pairs.index((stem, gone))]\n"
         '            there = system(side, top, words, Lookup("followed", links), top, False)\n'
         '            here = system(side, top, [*stem, Name("", LOADER, False)], Lookup("followed", links), top, '
         "False)\n"
         '            told = None if there[:2] == here[:2] else ("not compared", named(stem, gone))')]),
    "a climb forgets the pairs before it": ("C13", [("climbed = True", "climbed, lookup.pairs = True, []")]),
    "a pair differs where K itself is not there": ("C18, 2", [
        ("if at is None:\n        return None,",
         'if at is None:\n        return ("not compared", named(stem, gone)),')]),
    # those of the lead's rulings: on C15 and C14, and R16
    _COUNTED_TWICE: ("C15, C18", [("links = links + there.links - began", "links = there.links")]),
    "one count of links for all the pairs of real": ("R16", [(_BEGAN, "began = links if real else here.links")]),
    "N's links are counted after K's": ("R16", [(_BEGAN, "began = here.links")]),
    "an error at K always agrees": ("R16", [('here = Lookup("real" if real else "followed", links,',
                                             'here = Lookup("followed", 0 if real else links,')]),
    "past the bound of steps at K nothing is decided": ("R16", [
        ('if before[0] == "too many steps":', "if False:")]),
    # and of R18
    _STANDS: ("R18", [(_TELLS, "not real")]),
    "what cannot be told at K stands where it is climbed over": ("R18", [
        (_TELLS, "not real"),
        ('if real and before[0] == "untold":\n        return before[:2]',
         'behind = [path for path, entry in side.items() if entry[0] == "untold"\n'
         '              and ((here.at or "") + "/").startswith(path + "/")]\n'
         '    if real and behind:\n        return ("untold", behind[0])')]),
    "K is read followed first, and its steps are kept where it fails": ("R18", [
        (_HERE, 'first = Lookup("followed", 0, steps=steps)\n'
                '    if real and system(side, top, list(stem), first, top, False)[0] != "dir":\n'
                "        steps = first.steps\n    " + _HERE)]),
    "a link met again is counted again": ("R18", [("if real and spot in lookup.known:", "if False:")]),
    "K costs its text twice where it is followed": ("R18", [
        ('there = Lookup("followed", links, steps=steps)', 'there = Lookup("followed", links, steps=here.steps)')]),
    # and of R19
    "a loop of the side is read until the bound": ("R19", [
        ("if real and spot in lookup.being_read:", "if real and not counted and spot in lookup.being_read:")]),
    "the place of real has no count": ("R19", [(_OWN_COUNT, _OWN_COUNT.replace("0 if", "None if"))]),
    "the place of real shares the count of its pairs": ("R19", [(_OWN_COUNT, "reader = lookup.again(links, steps)")]),
    "a bound of the package lets a name stand at the place": ("R19", [(" or entry[2:])", ")")]),
    "a link handed down from above the top is taken as read": ("R19", [(" and link in lookup.began]", "]")]),
    # and of R20
    _FAR_AT_K: ("R20, 2", [
        ("return (TOO_FAR, stands or before[1]), links, here.steps", "return None, links, here.steps")]),
    _CLIMBED: ("R20, 2", [("if real and lookup.compared and left_unread(lookup.shown):", "if False:")]),
    _UNREAD_TOO: ("R20a, 1", [("if too_long(name):\n            return False", "if False:\n            return False")]),
    # and of the lead's word on the look k1bso
    _BY_LENGTH: ("R20a, 1", [
        ("directory_at(side, at, top) if unread else (None, None, [])",
         "(None, TOO_FAR, []) if too_far(at, (), top) else directory_at(side, at, top) if unread else (None, None, [])"
         )]),
    _SUBMODULE: ("R18, 2", [('if what in ("untold", NO_PERMISSION):', "if what == NO_PERMISSION:")]),
    _CANCELLED: ("R18, 2", [("if (lookup.compared or not real) and name.text and at in closed:",
                             "if not real and name.text and at in closed:")]),
    _REFUSED_FIRST: ("R20c, 1", [("if too_far(at, closed[at], top):", "if False:")]),
    _NOTHING_THERE: ("R20d", [("return NO_TEXT, spot, left  ", 'return "nothing", spot, left  ')]),
    _EACH: ("C7, C9", [('while told_here and left and left[0].text in ("", "."):', "while False:")]),
    # and of the long places
    "real reads a link however long its place": ("R18, 3", [("WHOLE and len(spelt", "False and len(spelt")]),
    "the directory of a pair is one only where real itself comes to it": ("R18, 4", [
        ("directory_at(side, at, top) if unread else (None, None, [])", "None, None, []")]),
    "an empty name after K is counted": ("R18", [
        ("before = system(side, top, list(stem), here,",
         'before = system(side, top, list(stem) + [Name("", LOADER, False)], here,')]),
    "real answers with git's spelling of the top": ("C14", [
        ('return "TOP", at, left', 'lookup.shown = at\n            return "TOP", at, left')])}


def _changed(changes):
    """The oracle's source with the changes made, as a module of its own"""
    source = pathlib.Path(rule.__file__).read_text(encoding="utf-8")
    for old, new in changes:
        assert source.count(old) == 1, f"{old!r} stands {source.count(old)} times in the oracle"
        source = source.replace(old, new)
    module = types.ModuleType("a_mutant_of_the_rule")
    exec(compile(source, "a_mutant_of_the_rule.py", "exec"), module.__dict__)
    module.MAX, module.STEPS, module.JOINED, module.WHOLE = rule.MAX, rule.STEPS, rule.JOINED, rule.WHOLE
    module.NAME_IN = rule.NAME_IN
    return module


@pytest.fixture(scope="module")
def cells():
    """[(the call of an oracle, its answer)]: the single rows; every road by three pairs, every climb, six ends and two
    closings; the loader's names; words told and asked otherwise; the top that is `/`. Left out are the words that go
    round through the top or a side: a mutant that counts its links anew would never end on them"""
    world, found = rule.World("", True), []

    def add(stands, project, typed, asked, ways=rule.WAYS):
        told, text = rule.told_texts(stands, project, typed), rule.absolute(stands, asked)
        found.extend((world.machine, world.sides, told, text, way, world.top) for way in ways)
    for single in SINGLES:
        if "wander" not in single.words:
            add(*_call(world, single))
    for row in rule.rows(rule.ROADS, ["", "n0/..", "xi/.."], rule.CLIMBS, ["", "f", "s", "alias", "n0/../f", "repo/f"],
                         ["", "/."]):
        add(row.stands, TOP, (row.words,), row.words)
    for row in rule.rows(rule.ROADS, ["", "xl/.."], [""], ["", "d"]):
        for loader in rule.LOADERS:
            add(row.stands, TOP, (row.words,), row.words + "/" + loader, (FOLLOWED,))
    for row in rule.spelt_rows(rule.ROADS[:4]):
        typed = rule.spelt_otherwise(row.words)
        add(row.stands, TOP, (typed,), str(pathlib.PurePosixPath(typed)))
    machine, sides, top = _root()
    found.extend((machine, sides, ["/", asked], asked, way, top) for asked in rule.THE_TOP_IS_THE_ROOT
                 for way in rule.WAYS)
    machine, sides, top = rule.past_a_tree()
    found.extend((machine, sides, [top], top + "/" + asked, way, top) for asked in rule.PAST_A_TREE_ASKED
                 for way in rule.WAYS)
    tree, way_there = rule.long_place(TOP, rule.WHOLE)
    beside, there = rule.long_place("/p/away", rule.WHOLE)
    out = {"out": ("link", "../away"), "f": ("file",)}
    not_read = rule.long_world(TOP, rule.THROUGH_UNREADABLE, "/p/away", rule.BESIDE_UNREADABLE)
    for table in not_read:
        table["/p/away/l"] = rule.UNREADABLE
    climbed, _, short = rule.climbed_over("/p/away", rule.WHOLE)
    own, _, shorter = rule.climbed_over(TOP, rule.WHOLE)
    far, far_at, shortest = rule.closed_far_away("/p/away", rule.WHOLE)
    machine, side = rule.long_world(TOP, out, "/p/away", climbed)
    typed = f"{TOP}/out/{short}gone" + "/" * 145
    found.append((machine, [side], [TOP, typed], typed, FOLLOWED, TOP))
    for table, lead, pairs in (
            (rule.long_world(TOP, tree), way_there, rule.LONG_PAIRS),
            (rule.long_world(TOP, out, "/p/away", beside), "out/" + there, rule.LONG_PAIRS),
            (rule.long_world(TOP, {**out, **rule.climbing_links("out/" + short)}, "/p/away", climbed), "",
             climbing := [words + "/f" for words, how in rule.CLIMBED_ROWS if how is True]),
            (rule.long_world(TOP, {"mod": ("submodule",), **rule.climbing_links(shorter), **own}), "", climbing),
            (_barred(rule.long_world(TOP, rule.THROUGH_CLOSED, "/p/away", rule.BESIDE_CLOSED), ["/p/away/closed"]), "",
             [words + "/f" for words, how in rule.CLOSED_ROWS if how is True]),
            (_barred(rule.long_world(TOP, {**out, **{name: ("link", f"out/{shortest}{text}") for name, text in
                                                     rule.THROUGH_CLOSED_FAR_AWAY.items()}}, "/p/away", far),
                     [f"/p/away/{far_at}{name}" for name in rule.CLOSED_FAR_AWAY]), "",
             [f"{'' if words[0] == 'v' else 'out/' + shortest}{words}/f" for words, how in rule.CLOSED_FAR_ROWS
              if how is True]),
            (not_read, "", [words + "/f" for words, how in rule.UNREADABLE_ROWS if how is True])):
        machine, side = table
        for words in pairs:
            machine["/p/pair"] = side["/p/pair"] = ("link", "repo/" + lead + words)
            found.extend((dict(machine), [dict(side)], [TOP, "/p/pair"], "/p/pair", way, TOP)
                         for way in (FOLLOWED, REAL))
    return [(call, rule.oracle(*call)[:2]) for call in found]


@pytest.mark.parametrize("name", MUTANTS)
def test_every_mutant_of_the_rule_differs(cells, name):
    clause, changes = MUTANTS[name]
    mutant = _changed(changes)
    differing = [(call[3], call[4], answer, other) for call, answer in cells
                 if (other := mutant.oracle(*call)[:2]) != answer]
    print(f"{clause} | {name} | {len(differing)} of {len(cells)} cells | first: {differing[:1]}")
    assert differing


def test_the_mutant_that_counts_the_links_before_a_pair_twice_differs_at_its_row(cells):
    """Table 9, group 12, and nowhere but near the bound of a followed reading: a chain of MAX - 1 links above the top
    whose last one writes `s/d/..`, `s` a link of both sides. Counted once, `s` is the last link the system allows;
    counted in the pair too, it is one too many"""
    mutant = _changed(MUTANTS[_COUNTED_TWICE][1])
    differing = {(call[3], call[4]): (answer[1], other) for call, answer in cells
                 if (other := mutant.oracle(*call)[1]) != answer[1]}
    print(f"counted twice: {sorted(differing)}")
    assert differing.pop((f"/p/t{rule.MAX - 1}", FOLLOWED)) == (
        [("file", TOP + "/d/f")] * 2, [("too many links", TOP + "/s")] * 2)
    assert {way for _, way in differing} <= {FOLLOWED} and len(differing) < 5, differing


def _barred(tables, directories):
    """The tables of this machine and of a side, these directories such as nobody may search"""
    for table in tables:
        table.update(dict.fromkeys(directories, rule.CLOSED))
    return tables


def _that_differ(cells, name):
    """{(what the link above the top writes, the way): (the answer of the rule, the mutant's)} of the long places,
    where they are not of one kind"""
    mutant = _changed(MUTANTS[name][1])
    return {(call[0]["/p/pair"][1], call[4]): (answer[1][0], other) for call, answer in cells
            if "/p/pair" in call[0] and (other := mutant.oracle(*call)[1][0])[0] != answer[1][0][0]}


def test_the_mutant_for_which_a_place_too_long_is_no_directory_differs_at_its_row(cells):
    """R20 (2): `s/gone/../f`, `s` a link of this machine at the bound of a path. Read as no directory, the pair is not
    asked about, and `real` gives a path over readings that differ"""
    differing = _that_differ(cells, _FAR_AT_K)
    (answer, other), = (told for (words, way), told in differing.items()
                        if words.startswith("repo/out/") and words.endswith("j/s/gone/../f") and way == REAL)
    print(f"{_FAR_AT_K}: {len(differing)} cells of the long places")
    assert answer[0] == rule.TOO_FAR and other[0] == "real" and other[1].endswith("/s/f")


def test_the_mutant_that_climbs_over_a_name_left_unread_differs_at_its_row(cells):
    """R20 (2), at the rows written by hand: there the mutant gives a path"""
    differing = _that_differ(cells, _CLIMBED)
    assert set(differing) == {(f"repo/{link}/n/../f", REAL) for link in ("v", "vl", "vg", "vmn", "vrm", "vm")}
    for (words, _), (answer, other) in differing.items():
        path = other[0] == "real" and other[1].endswith("/d2/f")
        assert answer[0] == rule.TOO_FAR and (other == (NOT_COMPARED, "vm/n") if "vm/" in words else path)


def test_the_mutant_for_which_a_name_too_long_is_left_unread_differs_at_its_rows(cells):
    """R20a: a name too long for one name is refused for that, and `real` goes on past it"""
    differing = _that_differ(cells, _UNREAD_TOO)
    assert set(differing) == {(f"repo/{words}/../f", REAL) for words in ("vn/n", "vb/n", "vn/gone")}
    assert {other[0] for _, other in differing.values()} == {rule.TOO_FAR}


def test_the_mutants_of_what_stands_at_the_end_of_k_differ_at_their_rows(cells):
    """The lead's word on k1bso: K behind a loop, K a link into a submodule, and a `..` over what nobody may search"""
    kinds = {name: {words: (answer[0], other[0]) for (words, way), (answer, other) in _that_differ(cells, name).items()
                    if way == REAL} for name in (_BY_LENGTH, _SUBMODULE, _CANCELLED)}
    assert kinds[_BY_LENGTH]["repo/vr/n/../f"] == ("real", rule.TOO_FAR)
    assert kinds[_SUBMODULE] == {"repo/vs/n/../f": ("untold", "real")}
    assert kinds[_CANCELLED] == {f"repo/{link}/n/../f": ("untold", "real") for link in ("vc", "vx", "vn")} | {
        "repo/vz/n/../f": (rule.TOO_FAR, "real"),
        # with the text read on past the directory, K is found: `closed` itself behind `x/..` (R20e, 4) and behind many
        # `.` (R20e, 5), whose pair is not compared; and a name in it, which a lookup refuses
        "repo/vu/n/../../f": ("untold", NOT_COMPARED), "repo/vcd/n/../f": (rule.TOO_FAR, NOT_COMPARED),
        "repo/vxu/n/../f": (rule.TOO_FAR, NOT_COMPARED), "repo/vxd/n/../f": (rule.TOO_FAR, "untold")}
    first = {(words.split("/", 1)[1].rsplit("/", 3)[0], way): answer[0]
             for (words, way), (answer, _) in _that_differ(cells, _REFUSED_FIRST).items()}
    # vt, vk, vz and the name of 200 letters; then, for R20e (5), vcd, vxd and vxu, each in both ways of asking, and the
    # followed question alone of vsep, whose separators count with the pair's name behind them
    assert len(first) == 15 and set(first.values()) == {rule.TOO_FAR}, first


def test_there_are_the_mutants_of_the_design():
    """The 24 of its table; of the lead's rulings: one on C15, one on C14, four of R16, six of R18, five of R19, three
    of R20, four of the lead's word on the look k1bso, one each of R20c and R20d, and two of what R18 makes of long
    places"""
    assert len(MUTANTS) == 24 + 1 + 1 + 4 + 6 + 5 + 3 + 4 + 2 + 2


# ----------------------------------------------------------------------------------- the product, asked

class Read:
    """A table of the oracle that keeps every path it is asked for"""

    def __init__(self, table):
        self.table, self.asked = table, []

    def get(self, path):
        self.asked.append(path)
        return self.table.get(path)


class Recorder:
    """What is asked of this machine: every entry strictly below the top that a system looks at on the way of an asked
    path is kept in `below`. It judges the place a path reaches, not its text; the top itself is excepted. The way is
    read as a system reads it, by the oracle's `system` over the working tree's table, which the judges hold to be this
    disk: a reading ends at a missing name and at a file with something after it (C4), and one of `real` goes on past
    both (C14)"""

    def __init__(self, world):
        self.world, self.below, self.count, self._known = world, [], 0, {}

    def see(self, path, way):
        self.count += 1
        path = os.path.join(os.getcwd(), os.fsdecode(path)) if path else os.getcwd()
        if (path, way) not in self._known:
            table = Read(self.world.full[WORKING])
            rule.system(table, "/", _raw(path), rule.Lookup(way), None, False)
            self._known[path, way] = [f"{path}: {spot}" for spot in table.asked
                                      if spot.startswith(self.world.top + "/")]
        self.below += self._known[path, way]

    def taken(self):
        found, self.below = self.below, []
        return found

    def around(self, looks):
        """The product's own look at one entry above the top, with the recorder before it"""
        def recorded(*args, **named):
            path = next((one for one in (*args, *named.values()) if isinstance(one, (str, bytes, os.PathLike))), None)
            assert path is not None, "host._entry was asked with no path: the recorder cannot judge it"
            self.see(path, NOT_FOLLOWED)
            return looks(*args, **named)
        return recorded


class WatchedMachine(Disk):
    """The view of this machine, with the recorder before it"""

    def __init__(self, recorder):
        self.recorder = recorder

    def look(self, path, follow, hint=None):
        self.recorder.see(path, FOLLOWED if follow else NOT_FOLLOWED)
        return super().look(path, follow, hint)

    def names(self, directory, keep):
        self.recorder.see(directory, FOLLOWED)
        return super().names(directory, keep)

    def real(self, path):
        self.recorder.see(path, REAL)
        return super().real(path)

    def content(self, path, limit, nofollow, looked=None, judged=None):
        self.recorder.see(path, NOT_FOLLOWED if nofollow else FOLLOWED)
        return super().content(path, limit, nofollow, looked, judged)


def _limit(error):
    """What an answer that is an error says: the limit of C18 with its names, another limit, or the system's error"""
    if isinstance(error, Untold):
        if error.cut is not None and error.cut.rule == "steps of a side's walk":
            return ("too many steps",)
        if error.reason in (*rule.UNTOLD.values(), "a symbolic link whose text is no path on every system"):
            return ("untold",)
        if error.cut is not None and error.cut.rule in ("tree objects of a side", "trees a side reads"):
            return "past a bound", error.cut.rule
        kind = getattr(error, "kind", "")
        return (NOT_COMPARED, *error.names) if kind == READ_TWO_WAYS else ("another limit", kind, error.reason)
    assert isinstance(error, OSError), repr(error)
    return (_ERRORS.get(error.errno, repr(error)),)


_KINDS = {DIRECTORY: "dir", FILE: "file", LINK: "link"}


class OneConfiguration(SideView):
    """The view of a side, which keeps what git's configuration says for a key in `kept`, the one table of a walk"""
    kept = None

    def _record_of(self, key):
        if key not in self.kept:
            self.kept[key] = super()._record_of(key)
        return self.kept[key]


class Walk:
    """The product asked about the world. configuration: git's own, by key, read once; spots[side]: {identity: path},
    what an answer of a look is told by"""

    def __init__(self, built):
        self.built, self.world = built, built.world
        self.recorder = Recorder(self.world)
        self.machine = WatchedMachine(self.recorder)
        self.objects, self.entries = Objects(built.repo), index_entries(built.repo)
        self.names = {side: self.world.names_in(side) for side in SIDES}
        self.configuration = {}
        self.view_of_a_side = type("ViewOfTheWalk", (OneConfiguration,), {"kept": self.configuration})
        self.not_told = []
        self.spots = {side: self._spots(side, view) for side, view in self.views(self.world.top, ())[1].items()}
        self.recorder.taken()

    def views(self, project, typed, view_of_a_side=None, **more):
        """(the places, {side: its view}) of one call that was given these words; more: what the views are handed beside
        that, the facts of another system"""
        made = view_of_a_side or self.view_of_a_side
        if THE_ONE_PLACE:
            places = host.places_from(project, self.world.top, tuple(typed))
        else:
            places = cli_side_view.places(project, *typed)
        return places, {"index": made(self.objects, places, "the index", self.machine, index=self.entries, **more),
                        "revision": made(self.objects, places, "HEAD", self.machine, revision=self.built.revision,
                                         **more)}

    def _spots(self, side, view):
        """This machine's entries outside the top, the side's own as its view tells them; and the working tree's, which
        are no answer of a side: they are told as what they are"""
        found, world = {}, self.world

        def learn(identity, spot):
            if identity is None or found.get(identity, spot) != spot:
                self.not_told.append((side, spot, identity, found.get(identity)))
            else:
                found[identity] = spot
        for path, entry in {**world.machine, **world.own[WORKING]}.items():
            if entry[0] == "link" or len(entry) == 1:
                inside = path == world.top or path.startswith(world.top + "/")
                learn(Disk().look(path, entry[0] != "link").identity, "the working tree's " + path if inside else path)
        for path, entry in {world.top: ("dir",), **world.own[side]}.items():
            if entry[0] != "untold":
                learn(view.look(path, entry[0] != "link").identity, path)
        return found

    def answer(self, side, view, path, way):
        if way == REAL:
            try:
                return "real", view.real(path)
            except OSError as error:
                return _limit(error)
        told = view.look(path, way == FOLLOWED)
        if told.error is not None:
            return _limit(told.error)
        return _KINDS.get(told.kind, told.kind), self.spots[side].get(told.identity, f"no entry known: {told.identity}")

    def place(self, places, path, way):
        """(the place in the form _place gives, the pairs, the error `enter` raised or None). `enter` takes an absolute
        text, on which its caller has carried out C1; an error of this machine it raises is the place outside, with no
        pairs"""
        asked_as = {FOLLOWED: host.FOLLOWED, NOT_FOLLOWED: host.NOT_FOLLOWED, REAL: host.REAL}[way]
        try:
            entered = host.enter(places, rule.absolute(os.getcwd(), path), asked_as, host.Links(host.PLATFORM))
        except OSError as error:
            return (rule.OUT,), (), _limit(error)
        if entered.where != host.INSIDE:
            assert entered.where == host.OUTSIDE, entered
            return (rule.OUT,), tuple(entered.pairs), None
        names = tuple(rule.plain(entered.path))
        ends = entered.path.rsplit("/", 1)[-1] in ("", ".", "..")
        return ("in", names, ends if names else None), tuple(entered.pairs), None


def _raised(place, answer):
    """What `enter` raises where the rule gives this place and this answer: the bound of links, passed above the top
    before a place is found. In every other cell it raises nothing"""
    return answer[:1] if place[0] == rule.OUT and answer[0] == "too many links" else None


@pytest.fixture(scope="module")
def walk(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        found = Walk(_built(tmp_path_factory, patch))
        if hasattr(host, "_entry"):
            patch.setattr(host, "_entry", found.recorder.around(host._entry))
        try:
            yield found
        finally:
            found.objects.close()


def _of_the_side(world, answer):
    """Whether an answer of the oracle for words that end inside is of the side alone: not of a place its link leads out
    to"""
    return answer[0] == NOT_COMPARED or (_canonical(world, answer[1]) + "/").startswith(world.top + "/")


class Cells:
    """The cells of one test: every one is asked, and the failures are told together"""

    def __init__(self, walk, dimensions):
        self.walk, self.dimensions = walk, dimensions
        self.asked, self.printed, self.wrong = 0, 0, []

    def fail(self, values, words, way, what, found, expected):
        self.wrong.append((values, words, way, what, found, expected))

    def compare(self, values, project, typed, asked, ways):
        """The product's place and answers for one path of one call against the oracle's; {way: (place, answers)} of the
        product, for the properties that ask no oracle. values: the row's value of each dimension"""
        walk, world, found = self.walk, self.walk.world, {}
        places, views = walk.views(project, typed)
        all_inside, any_outside = True, False
        for way in ways:
            place, answers, lookup = _by_the_rule(world, os.getcwd(), project, typed, asked, way)
            told = {side: walk.answer(side, view, asked, way) for side, view in views.items()}
            if lookup.names_after_a_loop:
                self.printed += 1
                print(f"NOT ASSERTED | {asked} | {way} | the oracle: {answers} | the product: {told}")
                all_inside = False
                continue
            self.asked += 1
            entered = (None, None, None)
            if THE_ONE_PLACE:
                entered = walk.place(places, asked, way)
                pairs = tuple(rule.named(*pair) for pair in lookup.pairs) if place[0] == "in" else ()
                expected = (_place(place), pairs, _raised(place, answers[0]))
                if entered != expected:
                    self.fail(values, asked, way, "the place, its pairs, what is raised", entered, expected)
            for side, answer in zip(SIDES, answers):
                if told[side] != _brief(answer):
                    self.fail(values, asked, way, side, told[side], answer)
                all_inside &= place[0] == "in" and _of_the_side(world, answer)
            any_outside |= place[0] == "out"
            found[way] = (entered[0], told)
        for side, view in views.items():
            if any_outside and not view.outside:
                self.fail(values, asked, "", f"{side}: an answer of this machine is not recorded", [], "a record")
            if all_inside and view.outside:
                self.fail(values, asked, "", f"{side}: recorded as this machine's", list(view.outside), [])
        self.watch(values, asked)
        return found

    def watch(self, values, asked):
        """A:103: nothing below the top was looked at on this machine"""
        below = self.walk.recorder.taken()
        if below and THE_ONE_PLACE:
            self.fail(values, asked, "", "looked at below the top on this machine", below[:2], [])

    def done(self):
        print(f"{self.asked} cells asserted, {self.printed} printed and not asserted")
        assert self.asked
        by_value = [collections.Counter(values[at] for values, *_ in self.wrong) for at in range(len(self.dimensions))]
        assert not self.wrong, (
            f"{len(self.wrong)} findings\n"
            + "\n".join(f"by {name}: {dict(counts)}" for name, counts in zip(self.dimensions, by_value))
            + "".join(f"\n{dict(zip(self.dimensions, values))}\n  asked {words!r}, {way}: {what}\n    the product: "
                      f"{found}\n    the oracle:  {expected}" for values, words, way, what, found, expected
                      in self.wrong[:25]))


ROW = ("road", "pair", "climb", "end", "closing")
only_the_one_place = pytest.mark.skipif(not THE_ONE_PLACE, reason="this head has no one place yet: it is asked through "
                                        "`look` and `real` alone (design, 10.3, point 8)")


def _values(row):
    return row.road, row.pair, row.climb, row.end, row.closing


@pytest.fixture(params=rule.ROADS, ids=lambda road: road.name)
def road(request, walk, monkeypatch):
    """One road, the process standing where its words begin; None for the spelling a volume that does not fold letter
    case does not take: nothing is there, which is all there is to say of it"""
    if request.param.name == rule.OTHER_SPELLING and not walk.built.folds:
        assert not os.path.lexists(walk.world.base + rule.OTHER_SPELLING)
        return None
    monkeypatch.chdir(walk.world.text(request.param.stands))
    return request.param


def test_the_gauge_of_the_walk(walk):
    """What tells one entry from another: every entry of a side has an identity of its own, the same in another view of
    the side; and every file's bytes and every directory's names are those of its own path"""
    assert not walk.not_told, walk.not_told[:10]
    world = walk.world
    untold_below = {os.path.dirname(world.top + "/" + name) for name in rule.UNTOLD}
    _, views = walk.views(world.top, (world.top + "/d",))
    for side, view in views.items():
        for path, entry in world.own[side].items():
            if entry[0] == "untold":
                assert _limit(view.look(path, True).error) == ("untold",), path
                continue
            told = view.look(path, entry[0] != "link")
            assert walk.spots[side].get(told.identity) == path, (side, path)
            if entry[0] == "file":
                assert view.content(path, None, False, None, None) == world.bytes_of(side, path)
            elif entry[0] == "dir" and path not in untold_below:
                assert tuple(sorted(view.names(path, EVERY_NAME).names)) == walk.names[side][path], (side, path)
    walk.recorder.taken()


@only_the_one_place
def test_the_recorder_stands_where_the_product_looks(walk):
    """The recorder is worth nothing where the product looks at this machine past it"""
    before = walk.recorder.count
    walk.place(walk.views(walk.world.top, ())[0], walk.world.base + "/p/alias/d", FOLLOWED)
    assert walk.recorder.count > before and walk.recorder.taken() == []
    walk.recorder.see(walk.world.base + "/p/sublink/..", FOLLOWED)  # a look through the working tree is seen
    assert [seen.rsplit(": ", 1)[1] for seen in walk.recorder.taken()] == [walk.world.top + "/sub"]


def test_the_recorder_reads_on_as_the_system_does(walk):
    """`look`, `names`, `content` and an entry end at a missing name and at a file with something after it; `real` goes
    on past both, and so comes to `sub` in the working tree"""
    machine, base = walk.machine, walk.world.base
    ways = {"look": lambda path: machine.look(path, True), "look, not followed": lambda path: machine.look(path, False),
            "names": lambda path: machine.names(path, EVERY_NAME),
            "content": lambda path: machine.content(path, 1, False),
            "content, not followed": lambda path: machine.content(path, 1, True),
            "an entry": walk.recorder.around(lambda path: None), "real": machine.real}
    walk.recorder.taken()
    for before in ("gone", "f"):
        for question, ask in ways.items():
            _asked(lambda: ask(f"{base}/p/out/{before}/../../sublink/f"))
            seen = [one.rsplit(": ", 1)[1] for one in walk.recorder.taken()]
            assert seen == ([walk.world.top + "/sub", walk.world.top + "/sub/f"] if question == "real" else []), (
                before, question)


@only_the_one_place
def test_what_the_walk_keeps_of_gits_configuration_is_what_a_view_reads(walk):
    """The one table of the walk is in use, and holds what a view that keeps nothing reads for each key"""
    link = walk.world.top + "/x"
    for view in walk.views(walk.world.top, (link,))[1].values():
        view.look(link, True)
    assert walk.configuration
    for side, view in walk.views(walk.world.top, (link,), SideView)[1].items():
        assert {key: view._record_of(key) for key in walk.configuration} == walk.configuration, side
    walk.recorder.taken()


@only_the_one_place
def test_a_place_is_asked_with_an_absolute_text_alone(walk, monkeypatch):
    """C1 is the caller's: `enter` refuses relative words, and does not read them from anywhere"""
    monkeypatch.chdir(walk.world.top)
    places, _ = walk.views(walk.world.top, ("d",))
    for way in (host.FOLLOWED, host.NOT_FOLLOWED, host.REAL):
        assert host.enter(places, walk.world.top + "/d", way, host.Links(host.PLATFORM)).where == host.INSIDE
        for words in ("d", "../repo/d", ".", ""):
            with pytest.raises(host.NotAbsolute):
                host.enter(places, words, way, host.Links(host.PLATFORM))
    walk.recorder.taken()


@pytest.mark.parametrize("single", SINGLES, ids=lambda single: f"{single.label}: {single.words}")
def test_the_product_gives_the_answers_written_by_hand(walk, monkeypatch, single):
    """Section 7 and table 9, against the answers written in the table and not through the oracle. Every way is asked
    before the row fails"""
    stands, project, typed, asked = _call(walk.world, single)
    monkeypatch.chdir(stands)
    places, views = walk.views(project, typed)
    found, written = {}, {}
    for way in rule.WAYS:
        expected = _expected(walk.world, single, way)
        if expected is None:
            continue
        place, answers = expected
        written[way] = {side: _brief(answer) for side, answer in answers.items()}
        found[way] = {side: walk.answer(side, view, asked, way) for side, view in views.items()}
        if THE_ONE_PLACE:
            written[way, "the place, what is raised"] = place, _raised(place, answers["index"])
            found[way, "the place, what is raised"] = walk.place(places, asked, way)[::2]
    below = walk.recorder.taken()
    assert found == written
    assert not (THE_ONE_PLACE and below), below


# Every question of a view: (the way it reads its words, how it is asked)
QUESTIONS = {
    "look": (FOLLOWED, lambda view, path: view.look(path, True)),
    "names": (FOLLOWED, lambda view, path: view.names(path, EVERY_NAME)),
    "content": (FOLLOWED, lambda view, path: view.content(path, None, False, None, None)),
    "converted": (FOLLOWED, lambda view, path: view.converted(path)),
    "look, not followed": (NOT_FOLLOWED, lambda view, path: view.look(path, False)),
    "content, not followed": (NOT_FOLLOWED, lambda view, path: view.content(path, None, True, None, None)),
    "real": (REAL, lambda view, path: view.real(path))}


def _links_recorded(view, path, *questions):
    """The links of the records a view holds when it was asked these questions, each twice; None: the words' own"""
    for question in questions * 2:
        _asked(lambda: QUESTIONS[question][1](view, path))
    return [record.link for record in view.outside]


def test_the_single_rows_end_outside_and_inside_in_every_way():
    """What the next test compares is met: each way has rows that end outside, and rows a side answers"""
    world, met = rule.World("", True), set()
    for single in SINGLES:
        for way in rule.WAYS:
            place, answers = _expected(world, single, way) or (None, None)
            if place is not None:
                met |= {(way, place == (rule.OUT,)) for side in SIDES
                        if place == (rule.OUT,) or _of_the_side(world, answers[side])}
    assert len(met) == 2 * len(rule.WAYS), met


@only_the_one_place
@pytest.mark.parametrize("single", SINGLES, ids=lambda single: f"{single.label}: {single.words}")
def test_a_question_asked_alone_records_what_this_machine_answered(walk, monkeypatch, single):
    """C16: where the words of a question end outside, this machine's answer is recorded, once for one path, whichever
    question is asked and though no other is; an error is an answer too ("too many links" above the top). Nothing is
    recorded where a side answered for a place inside, the bound passed in its own tree or in a pair included. A side's
    link that leads to the bound on this machine is recorded with the link"""
    stands, project, typed, asked = _call(walk.world, single)
    monkeypatch.chdir(stands)
    found, due = {}, {}
    for question, (way, _) in QUESTIONS.items():
        place, answers = _expected(walk.world, single, way) or (None, None)
        if place is None:
            continue
        for side in SIDES:
            if place == (rule.OUT,):
                due[question, side] = [None]
            elif _of_the_side(walk.world, answers[side]):
                due[question, side] = []
            elif single.label == rule.PAST_THE_BOUND_BY_A_LINK and way == FOLLOWED:
                due[question, side] = [single.words]
            else:
                continue  # where a side's link leads out: tests/test_views_conform.py holds what is recorded of it
            found[question, side] = _links_recorded(walk.views(project, typed)[1][side], asked, question)
    if due.get(("look", "index")) == [None]:
        together = [question for question, (way, _) in QUESTIONS.items() if way == FOLLOWED]
        for side, view in walk.views(project, typed)[1].items():
            due["together", side], found["together", side] = [None], _links_recorded(view, asked, *together)
    walk.recorder.taken()
    assert found == due


@only_the_one_place
@pytest.mark.parametrize("system", ["linux", "darwin"])
def test_real_is_one_answer_under_the_facts_of_each_system(walk, monkeypatch, system):
    """What a system's bounds do to a lookup decides nothing for `real`: every single row, asked of views that are
    handed the facts of either system on this one machine, has the answer written by hand. The one row that differs
    has a chain of 33 links as the NAME of its pair, which one system follows and the other does not"""
    wrong, asked_for = [], 0
    for single in SINGLES:
        expected = _expected(walk.world, single, REAL)
        if expected is None:
            continue
        stands, project, typed, asked = _call(walk.world, single)
        monkeypatch.chdir(stands)
        for side, view in walk.views(project, typed, platform=host.platform_of(system))[1].items():
            due = _brief(expected[1][side])
            if single.label == "9.14 nchain":
                due = ("real", walk.world.top + "/f") if system == "linux" else (NOT_COMPARED, "k33")
            told, asked_for = walk.answer(side, view, asked, REAL), asked_for + 1
            if told != due:
                wrong.append((single.label, side, told, due))
    walk.recorder.taken()
    assert asked_for > 150 and not wrong, _some(wrong, 60)


@only_the_one_place
@pytest.mark.parametrize("system", FACTS)
def test_the_loops_that_grow(walk, system):
    """Every question of the loops whose text grows, of views that are handed the facts of either system; and the place,
    which no fact moves. `converted` says a limit of the side, and nothing for the system's own error; nothing is
    recorded as this machine's, since the loop is the side's"""
    world, wrong, asked_for = walk.world, [], 0
    for row in rule.growing_rows(system):
        words, due = world.text(row.words), _grown(world, row)
        for question, (way, ask) in QUESTIONS.items():
            if way not in due:
                continue
            for side in SIDES:
                view = walk.views(world.top, (words,), platform=host.platform_of(system))[1][side]
                told, answer = _asked(lambda: ask(view, words)), due[way]
                error, asked_for = getattr(told, "error", told), asked_for + 1
                if question == "real":
                    said = ("real", told) if isinstance(told, str) else told
                elif answer[0] in ("file", "dir", "link"):
                    if not question.startswith("look"):
                        continue
                    said = told.error and _limit(told.error) or (
                        _KINDS[told.kind], walk.spots[side].get(told.identity, "no entry known"))
                else:
                    said = _limit(error) if isinstance(error, OSError) else told
                    if question == "converted" and answer[0] in ("too many links", "a name too long"):
                        answer = None
                if (said, view.outside) != (answer, []):
                    wrong.append((row.words, question, side, said, answer, list(view.outside)))
        for way in due:
            place = walk.place(walk.views(world.top, (words,))[0], words, way)
            if place[::2] != (_place_in_words(row.place), None):
                wrong.append((row.words, "the place", way, place, row.place))
    walk.recorder.taken()
    print(f"loops that grow, by {system}'s facts: {asked_for} questions, {len(wrong)} differ")
    assert not wrong, _some(wrong, 400)


@only_the_one_place
def test_a_loop_that_grows_before_a_place_of_every_length(walk):
    """`real` gives the place for every length and by either system's facts. The followed questions, by this system's: a
    text it refuses whole is its own answer, recorded; else the loop's end, which is the side's"""
    world, wrong = walk.world, []
    in_the_loop = ("too many steps",) if HERE == "linux" else ("a name too long",)
    for link, leads_to in LOOPS.items():
        for length in LENGTHS:
            path, tail = _of_length(world, link, length)
            for typed in ((path,), ()):  # told, and as a loader asks it
                for side in SIDES:
                    for system in FACTS:
                        view = walk.views(world.top, typed, platform=host.platform_of(system))[1][side]
                        said = walk.answer(side, view, path, REAL), list(view.outside)
                        if said != (("real", world.top + leads_to + tail), []):
                            wrong.append((link, length, bool(typed), side, "real", system, said))
                    whole = length >= WHOLE[HERE]
                    for question in ("look", "names", "content"):
                        view = walk.views(world.top, typed)[1][side]
                        told = _asked(lambda: _raised_by(QUESTIONS[question][1](view, path)))
                        said = told, [record.link for record in view.outside]
                        if said != ((("a name too long",), [None]) if whole else (in_the_loop, [])):
                            wrong.append((link, length, bool(typed), side, question, HERE, said))
    walk.recorder.taken()
    assert not wrong, _some([tuple(str(part)[:160] for part in one) for one in wrong], 80)


@only_the_one_place
def test_every_question_says_what_becomes_of_a_pair(walk):
    """R16, R18 and R19, table 9, groups 13 to 15: `names`, `content` and `converted` say what `look` says, with the
    name where a pair is not compared; `converted` gives a limit of the side, and nothing for the system's own
    error. Nothing of a pair is recorded as this machine's; the row whose PLACE leads to a loop on this machine is
    recorded with the side's link"""
    found, due = {}, {}
    for single in SINGLES:
        if not single.label.startswith(("9.13 ", "9.14 ", "9.15 ")):
            continue
        _, project, typed, asked = _call(walk.world, single)
        for question, (way, ask) in QUESTIONS.items():
            if way == NOT_FOLLOWED or _expected(walk.world, single, way) is None:
                continue
            for side, answer in _expected(walk.world, single, way)[1].items():
                if answer[0] == "dir":
                    continue  # each question says another thing of a directory, and none of them is a limit
                view = walk.views(project, typed)[1][side]
                told = _asked(lambda: ask(view, asked))
                error = getattr(told, "error", told)
                said = _limit(error) if isinstance(error, OSError) else told
                if answer[0] == "file" and question == "names":
                    answer = ("not a directory",)
                elif answer[0] in ("file", "real"):  # what is there is held by the row itself: here, that no error is
                    said, answer = isinstance(error, (OSError, tuple)), False  # a tuple: what _asked makes of one
                elif question == "converted" and answer[0] in ("too many links", "nothing"):
                    answer = None
                else:
                    answer = _brief(answer)
                links = [record.link for record in view.outside]
                out = single.label == "9.13 outloop"
                if not (out and way == REAL):
                    found[single.label, question, side] = said, links
                    due[single.label, question, side] = answer, ["xloop"] if out else []
    walk.recorder.taken()
    wrong = [(cell, found[cell], due[cell]) for cell in due if found[cell] != due[cell]]
    assert due and not wrong, _some(wrong, 100)


@only_the_one_place
def test_a_name_above_the_top_that_is_too_long_for_the_system(walk):
    """A name too long for the system ends the reading as a name that is not there does (C4): the place is outside and
    `enter` raises nothing; every question but `real` gives the system's error, and it is recorded. The oracle's tables
    know no bound of bytes, so it is said here"""
    words = walk.world.base + "/p/" + "n" * 300 + "/f"
    places, _ = walk.views(walk.world.top, (words,))
    limit = ("a name too long",)
    found = {way: walk.place(places, words, way) for way in rule.WAYS}
    due = {way: ((rule.OUT,), (), None) for way in rule.WAYS}
    for side in SIDES:
        for way in rule.WAYS:
            found[side, way] = walk.answer(side, walk.views(walk.world.top, (words,))[1][side], words, way)
            due[side, way] = ("real", words) if way == REAL else limit
        for question in QUESTIONS:
            view = walk.views(walk.world.top, (words,))[1][side]
            found[side, question, "recorded"] = _links_recorded(view, words, question)
            due[side, question, "recorded"] = [None]
    walk.recorder.taken()
    assert found == due


@only_the_one_place
@pytest.mark.parametrize("place", ["/p/f", TOP + "/f"])
def test_a_text_the_system_refuses_whole(walk, place):
    """A text as long as a path the system takes, or longer, is refused whatever it names, outside the top and
    inside: the same for every side, and recorded once for one path. One byte shorter it is read as any words are;
    and `real` answers for every length of these words, as os.path.realpath does: they are told, so their empty
    names are dropped. The length is made of separators, so no name is long, and this system itself says which texts
    it refuses"""
    world, limit = walk.world, os.pathconf("/", "PC_PATH_MAX")
    lead, name = world.base + place[:-len("/f")], "f"
    found, due, refused = {}, {}, []
    followed = [question for question, (way, _) in QUESTIONS.items() if way == FOLLOWED]
    for length in (limit - 1, limit, limit + 1, 3 * limit):
        words = lead + "/" * (length - len(os.fsencode(lead)) - len(name)) + name
        assert len(os.fsencode(words)) == length
        try:
            os.lstat(words)
            refused.append(False)
        except OSError as error:
            assert error.errno == errno.ENAMETOOLONG
            refused.append(True)
        for side in SIDES:
            def view():
                return walk.views(world.top, (words,))[1][side]
            for way in rule.WAYS:
                found[length, side, way] = walk.answer(side, view(), words, way)
                due[length, side, way] = (("real", world.base + place) if way == REAL else
                                          ("a name too long",) if refused[-1] else ("file", world.base + place))
            for asked in (*((question,) for question in QUESTIONS), tuple(followed)):
                found[length, side, asked] = _links_recorded(view(), words, *asked)
                told_here = place == "/p/f" or (refused[-1] and asked != ("real",))
                due[length, side, asked] = [None] if told_here else []
    walk.recorder.taken()
    assert refused == [False, True, True, True]
    assert found == due


@only_the_one_place
def test_the_product_answers_real_with_the_top_as_it_was_typed(walk):
    """C14, against the spellings written by hand; where the volume does not fold letter case, the rows without REPO"""
    world = walk.world
    for asked, expected in rule.SPELT_AS_TYPED.items():
        if walk.built.folds or "REPO" not in asked:
            words = world.text(asked)
            for side, view in walk.views(world.top, (words,))[1].items():
                assert walk.answer(side, view, words, REAL) == ("real", world.text(expected)), (asked, side)
    walk.recorder.taken()


def test_what_is_printed_and_not_asserted(walk, monkeypatch):
    """Table 9, group 3: names after a loop, and a loop that passes between this machine and a side. Seen on
    2026-12-25: for `/p/swing` (a link above the top to a side's link that leads back to it) the oracle's `real` stands
    at `/p/swing`, the link that is read again, and the product's at the side's `swung`, one link further round"""
    monkeypatch.chdir(walk.world.base)
    for words in map(walk.world.text, rule.PRINTED):
        _, views = walk.views(walk.world.top, (words,))
        _, answers, _ = _by_the_rule(walk.world, "/", walk.world.top, (words,), words, REAL)
        told = {side: walk.answer(side, view, words, REAL) for side, view in views.items()}
        print(f"NOT ASSERTED | {words} | real | the oracle: {answers} | the product: {told} | this system: "
              f"{os.path.realpath(words)}")
    walk.recorder.taken()


def _main_table(walk, road):
    """(the cells of table 1 for the road, {the row's values: {way: (place, answers)}} as the product gave them)"""
    cells, found = Cells(walk, ROW), {}
    for row in rule.walked(rule.main_rows, road):
        words = walk.world.text(row.words)
        found[row[1:5]] = cells.compare(_values(row), walk.world.top, (words,), words, rule.WAYS)
    return cells, found


def _without_the_pair(cells, road, found, values):
    """The product's answers for a row's words with the person's pair taken out, and a closing separator in its place
    where it was the end. Two of the 13 pairs, `d/n0/..` and `d/xl/..`, leave `d`: it stays in the words, or the climb's
    first `..` cancels it, which is a person's pair again. `d` before an end is no row of the table: it is asked here"""
    pair, climb, end, closing = values
    kept = pair.startswith("d/")
    if kept and climb:
        kept, climb = False, climb[3:]
    closing = closing or ("" if climb or end else "/")
    if kept:
        end = "d/" + end if end else "d"
    key = ("", climb, end, closing)
    if key not in found:
        row = rule._row(road, *key)
        words = cells.walk.world.text(row.words)
        found[key] = cells.compare(_values(row), cells.walk.world.top, (words,), words, rule.WAYS)
    return found[key]


def _properties(cells, road, found):
    """Three of the designer's sentences, held on the product's own answers with no oracle (10.3, point 4; the fourth is
    the recorder's)"""
    walk = cells.walk
    top = walk.world.top
    for (pair, climb, end, closing), told in list(found.items()):
        values, words = (road.name, pair, climb, end, closing), f"{pair} {climb} {end} {closing}"
        for way, (place, answers) in told.items():
            # (a) a cancelled name moves no answer: the pair taken out, a closing separator in its place at the end. The
            # recorder holds that it is not looked up on this machine; a look into the SIDE that is made and dropped is
            # seen by neither
            if pair and road.name in rule.INSIDE:
                without = _without_the_pair(cells, road, found, (pair, climb, end, closing))[way]
                if (place, answers) != without:
                    cells.fail(values, words, way, "(a) with a person's pair taken out", (place, answers), without)
            # (b) the same for every set
            if place == (rule.OUT,) and (answers["index"] != answers["revision"] or NOT_COMPARED in answers["index"]):
                cells.fail(values, words, way, "(b) outside, the same for every set", answers, "one answer")
            # (d) (N) reaches no more than it says
            wrote = set(rule.plain(road.words) + rule.plain(end)) & rule.WRITERS
            for side, answer in answers.items():
                if answer[0] == NOT_COMPARED and (
                        not wrote or walk.world.full[side].get(top + "/" + answer[1]) == ("dir",)):
                    cells.fail(values, words, way, "(d) not compared: no link wrote the name, or the side holds it",
                               answer, "an answer")


def _behind_a_link(cells, road, found):
    """(a) where the pair's name is a link's: the answer with the pair taken out, or the limit; never a third"""
    walk = cells.walk
    for end in rule.ENDS:
        for closing in rule.CLOSINGS:
            if ("", "..", end, closing) not in found:
                continue  # a repetition the walk leaves out
            words = walk.world.top + ("/" + end if end else "") + (closing or ("" if end else "/"))
            _, views = walk.views(walk.world.top, (words,))
            for way, (_, answers) in found["", "..", end, closing].items():
                for side, answer in answers.items():
                    without = walk.answer(side, views[side], words, way)
                    if answer != without and answer[0] != NOT_COMPARED:
                        cells.fail((road.name, "", "..", end, closing), words, way,
                                   f"(a) {side}, a link's name taken out", answer, without)
    walk.recorder.taken()


def test_table_1_the_main_product(walk, road):
    if road is None:
        return
    cells, found = _main_table(walk, road)
    if THE_ONE_PLACE:
        _properties(cells, road, found)
        if road.name in rule.BELOW:
            _behind_a_link(cells, road, found)
    cells.done()


def test_table_2_the_64_holders(walk, road):
    if road is None:
        return
    cells = Cells(walk, ROW)
    rows = rule.walked(rule.holder_rows, road)
    if not rows:
        return  # "from the top": every text is one of the road /p/repo
    for row in rows:
        words = walk.world.text(row.words)
        cells.compare(_values(row), walk.world.top, (words,), words, rule.WAYS)
    cells.done()


@pytest.mark.parametrize("stand", rule.STANDS, ids=lambda stand: stand.name)
def test_table_3_the_process_stands_in_a_name_the_sides_hold_otherwise(walk, monkeypatch, stand):
    monkeypatch.chdir(walk.world.text(stand.stands))
    cells = Cells(walk, ROW)
    for row in rule.walked(rule.stand_rows, stand):
        cells.compare(_values(row), walk.world.top, (row.words,), row.words, rule.WAYS)
    cells.done()


@pytest.fixture(scope="module")
def bases(walk):
    """{road: its rows} of the bases of tables 4, 5 and 8, each absolute text once over all the roads"""
    found = {road.name: [] for road in rule.ROADS}
    for row in rule.bases(rule.roads(walk.built.folds)):
        found[row.road].append(row)
    return found


def test_table_4_the_loaders_names_after_the_persons_words(walk, bases, road):
    if road is None or not bases[road.name]:
        return
    cells = Cells(walk, (*ROW, "loader"))
    for row in bases[road.name]:
        words = walk.world.text(row.words)
        for loader in rule.LOADERS:
            cells.compare((*_values(row), loader), walk.world.top, (words,), words + "/" + loader, (FOLLOWED,))
    cells.done()


def test_table_5_the_same_text_not_told(walk, bases, road):
    if road is None or not bases[road.name]:
        return
    cells = Cells(walk, ROW)
    for row in bases[road.name]:
        cells.compare(_values(row), walk.world.top, (), walk.world.text(row.words), (FOLLOWED, REAL))
    cells.done()


def test_table_6_told_and_asked_otherwise(walk, road):
    """Told with `./` before the words and `//` between them; asked the same, and as pathlib writes it"""
    if road is None:
        return
    cells = Cells(walk, (*ROW, "asked as"))
    for row in rule.walked(rule.spelt_rows, road, False):  # told in another spelling: no text of another road
        typed = rule.spelt_otherwise(walk.world.text(row.words))
        cells.compare((*_values(row), "told"), walk.world.top, (typed,), typed, rule.WAYS)
        tidied = str(pathlib.PurePosixPath(typed))
        cells.compare((*_values(row), "pathlib"), walk.world.top, (typed,), tidied, rule.WAYS)
    cells.done()


def test_table_7_the_directory_of_a_typed_file(walk, road):
    if road is None:
        return
    cells = Cells(walk, ROW)
    for row in rule.walked(rule.typed_file_rows, road):
        words = walk.world.text(row.words)
        cells.compare(_values(row), walk.world.top, (words + "/named.yaml",), words, rule.WAYS)
    cells.done()


def _asked(question):
    """The answer of a question that raises its error or gives a value"""
    try:
        return question()
    except OSError as error:
        return _limit(error)


@only_the_one_place
def test_table_8_the_other_questions(walk, bases, road):
    """names, content (the last link followed, and not) and converted: what they say follows from what is there"""
    if road is None or not bases[road.name]:
        return
    cells, world = Cells(walk, ROW), walk.world
    for row in bases[road.name]:
        words = world.text(row.words)
        _, views = walk.views(world.top, (words,))
        answers = {way: dict(zip(SIDES, _of_the_row(world, row, way)[1])) for way in (FOLLOWED, NOT_FOLLOWED)}
        for side, view in views.items():
            listed, limit = view.names(words, EVERY_NAME), view.converted(words)
            names = tuple(sorted(set(listed.names) - {".git"}))
            found = {"names": names if listed.error is None else _limit(listed.error),
                     "content": _asked(lambda: view.content(words, None, False, None, None)),
                     "content, not followed": _asked(lambda: view.content(words, None, True, None, None)),
                     "converted": None if limit is None else _limit(limit)}
            expected = _of_what_is_there(walk, side, answers[FOLLOWED][side], answers[NOT_FOLLOWED][side])
            for question, answer in found.items():
                cells.asked += 1
                if answer != expected[question]:
                    cells.fail(_values(row), words, question, side, answer, expected[question])
        cells.watch(_values(row), words)
    cells.done()


def _of_what_is_there(walk, side, followed, unfollowed):
    """What the other questions answer where these two looks answer so, by the calls of the system each stands for
    (os.scandir; os.open and os.read, with O_NOFOLLOW)"""
    def content(told):
        return walk.world.bytes_of(side, told[1]) if told[0] == "file" else {
            "dir": ("a directory",), "link": ("too many links",)}.get(told[0], _brief(told))
    return {"names": walk.names[side][followed[1]] if followed[0] == "dir" else
            ("not a directory",) if followed[0] == "file" else _brief(followed),
            "content": content(followed), "content, not followed": content(unfollowed),
            "converted": followed if followed[0] == NOT_COMPARED else None}


@only_the_one_place
def test_the_top_is_the_root(monkeypatch):
    """Table 9, group 1: `enter` alone, the top an input. The reader is at the top before it reads a name, so nothing
    of this machine is looked at"""
    def looked(*args, **named):
        raise AssertionError(f"this machine was looked at: {args} {named}")
    monkeypatch.setattr(host, "_entry", looked)
    for asked, names in rule.THE_TOP_IS_THE_ROOT.items():
        places = host.places_from("/", "/", (asked,))
        for way in (host.FOLLOWED, host.NOT_FOLLOWED, host.REAL):
            entered = host.enter(places, asked, way, host.Links(host.PLATFORM))
            assert (entered.where, tuple(rule.plain(entered.path)), tuple(entered.pairs)) == (host.INSIDE, names, ()), (
                asked, way)


# ------------------------------------------------------------- the two scenarios (A:105), their answers in words

THIS_MACHINES = b"this machine's\n"


@pytest.fixture
def layout(tmp_path, monkeypatch):
    """layout(main, index, working): a repository whose revision and index hold these trees and whose working tree
    holds these files beside other bytes; it gives a function that opens the views of one call"""
    repo = os.fspath(repo_maker(pathlib.Path(os.path.realpath(tmp_path)), monkeypatch)({}, commit=False))
    with contextlib.ExitStack() as opened:
        def make(main, index, directories=()):
            _git(repo, "read-tree", "--empty")
            _stage(repo, main)
            _git(repo, "commit", "-qm", "main")
            revision = _git(repo, "rev-parse", "HEAD").stdout.decode().strip()
            _git(repo, "read-tree", "--empty")
            _stage(repo, index)
            for directory in directories:
                rules = pathlib.Path(repo, directory, ".headrace", "rules.yaml")
                rules.parent.mkdir(parents=True, exist_ok=True)
                rules.write_bytes(b"the working tree's\n")
            objects = Objects(repo)
            opened.callback(objects.close)

            def views(project, *typed, **more):
                places = cli_side_view.places(project, *typed)
                return {"main": SideView(objects, places, "main", Disk(), revision=revision, **more),
                        "index": SideView(objects, places, "the index", Disk(), index=index_entries(repo), **more)}
            return views
        yield repo, make


def _machine_file(repo, name, data=THIS_MACHINES):
    path = pathlib.Path(os.path.dirname(repo), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _content(view, path):
    return _asked(lambda: view.content(path, None, False, None, None))


def _looked(view, path, follow=True):
    told = view.look(path, follow)
    return _limit(told.error) if told.error is not None else (_KINDS[told.kind],)


def _is_this_machines_file(views, path):
    for name, view in views.items():
        assert _content(view, path) == THIS_MACHINES, name
        assert _looked(view, path) == _looked(view, path, False) == ("file",), name
        assert view.outside, f"{name}: an answer of this machine is not recorded"


def _is_not_compared(view, path, name):
    """Said in every question, with the name, and never as "nothing there"; and this machine answered none"""
    limit = (NOT_COMPARED, name)
    assert _looked(view, path) == _content(view, path) == limit
    assert _asked(lambda: view.real(path)) == limit
    assert _limit(view.converted(path)) == limit
    assert view.outside == []


@only_the_one_place
@pytest.mark.parametrize("bound", ["tree objects of a side", "trees a side reads"])
def test_a_bound_on_gits_trees_ends_real_at_the_place(layout, monkeypatch, bound):
    """R19: `out -> big/l/../../sub/f`, where main cannot read the tree of `big`: 16,000 long names beside `l`, or a
    view whose bytes of trees are used up. The limit for every question, never `<top>/sub/f`, for which the same
    view answers. The index reads no tree and answers as a checkout does"""
    repo, make = layout
    tree = {name: To(entry[1]) if entry[0] == "link" else name.encode()
            for name, entry in rule.PAST_A_TREE.items() if entry[0] != "dir"}
    if bound == "tree objects of a side":
        tree.update({f"big/{number:05d}{'n' * 250}": b"" for number in range(16000)})
    opens = make(tree, tree)
    if bound == "trees a side reads":
        top_alone = int(_git(repo, "cat-file", "-s", "HEAD^{tree}").stdout)
        monkeypatch.setitem(budgets._NAMED, bound, budgets._NAMED[bound]._replace(limit=top_alone))
    found, due = {}, {}
    for asked, answers in rule.PAST_A_TREE_ASKED.items():
        path = os.path.join(repo, asked)
        for system in ("linux", "darwin"):  # one answer of `real` under the facts of either
            told = opens(repo, platform=host.platform_of(system))["main"]
            found[asked, system], due[asked, system] = _asked(lambda: told.real(path)), ("past a bound", bound)
        for question, (way, ask) in QUESTIONS.items():
            views = opens(repo)
            told = _asked(lambda: ask(views["index"], path))
            if question == "real":
                found[asked, "the index"], due[asked, "the index"] = told, repo + answers[1][1][len(TOP):]
            if way == NOT_FOLLOWED and asked == "out":
                continue  # the link itself, which main tells
            limit = _asked(lambda: _raised_by(ask(views["main"], path)))
            found[asked, question], due[asked, question] = limit, ("past a bound", bound)
    # what the system says of the same entries: the index's answers, and never the name that would have stood
    for name, entry in rule.PAST_A_TREE.items():
        where = pathlib.Path(repo, name)
        if entry[0] == "dir":
            where.mkdir(exist_ok=True)
        elif entry[0] == "link":
            where.symlink_to(entry[1])
        else:
            where.write_bytes(b"")
    for asked, answers in rule.PAST_A_TREE_ASKED.items():
        assert os.path.realpath(os.path.join(repo, asked)) == repo + answers[1][1][len(TOP):]
    assert found == due


# ------------------------------------------------------------------------- long places: made by the system, at run time

# Every link of a group lies at a path of so many bytes: two under each system's bound of a path, one under, at it, one
# over. `names`: the bounds of one name and of a link's text
# `wide`: names whose bytes, letters and UTF-16 units differ. `away <bytes>`: the same links, not the side's but this
# machine's, which a link of the side leads to; and asked for themselves, by words that end outside
GROUPS = ["names", "wide", *(bound + more for bound in (1024, 4096) for more in (-2, -1, 0, 1))]
AWAY = [f"away {bound + more}" for bound in (1024, 4096) for more in (-2, -1, 0, 1)]
# The rows written by hand: {name: (whose entries they are, the system by whose bound they are long)}. This machine's
# are asked by its own facts alone
CLIMBED = {"climbed over, this machine's": ("machine", HERE),
           **{f"climbed over, the side's, {system}": ("side", system) for system in FACTS}}
TOO_FAR = (rule.TOO_FAR,)
BARRED = "a directory nobody may search"
BARRED_FAR = "a directory nobody may search, far away"
UNREADABLE = "a link that may not be read"


def _by_the_facts_of(patch, system):
    for name, value in zip(("MAX", "JOINED", "WHOLE", "NAME_IN"), FACTS[system]):
        patch.setattr(rule, name, value)


class LongPlaces:
    """One group: a repository whose index and revision hold its entries and whose working tree is empty, until the
    entries are laid on this disk. The answers are told as (what, which): a file by its bytes, which are its path
    from the top; a directory by its names; a link by its text"""

    def __init__(self, tmp, patch, group):
        within = os.environ.get("K1B_LONG_PLACES") or os.fspath(tmp)
        self.base = os.path.join(os.path.realpath(within), "long-" + re.sub(r"\W+", "-", str(group)))
        os.makedirs(self.base)
        made = repo_maker(pathlib.Path(self.base), patch)({}, commit=False)
        self.repo, self.group = os.fspath(made), group
        self.away, self.beside = self.base + "/away", {}
        if group == "names":
            self.tree, self.there = rule.long_names(), ""
            words, pairs = rule.NAMES_WORDS, rule.NAMES_PAIRS
        elif group == "wide":
            self.tree, self.there = rule.wide_names(), ""
            words, pairs = rule.WIDE_WORDS, rule.WIDE_PAIRS
        elif group in CLIMBED:
            whose, system = CLIMBED[group]
            top, lead = (self.away, "out/") if whose == "machine" else (self.repo, "")
            entries, at, short = rule.climbed_over(top, WHOLE[system])
            self.there, self.long_directory = lead + short, top + "/" + at
            self.tree = {"f": ("file",), "mod": ("submodule",), **rule.climbing_links(self.there)}
            if whose == "machine":
                self.beside = entries
                self.tree["out"] = ("link", "../away")
            else:
                self.tree.update(entries)
            words, pairs = (), [one for one, how in rule.CLIMBED_ROWS if how is True]
        elif group == BARRED:
            self.tree, self.beside, self.there = rule.THROUGH_CLOSED, rule.BESIDE_CLOSED, ""
            words, pairs = (), [one for one, how in rule.CLOSED_ROWS if how is True]
        elif group == UNREADABLE:
            self.tree, self.beside, self.there = rule.THROUGH_UNREADABLE, rule.BESIDE_UNREADABLE, ""
            words, pairs = (), [one for one, how in rule.UNREADABLE_ROWS if how is True]
        elif group == BARRED_FAR:
            self.beside, at, short = rule.closed_far_away(self.away, WHOLE[HERE])
            self.there, self.long_directory = "out/" + short, self.away + "/" + at
            self.tree = {"out": ("link", "../away"), "f": ("file",), **{
                name: ("link", self.there + text) for name, text in rule.THROUGH_CLOSED_FAR_AWAY.items()}}
            words, pairs = (), [self.led(one) for one, how in rule.CLOSED_FAR_ROWS if how is True]
        else:
            words, pairs = rule.LONG_WORDS, rule.LONG_PAIRS
            place = int(str(group).split()[-1])
            if group in AWAY:
                self.beside, there = rule.long_place(self.away, place)
                self.tree, self.there = {"out": ("link", "../away"), "f": ("file",)}, "out/" + there
            else:
                self.tree, self.there = rule.long_place(self.repo, place)
            top, tree = (self.away, self.beside) if self.beside else (self.repo, self.tree)
            lie = {name for name in tree if len(name.rsplit("/", 1)[-1]) == 1 and tree[name][0] == "link"
                   and name.rsplit("/", 1)[-1] != "j"}
            assert len(lie) == 15 and {len(os.fsencode(top + "/" + name)) for name in lie} == {place}
        self.machine, self.side = rule.long_world(self.repo, self.tree, self.away if self.beside else None, self.beside)
        if self.beside:
            os.mkdir(self.away)
            assert not self.lay_inside(self.away, self.beside)
        self.closed = [self.away + "/closed"] if group == BARRED else [
            self.long_directory + name for name in rule.CLOSED_FAR_AWAY] if group == BARRED_FAR else []
        _barred((self.machine, self.side), self.closed)
        for closed in self.closed:
            os.chmod(closed, 0)
        if group == UNREADABLE:
            os.symlink(os.path.basename(self.repo), self.base + "/al")
            for link in (self.away + "/l", self.base + "/al"):
                self.machine[link] = self.side[link] = rule.UNREADABLE
                os.chmod(link, 0, follow_symlinks=False)
        self.rows = [(self.repo + "/" + self.there + one, ()) for one in words]
        if group in AWAY:  # words that end outside by themselves (R20, 4)
            self.rows += [(self.away + "/" + self.there.removeprefix("out/") + one, ()) for one in words]
        for number, one in enumerate(pairs):
            above = os.path.join(self.base, f"above{number}")
            lead = "" if group in CLIMBED or group == BARRED_FAR else self.there
            os.symlink(f"{os.path.basename(self.repo)}/{lead}{one}", above)
            self.machine[above] = self.side[above] = ("link", os.readlink(above))
            self.rows.append((above, (above,)))
        _stage(self.repo, {name: To(entry[1]) if entry[0] == "link" else SUBMODULE if entry[0] == "submodule"
                           else name.encode() for name, entry in self.tree.items()})
        tree = _git(self.repo, "write-tree").stdout.decode().strip()
        self.revision = _git(self.repo, "commit-tree", "-m", "long", tree).stdout.decode().strip()

    def led(self, words):
        """The words of a row of rule.CLOSED_FAR_ROWS from the top: as they are behind a link of the side, else from the
        directory the rows speak of"""
        return words if words.split("/")[0] in rule.THROUGH_CLOSED_FAR_AWAY else self.there + words

    def lay(self):
        """The entries on this disk, by git's own checkout where this system takes their paths from the top, else each
        made from inside its directory; which it was. A link this system does not make is left out, and named"""
        by_git = max(len(os.fsencode(name)) for name in self.tree) < WHOLE[HERE] and self.group not in (
            "names", "wide")
        if by_git:
            _git(self.repo, "checkout-index", "--all")
            return "git's checkout", []
        return "made from inside", self.lay_inside(self.repo, self.tree)

    def lay_inside(self, top, tree):
        """The entries, each made from inside its directory, whatever the length of its place; those the system
        refuses"""
        refused = []
        for name, entry in tree.items():
            *directories, last = name.split("/")
            at = os.open(top, os.O_RDONLY)
            try:
                for one in directories:
                    with contextlib.suppress(FileExistsError):
                        os.mkdir(one, dir_fd=at)
                    inside = os.open(one, os.O_RDONLY, dir_fd=at)
                    os.close(at)
                    at = inside
                if entry[0] == "link":
                    os.symlink(entry[1], last, dir_fd=at)
                elif entry[0] == "submodule":
                    os.mkdir(last, dir_fd=at)
                else:
                    made = os.open(last, os.O_WRONLY | os.O_CREAT, 0o644, dir_fd=at)
                    os.write(made, name.encode())
                    os.close(made)
            except OSError as error:
                refused.append((name[:20], len(name), len(entry[-1]), errno.errorcode[error.errno]))
            finally:
                os.close(at)
        return refused

    def told_path(self, path):
        """A path from the top, or from the directory beside it"""
        for top, lead in ((self.repo, ""), (self.away, "away/")):
            if path == top or path.startswith(top + "/"):
                return lead + path[len(top) + 1:]
        return path

    def words_of(self, path, typed):
        """The words of a row, as a message says them: the way to the long place is `J/`"""
        words = os.readlink(path) if typed else path[len(self.base) + 1:]
        return words.replace(self.there, "J/") if self.there else words

    def remove(self):
        for closed in self.closed:
            os.chmod(closed, 0o700)
        shutil.rmtree(self.base)  # by descriptors, from the inside out: no path of it is too long for that

    def by_the_rule(self, path, typed, way):
        place, answers, lookup = rule.oracle(self.machine, [self.side], [self.repo, *typed], path, way, self.repo)
        what, *where = _brief(answers[0])
        if what in ("file", "real"):
            told = self.told_path(where[0])
            return (what, told.removeprefix("away/") if what == "file" else told), place, lookup
        if what == "dir":
            lead = where[0] + "/"
            return ("dir", tuple(sorted(one[len(lead):] for one in self.side if one.startswith(lead)
                                        and "/" not in one[len(lead):] and not rule.too_long(one[len(lead):])))
                    ), place, lookup
        return ("link", self.side[where[0]][1]) if what == "link" else (what, *where), place, lookup

    def on_disk(self, path, way):
        """What this system says of a path, by the calls a checkout is read with"""
        try:
            if way == REAL:
                return "real", self.told_path(os.path.realpath(path))
            status = os.stat(path) if way == FOLLOWED else os.lstat(path)
            if stat.S_ISLNK(status.st_mode):
                return "link", os.readlink(path)
            if stat.S_ISDIR(status.st_mode):
                return "dir", tuple(sorted(name for name in os.listdir(path) if name != ".git"))
            with open(path, "rb") as held:
                return "file", held.read().decode()
        except OSError as error:
            return (_ERRORS.get(error.errno, error.errno),)

    def arrives(self, path):
        """The directory one lookup of a path comes to on this system, whatever the length of the whole: each name is
        opened from inside the one before it, and a link's text read there and put before what is left; no more links
        than the system follows in one lookup. A descriptor; an OSError where there is no such directory"""
        at, left, links = os.open(self.base, os.O_RDONLY | os.O_DIRECTORY), rule.plain(path[len(self.base):]), 0
        try:
            while left:
                name, left = left[0], left[1:]
                try:
                    text = os.readlink(name, dir_fd=at)
                except OSError as error:
                    if error.errno != errno.EINVAL:
                        raise
                    inside = os.open(name, os.O_RDONLY | os.O_DIRECTORY, dir_fd=at)
                    os.close(at)
                    at = inside
                    continue
                links += 1
                if links > FACTS[HERE][0]:
                    raise OSError(errno.ELOOP, "more links than one lookup follows")
                assert not text.startswith("/"), "no text of these entries is absolute"
                left = rule.plain(text) + left
        except OSError:
            os.close(at)
            raise
        return at

    def outside(self, path):
        return not (path + "/").startswith(self.repo + "/")

    def comes_too_far(self, path, follow=True):
        """Whether one lookup of a path comes, outside the top, to a place whose whole text this system does not take as
        a path, or ends at one that is so long with what is left to read: where nothing is there, or a file with names
        after it. It is asked of the disk, name by name from inside each directory, and not of the rule. Where the
        system ends the lookup before that (its bound of links, a text joined past its bound, one name too long) it
        does not"""
        links, joined, whole, _ = FACTS[HERE]
        at, here = os.open(self.base, os.O_RDONLY | os.O_DIRECTORY), self.base
        left = path[len(self.base):].split("/")
        try:
            while left:
                name, left = left[0], left[1:]
                if name in ("", "."):
                    continue
                kind, spot = stat.S_IFDIR, os.path.dirname(here)
                if name != "..":
                    spot = here + "/" + name
                    try:
                        kind = stat.S_IFMT(os.lstat(name, dir_fd=at).st_mode)
                    except FileNotFoundError:
                        kind = None
                    except OSError as error:
                        assert error.errno == errno.ENAMETOOLONG, error
                        return False
                    rest = left if kind in (None, stat.S_IFREG) else []
                    if self.outside(spot) and len(os.fsencode("/".join([spot, *rest]))) >= whole:
                        return True
                if kind == stat.S_IFLNK and (left or follow):
                    text, links = os.readlink(name, dir_fd=at), links - 1
                    rest = "/".join(["", *left]).lstrip("/")  # the separators right after a link are not joined
                    if links < 0 or joined and len(os.fsencode(text + ("/" + rest if rest else ""))) >= joined:
                        return False
                    assert not text.startswith("/"), "no text of these entries is absolute"
                    left = text.split("/") + left
                elif kind == stat.S_IFDIR:
                    try:
                        inside = os.open(name, os.O_RDONLY | os.O_DIRECTORY, dir_fd=at)
                    except PermissionError:  # the lookup ends here, unless nothing but separators is left
                        text = "/".join([spot, *left])
                        return any(left) and self.outside(spot) and len(os.fsencode(text)) >= whole
                    os.close(at)
                    at, here = inside, spot
                else:
                    return False
            return False
        finally:
            os.close(at)

    def pair_comes_too_far(self, words, gone, way):
        """R20 (2) by the disk: the directory K of a pair (its words), or the name of the pair read from there"""
        if way != REAL:
            if self.comes_too_far(words):
                return True
            return os.path.isdir(words) and self.comes_too_far(f"{words}/{gone}/..")
        led = os.path.realpath(words)
        if self.comes_too_far(led):  # the lookup says it, which stops before a long name where a loop is met first
            return True
        try:
            os.close(self.arrives(led))
        except OSError:
            return False
        return self.comes_too_far(f"{led}/{gone}/..")

    def pairs_on_disk(self, lookup, way, limit):
        """C18 by the system: the first pair whose name does not lead back to the directory before it; None where every
        pair agrees or its directory is none. Followed, both are read from the words. For `real` the directory is the
        one os.path.realpath comes to, and the name is read from inside it. With `limit`, the limit of R20 where a pair
        comes to such a place"""
        for stem, gone in lookup.pairs:
            words = "/".join([self.repo, *(one.text for one in stem)]) + "/"
            if limit and self.pair_comes_too_far(words[:-1], gone.text, way):
                return TOO_FAR
            try:
                if way == REAL:
                    at = self.arrives(os.path.realpath(words))
                    try:
                        agree = os.path.samestat(os.fstat(at), os.stat(gone.text + "/..", dir_fd=at))
                    except OSError:
                        agree = False
                    finally:
                        os.close(at)
                else:
                    here = os.stat(words)
                    try:
                        agree = os.path.samestat(here, os.stat(words + gone.text + "/.."))
                    except OSError:
                        agree = False
            except OSError:
                continue
            if not agree:
                return NOT_COMPARED, rule.named(stem, gone)
        return None

    def by_the_system(self, path, typed, way, limit=False):
        """What the rule makes of this system's answers alone: a pair first, then the place the words leave. With
        `limit`, the limit of R20 where the disk says that the question comes to such a place"""
        _, place, lookup = self.by_the_rule(path, typed, way)
        differs = self.pairs_on_disk(lookup, way, limit) if place[0] == "in" else None
        if differs:
            return differs
        words = "/".join([self.repo, *place[1]]) + ("/" if place[2] else "") if (
            typed and place[0] == "in") else path
        if limit and way != REAL and self.comes_too_far(words, way == FOLLOWED):
            return TOO_FAR
        return self.on_disk(words, way)


def _some_text(value):
    """A value with its long runs of one letter told by their number"""
    return re.sub("(w|n|a|M|N|L|G|\u65e5|\u00e9|e\u0301|\U0001f600)\\1{20,}",
                  lambda run: f"<{len(run.group()) // len(run.group(1))} {ascii(run.group(1))}>", str(value))


@pytest.mark.parametrize("group", [*GROUPS, *AWAY], ids=str)
def test_the_system_judges_the_long_places(tmp_path, monkeypatch, group):
    """The oracle against this system, the entries laid on this disk: os.stat, os.lstat, os.listdir and
    os.path.realpath of every row. No system has our bound of steps, so the oracle is asked without it. Left out, and
    printed, is what the side does not tell and a system does: a link's text of 1,024 bytes. Where the rule says that a
    place of this machine is too long to be asked for (R20), a system answers all the same: those cells are counted and
    printed with its answer, and they are the cells of which the disk says that they come to such a place, no more and
    no fewer"""
    monkeypatch.setattr(rule, "STEPS", 10 ** 9)
    places, wrong, met = LongPlaces(tmp_path, monkeypatch, group), [], collections.Counter()
    too_far = {}
    try:
        how, refused = places.lay()
        print(_some_text(f"long places | {group} | {how}; not made here: {refused}; {len(places.rows)} rows"))
        for path, typed in places.rows:
            for way in rule.WAYS if not typed else (FOLLOWED, REAL):
                answer, _, _ = places.by_the_rule(path, typed, way)
                said = places.by_the_system(path, typed, way)
                met[way, answer[0]] += 1
                if "t1024" in (path if not typed else os.readlink(path)):
                    print(_some_text(f"not judged | {path[len(places.base):]} | {way} | the rule {answer} | the system "
                                     f"{said}"))
                    continue
                due = places.by_the_system(path, typed, way, limit=True)
                if answer == due == TOO_FAR:
                    too_far.setdefault((way, said), []).append(places.words_of(path, typed))
                elif answer != due:
                    said = due, said
                    wrong.append(_some_text((path[len(places.base):], typed and os.readlink(path), way, answer, said)))
        print(f"long places | {group} | {dict(met)}")
        print(f"long places | {group} | {HERE} | the limit of R20 in {sum(map(len, too_far.values()))} cells")
        for (way, said), words in too_far.items():
            print(_some_text(f"the limit of R20 | {group} | {way} | the system {said} | {len(words)}: {words}"))
        assert not too_far or group in AWAY
    finally:
        places.remove()
    assert not wrong, _some(wrong, 80)


def _too_far(told):
    """An answer of the product, the limit of R20 told as the rule tells it: by the name the product gives its kind
    (cli_side_view.NOT_BY_ITS_PATH), written down here, and a sentence that is none of the three R20 (1) forbids"""
    if told[:2] == ("another limit", "a path longer than the system takes") and not re.search(
            "file name too long|read two ways|leads to no directory", str(told[2]), re.IGNORECASE):
        return TOO_FAR
    return told


def _not_entered(told):
    """An answer of the product, the limit at a directory of this machine nobody may search told as the rule tells it:
    by the name the product gives its kind (cli_side_view.NOT_ENTERED), written down here"""
    return ("untold",) if told[:2] == ("another limit", "a directory that may not be entered") else told


def _the_product(places, view, path, way):
    """An answer of the product in the form the answers of LongPlaces have, but that no question gives a link's text"""
    if way == REAL:
        try:
            return "real", places.told_path(view.real(path))
        except OSError as error:
            return _limit(error)
    looked = view.look(path, way == FOLLOWED)
    if looked.error is not None:
        return _limit(looked.error)
    if looked.kind == DIRECTORY:
        return "dir", tuple(sorted(set(view.names(path, EVERY_NAME).names) - {".git"}))
    if looked.kind == LINK:
        return ("link",)
    return "file", view.content(path, None, way == NOT_FOLLOWED, None, None).decode()


def _of_the_long_places(places, monkeypatch, systems):
    """(the questions asked; those whose answer is another; those the rule does not hold) of the product: against the
    oracle by the facts of these systems, and against this system's own answers by its own. The working tree is empty
    while the product is asked. Past our own bound of steps, and at the limit of R20, no system answers. Where the rule
    holds nothing, the product may give this system's answer or say that bound, and no other"""
    wrong, not_held, asked_for, here = {}, collections.Counter(), 0, {}
    objects, entries = Objects(places.repo), index_entries(places.repo)
    steps = ("too many steps",)

    def without_text(answer):
        return ("link",) if answer[0] == "link" else answer

    def tell(which, side, path, typed, way, said, due):
        words = _some_text(places.words_of(path, typed))
        wrong.setdefault(_some_text((words, way, said, due)), []).append(f"{which}: {side}")
    try:
        for system in systems:
            with monkeypatch.context() as facts:
                _by_the_facts_of(facts, system)
                for path, typed in places.rows:
                    found = cli_side_view.places(places.repo, *typed)
                    for side, more in (("index", {"index": entries}), ("revision", {"revision": places.revision})):
                        for way in rule.WAYS if not typed else (FOLLOWED, REAL):
                            view = SideView(objects, found, side, Disk(), platform=host.platform_of(system), **more)
                            said = _the_product(places, view, path, way)
                            due = without_text(places.by_the_rule(path, typed, way)[0])
                            if due == TOO_FAR:
                                said = _too_far(said)
                            asked_for += 1
                            if due[0] == "not held":
                                not_held[system, os.readlink(path)[-10:], said[0]] += 1
                            elif said != due:
                                tell(system, side, path, typed, way, said, due)
                            elif not places.beside and view.outside:
                                tell(system, side, path, typed, way, list(view.outside), "nothing recorded")
                            if system == HERE:
                                here[path, typed, side, way] = said, due
        how, _ = places.lay()
        for (path, typed, side, way), (said, due) in here.items():
            if due in (steps, TOO_FAR) or "t1024" in (path if not typed else os.readlink(path)):
                continue
            answer = without_text(places.by_the_system(path, typed, way))
            if said != answer and not (due[0] == "not held" and said == steps):
                tell(f"this system, {how}", side, path, typed, way, said, answer)
    finally:
        objects.close()
        places.remove()
    print(f"long places | {places.group} | {asked_for} questions of the product, {len(here)} beside {how}; "
          f"{len(wrong)} rows differ; not held by the rule: {dict(not_held)}")
    return [f"{row} | {', '.join(where)}" for row, where in wrong.items()]


@only_the_one_place
@pytest.mark.parametrize("group", GROUPS, ids=str)
def test_the_long_places(tmp_path, monkeypatch, group):
    """The side's own links at a long place, and long names, by either system's facts"""
    wrong = _of_the_long_places(LongPlaces(tmp_path, monkeypatch, group), monkeypatch, FACTS)
    assert not wrong, _some(wrong, 400)


@only_the_one_place
@pytest.mark.parametrize("group", AWAY)
def test_the_long_places_of_this_machine(tmp_path, monkeypatch, group):
    """This machine's links at a long place, which a link of the side leads to, by this system's facts alone: it is this
    system that is asked there"""
    wrong = _of_the_long_places(LongPlaces(tmp_path, monkeypatch, group), monkeypatch, [HERE])
    assert not wrong, _some(wrong, 400)


def _climbed_answers(places, group):
    """[(the words of the row, the path asked, the words told, the way, the answer the row writes)]"""
    whose, _ = CLIMBED[group]
    above = iter(places.rows)  # the pairs, in the order of the rows
    found = []
    for (words, how), answers in rule.CLIMBED_ROWS.items():
        if how is True:
            link, typed = next(above)
            path = link + "/f"
        else:
            lead = "" if words.split("/")[0] in rule.CLIMBING else places.there
            path = f"{places.repo}/{lead}{words}"
            typed = (path,) if how == rule.TOLD else ()
            if how == rule.TOLD_OUTSIDE:
                path = f"{places.away}/{places.there.removeprefix('out/')}{words}"
                typed = (path,)
        for way, answer in zip((FOLLOWED, REAL), answers.get(whose, ())):
            if answer is None:
                continue
            if answer[0] in ("real", "file"):  # a file says its path from the top it lies below
                told = places.told_path(places.long_directory + answer[1])
                answer = answer[0], told if answer[0] == "real" else told.removeprefix("away/")
            found.append((words, path, typed, way, answer))
    return found


@pytest.mark.parametrize("group", CLIMBED)
def test_the_oracle_gives_the_answers_at_names_too_long_to_be_asked_for(tmp_path, monkeypatch, group):
    """R20 and R20a: the rows of rule.CLIMBED_ROWS. The system judges each on this disk, as it judges the long places,
    but for those of rule.CLIMBED_BY_HAND, of which it says otherwise, every one. What the disk says of the first of
    them is held beside it: `v -> .../M/../d2`, where os.path.realpath comes to `d2`, which holds `n`, and a lookup of
    the words to `other/d2`, which does not"""
    places, (whose, system) = LongPlaces(tmp_path, monkeypatch, group), CLIMBED[group]
    try:
        with monkeypatch.context() as facts:
            _by_the_facts_of(facts, system)
            rows = _climbed_answers(places, group)
            wrong = [_some_text((words, way, told, due)) for words, path, typed, way, due in rows
                     if (told := places.by_the_rule(path, typed, way)[0]) != due]
        assert not wrong, _some(wrong, 60)
        if system == HERE:
            how, refused = places.lay()
            assert not refused, (how, refused)
            others = {}
            for words, path, typed, way, due in rows:
                said = places.by_the_system(path, typed, way, limit=True)
                if said != due:
                    others[whose, words, way] = said, due
                print(_some_text(f"too long to be asked for | {group} | {words} | {way} | {due} | the system "
                                 f"{places.by_the_system(path, typed, way)}{' | BY HAND' if said != due else ''}"))
            by_hand = {one for one in rule.CLIMBED_BY_HAND if one[0] == whose}
            assert set(others) == by_hand, _some([_some_text(one) for one in others.items()], 60)
            words = places.repo + "/v"
            assert os.path.realpath(words) == places.long_directory + "d2"
            assert sorted(os.listdir(os.path.realpath(words))) == ["f", "n"]
            at = places.arrives(words)
            try:
                assert os.listdir(at) == ["f"]
            finally:
                os.close(at)
    finally:
        places.remove()


@only_the_one_place
@pytest.mark.parametrize("group", CLIMBED)
def test_the_answers_at_names_too_long_to_be_asked_for(tmp_path, monkeypatch, group):
    """The same rows of the product, for both sides"""
    places, (_, system) = LongPlaces(tmp_path, monkeypatch, group), CLIMBED[group]
    objects, entries, wrong = Objects(places.repo), index_entries(places.repo), []
    rows = _climbed_answers(places, group)
    try:
        for words, path, typed, way, due in rows:
            found = cli_side_view.places(places.repo, *typed)
            for side, more in (("index", {"index": entries}), ("revision", {"revision": places.revision})):
                view = SideView(objects, found, side, Disk(), platform=host.platform_of(system), **more)
                told = _the_product(places, view, path, way)
                if (_too_far(told) if due == TOO_FAR else told) != due:
                    wrong.append(_some_text((side, words, way, told, due)))
    finally:
        objects.close()
        places.remove()
    assert not wrong, _some(wrong, 80)


def _closed_rows(places):
    """[(the words of the row, the path asked, the words told, the way, the answer the row writes)]"""
    above, found, far = iter(places.rows), [], places.group == BARRED_FAR
    real = places.told_path(places.long_directory) if far else "away/"
    for (words, how), answers in (rule.CLOSED_FAR_ROWS if far else rule.CLOSED_ROWS).items():
        words = places.led(words) if far else words
        path = places.repo + "/" + words
        typed = (path,) if how == rule.TOLD else ()
        if how is True:
            link, typed = next(above)
            path = link + "/f"
        for way, answer in zip((FOLLOWED, REAL), answers):
            if answer is None:
                continue
            if answer[0] == "real":
                answer = "real", real + answer[1]
            elif answer[0] == NOT_COMPARED and far:
                answer = NOT_COMPARED, places.led(answer[1])
            found.append((words, path, typed, way, answer))
    return found


not_as_root = pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root may search every directory")


@not_as_root
@pytest.mark.parametrize("group", [BARRED, BARRED_FAR])
def test_the_system_judges_a_directory_nobody_may_search(tmp_path, monkeypatch, group):
    """The lead's word on k1bso-x2. The oracle's answers are the rows', and the system says each: "Permission denied" of
    the place, the real path, and, where the side cannot tell or the readings differ, "Permission denied" of the lookup
    of the pair itself, `K/N/..`, over which os.path.realpath guesses. Where they differ, K is a directory to it,
    but for a K whose text ends in `.`, which the system refuses to look up.
    Where the limit of length is due (R20c), it is the lookup of the disk, name by name, that says so"""
    places, wrong = LongPlaces(tmp_path, monkeypatch, group), []
    try:
        places.lay()
        for words, path, typed, way, due in _closed_rows(places):
            told = places.by_the_rule(path, typed, way)[0]
            said = places.by_the_system(path, typed, way) if typed == (path,) else places.on_disk(path, way)
            of_the_pair = places.on_disk(places.repo + "/" + words, FOLLOWED)
            print(_some_text(f"nobody may search | {words} | {way} | {due} | the rule {told} | the system {said}, of "
                             f"the words {of_the_pair}"))
            if places.comes_too_far(places.repo + "/" + words) != (due == TOO_FAR) and way == FOLLOWED:
                wrong.append((words, way, "the length", due))
            if due == TOO_FAR:
                wrong += [(words, way, told, due, of_the_pair)] * (told != due or of_the_pair != (rule.NO_PERMISSION,))
                continue
            of_a_pair = due[0] in ("untold", NOT_COMPARED)
            if due == ("dir",):  # what a directory without permission lists is not of this rule
                told, said = told[:1], ("dir",) if os.path.isdir(path) else said
            k = due[1].rpartition("/")[0] if due[0] == NOT_COMPARED else None
            if k is not None and k not in rule.CLOSED_BY_A_DOT:
                assert os.path.isdir(places.repo + "/" + k), words
            if told != due or (of_the_pair if of_a_pair else said) != ((rule.NO_PERMISSION,) if of_a_pair else due):
                wrong.append((words, way, told, due, said, of_the_pair))
    finally:
        places.remove()
    assert not wrong, _some([_some_text(one) for one in wrong], 40)


@not_as_root
@only_the_one_place
@pytest.mark.parametrize("group", [BARRED, BARRED_FAR])
def test_a_directory_nobody_may_search_is_not_climbed_over_by_text(tmp_path, monkeypatch, group):
    """The same rows of the product, for both sides, and never a path where a lookup is refused. `real` that cannot tell
    where K leads says the one limit of that kind; every other answer is the row's, for `names` and `content` too"""
    places, wrong = LongPlaces(tmp_path, monkeypatch, group), []
    objects, entries = Objects(places.repo), index_entries(places.repo)
    try:
        for words, path, typed, way, due in _closed_rows(places):
            found = cli_side_view.places(places.repo, *typed)
            for side, more in (("index", {"index": entries}), ("revision", {"revision": places.revision})):
                view = SideView(objects, found, side, Disk(), **more)
                told = _the_product(places, view, path, way)
                print(_some_text(f"nobody may search | {side} | {words} | {way} | {told}"))
                told = (_not_entered(told) if due == ("untold",) else _too_far(told) if due == TOO_FAR else
                        told[:1] if due == ("dir",) else told)
                if told != due:
                    wrong.append((side, words, way, told, due))
                for question in ("names", "content") if (
                        way == FOLLOWED and typed != (path,) and due != ("dir",)) else ():
                    said = _asked(lambda: _raised_by(QUESTIONS[question][1](view, path)))
                    if (_too_far(said) if due == TOO_FAR else said) != due:
                        wrong.append((side, words, question, said, due))
    finally:
        objects.close()
        places.remove()
    assert not wrong, _some([_some_text(one) for one in wrong], 40)


links_have_modes = pytest.mark.skipif(
    sys.platform != "darwin", reason="this system keeps no mode of a link: its text can always be read")


def _unreadable_rows(places):
    """[(the words of the row, the path asked, the words told, the way, the answer the row writes)]"""
    above, found = iter(places.rows), []
    for (words, how), answers in rule.UNREADABLE_ROWS.items():
        path, typed = (places.base if how == rule.ABOVE else places.repo) + "/" + words, ()
        if how is True:
            link, typed = next(above)
            path = link + "/f"
        elif how == rule.ABOVE:
            typed = (path,)
        for way, answer in zip((FOLLOWED, NOT_FOLLOWED, REAL), answers):
            if answer is not None:
                found.append((words, path, typed, way, answer))
    return found


@links_have_modes
@not_as_root
def test_the_oracle_gives_no_answer_through_a_link_that_may_not_be_read(tmp_path, monkeypatch):
    """R20d, by hand: the system itself follows such a link, so it cannot judge the rows. The facts they rest on are
    held here: the link is seen, its text is refused, and a lookup through it comes to the working tree"""
    places, wrong = LongPlaces(tmp_path, monkeypatch, UNREADABLE), []
    try:
        places.lay()
        for link in (places.away + "/l", places.base + "/al"):
            assert stat.S_ISLNK(os.lstat(link).st_mode)
            with pytest.raises(PermissionError):
                os.readlink(link)
            assert os.path.samefile(link + "/f", places.repo + "/f")
        for words, path, typed, way, due in _unreadable_rows(places):
            told = places.by_the_rule(path, typed, way)[0]
            said = places.on_disk(path, way)
            print(f"may not be read | {words} | {way} | {due} | the rule {told} | the system {said}")
            if (told[:1] if told[0] == "link" else told) != due:
                wrong.append((words, way, told, due))
    finally:
        places.remove()
    assert not wrong, _some(wrong, 40)


@links_have_modes
@not_as_root
@only_the_one_place
def test_a_link_that_may_not_be_read_leads_to_no_answer(tmp_path, monkeypatch):
    """The same rows of the product, for both sides, every question; the working tree holds other bytes, and none of
    them is ever an answer. A limit has the kind the design names"""
    places, wrong = LongPlaces(tmp_path, monkeypatch, UNREADABLE), []
    objects, entries = Objects(places.repo), index_entries(places.repo)

    def limit(told):
        return (rule.NO_TEXT,) if told[:2] == ("another limit", rule.NO_TEXT) else _too_far(told)
    try:
        os.makedirs(places.repo + "/d/n")
        for name in ("f", "d/f", "d/n/f"):
            pathlib.Path(places.repo, name).write_bytes(b"the working tree's")
        for words, path, typed, way, due in _unreadable_rows(places):
            found = cli_side_view.places(places.repo, *typed)
            for side, more in (("index", {"index": entries}), ("revision", {"revision": places.revision})):
                view = SideView(objects, found, side, Disk(), **more)
                told = {"look or real": limit(_the_product(places, view, path, way))}
                for question in ("names", "content", "converted") if way == FOLLOWED else ():
                    said = _asked(lambda: _raised_by(QUESTIONS[question][1](view, path)))
                    told[question] = limit(said) if isinstance(said, tuple) else said
                print(f"may not be read | {side} | {words} | {way} | {told}")
                wrong += [(side, words, way, question, said, due) for question, said in told.items() if said != due]
    finally:
        objects.close()
        places.remove()
    assert not wrong, _some(wrong, 80)


def _refused(entry):
    """What an entry of this machine may be refused as: whether it is there; what it holds; where it leads"""
    more = {"dir": [rule.CLOSED], "link": [rule.UNREADABLE], "file": []}[entry[0]]
    return [("untold", "the system refuses to say"), *more]


ANSWERS = ("dir", "file", "link", "nothing", "not a directory", "real")


def test_the_oracle_gives_no_answer_past_what_this_machine_refuses():
    """The invariant behind R20, R20b and R20d, by the tables alone: each entry of this machine that a question comes
    to is refused in turn, in each way it can be. The question then ends in a limit or in the system's own error,
    unless the refused entry is the last one read and is told without it: a directory nobody may search, or a link not
    followed. A `real` over a pair is held for every entry the pair is read by. A plain `real` lets a name stand
    that cannot be looked at, as os.path.realpath does, and is held for a link that may not be read alone (R20d, 2)"""
    beside = {"d/f": ("file",), "d/n/f": ("file",), "e/f": ("file",), "l": ("link", "d"), "m": ("link", "l/n"),
              "f": ("file",)}
    tree = {"out": ("link", "../away"), "f": ("file",), "vt": ("link", "out/m"), "vk": ("link", "out/e/../d"),
            "vl": ("link", "out/l/../d")}
    machine, side = rule.long_world(TOP, tree, "/p/away", beside)
    counted, wrong = collections.Counter(), []

    def try_each(words, typed, way, by, ends_there):
        asked = Read(side)
        rule.system(asked, "/", _raw(by), rule.Lookup(FOLLOWED if way == REAL else way), TOP, False)
        spots = [spot for spot in asked.asked if spot.startswith("/p/away/") and side.get(spot)]
        for spot in dict.fromkeys(spots):
            for entry in _refused(side[spot]) if way != REAL or typed else [rule.UNREADABLE]:
                if entry == rule.UNREADABLE and side[spot][0] != "link":
                    continue
                tables = [{**table, spot: entry} for table in (machine, side)]
                answer = rule.oracle(tables[0], tables[1:], [TOP, *typed], words, way, TOP)[1][0]
                allowed = ends_there and spot == spots[-1] and (
                    entry == rule.CLOSED and answer[0] == "dir" or entry == rule.UNREADABLE and answer[0] == "link")
                counted[way, entry[0], answer[0]] += 1
                if answer[0] in ANSWERS and not allowed:
                    wrong.append((words, side.get("/p/pair") if typed else "", way, spot, entry, answer))
    for words in ("out/d", "out/d/f", "out/l", "out/l/f", "out/m", "out/m/f", "out/e/../d/f", "out/l/../f", "vk/f",
                  "vl/f"):
        for way in rule.WAYS:
            try_each(TOP + "/" + words, (), way, TOP + "/" + words, True)
    for pair in ("out/d/n/..", "out/l/n/..", "out/l/..", "vt/x/..", "vt/f/..", "vk/n/..", "vl/n/..", "out/d/.."):
        machine["/p/pair"] = side["/p/pair"] = ("link", "repo/" + pair)
        for way in (FOLLOWED, REAL):
            try_each("/p/pair/f", ("/p/pair",), way, TOP + "/" + pair, False)
    print(f"refused in turn: {dict(counted)}")
    assert not wrong, _some(wrong, 80)
    assert {entry for _, entry, _ in counted} == {"untold", "closed", "link"}


def test_the_system_judges_a_text_joined_with_what_is_left(tmp_path, monkeypatch):
    """k1bso-x3: which separators macOS counts where it puts a link's text before what is left: links whose texts have
    1,015 to 1,023 bytes, and what may stand after them. On Linux no such bound is met"""
    base, wrong, met = os.path.realpath(tmp_path), [], collections.Counter()
    os.makedirs(base + "/d/e")
    pathlib.Path(base, "d/f").write_bytes(b"")
    machine = {"/": ("dir",), base + "/d": ("dir",), base + "/d/e": ("dir",), base + "/d/f": ("file",)}
    path = base
    while path != "/":
        machine[path], path = ("dir",), os.path.dirname(path)
    for size in range(1015, 1024):
        text = "./" * ((size - 1) // 2) + "/" * ((size - 1) % 2) + "d"
        assert len(text) == size
        os.symlink(text, f"{base}/t{size}")
        machine[f"{base}/t{size}"] = ("link", text)
        for rest in ("", "/", "//", "//////", "/.", "//.", "/./", "/f", "//f", "//////f", "/.//f", "/./f", "/e/",
                     "/e//", "//e//", "/e////", "/e/../f", "/e//../f", "//e//..//f", "/f/", "/f//", "/gone", "//gone",
                     "/gone//"):
            path = f"{base}/t{size}{rest}"
            what = rule.system(machine, "/", _raw(path), rule.Lookup(FOLLOWED), None, False)[0]
            try:
                status = os.stat(path)
                said = "dir" if stat.S_ISDIR(status.st_mode) else "file"
            except OSError as error:
                said = _ERRORS[error.errno]
            met[said] += 1
            if what != said:
                wrong.append((size, rest, what, said))
    print(f"a text joined with what is left: {dict(met)}")
    assert not wrong, _some(wrong, 220)


def _raised_by(told):
    """An answer as it is, or the error it carries, raised"""
    error = getattr(told, "error", told)
    if isinstance(error, OSError):
        raise error
    return told


STRICT, LOOSE = b"strict\n", b"loose\n"
RULES_OF_SVC = "svc/.headrace/rules.yaml"


def test_scenario_words_that_climb_out_of_the_top(layout, monkeypatch):
    """The first of the two edges he asks a scenario for. The change adds `tools/`; a person stands there and names the
    project `../svc`, which main holds"""
    repo, make = layout
    main = {RULES_OF_SVC: STRICT, "conf/rules.yaml": b"main's\n"}
    index = {RULES_OF_SVC: STRICT, "conf/rules.yaml": b"the index's\n", "tools/x": b"x"}
    shared = os.path.join("..", "..", "shared", "rules.yaml")
    _machine_file(repo, "shared/rules.yaml")
    opens = make(main, index, ("tools", "svc", "conf"))
    monkeypatch.chdir(os.path.join(repo, "tools"))
    # N1: `../../shared/rules.yaml` is this machine's file for main and for the index alike
    _is_this_machines_file(opens("../svc", shared), shared)

    # each side's own file, where the words climb out and come back in through `tools`
    back = f"../../{os.path.basename(repo)}/tools/../conf/rules.yaml"
    views = opens("../svc", back)
    assert (_content(views["main"], back), _content(views["index"], back)) == (b"main's\n", b"the index's\n")
    assert views["main"].outside == views["index"].outside == []

    # a link beside the repository to its top: itself where it is not followed, the top where it is
    os.symlink(repo, os.path.join(os.path.dirname(repo), "named"))
    for name, view in opens("../svc", "../../named").items():
        assert _looked(view, "../../named", False) == ("link",), name
        assert view.look("../../named", False).identity == Disk().look("../../named", False).identity, name
        assert _looked(view, "../../named") == ("dir",), name

    # a name of this machine that is not there, and then a file, before the words' last `..`
    gone = "../../shared/gone/../rules.yaml"
    for name, view in opens("../svc", gone).items():
        assert _looked(view, gone) == _content(view, gone) == ("nothing",), name
    _machine_file(repo, "shared/gone")
    for name, view in opens("../svc", gone).items():
        assert _looked(view, gone) == _content(view, gone) == ("not a directory",), name

    # where main holds `tools` as a link, and a file of its own where the link's reading would lead
    opens = make({**main, "tools": To("a/b"), "a/b/x": b"x", "shared/rules.yaml": b"main's own shared file\n"}, index)
    _is_this_machines_file(opens("../svc", shared), shared)


def test_scenario_a_name_a_link_above_the_repository_writes_below_the_top(layout, monkeypatch):
    """The second edge, the first layout: main and the index hold `svc` with the strict rules, and the index alone holds
    `sub`; `alias` leads to `sub`, `n` to `sub/..`"""
    repo, make = layout
    main = {RULES_OF_SVC: STRICT, "plain": b"a file\n"}
    opens = make(main, {**main, "sub/rules.yaml": b"the index's\n", "tools/x": b"x"}, ("sub", "svc", "tools"))
    above = os.path.dirname(repo)
    pathlib.Path(repo, "sub", "rules.yaml").write_bytes(b"the working tree's\n")
    pathlib.Path(repo, "plain").write_bytes(b"the working tree's\n")
    _machine_file(repo, "shared/rules.yaml")
    for name, text in {"alias": repo + "/sub", "n": repo + "/sub/..", "dot": repo + "/.", "to-a-file": repo + "/plain"
                       }.items():
        os.symlink(text, os.path.join(above, name))
    alias = above + "/alias"

    views = opens(repo, alias)
    assert _looked(views["main"], alias) == ("nothing",) and _looked(views["index"], alias) == ("dir",)
    assert views["index"].names(alias, EVERY_NAME).names == ("rules.yaml",)  # the working tree's holds one more
    for name in ("alias", "dot", "n", "to-a-file"):
        link = f"{above}/{name}"
        for side, view in opens(repo, link).items():
            assert _looked(view, link, False) == ("link",), (name, side)
            assert view.look(link, False).identity == Disk().look(link, False).identity, (name, side)

    views = opens(repo, alias + "/rules.yaml")
    assert _content(views["main"], alias + "/rules.yaml") == ("nothing",)
    assert _content(views["index"], alias + "/rules.yaml") == b"the index's\n"

    # the pair `sub/..`: main cannot say what it is, and says so; the index reads it as the text does
    for asked in (f"{alias}/../{RULES_OF_SVC}", f"{above}/n/{RULES_OF_SVC}"):
        views = opens(repo, asked)
        _is_not_compared(views["main"], asked, "sub")
        assert _content(views["index"], asked) == STRICT and views["index"].outside == [], asked

    # his first boundary: a pair the person typed whole is text, and main answers
    monkeypatch.chdir(os.path.join(repo, "tools"))
    typed = "../" + RULES_OF_SVC
    for name, view in opens("../svc", typed).items():
        assert _content(view, typed) == STRICT and _looked(view, typed) == ("file",) and view.outside == [], name

    # his third boundary: words that end outside are this machine's, for main and the index alike
    outside = alias + "/../../shared/rules.yaml"
    _is_this_machines_file(opens(repo, outside), outside)


def test_scenario_the_name_is_a_link_of_both_sides(layout):
    """The second edge, the second layout: `via -> a/b` on both sides, loose rules at `a/svc` and strict ones at `svc`.
    By text the words are `svc`, by a checkout `a/svc`: neither answers, on either side"""
    repo, make = layout
    tree = {"via": To("a/b"), "a/b/x": b"x", "a/" + RULES_OF_SVC: LOOSE, RULES_OF_SVC: STRICT}
    opens = make(tree, tree, ("a/svc", "a/b", "svc"))
    os.symlink("a/b", os.path.join(repo, "via"))
    above = os.path.dirname(repo)
    os.symlink(repo + "/via", above + "/alias2")
    os.symlink(repo + "/via/..", above + "/round2")
    for asked in (f"{above}/alias2/../{RULES_OF_SVC}", f"{above}/round2/{RULES_OF_SVC}"):
        for view in opens(repo, asked).values():
            _is_not_compared(view, asked, "via")


# ------------------------------------------------------------------------------- the source: one place, no second

OLD_NAMES = {"at_last", "persons", "persons_place", "_by_a_spelling", "_place_by_its_words"}
PACKAGE = pathlib.Path(host.__file__).parent


def _source(path):
    return path.read_text(encoding="utf-8")


def _names_the_host(tree):
    """Whether a module imports headrace.host, or a name of it, under any form of the import"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(alias.name == "headrace.host" for alias in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and ((node.module or "").rsplit(".", 1)[-1] == "host"
                                                 or any(alias.name == "host" for alias in node.names)):
            return True
    return False


@only_the_one_place
def test_no_old_name_remains_in_the_package():
    found = []
    for path in sorted(PACKAGE.rglob("*.py")):
        text = _source(path)
        if any(name in text for name in OLD_NAMES):
            found += [(path.name, token.start[0], token.string)
                      for token in tokenize.generate_tokens(io.StringIO(text).readline)
                      if token.type == tokenize.NAME and token.string in OLD_NAMES]
    assert not found


@only_the_one_place
def test_the_view_of_a_side_asks_for_a_place_through_enter_alone():
    """Every function of host that answers with an Entered, but `enter`, is no business of cli_side_view"""
    others = {name for name, member in inspect.getmembers(host, inspect.isfunction)
              if name != "enter" and "Entered" in str(member.__annotations__.get("return", ""))}
    tree = ast.parse(_source(pathlib.Path(cli_side_view.__file__)))
    named = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)
             and isinstance(node.value, ast.Name) and node.value.id == "host"}
    named |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
              and (node.module or "").rsplit(".", 1)[-1] == "host" for alias in node.names}
    assert "enter" in named and not named & (others | {"_entry"})


def _chosen_by(tree, field):
    """The lines at which code chooses by an attribute of that name, or by a local name that was given its value: in a
    condition, a comparison, a `not`, an `and` or `or` (its last part is handed on, not asked), a match, an index"""
    def reads(part, names):
        return any(isinstance(node, ast.Attribute) and node.attr == field
                   or isinstance(node, ast.Name) and node.id in names for node in ast.walk(part))

    def asked(node):
        if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
            return [node.test]
        if isinstance(node, ast.Compare):
            return [node]
        if isinstance(node, ast.BoolOp):
            return node.values[:-1]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return [node.operand]
        if isinstance(node, ast.comprehension):
            return node.ifs
        if isinstance(node, ast.Match):
            return [node.subject, *(case.guard for case in node.cases if case.guard)]
        return [node.slice] if isinstance(node, ast.Subscript) else []
    lines = set()
    functions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for scope in [tree, *functions]:
        given = set()
        for node in ast.walk(scope) if scope is not tree else ():
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and isinstance(node.value, ast.Attribute) \
                    and node.value.attr == field:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                given |= {target.id for target in targets if isinstance(target, ast.Name)}
        lines |= {part.lineno for node in ast.walk(scope) for part in asked(node) if reads(part, given)}
    return sorted(lines)


def test_the_reading_of_a_choice_tells_a_choice_from_handing_on():
    chooses = ["if x.by: pass", "y = 1 if x.by else 2", "y = x.by == 'a'", "y = x.by or z", "y = not x.by",
               "y = T[x.by]", "y = [a for a in b if a.by]", "while x.by: pass", "assert x.by",
               "def f(x):\n    way = x.by\n    return 1 if way else 2"]
    hands_on = ["y = E(x.where, x.by)", "x = x._replace(by=z)", "y = x.by", "y = z or x.by", "y = x.by if z else None",
                "def f(x):\n    way = x.by\n    return E(way)", "y = f'through {x.by}'"]
    assert [source for source in chooses if not _chosen_by(ast.parse(source), "by")] == []
    assert [source for source in hands_on if _chosen_by(ast.parse(source), "by")] == []


# The one site outside host that may SAY how a path came in (a result names the alias): (module, function). The wiring
# line adds it by name when it exists
BY_IS_SAID_AT = set()


@only_the_one_place
def test_no_rule_reads_the_way_in():
    """`Entered.by` is a record: host sets it and hands it on, a result may say it, and nothing is chosen by it. Read of
    the modules that import host: elsewhere the word is another thing's name"""
    chosen, read = [], []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(_source(path))
        if path.name != "host.py" and not _names_the_host(tree):
            continue
        chosen += [(path.name, line) for line in _chosen_by(tree, "by")]
        said = {id(node) for function in ast.walk(tree) if isinstance(function, ast.FunctionDef)
                and (path.name, function.name) in BY_IS_SAID_AT for node in ast.walk(function)}
        if path.name != "host.py":
            read += [(path.name, node.lineno) for node in ast.walk(tree)
                     if isinstance(node, ast.Attribute) and node.attr == "by" and id(node) not in said]
    assert not chosen and not read
    assert len(BY_IS_SAID_AT) <= 1


@only_the_one_place
def test_the_told_words_are_read_by_the_host_alone():
    """No module but host reads the field `said` of Places; cli_side_view may only empty it"""
    read, set_otherwise = [], []
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(_source(path))
        if path.name == "host.py" or not _names_the_host(tree):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "said":
                read.append((path.name, node.lineno))
            if isinstance(node, ast.keyword) and node.arg == "said":
                empty = isinstance(node.value, ast.Tuple) and not node.value.elts
                if not empty or path.name != "cli_side_view.py":
                    set_otherwise.append((path.name, node.value.lineno))
    assert not read and not set_otherwise
