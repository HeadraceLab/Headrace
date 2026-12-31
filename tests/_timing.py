"""The one way the tests measure time (F28): the fastest of five runs, with the cyclic garbage collector off while the
clock runs.

Late in a full suite the test process holds a large heap, and a full collection that falls inside a measurement costs
time by the heap, not by the input; the standard library's `timeit` turns the collector off for the same reason. The
collector is left as it was found, also after an exception. A setup, when given, runs before each run off the clock and
with the collector as found, and its result is the measured function's first argument. Two measurements that are
compared with each other are taken in turn (a, b, a, b, ...) so that both see the same load.

The recipe of a timing test stays in the test: four times the input in at most 8 times the time, with the baseline
counted as at least 100 milliseconds (`large < 8 * max(small, 0.1)`), or the bound a comparison names.
tests/test_timing_guard.py keeps timing loops out of the other test files.

assert_linear(make, run, sizes, measure, where=...) is the shared way a test holds that work does not grow as the
square of its input or faster; what exactly it shows and what it cannot is said at assert_linear (the linear-tests
design of 2026-12-18, section 3 point 4, with the lead's refinements of 2026-12-19 and his rulings on K7 of
2026-12-22); the recipes written out at the sites move to it in the linear-tests wave. Its measures: work (a count the
product gives), kept (the size of what a structure keeps, read after run), calls (the calls of a named product
function, counted at each of its bindings, which the test names) and cpu (the CPU time of this process). The caller
says where the work runs; calls and cpu see this process only: they are refused for work elsewhere, and a run that used
one of the product's starts or worker clients (the doors of _Watch, which the STARTS of
tests/test_program_starts_listed.py keep complete) fails with the words of ELSEWHERE; a door outside the product
(os.system, a pool started before the measurement) is not watched. The measures of a child that is waited for and of a
worker are the linear-tests wave's.
"""
import functools
import gc
import importlib
import os
import subprocess
import sys
import threading
import time
from fractions import Fraction

RUNS = 5


def _measure(function, args, setup):
    """(seconds, result) of one call of function, the collector off while the clock runs"""
    if setup is not None:
        args = (setup(),) + args
    was = gc.isenabled()
    gc.disable()
    try:
        start = time.perf_counter()
        result = function(*args)
        seconds = time.perf_counter() - start
    finally:
        if was:
            gc.enable()
    return seconds, result


def fastest_and_result(function, *args, runs=RUNS, setup=None):
    """(the fastest of runs calls of function(*args), the result of the last call)"""
    best = result = None
    for _ in range(runs):
        seconds, result = _measure(function, args, setup)
        best = seconds if best is None else min(best, seconds)
    return best, result


def fastest(function, *args, runs=RUNS, setup=None):
    """The fastest of runs calls of function(*args), in seconds"""
    return fastest_and_result(function, *args, runs=runs, setup=setup)[0]


def in_turn(first, second, runs=RUNS):
    """(the fastest of first(), the fastest of second()), the calls taken in turn: first, second, first, second, ..."""
    best = [None, None]
    for _ in range(runs):
        for index, function in enumerate((first, second)):
            seconds, _ = _measure(function, (), None)
            best[index] = seconds if best[index] is None else min(best[index], seconds)
    return best[0], best[1]


# ---------- assert_linear: the shared way a test holds "linear" (the linear-tests design, section 3 point 4) ----------

# Where the product leaves the process, for the refusal of the measures that see only this process. A start of a
# program is seen at its one door (subprocess.Popen, which subprocess.run and its kin open; os.fork, os.posix_spawn and
# a multiprocessing start beside it). Work sent to a worker that is already running is seen at the worker's client.
# Every start of tests/test_program_starts_listed.py's STARTS is one of the two kinds below, and the helper's own tests
# hold that the two lists name exactly those starts: a new start fails there until it is placed.
# (module, function) of the start -> the client through which work reaches the worker it starts
WORKERS = {
    ("ts_worker.py", "TreeSitterWorker._ensure_started"): "headrace.ts_worker_io:_WorkerIO._send",
    # the one git that is asked question after question: the contents of a staged check (Contents), and the two cat-file
    # processes of the view of a side of git (cli_side_objects.Objects)
    ("git_runs.py", "Fed._start"): "headrace.git_runs:Fed.asked",
}
# The starts whose process is started and ended within one call: the door of the start sees them
CHILDREN_OF_THE_CALL = {
    ("baseline.py", "_asked_git"),
    ("core_second_opinion_run.py", "_started"),
    ("core_second_opinion_run_tree.py", "_taskkill"),
    ("git_runs.py", "git_answer"),
    ("parse_isolation.py", "python_child_check"),
    ("parse_isolation.py", "trial_parse"),
    ("repository_regex.py", "ask_limited_children"),
}
# Where the work of a run is done: the caller of assert_linear says it (where=), the helper never guesses (the
# linear-tests design, section 3, the lead's caution; his ruling on k7l0-7 of 2026-12-22)
THIS_PROCESS = "this process"
WHERE = (THIS_PROCESS, "a child that is waited for", "a worker")
ELSEWHERE = "the measured code used a child or a worker: say where the work runs"
BLIND = ("the {measure} sees this process only and cannot see work done in {where}; its measure there is the "
         "linear-tests wave's (a count of work, work or kept, sees it wherever it runs)")
# The rule of the sizes (k7l0-1): each size is at least 2 * margin times the one before it. There a value that grows as
# the square of the size exceeds the bound at least twice over (with no constant and no floor deciding the pair), and a
# line stays within it; closer sizes are refused. The rule of the constant (k7l0b-1) and of a fixed part (k7l0b-2) are
# at assert_linear.
STEP = 2
CLOSE = ("sizes {small} and {large} stand {ratio:g} apart, under {step:g} = {STEP} * the margin {margin:g}: at that "
         "step a square cannot be told from a line; make each size at least {step:g} times the one before")
TOO_LARGE = ("the constant {constant:g} is not below {limit:g}, the linear part of the bound of sizes {small} and "
             "{large} ({ratio:g} * the margin {margin:g} * {before:g}): with it a square could pass; give a constant "
             "below the linear part of every pair")
FEW_SIZES = ("a count needs three sizes or more: with two, a fixed part of the work can hide its growth (the "
             "differences of three sizes cancel it): {sizes}")
FLOOR_ONLY = ("every pair of sizes was decided by the floor of {floor!r} (the smaller value of each pair was under "
              "it): no growth was measured; grow the sizes until the smaller values pass the floor")
# The floor of CPU time, set by the load measurement of the linear-tests design, section 6 point 3, made on
# 2026-12-23 on the gate's machine (15 cores, Python 3.12; best of 3; alone, beside 6 and beside 12 busy processes).
# The largest time of a step of work in any condition over the smallest in any: 1.97 at 0.5 ms, 1.80 at 1 ms, 1.60 at
# 2 ms, 1.39 at 5 ms, 1.32 at 10 ms, 1.27 at 20 and at 50 ms, 1.28 at 100 ms; three real workloads (3.6 ms to 610 ms
# alone): 1.33 to 1.48. Below 10 ms a fixed disturbance of one to two milliseconds decides the ratio; from 10 ms up the
# spread no longer falls as the work grows, and its worst, 1.48, stands well under the margin of 2 that cpu gives.
CPU_FLOOR_SECONDS = 0.010


def _resolved(path: str):
    """(the owner, the attribute name) of "module:name" or "module:Class.name", the module imported"""
    module, _, qualified = path.partition(":")
    owner = importlib.import_module(module)
    *classes, name = qualified.split(".")
    for part in classes:
        owner = getattr(owner, part)
    return owner, name


def _own_value(owner, name):
    """What owner itself holds under name, the one reading of a binding for the watch and for calls: a class's own dict
    entry (a staticmethod or classmethod stays what it is), a module's attribute (None when it has none). A class that
    only inherits the name holds no binding of it: refused, so that nothing is left in its dict afterwards"""
    if isinstance(owner, type):
        assert name in owner.__dict__, f"{owner.__qualname__} does not hold {name} itself: name the class that does"
        return owner.__dict__[name]
    return getattr(owner, name, None)


def _function_of(value):
    """The function a binding holds: the function inside a staticmethod or classmethod, else the value"""
    return value.__func__ if isinstance(value, (staticmethod, classmethod)) else value


def _in_its_kind(value, function):
    """function, to stand where value stood, in value's kind (a staticmethod stays a staticmethod)"""
    return type(value)(function) if isinstance(value, (staticmethod, classmethod)) else function


class _Watch:
    """While it is entered, every door out of the process records its use in self.used (the doors are put back on
    exit, also after an exception); the call itself still goes through, so that product code that catches an
    exception cannot hide the use"""

    def __init__(self):
        self.used = []
        self._put_back = []

    def _wrap(self, owner, name, label):
        held = _own_value(owner, name)
        original = _function_of(held)
        used = self.used

        @functools.wraps(original)
        def door(*args, **kwargs):
            used.append(label)
            return original(*args, **kwargs)
        setattr(owner, name, _in_its_kind(held, door))
        self._put_back.append((owner, name, held))

    def __enter__(self):
        import multiprocessing.process
        try:
            self._wrap(subprocess.Popen, "__init__", "a child (subprocess.Popen)")
            for name in ("fork", "posix_spawn", "posix_spawnp"):
                if hasattr(os, name):
                    self._wrap(os, name, f"a child (os.{name})")
            self._wrap(multiprocessing.process.BaseProcess, "start", "a child (multiprocessing)")
            for client in WORKERS.values():
                owner, name = _resolved(client)
                self._wrap(owner, name, f"a worker ({client})")
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_):
        while self._put_back:
            owner, name, held = self._put_back.pop()
            setattr(owner, name, held)
        return False


class _Unwatched:
    """The watch of a measure that does not see this process only: it watches nothing"""
    used = ()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class _Measure:
    """What assert_linear reads at each size. name says it in a failure; own_process says that the value sees only
    this process, so the work must run here (where=THIS_PROCESS) and a use of a child or a worker during run is
    refused; margin is the bound's default: value(m) <= m / n * margin * max(value(n), floor) + constant"""
    own_process = False
    exact = False
    margin = 1
    floor = 0

    def values(self, make, run, sizes):
        return [self.take(make, run, size) for size in sizes]

    def _watched(self):
        """A watch of the doors out of the process for a measure of this process only, else one that watches nothing"""
        return _Watch() if self.own_process else _Unwatched()

    @staticmethod
    def _refuse(watch):
        assert not watch.used, f"{ELSEWHERE} ({', '.join(sorted(set(watch.used)))})"

    def _run(self, run, made):
        with self._watched() as watch:
            result = run(made)
        self._refuse(watch)
        return result


class _Count(_Measure):
    exact = True  # a count: the same at every run, so the differences of its values are judged too

    def __init__(self, name, read):
        self.name, self.read = name, read

    def take(self, make, run, size):
        made = make(size)
        return self.read(made, self._run(run, made))


def work(read=None):
    """A count of work the product gives: read(made, result) after run, or the result of run itself"""
    return _Count("work", read or (lambda made, result: result))


def kept(read):
    """The size of what a structure keeps, read(made, result) after run (the lead's ruling 2 of 2026-12-22: entries,
    not bytes; no tracemalloc)"""
    return _Count("kept", read)


class _Calls(_Measure):
    """The calls of a named product function, counted by a wrapper put at each of its bindings (the lead's ruling 3 of
    2026-12-22). The test names every binding, the defining one too, as "module:name" or "module:Class.name"; a
    binding in a class is read in the class's own dict and wrapped in its kind (a staticmethod stays one), as the watch
    does. The measure fails on a listed binding that does not hold the function, and on a module-level binding of it
    the list does not name, looked for in every loaded module of the function's top package before the runs and after
    them (a binding made during a run holds the wrapper and is found as well). A binding the search cannot see (a
    class attribute other than the listed ones, a default argument, a closure, a container) is not counted: name the
    function where it is bound by name. The count sees this process only, so a child or a worker used during run is
    refused."""
    own_process = True
    exact = True

    def __init__(self, function, bindings):
        self.name = f"calls of {function}"
        self.function, self.bindings = function, tuple(bindings)

    def _found(self, held):
        """The "module:name" bindings of the top package of the function that hold one of held"""
        top = self.function.partition(":")[0].split(".")[0]
        found = set()
        for name, module in list(sys.modules.items()):
            if module is None or not (name == top or name.startswith(top + ".")):
                continue
            for attribute, value in list(vars(module).items()):
                if any(value is item for item in held):
                    found.add(f"{name}:{attribute}")
        return found

    def values(self, make, run, sizes):
        held = _own_value(*_resolved(self.function))
        original = _function_of(held)
        assert callable(original) and not isinstance(held, property), f"{self.function} is no function to count"
        for binding in self.bindings:
            assert _function_of(_own_value(*_resolved(binding))) is original, \
                f"the list names a binding that does not hold {self.function}: {binding}"
        unnamed = self._found((original,)) - set(self.bindings)
        assert not unnamed, f"{self.function} is bound at a place the list does not name: {', '.join(sorted(unnamed))}"
        counted, lock = [0], threading.Lock()

        @functools.wraps(original)
        def counter(*args, **kwargs):
            with lock:
                counted[0] += 1
            return original(*args, **kwargs)
        places = [(place, attribute, _own_value(place, attribute))
                  for place, attribute in (_resolved(binding) for binding in self.bindings)]
        try:
            for place, attribute, value in places:
                setattr(place, attribute, _in_its_kind(value, counter))
            values = []
            for size in sizes:
                made = make(size)
                counted[0] = 0
                self._run(run, made)
                values.append(counted[0])
            unnamed = self._found((original, counter)) - set(self.bindings)
        finally:
            for place, attribute, value in places:
                setattr(place, attribute, value)
        assert not unnamed, f"{self.function} is bound at a place the list does not name: {', '.join(sorted(unnamed))}"
        return values


def calls(function, bindings):
    """The number of calls of function ("module:name" or "module:Class.name", where it is defined), counted at every
    binding listed"""
    return _Calls(function, bindings)


class _Cpu(_Measure):
    """The CPU time of this process (time.process_time, every thread of it), the best of runs, the collector off while
    the clock runs; make runs off the clock before each run. Work in a child or a worker is refused (the design's
    section 6 point 2). margin 2, so sizes step by at least 4: four times the input in at most eight times the time.
    make must give, at every run, content no earlier run has shown the product: a cache of the product keyed on
    content (an lru_cache, a parse cache keyed by text) would answer runs 2 and 3, and the best run would time a
    lookup (tests/test_timing_assert_linear.py shows both). The helper does not refuse a first run far above the best:
    every first run pays for imports and cold caches of its own, so that refusal would mostly raise false alarms"""
    name = "CPU seconds of this process"
    own_process = True
    margin = 2

    def __init__(self, floor, clock, runs):
        self.floor, self.clock, self.runs = floor, clock, runs

    def take(self, make, run, size):
        best = None
        for _ in range(self.runs):
            made = make(size)
            was = gc.isenabled()
            with self._watched() as watch:  # the doors are set before the clock starts and put back after it stops
                gc.disable()
                try:
                    start = self.clock()
                    run(made)
                    seconds = self.clock() - start
                finally:
                    if was:
                        gc.enable()
            self._refuse(watch)
            best = seconds if best is None else min(best, seconds)
        return best


def cpu(floor=None, clock=time.process_time, runs=3):
    """CPU time of this process; floor is the baseline the bound counts at least (CPU_FLOOR_SECONDS when None)"""
    return _Cpu(CPU_FLOOR_SECONDS if floor is None else floor, clock, runs)


def assert_linear(make, run, sizes, measure, *, where, margin=None, constant=None):
    """Hold, by the measure (work, kept, calls or cpu) and for work done where the caller says (where: one of WHERE),
    that run(make(size)) does not grow as the square of the size or faster. For each two sizes in turn, n then m:
    value(m) <= m / n * margin * max(value(n), floor) + constant, compared exactly (a value on the bound passes), margin
    and constant the measure's own when not given (a count: 1 and 0; CPU time: 2 and 0).

    What it shows: sizes step by r >= 2 * margin, so a value growing as n^e passes a pair only if
    r^e <= r * margin, that is e <= 1 + log(margin) / log(r): a count (margin 1) passes nothing above a line, cpu's
    default (margin 2, step 4) passes up to n^1.5, and a square fails at every step accepted. A fixed part of the
    work: for a count, three sizes are required and the differences of consecutive values are judged as well
    (d2 <= q * margin * d1, q the ratio of the differences of the sizes), which a fixed part cancels; for cpu the
    caller must ensure that no fixed part dominates the values at the sizes given, which the helper cannot know.
    The rule of the constant (k7l0b-1): a constant must be below the linear part of every pair's bound,
    ratio * margin * max(before, floor); then a square still fails, since at a step r >= 2 * margin it reaches
    r * r * before >= 2 * r * margin * before > the bound.

    Refused, each with its reason: a measure of this process (calls, cpu) where the work runs elsewhere; a margin under
    1 (it fails a line); sizes that are not positive or closer than STEP * margin; a count with fewer than three sizes;
    a constant below zero or not below the linear part of a pair; values that are all zero, or pairs that the floor
    decided every one (nothing was measured). Returns [(size, value)] for an exact bound the test holds besides"""
    if where not in WHERE:
        raise ValueError(f"where is one of {WHERE}, not {where!r}")
    assert not (measure.own_process and where != THIS_PROCESS), BLIND.format(measure=measure.name, where=where)
    sizes = list(sizes)
    if len(sizes) < 2 or sizes[0] <= 0 or any(later <= earlier for earlier, later in zip(sizes, sizes[1:])):
        raise ValueError(f"assert_linear needs at least two positive sizes, each larger than the one before: {sizes}")
    if measure.exact and len(sizes) < 3:
        raise ValueError(FEW_SIZES.format(sizes=sizes))
    margin = Fraction(measure.margin if margin is None else margin)
    constant = Fraction(0 if constant is None else constant)
    if margin < 1:
        raise ValueError(f"a margin under 1 fails a line: {float(margin):g}")
    if constant < 0:
        raise ValueError(f"a constant below zero fails a line: {float(constant):g}")
    for small, large in zip(sizes, sizes[1:]):
        ratio = Fraction(large) / Fraction(small)
        if ratio < STEP * margin:
            raise ValueError(CLOSE.format(small=small, large=large, ratio=float(ratio), step=float(STEP * margin),
                                          STEP=STEP, margin=float(margin)))
    values = measure.values(make, run, sizes)
    assert any(values), f"the {measure.name} saw nothing at any size {sizes}: nothing was measured"
    floor = Fraction(measure.floor)
    assert not floor or any(Fraction(before) >= floor for before in values[:-1]), FLOOR_ONLY.format(floor=measure.floor)
    pairs = list(zip(zip(sizes, values), zip(sizes[1:], values[1:])))
    for (small, before), (large, after) in pairs:
        ratio = Fraction(large) / Fraction(small)
        limit = ratio * margin * max(Fraction(before), floor)
        if constant and constant >= limit:
            raise ValueError(TOO_LARGE.format(constant=float(constant), limit=float(limit), small=small, large=large,
                                              ratio=float(ratio), margin=float(margin), before=float(before)))
    for (small, before), (large, after) in pairs:
        bound = Fraction(large) / Fraction(small) * margin * max(Fraction(before), floor) + constant
        assert Fraction(after) <= bound, (f"not linear: {measure.name} {after!r} at size {large} after {before!r} at "
                                          f"size {small} (the bound is {float(bound)!r})")
    if measure.exact:
        for (s0, v0), (s1, v1), (s2, v2) in zip(zip(sizes, values), zip(sizes[1:], values[1:]),
                                               zip(sizes[2:], values[2:])):
            q = Fraction(s2 - s1) / Fraction(s1 - s0)
            assert v2 - v1 <= q * margin * (v1 - v0), (
                f"not linear: {measure.name} grew by {v2 - v1!r} from size {s1} to {s2} after {v1 - v0!r} from size "
                f"{s0} to {s1} (the bound of the differences is {float(q * margin * (v1 - v0))!r}; a fixed part of the "
                f"work cancels in them)")
    return list(zip(sizes, values))
