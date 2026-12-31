"""Time and memory bounds of the .gitignore reader and matcher (gitignore design, section 4 "Cost and the bound that
holds"; tests 22-26 of section 11). Ratio tests: four times the input in at most eight times the time, the fastest of
five runs, the baseline counted as at least 100 milliseconds. Absolute bounds run in a child process with a time
limit, so a slow matcher fails the test instead of stalling the run, and count the child's processor time, not the
time it waits for a core. Memory: the parse cache holds at most PARSE_CACHE_SIZE files, and an index's memory grows
linearly with the .gitignore text it reads."""
import json
import os
import subprocess
import sys
import tracemalloc
from pathlib import Path

import pytest

from headrace import gitignore
from headrace.gitignore import GitignoreIndex, parse_gitignore
from _timing import fastest_and_result as _best

SRC = Path(gitignore.__file__).resolve().parents[1]

# The bound per directory entry that a chain of .gitignore files at the limits costs at most (the README states it),
# with the margin of the slowest matrix leg
ADVERSARIAL_SECONDS_PER_ENTRY = 0.1


def _ratio(small: float, large: float, what: str) -> None:
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _linear(make, run, check, what: str, base: int) -> None:
    small_input, large_input = make(base), make(4 * base)
    small, found = _best(lambda: run(small_input))
    check(found, base)
    large, found = _best(lambda: run(large_input))
    check(found, 4 * base)
    _ratio(small, large, what)


def realistic_patterns(count: int) -> str:
    """Patterns in the clones' shapes: suffixes, prefixes, literal names, classes, any-depth and anchored paths"""
    shapes = ["*.ext{i}", "pre{i}*", "name{i}", "[Dd]ebug{i}/", "**/deep{i}", "/top{i}/", "bin{i}/[Rr]elease/",
              "*.g{i}.cs", "!keep{i}.ext{i}", "[Tt]est[Rr]esult{i}*"]
    return "".join(shapes[i % len(shapes)].format(i=i) + "\n" for i in range(count))


def entry_names(count: int) -> list:
    """(rel_dir, name, is_dir) of count entries three levels down"""
    kinds = ["file{i}.py", "pre{i}x.txt", "Debug{i}", "deep{i}", "x{i}.g{i}.cs", "keep{i}.ext{i}", "Name{i}"]
    return [(f"src/d{i % 7}/e{i % 11}", kinds[i % len(kinds)].format(i=i % 997), i % 3 == 0) for i in range(count)]


def _verdicts(index, entries):
    return sum(index.ignores_entry(rel_dir, name, is_dir) for rel_dir, name, is_dir in entries)


# ---------- 22-25. Ratios ----------

def test_four_times_the_patterns_match_in_linear_time():
    entries = entry_names(2000)

    def make(count):
        return GitignoreIndex.from_texts({"": realistic_patterns(count)})

    def check(found, count):
        assert 0 < found < len(entries)

    _linear(make, lambda index: _verdicts(index, entries), check, "patterns", 500)


def test_four_times_the_entries_match_in_linear_time():
    index = GitignoreIndex.from_texts({"": realistic_patterns(200)})

    def check(found, count):
        assert 0 < found < count

    _linear(entry_names, lambda entries: _verdicts(index, entries), check, "entries", 2000)


def test_four_times_the_text_parses_in_linear_time():
    def make(kilobytes):
        text = realistic_patterns(20000)
        return text[:text.rfind("\n", 0, kilobytes * 1024) + 1]

    def check(found, kilobytes):
        assert found.patterns and not found.truncated

    _linear(make, parse_gitignore, check, "parse", 16)


def test_four_times_the_directories_are_entered_in_linear_time(tmp_path):
    def make(count):
        root = tmp_path / f"n{count}"
        for i in range(count):
            directory = root / f"g{i % 50}" / f"d{i}"
            directory.mkdir(parents=True)
            (directory / ".gitignore").write_text(f"*.o{i}\n/build{i}/\n", encoding="utf-8")
        (root / ".gitignore").write_text(realistic_patterns(100), encoding="utf-8")
        return root

    def run(root):
        index = GitignoreIndex(root)
        index.begin_listing()
        stack, found = [""], 0
        while stack:
            rel_dir = stack.pop()
            entries = list(os.scandir(root / rel_dir if rel_dir else root))
            index.enter(rel_dir, next((e for e in entries if e.name == ".gitignore"), None))
            for entry in entries:
                is_dir = entry.is_dir(follow_symlinks=False)
                found += index.ignores_entry(rel_dir, entry.name, is_dir)
                if is_dir:
                    stack.append(f"{rel_dir}/{entry.name}" if rel_dir else entry.name)
        return found, len(index.signature())

    def check(found, count):
        assert found[1] == count + 1

    _linear(make, run, check, "directories", 1000)


# ---------- 26. Absolute bounds, in a child process ----------

# The verdicts the child gives and counts, the work its clock measures. The clock is the processor time of the
# child's own process: the bounds are about what the matcher costs, and a wall clock also counts the time the child
# waits for a core (three reds under load on 2026-12-21, 2.6 to 3.0 s on the wall clock for work that takes about 1 s
# of processor time); the time limit of the run stays a wall clock, so a matcher that never ends still fails
VERDICTS = "sum(index.ignores_entry(rel_dir, name, is_dir) for rel_dir, name, is_dir in entries)"

CHILD = """
import json, sys, time
from headrace.gitignore import GitignoreIndex
texts, entries = json.loads(sys.stdin.read())
index = GitignoreIndex.from_texts(texts)
start = time.process_time()
found = {work}
print(json.dumps({{"elapsed": time.process_time() - start, "found": found}}))
"""


def _timed_in_child(texts, entries, limit, work=VERDICTS):
    """(processor seconds, ignored count) of the verdicts in a child process; None when it does not finish within
    limit seconds of wall-clock time"""
    env = {"PYTHONPATH": str(SRC), "PATH": "/usr/bin:/bin"}
    if sys.platform == "win32":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
    try:
        done = subprocess.run([sys.executable, "-c", CHILD.format(work=work)], input=json.dumps([texts, entries]),
                              env=env, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return None
    assert done.returncode == 0, done.stderr
    data = json.loads(done.stdout.strip().splitlines()[-1])
    return data["elapsed"], data["found"]


def test_the_child_counts_the_time_it_works_not_the_time_it_waits():
    # Under load the child waits for a core, and a wall clock counts the wait: the bound is about the matcher's cost,
    # so the child's clock is the processor time of its own process (three reds under load, 2026-12-21)
    outcome = _timed_in_child({"": "x\n"}, [], 10, work="time.sleep(0.5) or 0")
    assert outcome is not None and outcome[1] == 0 and outcome[0] < 0.1, outcome


def test_a_run_of_double_stars_is_collapsed_and_matches_quickly():
    text = "/".join(["**"] * 128) + "/x\n"
    entries = [["/".join(["d"] * 20), "a" * 200, False], ["/".join(["d"] * 20), "x", False]]
    outcome = _timed_in_child({"": text}, entries, 10)
    assert outcome is not None and outcome[1] == 1 and outcome[0] < 0.05, outcome


def test_many_stars_against_a_long_name_match_quickly():
    outcome = _timed_in_child({"": "*a*a*a*a*a*[z-a]\n"}, [["", "a" * 200, False]], 10)
    assert outcome is not None and outcome[1] == 0 and outcome[0] < 0.05, outcome


def test_two_thousand_realistic_patterns_against_a_thousand_entries_take_under_two_seconds():
    outcome = _timed_in_child({"": realistic_patterns(2000)}, entry_names(1000), 30)
    assert outcome is not None and outcome[1] > 0 and outcome[0] < 2, outcome


def _filled(pattern: str) -> str:
    """The pattern repeated until the wildcard budget is full; the set-token cap decides how many are read"""
    return (pattern + "\n") * (gitignore.MAX_WILDCARD_CHARS // len(pattern) + 1)


ADVERSARIAL = {
    # * + 100 [a-z] + x* patterns (503 characters each)
    "long set runs": _filled("*" + "[a-z]" * 100 + "x*"),
    # short set pieces that no pre-filter can skip
    "short set pieces": _filled("*[a-z]?x*"),
    # a ? run half as long as the name
    "a ? run": _filled("*" + "?" * 128 + "x*"),
    # a ? piece with no literal start to skip by, one token, so twice the patterns of a set piece fit the token cap
    # (review of b1799f2, finding H1)
    "a ? piece": _filled("*?q*"),
}


@pytest.mark.parametrize("shape", sorted(ADVERSARIAL))
def test_the_adversarial_worst_case_the_caps_admit_stays_under_the_stated_bound(shape):
    names = [["", "a" * 254 + "0", False] for _ in range(100)]
    outcome = _timed_in_child({"": ADVERSARIAL[shape]}, names, 60)
    assert outcome is not None, f"{shape} did not finish within the time limit"
    assert outcome[0] < ADVERSARIAL_SECONDS_PER_ENTRY * len(names), (shape, outcome)


def test_alternating_double_stars_on_a_deep_path_stay_under_the_stated_bound():
    pattern = "/".join(["**", "a"] * 60)
    text = "".join(f"{pattern}/z{i}\n" for i in range(8192 // (len(pattern) + 4) + 1))
    entries = [["/".join(["a"] * 40), f"a{i}", False] for i in range(100)]
    outcome = _timed_in_child({"": text}, entries, 60)
    assert outcome is not None and outcome[0] < ADVERSARIAL_SECONDS_PER_ENTRY * len(entries), outcome


# Shapes behind a leading **/ on deep paths (review of 3544dd3, finding H1, and the shapes found while measuring it):
# a component after ** is tried on every name of the path, so a set whose ranges were tested one by one cost ranges x
# path length, and an any-depth component cost patterns x path length per entry. A set now matches in constant time,
# every range counts toward MAX_SET_TOKENS, and the any-depth state of each directory is carried from its parent, so
# the bound holds at the path lengths Linux admits (4,096 characters plus the root).
DEEP_SHAPES = {
    # 165 one-character ranges in one set, 16 such lines (the review's input)
    "many ranges": "".join("**/*[" + "b-b" * 165 + "]*x\n" for _ in range(16)),
    # ranges wider than 256 code points stay range tests, each counting 8 tokens
    "wide ranges": "".join("**/*[" + "\u0100-\u0300" * 32 + "]*x\n" for _ in range(16)),
    # an any-depth directory that no name of the path matches, up to the wildcard cap
    "any-depth directory": _filled("**/*q*/**"),
    # an any-depth ? piece, up to the token cap
    "any-depth ? piece": _filled("**/*?q*"),
    # fixed components on both sides of two **
    "fixed ends": _filled("a/**/b/**/c"),
}


def deep_entries(length: int, count: int, directory_length: int = 60) -> list:
    """The entries a walk gives verdicts for on the way to count files whose project-relative path has about length
    characters, in directories of directory_length characters: every directory from the top, then the files"""
    directory = "a" * (directory_length - 1) + "x" if directory_length > 1 else "a"
    depth = max(1, (length - 40) // (directory_length + 1))
    entries = [["/".join([directory] * level), directory, True] for level in range(depth)]
    rel_dir = "/".join([directory] * depth)
    name_length = max(8, length - len(rel_dir) - 1)
    return entries + [[rel_dir, f"{i:03d}" + "a" * (name_length - 6) + ".py", False] for i in range(count)]


@pytest.mark.parametrize("directory_length", [1, 60])
@pytest.mark.parametrize("length", [850, 1000, 4100])
@pytest.mark.parametrize("shape", sorted(DEEP_SHAPES))
def test_any_depth_shapes_stay_under_the_stated_bound_on_deep_paths(shape, length, directory_length):
    entries = deep_entries(length, 10, directory_length)
    assert abs(len(entries[-1][0]) + 1 + len(entries[-1][1]) - length) <= directory_length + 1
    outcome = _timed_in_child({"": DEEP_SHAPES[shape]}, entries, 60)
    assert outcome is not None, f"{shape} at {length} characters did not finish within the time limit"
    assert outcome[1] == 0 and outcome[0] < ADVERSARIAL_SECONDS_PER_ENTRY * len(entries), (shape, length, outcome)


LONG_NAME_SHAPES = {
    # the any-depth ? piece over directories of 255 characters, the file-system maximum (review of b1799f2, H1): a
    # directory entry pays its own verdict and its state step, so a long directory name counts twice
    "any-depth ? piece": _filled("**/*?q*"),
}


def long_name_entries(length: int, count: int) -> list:
    """The entries a walk gives verdicts for on the way to count files of 255 characters in directories of 255
    characters, the path about length characters long"""
    directory = "a" * 254 + "0"
    depth = max(1, (length - 300) // (len(directory) + 1))
    entries = [["/".join([directory] * level), directory, True] for level in range(depth)]
    rel_dir = "/".join([directory] * depth)
    return entries + [[rel_dir, f"{i:03d}" + "a" * 251 + "0", False] for i in range(count)]


@pytest.mark.parametrize("length", [850, 4100])
@pytest.mark.parametrize("shape", sorted(LONG_NAME_SHAPES))
def test_any_depth_shapes_stay_under_the_stated_bound_on_long_names(shape, length):
    entries = long_name_entries(length, 10)
    assert all(len(name) == 255 for _, name, _ in entries)
    assert length - 300 <= len(entries[-1][0]) + 1 + len(entries[-1][1]) <= length
    outcome = _timed_in_child({"": LONG_NAME_SHAPES[shape]}, entries, 60)
    assert outcome is not None, f"{shape} at {length} characters did not finish within the time limit"
    assert outcome[1] == 0 and outcome[0] < ADVERSARIAL_SECONDS_PER_ENTRY * len(entries), (shape, length, outcome)


# ---------- Memory ----------

def _peak_increase(func):
    """Peak increase (bytes) in memory allocated by Python while func runs"""
    started = not tracemalloc.is_tracing()
    if started:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        result = func()
        return result, tracemalloc.get_traced_memory()[1] - before
    finally:
        if started:
            tracemalloc.stop()


def test_the_parse_cache_holds_at_most_its_size(tmp_path, monkeypatch):
    assert gitignore.PARSE_CACHE_SIZE == 4096
    monkeypatch.setattr(gitignore, "PARSE_CACHE_SIZE", 16)
    for i in range(40):
        directory = tmp_path / f"d{i}"
        directory.mkdir()
        (directory / ".gitignore").write_text(f"x{i}\n", encoding="utf-8")
        assert GitignoreIndex(tmp_path).ignores_path(f"d{i}/x{i}")
    assert len(gitignore._PARSE_CACHE) <= 16


def test_an_index_grows_linearly_with_the_text_it_reads():
    def build(count):
        texts = {f"g{i % 20}/d{i}": f"*.o{i}\n/b{i}/\n[Dd]ebug{i}/\nname{i}\n" for i in range(count)}
        texts[""] = realistic_patterns(200)
        index = GitignoreIndex.from_texts(texts)
        return sum(index.ignores_path(f"{rel}/name{i}") for i, rel in enumerate(texts) if rel)

    small = _peak_increase(lambda: build(500))[1]
    large = _peak_increase(lambda: build(2000))[1]
    assert large < 6 * small, (small, large)
    assert large < 8000 * 2000, large          # under 8 KB per directory of four patterns


def test_a_file_of_many_distinct_ranges_parses_in_bounded_memory():
    # A set's small ranges become members (review of 3544dd3, H1); a file whose sets could never all be admitted
    # (64 KB of lines of 168 distinct ranges of 256 code points each) keeps the ranges past the token cap as ranges
    line = "[" + "".join(chr(0x1000 + 256 * k) + "-" + chr(0x1000 + 256 * k + 255) for k in range(168)) + "]"
    text = (line + "\n") * (gitignore.MAX_FILE_BYTES // len(line.encode("utf-8")))
    parsed, peak = _peak_increase(lambda: parse_gitignore(text))
    assert len(parsed.patterns) > 40 and all(p.set_tokens == 168 for p in parsed.patterns)
    assert peak < 32 * 1024 * 1024, peak


def test_the_any_depth_states_of_an_index_are_kept_for_at_most_the_cache_size():
    index = GitignoreIndex.from_texts({"": "**/q/**\na/**/b\n"})
    for i in range(gitignore.STATE_CACHE_SIZE + 50):
        assert not index.ignores_entry(f"d/e{i}", "x", False)
    assert index.ignores_entry("a/c", "b", False) and index.ignores_entry("d/q", "x", False)
    assert len(index._states) <= gitignore.STATE_CACHE_SIZE
