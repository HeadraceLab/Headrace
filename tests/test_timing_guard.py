"""No test file outside the shared helper holds a timing loop of its own (F28).

A timing test measures through tests/_timing.py (the collector off while the clock runs, the fastest of five runs,
compared measurements taken in turn). The guard reads every tests/*.py but the helper and reports each timing loop:
a `for` or `while` loop whose body (not counting functions defined in it) subtracts something other than a number
from a clock reading, the clock being `time.perf_counter`, `monotonic`, `process_time`, `thread_time`, `time` (each
also as `*_ns`) or `timeit.default_timer`, called as `time.<name>()` or as a bare name after `from time import`; and
every use of `timeit.timeit`, `timeit.repeat` or `timeit.Timer`. It lets through a single measurement outside a loop
(the absolute bounds: a call that must return within N seconds, a timeout that must fire), a deadline loop
(`while time.monotonic() < deadline`), file times in a loop (`time.time() - 3600`), loops that call the helper, and
the loops of the tests listed in ABSOLUTE_ONLY below, which bound an absolute time and were left as they are (ruling
6 of F28); that list can only shrink: an entry that no longer holds a loop fails the guard as well.

The helper's assert_linear (K7 line L0, 2026-12-22; the linear-tests design, section 3 point 4) is the shared way a
test holds that work grows at most as its input: a test calls it, in a loop or not, and the loops that measure stay in the
helper, which the guard passes by.
"""
import ast
from pathlib import Path

import _timing

TESTS = Path(__file__).resolve().parent

_CLOCKS = {"perf_counter", "monotonic", "process_time", "thread_time", "time"}
CLOCKS = _CLOCKS | {name + "_ns" for name in _CLOCKS} | {"default_timer"}
TIMEIT = {"timeit", "repeat", "Timer"}

# (file, function): loops that only bound an absolute time, left as they were
# ABSOLUTE_ONLY counts the timing loops of the tests that bound an absolute time; an entry is added only by the lead,
# with a reason, seen by an independent look (L2).
ABSOLUTE_ONLY = {
    ("test_go_patterns.py", "_fastest"),
    ("test_jvm_packages.py", "test_resolution_takes_linear_time_in_the_length_of_the_names"),
    ("test_jvm_patterns.py", "_fastest"),
    ("test_php_patterns.py", "_fastest"),
    ("test_review9_iso_file_budget.py", "_fastest"),
    ("test_review9_util_9b_regex.py", "_best_seconds"),
    ("test_review_w4_freshness.py", "test_no_change_access_is_fast_on_1000_files"),
    ("test_rust_crates.py", "test_the_crate_model_takes_linear_time_in_the_number_of_files"),
    ("test_rust_crates.py", "test_resolution_takes_linear_time_in_the_number_of_files_and_the_length_of_the_paths"),
    ("test_rust_patterns.py", "_fastest"),
}


def _is_clock(node) -> bool:
    if not isinstance(node, ast.Call) or node.args or node.keywords:
        return False
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr in CLOCKS and isinstance(func.value, ast.Name) and func.value.id in ("time", "timeit")
    return isinstance(func, ast.Name) and func.id in CLOCKS - {"time"}


def _is_timeit(node) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in TIMEIT
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "timeit")


def _own_nodes(statements):
    """The nodes of statements, without the bodies of functions, lambdas and classes defined in them"""
    stack = list(statements)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield node
        stack.extend(ast.iter_child_nodes(node))


def _elapsed(node) -> bool:
    return (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub) and _is_clock(node.left)
            and not (isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float))))


def timing_loops(source: str) -> list:
    """[(function, line)] of the timing loops and timeit uses of source; function is "<module>" at the top level"""
    found = []

    def walk(node, owner):
        for child in ast.iter_child_nodes(node):
            name = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else owner
            if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                if any(_elapsed(inner) for inner in _own_nodes(child.body + child.orelse)):
                    found.append((owner, child.lineno))
            elif _is_timeit(child):
                found.append((owner, child.lineno))
            walk(child, name)
    walk(ast.parse(source), "<module>")
    return found


def test_no_test_file_outside_the_helper_holds_a_timing_loop():
    found = {}
    for path in sorted(TESTS.glob("*.py")):
        if path.name != "_timing.py":
            for owner, line in timing_loops(path.read_text(encoding="utf-8")):
                found.setdefault((path.name, owner), []).append(line)
    assert sorted(set(found) - ABSOLUTE_ONLY) == [], "measure through tests/_timing.py"
    assert sorted(ABSOLUTE_ONLY - set(found)) == [], "no loop left: remove the entry"


OFFENDERS = {
    "the old recipe": """
def _best(function, *args):
    times = []
    for _ in range(3):
        start = time.perf_counter()
        function(*args)
        times.append(time.perf_counter() - start)
    return min(times)
""",
    "a while loop and a bare clock": """
from time import monotonic
def test_x():
    n = best = 0
    while n < 5:
        began = monotonic()
        work()
        best = min(best, monotonic() - began)
        n += 1
""",
    "nested in a test, with nanoseconds": """
def test_x():
    def run(code):
        for _ in range(5):
            s = time.perf_counter_ns()
            f(code)
            yield time.perf_counter_ns() - s
""",
    "timeit": """
import timeit
def test_x():
    assert min(timeit.repeat(f, number=1, repeat=5)) < 1
""",
}

ALLOWED = {
    "a single measurement against an absolute bound": """
def test_x():
    start = time.perf_counter()
    f()
    assert time.perf_counter() - start < 2.0
""",
    "a deadline loop": """
def wait(condition):
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.05)
""",
    "file times in a loop": """
def test_x(paths):
    for path in paths:
        past = time.time() - 3600
        os.utime(path, (past, past))
""",
    "loops that call the helper": """
def test_x():
    for size in SIZES:
        small, large = fastest(f, size), fastest(f, 4 * size)
        assert large < 8 * max(small, 0.1)
""",
    "loops that call assert_linear": """
def test_x():
    for measure in (work(), cpu()):
        assert_linear(make, run, [1000, 4000, 16000], measure)
""",
}


def test_the_guard_finds_made_up_offenders():
    for name, source in OFFENDERS.items():
        assert timing_loops(source), name


def test_the_guard_lets_through_what_it_names():
    for name, source in ALLOWED.items():
        assert timing_loops(source) == [], name


def test_the_helper_the_guard_passes_by_holds_assert_linear_and_its_measures():
    """The guard sends every timing test to tests/_timing.py; there it finds the one assert_linear with the measures
    the lead ruled for K7 (work, kept, calls, cpu) and the refusal of work done in a child or a worker"""
    assert all(map(callable, (_timing.assert_linear, _timing.work, _timing.kept, _timing.calls)))
    assert _timing.cpu(floor=1).name == "CPU seconds of this process"
    assert _timing.ELSEWHERE == "the measured code used a child or a worker: say where the work runs"
