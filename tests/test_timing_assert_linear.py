"""The helper assert_linear of tests/_timing.py (K7 line L0, 2026-12-22): the linear-tests design of 2026-12-18
(section 3 point 4; section 6 points 2 and 4) with the lead's rulings 1 to 3 on K7, and the mend of the look at the
line (k7l0-1, -3, -6, -7, -10, -x1).

What it holds, each "holds" with a twin that refuses:
- work, kept, calls and cpu each hold a linear run and refuse a quadratic one, at the closest step of sizes they
  accept (STEP * margin: 2 for a count, 4 for CPU time); a closer step is refused with its reason, never passed; a
  value exactly on the bound passes and the least value above it fails (the comparison is exact);
- calls counts a named function at every binding the test lists, fails on a binding the list does not name (found
  before the runs and after them, a binding made during a run included) and on a listed one that does not hold the
  function, keeps a staticmethod or classmethod what it is, and puts every binding back;
- cpu takes its floor from CPU_FLOOR_SECONDS (10 ms, set by the design's load measurement of 2026-12-23) or from the
  test, and a run whose every pair the floor decided is refused (nothing was measured);
- the caller says where the work runs: a measure of this process is refused for work in a child or a worker, and
  refuses a run that hides quadratic work in a child or in a worker started before the measurement (the two mutants
  of the design's section 6 point 2); without the watch the same mutants pass while the work they hide exceeds the
  bound, which is the blindness the refusal closes;
- every start of tests/test_program_starts_listed.py is placed as a worker (with its client) or a child of the call.
The CPU tests of the arithmetic run on a clock of the test's own, so their verdict does not depend on the machine's
load; the mutants' children and worker do at most two thirds of a second of work each (the square of the size times
SECONDS, by their own clock).
"""
import multiprocessing.process
import os
import queue
import subprocess
import sys
import types

import pytest

import _timing
from _timing import THIS_PROCESS, assert_linear, calls, cpu, kept, work

HERE = THIS_PROCESS


# ---------- work and kept ----------

def test_work_holds_a_linear_count():
    values = assert_linear(lambda n: n, lambda n: 3 * n + 5, [100, 400, 1600], work(), where=HERE)
    assert values == [(100, 305), (400, 1205), (1600, 4805)]


def test_work_refuses_a_quadratic_count():
    with pytest.raises(AssertionError, match="not linear: work 160000 at size 400 after 10000 at size 100"):
        assert_linear(lambda n: n, lambda n: n * n, [100, 400, 1600], work(), where=HERE)


def test_work_reads_the_count_from_what_was_made_and_the_result():
    def run(made):
        made["steps"] = 2 * made["size"]
        return None
    assert_linear(lambda n: {"size": n}, run, [10, 40, 160], work(lambda made, result: made["steps"]), where=HERE)
    with pytest.raises(AssertionError, match="not linear: work"):
        assert_linear(lambda n: {"size": n}, lambda made: made["size"] ** 2, [10, 40, 160],
                      work(lambda made, result: result), where=HERE)


def _store_size(made, store):
    return sum(len(kept) for kept in store.values())


def _chain(n):
    return {node: (node + 1,) for node in range(n)}  # each node keeps the next one


def _closures(n):
    return {node: frozenset(range(node + 1, n)) for node in range(n)}  # each node of a chain keeps all it reaches


def test_kept_holds_a_store_that_grows_with_the_input():
    assert_linear(lambda n: n, _chain, [50, 200, 800], kept(_store_size), where=HERE)


def test_kept_refuses_a_store_that_keeps_a_closure_per_node():
    with pytest.raises(AssertionError, match="not linear: kept"):
        assert_linear(lambda n: n, _closures, [50, 200, 800], kept(_store_size), where=HERE)


def test_a_constant_is_given_by_the_test():
    with pytest.raises(AssertionError, match="not linear"):
        assert_linear(lambda n: n, lambda n: n - 10, [100, 400, 1600], work(), where=HERE)
    assert_linear(lambda n: n, lambda n: n - 10, [100, 400, 1600], work(), where=HERE, constant=30)


def test_the_sizes_are_at_least_two_and_grow():
    for sizes in ([100], [100, 100], [400, 100]):
        with pytest.raises(ValueError, match="at least two positive sizes, each larger than the one before"):
            assert_linear(lambda n: n, lambda n: n, sizes, work(), where=HERE)


def test_a_measure_that_saw_nothing_proves_nothing():
    with pytest.raises(AssertionError, match="saw nothing at any size"):
        assert_linear(lambda n: n, lambda n: 0, [100, 400, 1600], work(), where=HERE)


# ---------- k7l0-1: the step of the sizes, measure by measure ----------

def test_a_count_refuses_a_square_at_a_step_of_two_and_passes_a_line_exactly_on_its_bound():
    """At a step of 2 (the closest a count accepts) a square is twice its bound; a line of 3n is exactly on it"""
    with pytest.raises(AssertionError, match="not linear: work 40000 at size 200 after 10000 at size 100"):
        assert_linear(lambda n: n, lambda n: n * n, [100, 200, 400], work(), where=HERE)
    values = assert_linear(lambda n: n, lambda n: 3 * n, [100, 200, 400], work(), where=HERE)
    assert values == [(100, 300), (200, 600), (400, 1200)]
    with pytest.raises(AssertionError, match="not linear"):
        assert_linear(lambda n: n, lambda n: 3 * n + (n == 400), [100, 200, 400], work(), where=HERE)


def test_kept_refuses_a_square_at_a_step_of_two():
    with pytest.raises(AssertionError, match="not linear: kept"):
        assert_linear(lambda n: n, _closures, [100, 200, 400], kept(_store_size), where=HERE)
    assert_linear(lambda n: n, _chain, [100, 200, 400], kept(_store_size), where=HERE)


@pytest.mark.parametrize("measure", [work(), kept(lambda made, result: result)], ids=["work", "kept"])
@pytest.mark.parametrize("sizes", [[100, 150, 300], [100, 199, 400], [100, 200, 300]])
def test_a_count_refuses_sizes_closer_than_a_step_of_two(measure, sizes):
    with pytest.raises(ValueError, match="at that step a square cannot be told from a line"):
        assert_linear(lambda n: n, lambda n: n * n, sizes, measure, where=HERE)


def test_a_margin_of_the_test_raises_the_step_with_it():
    """margin 2 asks a step of 4: at a step of 2 a square would be exactly on the bound, so it is refused"""
    with pytest.raises(ValueError, match="stand 2 apart, under 4 = 2 \\* the margin 2"):
        assert_linear(lambda n: n, lambda n: n * n, [100, 200, 800], work(), where=HERE, margin=2)
    with pytest.raises(AssertionError, match="not linear"):
        assert_linear(lambda n: n, lambda n: n * n, [100, 400, 1600], work(), where=HERE, margin=2)
    with pytest.raises(ValueError, match="a margin under 1 fails a line"):
        assert_linear(lambda n: n, lambda n: n, [100, 400, 1600], work(), where=HERE, margin=0.5)


class Clock:
    """A clock the run moves by the seconds it stands for; make sets it back to zero before each run, so that a
    measured value is exactly what the run added"""

    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def make(self, n):
        self.now = 0.0
        return n


def _cpu_of(seconds, floor=0.001):
    """(make, run, measure) of a run that takes seconds(n) on a clock of the test's own"""
    clock = Clock()

    def run(n):
        clock.now += seconds(n)
    return clock.make, run, cpu(floor=floor, clock=clock)


@pytest.mark.parametrize("sizes", [[100, 200], [100, 150], [100, 300], [100, 400, 1000]])
def test_cpu_refuses_sizes_closer_than_a_step_of_four(sizes):
    make, run, measure = _cpu_of(lambda n: n * n * 1e-7)
    with pytest.raises(ValueError, match="at that step a square cannot be told from a line"):
        assert_linear(make, run, sizes, measure, where=HERE)


def test_cpu_refuses_a_square_at_a_step_of_four_and_passes_a_value_exactly_on_its_bound():
    make, run, measure = _cpu_of(lambda n: n * n * 1e-7)
    with pytest.raises(AssertionError, match="not linear: CPU seconds of this process"):
        assert_linear(make, run, [1000, 4000], measure, where=HERE)
    table = {100: 0.125, 400: 1.0}  # 1.0 = 4 * 2 * 0.125: exactly the bound
    make, run, measure = _cpu_of(table.__getitem__)
    assert assert_linear(make, run, [100, 400], measure, where=HERE) == [(100, 0.125), (400, 1.0)]
    table[400] = 1.0000000000000002  # the next float above the bound
    with pytest.raises(AssertionError, match="not linear"):
        assert_linear(make, run, [100, 400], measure, where=HERE)


# ---------- calls ----------

PRODUCT = "_k7_fake_package.product:matches"


@pytest.fixture
def package(monkeypatch):
    """A package of two modules: product defines matches, user binds it by name and calls it in scan"""
    top = types.ModuleType("_k7_fake_package")
    product = types.ModuleType("_k7_fake_package.product")
    user = types.ModuleType("_k7_fake_package.user")

    def matches(pattern, name):
        return pattern == name
    product.matches = matches
    user.matches = matches

    def scan(names, pairs):
        if pairs:
            return [user.matches(a, b) for a in names for b in names]
        return [user.matches(a, a) for a in names]
    user.scan = scan
    for module in (top, product, user):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    return types.SimpleNamespace(top=top, product=product, user=user, matches=matches)


BOTH = ["_k7_fake_package.product:matches", "_k7_fake_package.user:matches"]


def test_calls_counts_the_function_at_every_binding(package):
    values = assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, False), [10, 40, 160],
                           calls(PRODUCT, BOTH), where=HERE)
    assert values == [(10, 10), (40, 40), (160, 160)]


def test_calls_refuses_a_quadratic_number_of_calls(package):
    with pytest.raises(AssertionError, match="not linear: calls of _k7_fake_package.product:matches 1600 at size 40"):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, True), [10, 40, 160],
                      calls(PRODUCT, BOTH), where=HERE)


def test_calls_refuses_a_square_at_a_step_of_two_and_sizes_closer(package):
    with pytest.raises(AssertionError, match="not linear: calls"):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, True), [10, 20, 40],
                      calls(PRODUCT, BOTH), where=HERE)
    with pytest.raises(ValueError, match="at that step a square cannot be told from a line"):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, True), [10, 15, 30],
                      calls(PRODUCT, BOTH), where=HERE)
    assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, False), [10, 20, 40],
                  calls(PRODUCT, BOTH), where=HERE)


def test_calls_fails_on_a_binding_the_list_does_not_name(package):
    with pytest.raises(AssertionError, match="bound at a place the list does not name: _k7_fake_package.user:matches"):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, False), [10, 40, 160],
                      calls(PRODUCT, [BOTH[0]]), where=HERE)


def test_calls_fails_on_a_binding_made_during_a_run(package, monkeypatch):
    def run(names):
        late = types.ModuleType("_k7_fake_package.late")
        late.matches = package.user.matches  # an import of the function made while the runs go on
        monkeypatch.setitem(sys.modules, late.__name__, late)
        return package.user.scan(names, False)
    with pytest.raises(AssertionError, match="bound at a place the list does not name: _k7_fake_package.late:matches"):
        assert_linear(lambda n: list(range(n)), run, [10, 40, 160], calls(PRODUCT, BOTH), where=HERE)


def test_calls_fails_on_a_listed_binding_that_does_not_hold_the_function(package):
    package.user.other = len
    with pytest.raises(AssertionError, match="names a binding that does not hold .*: _k7_fake_package.user:other"):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, False), [10, 40, 160],
                      calls(PRODUCT, BOTH + ["_k7_fake_package.user:other"]), where=HERE)


def test_calls_puts_every_binding_back_after_a_failure(package):
    with pytest.raises(AssertionError):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, True), [10, 40, 160],
                      calls(PRODUCT, BOTH), where=HERE)
    assert package.product.matches is package.matches and package.user.matches is package.matches


STATIC = "headrace.checkers.coverage:TestCoverageChecker.expected_test_names"


def test_calls_counts_a_staticmethod_of_the_product_and_keeps_it_one():
    """k7l0-3: the product calls it through an instance (coverage.py, self.expected_test_names(name)); counted, the
    instance still calls it without itself, and afterwards the class holds the same staticmethod"""
    from headrace.checkers.coverage import TestCoverageChecker
    held = TestCoverageChecker.__dict__["expected_test_names"]
    checker = TestCoverageChecker.__new__(TestCoverageChecker)

    def run(names):
        return [checker.expected_test_names(name) for name in names]
    values = assert_linear(lambda n: [f"src/m{i}.py" for i in range(n)], run, [10, 40, 160], calls(STATIC, [STATIC]),
                           where=HERE)
    assert values == [(10, 10), (40, 40), (160, 160)]
    assert TestCoverageChecker.__dict__["expected_test_names"] is held and isinstance(held, staticmethod)


def test_calls_keeps_a_classmethod_one_and_refuses_an_inherited_binding_and_a_property(monkeypatch):
    module = types.ModuleType("_k7_fake_classes")

    class Base:
        @classmethod
        def build(cls, name):
            return (cls.__name__, name)

        @property
        def size(self):
            return 1

    class Child(Base):
        pass
    module.Base, module.Child = Base, Child
    monkeypatch.setitem(sys.modules, module.__name__, module)
    build = "_k7_fake_classes:Base.build"
    values = assert_linear(lambda n: n, lambda n: [Child.build(i) for i in range(n)], [10, 40, 160],
                           calls(build, [build]), where=HERE)
    assert values == [(10, 10), (40, 40), (160, 160)] and Child.build(1) == ("Child", 1)
    assert isinstance(Base.__dict__["build"], classmethod) and "build" not in Child.__dict__
    with pytest.raises(AssertionError, match="Child does not hold build itself"):
        assert_linear(lambda n: n, lambda n: n, [10, 40, 160], calls("_k7_fake_classes:Child.build", []), where=HERE)
    with pytest.raises(AssertionError, match="is no function to count"):
        assert_linear(lambda n: n, lambda n: n, [10, 40, 160], calls("_k7_fake_classes:Base.size", []), where=HERE)


# ---------- cpu, on a clock of the test's own ----------

def test_cpu_holds_a_linear_time():
    make, run, measure = _cpu_of(lambda n: n * 0.001, floor=0.01)
    assert_linear(make, run, [100, 400, 1600], measure, where=HERE)


def test_cpu_refuses_a_quadratic_time():
    make, run, measure = _cpu_of(lambda n: n * n * 0.00001, floor=0.01)
    with pytest.raises(AssertionError, match="not linear: CPU seconds of this process"):
        assert_linear(make, run, [100, 400], measure, where=HERE)


def test_cpu_counts_a_fast_baseline_as_its_floor_but_not_every_pair():
    """k7l0-6: a pair whose smaller value is under the floor is bounded by the floor; when the floor decided every
    pair, nothing was measured and the run is refused"""
    table = {100: 0.001, 400: 0.02, 1600: 0.08}
    make, run, measure = _cpu_of(table.__getitem__, floor=0.01)
    assert_linear(make, run, [100, 400, 1600], measure, where=HERE)
    with pytest.raises(AssertionError, match="every pair of sizes was decided by the floor of 0.01"):
        assert_linear(make, run, [100, 400], measure, where=HERE)


def test_cpu_takes_the_best_of_its_runs():
    clock = Clock()
    seen = []

    def run(n):
        seen.append(n)
        clock.now += n * (10 if len(seen) % 3 == 1 else 1)  # the first run of each size is slow
    values = assert_linear(clock.make, run, [10, 40], cpu(floor=1, clock=clock, runs=3), where=HERE)
    assert values == [(10, 10), (40, 40)] and len(seen) == 6


def test_cpu_takes_the_measured_floor_or_the_test_s_own(monkeypatch):
    """The floor of CPU time is measured (the linear-tests design, section 6 point 3; 2026-12-23): 10 ms, and cpu
    takes it unless the test gives its own"""
    assert _timing.CPU_FLOOR_SECONDS == 0.010
    assert cpu().floor == 0.010 and cpu(floor=0.5).floor == 0.5
    assert not hasattr(_timing, "NO_FLOOR")  # the wait for the measurement is over: its words are gone
    monkeypatch.setattr(_timing, "CPU_FLOOR_SECONDS", 0.25)
    assert cpu().floor == 0.25


# ---------- where the work runs (k7l0-7) and the doors out of the process: the mutants of section 6 point 2 ----------

def test_the_caller_says_where_the_work_runs():
    with pytest.raises(TypeError):
        assert_linear(lambda n: n, lambda n: n, [10, 40], work())  # where= is required: the helper never guesses
    with pytest.raises(ValueError, match="where is one of"):
        assert_linear(lambda n: n, lambda n: n, [10, 40], work(), where="somewhere")


@pytest.mark.parametrize("where", _timing.WHERE[1:])
def test_a_measure_of_this_process_is_refused_for_work_elsewhere_and_a_count_is_not(where, package):
    make, run, measure = _cpu_of(lambda n: n * 0.001)
    with pytest.raises(AssertionError, match=f"the CPU seconds of this process sees this process only and cannot see "
                                             f"work done in {where}"):
        assert_linear(make, run, [10, 40], measure, where=where)
    with pytest.raises(AssertionError, match=f"cannot see work done in {where}"):
        assert_linear(lambda n: list(range(n)), lambda names: package.user.scan(names, False), [10, 40],
                      calls(PRODUCT, BOTH), where=where)
    assert_linear(lambda n: n, lambda n: n, [10, 40, 160], work(), where=where)
    assert_linear(lambda n: n, _chain, [10, 40, 160], kept(_store_size), where=where)


# The work a mutant hides is CPU time by the clock of the process that does it: the square of the size times SECONDS,
# so its amount is set here and not by the speed of a loop. The work before was a sum over a range of the square: in
# the three lone runs of the timed tests in the whole pregate of 2026-12-23 it gave the child 0.10 to 0.11 s at the
# larger size against a bound of 0.065 s (this process's own part at the small size was about 8 ms there; why it was
# that large there was not looked into), under twice the bound, and the test of the child failed three times of three
SECONDS = 4e-8
SQUARE = f"""import sys, time
end = int(sys.argv[1]) ** 2 * {SECONDS!r}
while time.process_time() < end:
    pass
"""
WORKER = f"""import sys, time
for line in sys.stdin:
    began = time.process_time()
    end = began + int(line) ** 2 * {SECONDS!r}
    while time.process_time() < end:
        pass
    sys.stdout.write(repr(time.process_time() - began) + "\\n")
    sys.stdout.flush()
"""
OWN_WORK = 200_000  # a constant own-process part of each mutant's run, so that its CPU time is steady


def in_a_child(n):
    """The mutant that hides quadratic work in a child"""
    sum(range(OWN_WORK))
    subprocess.run([sys.executable, "-c", SQUARE, str(n)], check=True, stdin=subprocess.DEVNULL)


@pytest.fixture
def worker():
    """A worker started before any measurement, as the tree-sitter worker is, reached through the product's client;
    seconds holds the CPU time the worker reports for each request"""
    from headrace import ts_worker_io
    proc = subprocess.Popen([sys.executable, "-c", WORKER], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    # caps: where _send hands the limit of the answer it asks for to the slot's reader (line K8 L1); none reads it here
    slot = types.SimpleNamespace(proc=proc, caps=queue.Queue())
    seconds = []

    def in_the_worker(n):
        """The mutant that hides quadratic work in a worker"""
        sum(range(OWN_WORK))
        ts_worker_io._WorkerIO._send(None, slot, f"{n}\n".encode("ascii"), "the worker ended",
                                     ts_worker_io.answer_limit_bytes(0))
        seconds.append(float(proc.stdout.readline()))
    in_the_worker.seconds = seconds
    try:
        yield in_the_worker
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def blind():
    """The CPU time of this process with no watch of the doors: what the refusal guards against"""
    measure = cpu(floor=0.000001)
    measure.own_process = False
    return measure


def test_cpu_refuses_work_hidden_in_a_child():
    with pytest.raises(AssertionError, match="the measured code used a child or a worker: say where the work runs "
                                             r"\(.*a child \(subprocess\.Popen\)"):
        assert_linear(lambda n: n, in_a_child, [100, 400], cpu(floor=0.05), where=HERE)


def test_cpu_refuses_work_hidden_in_a_worker(worker):
    with pytest.raises(AssertionError, match="the measured code used a child or a worker: say where the work runs "
                                             r"\(a worker \(headrace.ts_worker_io:_WorkerIO._send\)\)"):
        assert_linear(lambda n: n, worker, [100, 400], cpu(floor=0.05), where=HERE)


def test_without_the_watch_the_cpu_time_of_this_process_is_blind_to_the_child():
    """k7l0-x1: the blind measure passes the mutant on a bound its own values decide (the floor is far below them),
    while the child's own CPU time at the larger size, which the bound would fail, is several times that bound"""
    (small, own_small), _ = assert_linear(lambda n: n, in_a_child, [1000, 4000], blind(), where=HERE)
    bound = 4 * 2 * own_small
    before = os.times()
    in_a_child(4000)
    after = os.times()
    child = (after.children_user + after.children_system) - (before.children_user + before.children_system)
    assert child > 2 * bound, (child, bound)


def test_without_the_watch_the_cpu_time_of_this_process_is_blind_to_the_worker(worker):
    (small, own_small), _ = assert_linear(lambda n: n, worker, [1000, 4000], blind(), where=HERE)
    bound = 4 * 2 * own_small
    assert worker.seconds[-1] > 2 * bound, (worker.seconds, bound)  # the worker's own CPU time at the larger size


def test_calls_refuses_a_count_taken_where_a_child_was_used(package):
    def run(names):
        in_a_child(10)
        return package.user.scan(names, False)
    with pytest.raises(AssertionError, match="the measured code used a child or a worker"):
        assert_linear(lambda n: list(range(n)), run, [10, 40, 160], calls(PRODUCT, BOTH), where=HERE)


def test_work_and_kept_do_not_watch_the_doors():
    """A count the product gives says what it counts wherever the work ran"""
    def run(n):
        in_a_child(10)
        return n
    assert_linear(lambda n: n, run, [10, 40, 160], work(), where=HERE)
    assert_linear(lambda n: n, run, [10, 40, 160], kept(lambda made, result: result), where=HERE)


def test_the_watch_sets_every_door_and_puts_it_back_after_an_exception():
    from headrace import git_runs, ts_worker_io
    doors = [(subprocess.Popen, "__init__"), (multiprocessing.process.BaseProcess, "start"),
             (ts_worker_io._WorkerIO, "_send"), (git_runs.Fed, "asked")]
    doors += [(os, name) for name in ("fork", "posix_spawn", "posix_spawnp") if hasattr(os, name)]
    before = [getattr(owner, name) for owner, name in doors]
    with pytest.raises(KeyError):
        with _timing._Watch():
            assert all(getattr(owner, name) is not door for (owner, name), door in zip(doors, before))
            raise KeyError("in the run")
    assert [getattr(owner, name) for owner, name in doors] == before


def test_every_start_of_the_product_is_placed_as_a_worker_or_a_child_of_the_call():
    """A start added to tests/test_program_starts_listed.py fails here until it is placed: a worker names the client
    the watch sets its door on"""
    from test_program_starts_listed import STARTS
    assert set(_timing.WORKERS).isdisjoint(_timing.CHILDREN_OF_THE_CALL)
    assert set(_timing.WORKERS) | _timing.CHILDREN_OF_THE_CALL == set(STARTS)
    for client in _timing.WORKERS.values():
        owner, name = _timing._resolved(client)
        assert callable(getattr(owner, name)), client


# ---------- the second look (k7l0b): the constant, a fixed part, a cache, the next value for kept and calls ----------

def test_a_count_with_the_largest_constant_accepted_still_fails_a_square_and_the_next_is_refused(package):
    """k7l0b-1: a constant must be below ratio * margin * before for every pair; at that edge a square still fails"""
    square = (lambda n: n, lambda n: n * n, [100, 200, 400], work())  # 10000 first: the linear part is 20000
    with pytest.raises(AssertionError, match="not linear: work 40000 at size 200"):
        assert_linear(*square, where=HERE, constant=19999)
    with pytest.raises(ValueError, match="the constant 20000 is not below 20000, the linear part of the bound"):
        assert_linear(*square, where=HERE, constant=20000)
    closures = (lambda n: n, _closures, [100, 200, 400], kept(_store_size))  # 4950 first: the linear part is 9900
    with pytest.raises(AssertionError, match="not linear: kept"):
        assert_linear(*closures, where=HERE, constant=9899)
    with pytest.raises(ValueError, match="the constant 9900 is not below 9900"):
        assert_linear(*closures, where=HERE, constant=9900)
    pairs = (lambda n: list(range(n)), lambda names: package.user.scan(names, True), [10, 20, 40], calls(PRODUCT, BOTH))
    with pytest.raises(AssertionError, match="not linear: calls"):
        assert_linear(*pairs, where=HERE, constant=199)
    with pytest.raises(ValueError, match="the constant 200 is not below 200"):
        assert_linear(*pairs, where=HERE, constant=200)
    with pytest.raises(ValueError, match="a constant below zero fails a line"):
        assert_linear(lambda n: n, lambda n: n, [100, 200, 400], work(), where=HERE, constant=-1)


def test_cpu_with_the_largest_constant_accepted_still_fails_a_square_and_the_next_is_refused():
    table = {1000: 0.125, 4000: 2.0}  # sixteen times: the linear part of the bound is 4 * 2 * 0.125 = 1.0
    make, run, measure = _cpu_of(table.__getitem__)
    with pytest.raises(AssertionError, match="not linear: CPU seconds of this process"):
        assert_linear(make, run, [1000, 4000], measure, where=HERE, constant=0.9999999999999999)
    with pytest.raises(ValueError, match="the constant 1 is not below 1, the linear part of the bound"):
        assert_linear(make, run, [1000, 4000], measure, where=HERE, constant=1.0)


def test_a_fixed_part_of_a_count_cannot_hide_a_square():
    """k7l0b-2 (1): 1000 + n*n passes every pair of [10, 20, 40] by its values (1100, 1400, 2600), and fails by its
    differences (300, then 1200 against 2 * 300); with two sizes a count is refused, since nothing could see it"""
    with pytest.raises(AssertionError, match="grew by 1200 from size 20 to 40 after 300 from size 10 to 20"):
        assert_linear(lambda n: n, lambda n: 1000 + n * n, [10, 20, 40], work(), where=HERE)
    with pytest.raises(ValueError, match="a count needs three sizes or more"):
        assert_linear(lambda n: n, lambda n: 1000 + n * n, [10, 20], work(), where=HERE)
    assert_linear(lambda n: n, lambda n: 1000 + 3 * n, [10, 20, 40], work(), where=HERE)


def test_cpu_at_its_default_margin_passes_n_to_the_power_one_and_a_half_and_no_more():
    """k7l0b-2 (2): at margin 2 and step 4 the bound allows 4 ** 1.5 = 8 times: n^1.5 is on the bound"""
    table = {100: 1.0, 400: 8.0}
    make, run, measure = _cpu_of(table.__getitem__)
    assert_linear(make, run, [100, 400], measure, where=HERE)
    table[400] = 8.000000000000002
    with pytest.raises(AssertionError, match="not linear"):
        assert_linear(make, run, [100, 400], measure, where=HERE)


def test_cpu_times_a_cache_of_the_product_when_make_repeats_content():
    """k7l0b-4: a product cache keyed on content answers runs 2 and 3 when make repeats the content, and the best run
    times the lookup; make must give content no earlier run has shown the product"""
    clock, cache, fresh = Clock(), set(), iter(range(10 ** 6))

    def run(content):
        n = content[0]
        clock.now += n * 1e-6 if content in cache else n * n * 1e-7  # a lookup, or the quadratic work
        cache.add(content)

    def repeated(n):
        return (clock.make(n), "the same text")

    def new(n):
        return (clock.make(n), next(fresh))
    assert_linear(repeated, run, [1000, 4000], cpu(floor=0.0005, clock=clock), where=HERE)  # the lookup passes
    with pytest.raises(AssertionError, match="not linear: CPU seconds of this process"):
        assert_linear(new, run, [1000, 4000], cpu(floor=0.0005, clock=clock), where=HERE)


def test_kept_and_calls_fail_the_next_value_above_the_bound(package):
    """k7l0b-5: a line exactly on the bound passes and one more entry or call at the largest size fails"""
    def chain_and_one(n):
        store = _chain(n)
        if n == 400:
            store[-1] = (0,)
        return store
    assert_linear(lambda n: n, _chain, [100, 200, 400], kept(_store_size), where=HERE)
    with pytest.raises(AssertionError, match="not linear: kept"):
        assert_linear(lambda n: n, chain_and_one, [100, 200, 400], kept(_store_size), where=HERE)

    def scan_and_one(names):
        found = package.user.scan(names, False)
        return found + [package.user.matches(0, 0)] if len(names) == 40 else found
    with pytest.raises(AssertionError, match="not linear: calls"):
        assert_linear(lambda n: list(range(n)), scan_and_one, [10, 20, 40], calls(PRODUCT, BOTH), where=HERE)


def test_a_size_must_be_positive():
    with pytest.raises(ValueError, match="at least two positive sizes"):
        assert_linear(lambda n: n, lambda n: n, [0, 10, 20], work(), where=HERE)
