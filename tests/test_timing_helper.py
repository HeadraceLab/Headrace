"""The shared timing helper of the tests (tests/_timing.py, F28).

Late in a full suite the test process holds a large heap, and a full garbage collection that falls inside a measurement
costs time by the heap, not by the input. The helper keeps the cyclic collector off while the clock runs (as the
standard library's `timeit` does), leaves it as it found it (also after an exception), takes the fastest of five runs,
and has a form that takes two compared measurements in turn (a, b, a, b, ...) so that both see the same load.
"""
import gc
import time

import pytest

import _timing
from _timing import fastest, fastest_and_result, in_turn


@pytest.fixture
def collector():
    """Sets the collector to a starting state; restores the state the test found afterwards"""
    was = gc.isenabled()

    def start(enabled):
        (gc.enable if enabled else gc.disable)()
    yield start
    (gc.enable if was else gc.disable)()


class _Clock:
    """A stand-in for time.perf_counter: each reading advances by the next step"""
    def __init__(self, steps):
        self.now, self.steps, self.readings = 0.0, list(steps), 0

    def __call__(self):
        self.readings += 1
        if self.steps:
            self.now += self.steps.pop(0)
        return self.now


def _boom(*_args):
    raise RuntimeError("boom")


FORMS = {
    "fastest": lambda function: fastest(function),
    "fastest_and_result": lambda function: fastest_and_result(function),
    "in_turn, first": lambda function: in_turn(function, lambda: None),
    "in_turn, second": lambda function: in_turn(lambda: None, function),
}


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("form", sorted(FORMS))
def test_the_measured_function_sees_the_collector_off_and_the_state_is_restored(form, enabled, collector):
    collector(enabled)
    seen = []
    FORMS[form](lambda: seen.append(gc.isenabled()))
    assert seen == [False] * 5
    assert gc.isenabled() is enabled


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("form", sorted(FORMS))
def test_the_state_is_restored_after_an_exception(form, enabled, collector):
    collector(enabled)
    with pytest.raises(RuntimeError, match="boom"):
        FORMS[form](_boom)
    assert gc.isenabled() is enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_the_setup_runs_off_the_clock_with_the_collector_as_found(enabled, collector):
    """The setup is called before each run with the collector in its starting state; an exception in it restores
    the state as well"""
    collector(enabled)
    seen = []
    fastest(lambda value: seen.append(("run", value, gc.isenabled())),
            setup=lambda: seen.append(("setup", None, gc.isenabled())) or len(seen))
    assert seen == [entry for n in range(5) for entry in (("setup", None, enabled), ("run", 2 * n + 1, False))]
    with pytest.raises(RuntimeError, match="boom"):
        fastest(lambda value: None, setup=_boom)
    assert gc.isenabled() is enabled


def test_fastest_is_the_least_of_five_runs_and_takes_the_arguments(monkeypatch):
    # readings: start, stop per run; durations 0.5, 0.25, 0.75, 0.125, 0.375
    clock = _Clock([0.0, 0.5, 1.0, 0.25, 1.0, 0.75, 1.0, 0.125, 1.0, 0.375])
    monkeypatch.setattr(_timing.time, "perf_counter", clock)
    calls = []
    assert fastest(lambda *args: calls.append(args), 1, 2) == 0.125
    assert calls == [(1, 2)] * 5 and clock.readings == 10


def test_runs_can_be_set():
    calls = []
    fastest(lambda: calls.append(1), runs=1)
    assert calls == [1]


def test_the_setup_is_not_on_the_clock(monkeypatch):
    clock = _Clock([])
    monkeypatch.setattr(_timing.time, "perf_counter", clock)

    def setup():
        clock.now += 100.0  # what setup costs must not show in the measurement
    assert fastest(lambda _: None, setup=setup) == 0.0


def test_fastest_and_result_returns_the_result_of_the_last_run():
    count = []

    def run():
        count.append(1)
        return len(count)
    seconds, result = fastest_and_result(run)
    assert result == 5 and isinstance(seconds, float) and seconds >= 0


def test_in_turn_takes_the_measurements_a_b_a_b_and_returns_the_fastest_of_each(monkeypatch):
    # durations a: 0.5, 0.25, 0.75, 0.625, 0.375; b: 1.0, 2.0, 0.875, 3.0, 1.5
    a = [0.5, 0.25, 0.75, 0.625, 0.375]
    b = [1.0, 2.0, 0.875, 3.0, 1.5]
    steps = [step for pair in zip(a, b) for duration in pair for step in (1.0, duration)]
    monkeypatch.setattr(_timing.time, "perf_counter", _Clock(steps))
    order = []
    assert in_turn(lambda: order.append("a"), lambda: order.append("b")) == (0.25, 0.875)
    assert order == ["a", "b"] * 5


def _linear(n):
    time.sleep(0.06 * n)


def _quadratic(n):
    time.sleep(0.06 * n * n)


@pytest.mark.parametrize("function, rejected", [(_linear, False), (_quadratic, True)], ids=["linear", "quadratic"])
def test_the_ratio_recipe_keeps_its_teeth(function, rejected):
    """The repository's recipe through the helper: four times the input in at most 8 times the time, the baseline
    counted as at least 100 ms. A stand-in whose time grows with the square of its input (0.06 s, then 0.96 s) is
    still rejected; a linear one (0.06 s, then 0.24 s) passes"""
    small, large = fastest(function, 1), fastest(function, 4)
    assert (large >= 8 * max(small, 0.1)) is rejected, (small, large)
