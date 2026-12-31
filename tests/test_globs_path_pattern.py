"""The one matcher of the manifest globs (line R-D of 2026-12-12, change 1, rulings C1 and C2; findings 14-4, 16-2 and
17-6): the readers of Cargo's workspace members and exclude, Composer's exclude-from-classmap and the JS workspace globs
keep their reading of their tool's syntax and give globs.PathPattern its tokens, in place of a regular expression that
backtracks.

- Every verdict is the one of the old regular expression of each reader (kept below as the oracle), over every glob of
  a small alphabet and every path of another, line feeds included (ruling C2: the line-feed and $ edges are kept).
- The work of a match is counted, not timed, and the count holds all of it (the closure's too): at two sizes of the
  path it grows in proportion to the path, at two sizes of a run of wildcards (Cargo's *, the **/ of JS workspaces and
  Composer) in proportion to the glob, and so does the memory (counted by tracemalloc).
- The wider forms (braces, commas, a backslash, a space, deep paths) give the old verdicts too.
- C8: the fnmatch calls on the repository's text (Composer path-repository urls, NOLINT check lists) go to the one name
  matcher of globs, name_glob_match, which gives fnmatch.fnmatchcase's verdict on every name they are given.
"""
import ast
import fnmatch
import itertools
import re
from pathlib import Path

import pytest

from headrace import globs
from headrace.js_workspaces import _glob_regex as js_glob
from headrace.php_composer import _excluded_pattern as composer_glob
from headrace.rust_crates import _glob_regex as cargo_glob
from headrace.rust_module_index import _normalize

PACKAGE = Path(globs.__file__).resolve().parent


# ---------- the oracles: the regular expressions the three readers built before (main 5fb29c31) ----------

def _old_cargo(pattern):
    pattern = _normalize(pattern)
    out, index = [], 0
    while index < len(pattern):
        if pattern.startswith("**", index):
            out.append(".*")
            index += 2
        elif pattern[index] == "*":
            out.append("[^/]*")
            index += 1
        elif pattern[index] == "?":
            out.append("[^/]")
            index += 1
        else:
            out.append(re.escape(pattern[index]))
            index += 1
    return re.compile("".join(out) + r"\Z")


def _old_composer(place):
    parts = re.split(r"(\*\*|\*)", place)
    body = "".join({"**": ".+?", "*": "[^/]+?"}.get(part, re.escape(part)) for part in parts)
    return re.compile(body + "(?:$|/)")


def _old_js(glob):
    text = glob.strip()
    text = text[2:] if text.startswith("./") else text
    text, out, index = text.rstrip("/"), "", 0
    while index < len(text):
        if text.startswith("**/", index):
            out, index = out + "(?:[^/]+/)*", index + 3
        elif text.startswith("**", index):
            out, index = out + ".*", index + 2
        elif text[index] == "*":
            out, index = out + "[^/]*", index + 1
        elif text[index] == "?":
            out, index = out + "[^/]", index + 1
        else:
            out, index = out + re.escape(text[index]), index + 1
    return re.compile(out + r"\Z")


DIALECTS = {"cargo": (cargo_glob, _old_cargo), "composer": (composer_glob, _old_composer), "js": (js_glob, _old_js)}


def _words(alphabet, longest):
    for length in range(longest + 1):
        for letters in itertools.product(alphabet, repeat=length):
            yield "".join(letters)


def _disagreements(dialect, glob_alphabet, glob_length, path_alphabet, path_length):
    new, old = DIALECTS[dialect]
    paths = list(_words(path_alphabet, path_length))
    found = []
    for glob in _words(glob_alphabet, glob_length):
        if dialect == "composer" and not glob:
            continue  # the reader never builds the matcher of an empty place (php_packages: "if place")
        matcher, oracle = new(glob), old(glob)
        found.extend((glob, path) for path in paths if bool(matcher.match(path)) != bool(oracle.match(path)))
        if len(found) > 20:
            break
    return found[:20]


@pytest.mark.parametrize("dialect", sorted(DIALECTS))
def test_the_three_dialects_give_the_verdicts_of_their_old_regexes(dialect):
    """Every glob of up to six characters over a, /, * and ? against every path of up to four characters over a, b,
    / and a line feed: the same verdict as the old regular expression"""
    assert _disagreements(dialect, "a/*?", 6, "ab/\n", 4) == []


@pytest.mark.parametrize("dialect", sorted(DIALECTS))
def test_the_characters_a_regex_would_read_stand_for_themselves(dialect):
    """Dots, brackets, a leading ./, a ! and a line feed in the glob, against paths that hold them"""
    assert _disagreements(dialect, "a./[]*!\n", 3, "a./[]\n", 3) == []


# The wider forms (the independent look of 2026-12-12, L2): braces and commas, a backslash, a space, sets, dots,
# !, ./, empty segments and line feeds, in seeded random globs and paths of up to six pieces
WIDE_GLOB_PIECES = ["a", "b", "/", "*", "**", "**/", "?", "[a]", "[!a]", "{a,b}", ",", "\\", ".", "./", "!", "\n", " ",
                    "[", "]", "{", "}"]
WIDE_PATH_PIECES = ["a", "b", "/", ".", ",", "{", "}", "\\", "[", "]", "!", "\n", " ", "a/b", "/a"]


def _seeded(pieces, count, shortest, longest, seed):
    import random
    rng = random.Random(seed)
    return sorted({"".join(rng.choice(pieces) for _ in range(rng.randint(shortest, longest))) for _ in range(count)})


@pytest.mark.parametrize("dialect", sorted(DIALECTS))
def test_braces_commas_backslashes_and_spaces_give_the_verdicts_of_the_old_regexes(dialect):
    new, old = DIALECTS[dialect]
    paths = _seeded(WIDE_PATH_PIECES, 150, 0, 6, 20261212) + ["{a,b}", "[a]", "a\\b", "a b", "a,b"]
    found = []
    for glob in _seeded(WIDE_GLOB_PIECES, 600, 1, 5, 1212) + ["{a,b}/*", "[ab]/**", "a\\b", " a ", "a,b"]:
        matcher, oracle = new(glob), old(glob)
        found.extend((glob, path) for path in paths if bool(matcher.match(path)) != bool(oracle.match(path)))
    assert found[:10] == []


@pytest.mark.parametrize("dialect", sorted(DIALECTS))
def test_runs_of_globstars_give_the_verdicts_of_the_old_regexes_on_deep_paths(dialect):
    """Paths of every depth up to six over a and b, and empty segments, against runs of up to four **/"""
    new, old = DIALECTS[dialect]
    paths = ["/".join(parts) for depth in range(7) for parts in itertools.product("ab", repeat=depth)]
    paths += ["a//b", "/b", "b/"]
    found = []
    for k in range(1, 5):
        for glob in ["**/" * k + "b", "a/" + "**/" * k + "b", "**/a/**/b", "*/**/*", "**" * k + "/b"]:
            matcher, oracle = new(glob), old(glob)
            found.extend((glob, path) for path in paths if bool(matcher.match(path)) != bool(oracle.match(path)))
    assert found[:10] == []


def test_each_reader_gives_the_one_matcher():
    for dialect, (new, _) in DIALECTS.items():
        assert isinstance(new("a/*/b"), getattr(globs, "PathPattern", ())), dialect


# ---------- the work, counted ----------

# The worst cases of the findings: Cargo's ten stars (14-4), Composer's run of **/ (16-2), the JS run of **/ (17-6)
WORST = {"cargo": ("*a" * 10 + "*b", "a"), "composer": ("**/" * 12 + "zz", "a/"), "js": ("**/" * 16 + "zz", "a/")}


@pytest.mark.parametrize("dialect", sorted(WORST))
def test_the_work_of_a_match_grows_with_the_path_and_not_with_the_wildcards(dialect):
    glob, unit = WORST[dialect]
    matcher = DIALECTS[dialect][0](glob)
    assert hasattr(matcher, "run"), "the reader still builds a regular expression"
    counts, states = [], 2 * len(matcher.tokens) + 1
    for size in (128, 512):
        path = unit * (size // len(unit))
        verdict, steps = matcher.run(path)
        assert verdict is False
        # on every character, at most every state (a token position, or the inside of a segment) taken once and put
        # into the next set once, and one look that stops each sweep of the closure
        assert steps <= 3 * states * (len(path) + 1)
        counts.append(steps)
    # four times the path, at most four times the work, once every state has been reached (within the first states
    # characters)
    assert counts[1] <= 4 * counts[0] + states * states


# Globs that grow in their wildcards with the path fixed (the independent look of 2026-12-12, H1): a run of * in
# Cargo (each ** a Star across /), a run of **/ in the JS workspaces (each a SEGMENTS) and the same run in Composer
# (each ** one character and a Star). Each holds unit k times, and no path of PATH_UNIT matches it
GROWN = {"cargo": ("**", "b"), "js": ("**/", "zz"), "composer": ("**/", "zz")}
PATH_UNIT = "ab/"


def _grown(dialect, k):
    unit, tail = GROWN[dialect]
    return DIALECTS[dialect][0](unit * k + tail)


@pytest.mark.parametrize("token, path", [(globs.SEGMENTS, "a/b/c/d/e/f/g/h/zz"), (globs.Star(False, False), "abcdefzz"),
                                         (globs.Star(True, True), "a/b/c/d/e/f/g/h/zz")],
                         ids=["segments", "star", "star-crossing"])
def test_a_run_of_equal_wildcards_costs_what_one_costs(token, path):
    """The second look's L5: a run of equal tokens that may match nothing (SEGMENTS SEGMENTS, two equal Stars)
    matches what one matches, so it is read as one: the work does not grow with the run"""
    one = globs.PathPattern([token, "z", "z"]).run(path)
    many = globs.PathPattern([token] * 400 + ["z", "z"]).run(path)
    assert many == one and one[0] is True


@pytest.mark.parametrize("dialect", sorted(GROWN))
def test_the_work_of_a_match_grows_with_the_glob_in_proportion(dialect):
    """Four times the wildcards, the path the same: at most a little over four times the counted work (a matcher
    whose closure is quadratic in a run of wildcards does sixteen times)"""
    path = PATH_UNIT * 14
    counts = []
    for k in (64, 256):
        verdict, steps = _grown(dialect, k).run(path)
        assert verdict is False
        counts.append(steps)
    assert counts[1] <= 5 * counts[0], counts


@pytest.mark.parametrize("dialect", sorted(GROWN))
def test_the_memory_of_a_match_grows_with_the_glob_in_proportion(dialect):
    """Four times the wildcards: at most a little over four times the memory taken to build the matcher and run it
    (counted by tracemalloc, not timed); a closure that stores, for every position, every position it reaches takes
    sixteen times"""
    import tracemalloc
    path = PATH_UNIT * 14
    peaks = []
    for k in (128, 512):
        tracemalloc.start()
        try:
            _grown(dialect, k).run(path)
            peaks.append(tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
    assert peaks[1] <= 6 * peaks[0], peaks


def test_the_count_of_work_counts_the_closure_too():
    """A run of n wildcards keeps all n + 1 positions live on every character; each is put into the next set (the
    closure's work) and taken from it, so the count is at least 2 n for each character read (two kinds of Star in
    turn: a run of one kind is read as one, test_a_run_of_equal_wildcards_costs_what_one_costs)"""
    n, path = 50, "x" * 30
    pair = [globs.Star(cross=True, newline=False), globs.Star(cross=False, newline=False)]
    verdict, steps = globs.PathPattern(pair * (n // 2) + ["b"]).run(path)
    assert verdict is False
    assert steps >= 2 * n * len(path), steps


def test_the_closure_of_a_run_of_wildcards_of_two_kinds_grows_in_proportion():
    """A run that is not read as one (two kinds of Star in turn): four times the run, at most a little over four
    times the counted work, so the sweep stops at a state already in the set (the first look's H1)"""
    pair = [globs.Star(cross=True, newline=False), globs.Star(cross=False, newline=False)]
    counts = [globs.PathPattern(pair * k + ["b"]).run("x" * 40)[1] for k in (32, 128)]
    assert counts[1] <= 5 * counts[0], counts


def test_a_glob_without_wildcards_is_one_comparison():
    assert globs.PathPattern(list("crates/web"), end=globs.WHOLE).run("crates/web") == (True, 1)
    assert globs.PathPattern(list("src/Old"), end=globs.SEGMENT_END).run("src/Old/A.php") == (True, 1)


@pytest.mark.parametrize("path, verdict", [
    ("src/Old", True), ("src/Old/A.php", True), ("src/Old\n", True), ("src/OldKit/A.php", False),
    ("src/Old\n/x", False), ("src/Ol", False)])
def test_the_segment_end_is_the_path_end_a_final_line_feed_or_a_slash(path, verdict):
    assert globs.PathPattern(list("src/Old"), end=globs.SEGMENT_END).match(path) is verdict
    assert globs.PathPattern(_tokens(list("src/") + ["s?", "s*", "l", "d"]), end=globs.SEGMENT_END).match(path) is verdict


def _tokens(spec):
    """The tokens a short spec names: S* a Star across /, s* a Star within a segment, S? and s? the AnyChar of each,
    ** SEGMENTS; anything else is the character itself"""
    kinds = {"S*": lambda: globs.Star(cross=True, newline=False), "s*": lambda: globs.Star(cross=False, newline=True),
             "S?": lambda: globs.AnyChar(cross=True, newline=False),
             "s?": lambda: globs.AnyChar(cross=False, newline=True), "**": lambda: globs.SEGMENTS}
    return [kinds[item]() if item in kinds else item for item in spec]


@pytest.mark.parametrize("spec, path, verdict", [
    (["S*"], "a/b", True), (["s*"], "a/b", False), (["s*"], "a\nb", True), (["S*"], "a\nb", False),
    (["**", "b"], "b", True), (["**", "b"], "x/y/b", True), (["**", "b"], "/b", False), (["**", "b"], "x//b", False),
    (["**", "b"], "xb", False), (["a", "s?"], "a/", False), (["a", "S?"], "a/", True), (["a", "S?"], "a\n", False),
    (["a", "s?"], "a\n", True)])
def test_each_token_takes_what_its_regex_took(spec, path, verdict):
    assert globs.PathPattern(_tokens(spec), end=globs.WHOLE).match(path) is verdict


# Each kind of Star (cross, newline) as a regular expression: the reference a run of Stars is compared with
STAR_KINDS = {(True, True): r"[\s\S]*", (True, False): r"[^\n]*", (False, True): r"[^/]*", (False, False): r"[^/\n]*"}


@pytest.mark.parametrize("first, second", list(itertools.product(sorted(STAR_KINDS), repeat=2)),
                         ids=lambda kind: f"cross={kind[0]},newline={kind[1]}")
def test_two_stars_of_any_kinds_match_what_their_regexes_match_in_turn(first, second):
    """A run of Stars is read as one token only where that one matches what the run matches: two Stars that differ in
    cross or in newline are both kept, so each takes what its regex takes (mutant f03: Stars that differ in newline
    alone joined). The matcher is the one place every dialect's globs are matched, so this holds for any tokens"""
    pattern = globs.PathPattern([globs.Star(*first), globs.Star(*second), "z"])
    oracle = re.compile(STAR_KINDS[first] + STAR_KINDS[second] + "z")
    paths = ["".join(chars) for size in range(5) for chars in itertools.product("a/\nz", repeat=size)]
    assert [path for path in paths if pattern.match(path) != bool(oracle.fullmatch(path))] == []


def test_an_unknown_end_is_refused():
    with pytest.raises(ValueError):
        globs.PathPattern(["a"], end="prefix")


# ---------- end to end: the members, exclusions and packages the globs of many wildcards name ----------
# Each reader is run whole at two sizes of its glob, over the same paths; the work of every match it makes is counted
# (a counter on PathPattern.run, never a clock) and grows in proportion to the glob. On main (5fb29c31) the readers matched with a
# regular expression that backtracks, whose work no count bounds: there each test fails at its first assertion.

UNBOUNDED = "the reader matches its glob with a backtracking regular expression: no count bounds its work"


def _counting(monkeypatch):
    """The total of the steps of every PathPattern.run from now on (a list of one number)"""
    assert hasattr(globs, "PathPattern"), UNBOUNDED
    total, run = [0], globs.PathPattern.run

    def counted(self, path):
        verdict, steps = run(self, path)
        total[0] += steps
        return verdict, steps
    monkeypatch.setattr(globs.PathPattern, "run", counted)
    return total


def _work_at_two_sizes(monkeypatch, read):
    """[the work of read(k) at k = 10, at k = 40], each read(k) checked by itself"""
    total, work = _counting(monkeypatch), []
    for k in (10, 40):
        before = total[0]
        read(k)
        work.append(total[0] - before)
    assert 0 < work[0] and work[1] <= 6 * work[0], work
    return work


def test_a_member_glob_of_many_stars_names_its_member(tmp_path, monkeypatch):
    from headrace import Headrace

    def read(k):
        root = tmp_path / str(k)
        files = {"Cargo.toml": '[workspace]\nmembers = ["' + "*a" * k + '*b"]\n',
                 "a" * 40 + "b/Cargo.toml": '[package]\nname = "m"\n', "a" * 40 + "b/src/lib.rs": "",
                 "aaab/Cargo.toml": '[package]\nname = "n"\n', "aaab/src/lib.rs": ""}
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        packages = Headrace(str(root), language="rust").project_map["rust_crates"]["packages"]
        assert packages["a" * 40 + "b"]["workspace"] == "" and packages["aaab"]["workspace"] == "aaab"
    _work_at_two_sizes(monkeypatch, read)


def test_an_exclude_glob_of_many_globstars_leaves_its_files_out(monkeypatch):
    def read(k):
        pattern = composer_glob("**/" * k + "Fixtures")
        assert pattern.match("d/" * 40 + "Fixtures/X.php") and not pattern.match("d/" * 5 + "Fixtures/X.php")
        assert not pattern.match("d/" * 40 + "Other/X.php")
    _work_at_two_sizes(monkeypatch, read)


def test_a_workspace_glob_of_many_globstars_names_its_packages(monkeypatch):
    from headrace.js_workspaces import _names

    def read(k):
        named = _names(["**/" * k + "pkg", "!old/**"])
        assert named("pkg") and named("a/b/c/pkg") and not named("old/pkg") and not named("a/pkgs")
        assert not named("a/" * 40 + "pkgs")
    _work_at_two_sizes(monkeypatch, read)


# ---------- C8: the fnmatch calls on the repository's text ----------

def test_the_name_matcher_gives_fnmatch_s_verdict_on_the_names_it_is_given():
    """Every pattern of up to four characters over a, -, *, ?, [, ], !, ^ and a backslash against every name of up to
    four characters over a, b, -, ] and a line feed (the names of directories and of clang-tidy checks: no /)"""
    match = getattr(globs, "name_glob_match", None)
    assert match is not None, "globs offers no name matcher"
    names = list(_words("ab-]\n", 4))
    differ = [(pattern, name) for pattern in _words("a-*?[]!^\\", 4) for name in names
              if match(pattern, name) != fnmatch.fnmatchcase(name, pattern)]
    assert differ[:10] == []


def test_the_naming_check_s_nolint_lists_read_as_before():
    from headrace.cpp_declarators import _list_applies
    for entries, applies in [(None, True), ("readability-identifier-naming", True), ("readability-*", True),
                             ("*-naming", True), ("bugprone-*, readability-identifier-*", True), ("modernize-*", False),
                             ("readability-identifier-namin?", True), ("[r]eadability-*", True), ("", False),
                             ("readability-*-naming*", True), ("Readability-*", False)]:
        assert _list_applies(entries) is applies, entries


def _calls_fnmatch(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return any(isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "fnmatch"
               for node in ast.walk(tree))


@pytest.mark.parametrize("module", ["php_composer.py", "cpp_declarators.py"])
def test_the_repository_s_text_is_matched_by_the_one_name_matcher(module):
    assert not _calls_fnmatch(PACKAGE / module)
