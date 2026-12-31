"""Which tests measure time is decided in one place, tests/_timed.py (MX-2): the matrix leaves them out of its nine
lanes through tests/conftest.py (HEADRACE_NO_TIMED=1) and runs the list `python tests/_timed.py <repository>` prints
alone after the lanes, and the pregate reads the same list.

A test measures time when it, or a function or method of its own file that it calls, calls a helper of
tests/_timing.py (under any name it was imported as), takes an elapsed time of its own (a subtraction of two clock
readings) or uses timeit; a deadline, a file time or a word in a string does not make a test timed. By the same
reach, a test that calls a reading of the process's memory (tracemalloc's peak or snapshot, resource.getrusage) is
listed too and runs alone (MX-8); the state of tracing alone is no reading. The last test
is the guard of the class: the tests the conftest deselects in a lane are exactly the tests the lister names, so
that no test is left out of the lanes without being run alone, and none is run in both."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"

TIMED = {
    "a helper under an alias": ("from _timing import fastest as _best\n"
                                "def test_a():\n    assert _best(sorted, [1]) < 1\n", {"test_a"}),
    "a helper through the module": ("import _timing\n"
                                    "def test_a():\n    _timing.in_turn(f, g)\n", {"test_a"}),
    "fastest_and_result": ("from _timing import fastest_and_result\n"
                           "def test_a():\n    fastest_and_result(f)\n", {"test_a"}),
    "an elapsed time of its own": ("import time\ndef test_a():\n    started = time.monotonic()\n    f()\n"
                                   "    assert time.monotonic() - started < 2.0\n", {"test_a"}),
    "two readings by name, bare clocks": ("from time import perf_counter\ndef test_a():\n    t0 = perf_counter()\n"
                                          "    f()\n    t1 = perf_counter()\n    assert t1 - t0 < 1\n", {"test_a"}),
    "timeit": ("import timeit\ndef test_a():\n    assert min(timeit.repeat(f, number=1)) < 1\n", {"test_a"}),
    "through a helper of the file, two levels": (
        "import time\n"
        "def _once(f):\n    s = time.perf_counter()\n    f()\n    return time.perf_counter() - s\n"
        "def _best(f):\n    return min(_once(f) for _ in range(3))\n"
        "def test_b():\n    assert _best(f) < 1\n"
        "def test_plain():\n    assert True\n", {"test_b"}),
    "a method of a test class through self": (
        "import time\nclass TestX:\n"
        "    def _measure(self):\n        s = time.monotonic()\n        return time.monotonic() - s\n"
        "    def test_c(self):\n        assert self._measure() < 1\n"
        "    def test_d(self):\n        assert True\n", {"TestX::test_c"}),
    "a method of a helper class through an object": (
        "import time\nclass _Server:\n"
        "    def signal(self):\n        started = time.monotonic()\n        return time.monotonic() - started\n"
        "def test_a():\n    server = _Server()\n    assert server.signal() < 1.0\n"
        "def test_plain():\n    server = _Server()\n    assert server\n", {"test_a"}),
    # K7 L0 (k7l0-2): the CPU measure of assert_linear takes a time inside tests/_timing.py; a count measure does not
    "the cpu measure of assert_linear": ("from _timing import assert_linear, cpu\n"
                                         "def test_a():\n    assert_linear(make, run, [1, 4], cpu(), where=HERE)\n",
                                         {"test_a"}),
    "the cpu measure under an alias, through a helper of the file": (
        "import _timing\ndef _measure():\n    return _timing.cpu(floor=0.1)\n"
        "def test_a():\n    _timing.assert_linear(make, run, [1, 4], _measure(), where=HERE)\n", {"test_a"}),
}

NOT_TIMED = {
    "a deadline loop": ("import time\ndef test_a():\n    deadline = time.monotonic() + 5\n"
                        "    while time.monotonic() < deadline:\n        time.sleep(0.05)\n"
                        "    left = deadline - time.monotonic()\n"),
    "file times": ("import time, os\ndef test_a(path, seconds):\n    old = time.time() - seconds\n"
                   "    os.utime(path, (old, old))\n    past = time.time() - 3600\n"),
    "words in a string": ('def test_a():\n    assert "perf_counter monotonic( timeit in_turn(" in DOC\n'),
    "a helper that is not a test": ("from _timing import fastest\ndef helper():\n    return fastest(f)\n"
                                    "class Helper:\n    def test_x(self):\n        fastest(f)\n"),
    "a sleep": "import time\ndef test_a():\n    time.sleep(0.1)\n",
    "a count measure of assert_linear": ("from _timing import assert_linear, calls, kept, work\n"
                                         "def test_a():\n    assert_linear(make, run, [1, 4], work(), where=HERE)\n"
                                         "def test_b():\n    assert_linear(make, run, [1, 4], kept(read), where=HERE)\n"
                                         "def test_c():\n    assert_linear(make, run, [1, 4], calls(F, [F]), where=HERE)\n"),
}


def timed_tests(source):
    from _timed import timed_tests as answer  # imported here, so that each test fails alone where it is missing
    return answer(source)


@pytest.mark.parametrize("name", sorted(TIMED))
def test_a_test_that_measures_time_is_timed(name):
    source, expected = TIMED[name]
    assert timed_tests(source) == expected


@pytest.mark.parametrize("name", sorted(NOT_TIMED))
def test_a_test_that_does_not_measure_time_is_not_timed(name):
    assert timed_tests(NOT_TIMED[name]) == set()


TOY_TIMED = ("import time\n"
             "def _once():\n    s = time.perf_counter()\n    return time.perf_counter() - s\n"
             "def test_b():\n    assert _once() < 10\n"
             "def test_plain():\n    assert True\n")


TOY_CLASS = ("from _timing import fastest\n"
             "def test_other():\n    assert True\n"
             "class TestQuick:\n    def test_fast(self):\n        assert fastest(sum, []) < 10\n")


def _toy(tmp_path):
    """A repository of two test files, two tests of measured time among four (one a method of a test class), with
    the repository's conftest and the helper modules they import (_matrix_jobs.py for the conftest's fixture matrix,
    _resolved_names.py for the lister's reading of names)"""
    toy = tmp_path / "toy"
    (toy / "tests").mkdir(parents=True)
    for helper in ("conftest.py", "_timed.py", "_timing.py", "_resolved_names.py", "_matrix_jobs.py"):
        shutil.copy2(TESTS / helper, toy / "tests" / helper)
    (toy / "tests" / "test_a.py").write_text(TOY_TIMED, encoding="utf-8")
    (toy / "tests" / "test_b.py").write_text(TOY_CLASS, encoding="utf-8")
    return toy


def _lister(*args):
    return subprocess.run([sys.executable, "-I", str(TESTS / "_timed.py"), *args], capture_output=True, text=True,
                          timeout=60)


def test_the_lister_prints_the_node_ids_of_the_repository(tmp_path):
    toy = _toy(tmp_path)
    done = _lister(str(toy))
    both = "tests/test_a.py::test_b\ntests/test_b.py::TestQuick::test_fast\n"
    assert (done.returncode, done.stdout, done.stderr) == (0, both, "")
    done = _lister(str(toy), "tests/test_a.py")
    assert (done.returncode, done.stdout) == (0, "tests/test_a.py::test_b\n")
    done = _lister(str(toy), "tests/test_b.py", "tests/test_a.py")
    assert done.stdout == both


def test_the_lister_without_a_repository_prints_its_usage():
    done = _lister()
    assert done.returncode == 2 and done.stdout == ""
    assert done.stderr.startswith("usage: python tests/_timed.py <repository> [<test file> ...]")


def _pytest(toy, value):
    env = {key: item for key, item in os.environ.items() if key != "HEADRACE_NO_TIMED"}
    if value is not None:
        env["HEADRACE_NO_TIMED"] = value
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfEs",
                           f"--basetemp={toy.parent / 'basetemp'}", str(toy / "tests")],
                          cwd=toy, env=env, capture_output=True, text=True, timeout=120)
    return done.stdout.splitlines()[-1] if done.stdout else done.stderr


@pytest.mark.parametrize("value, last", [(None, "4 passed"), ("0", "4 passed"), ("", "4 passed"),
                                         ("1", "2 passed, 2 deselected")])
def test_the_conftest_leaves_out_the_timed_tests_when_the_matrix_says_so(tmp_path, value, last):
    assert _pytest(_toy(tmp_path), value).startswith(f"{last} in "), _pytest(_toy(tmp_path / "again"), value)


RESULTS_TESTS = ("import pytest\n@pytest.fixture\ndef broken():\n    raise OSError('no')\n"
                 "@pytest.mark.parametrize('p', ['a b'])\n@pytest.mark.skipif(True, reason='needs Linux and unshare(1)')\n"
                 "def test_skip(p):\n    pass\ndef test_pass():\n    pass\ndef test_fail():\n    assert 0\n"
                 "def test_error(broken):\n    pass\ndef test_inner_skip():\n    pytest.skip('later')\n")


@pytest.mark.parametrize("value", ["1", None])
def test_the_conftest_prints_a_result_line_per_test_when_the_matrix_asks(tmp_path, value):
    """HEADRACE_TIMED_RESULTS=1 (set by the matrix for its runs alone): one line `timed-result<TAB><outcome><TAB><node
    id><TAB><skip reason>` per test before pytest's last line, from which the matrix reads the failures to run
    again and the tests skipped for Linux"""
    toy = _toy(tmp_path)
    (toy / "tests" / "test_r.py").write_text(RESULTS_TESTS, encoding="utf-8")
    env = {key: item for key, item in os.environ.items() if key not in ("HEADRACE_NO_TIMED", "HEADRACE_TIMED_RESULTS")}
    if value is not None:
        env["HEADRACE_TIMED_RESULTS"] = value
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfEs",
                           f"--basetemp={tmp_path / 'b'}", "tests/test_r.py"], cwd=toy, env=env, capture_output=True,
                          text=True, timeout=120)
    lines = done.stdout.splitlines()
    assert lines[-1].startswith("1 failed, 1 passed, 2 skipped, 1 error in "), done.stdout
    results = sorted(line for line in lines if line.startswith("timed-result"))
    assert results == ([] if value is None else sorted([
        "timed-result\tskipped\ttests/test_r.py::test_skip[a b]\tneeds Linux and unshare(1)",
        "timed-result\tpassed\ttests/test_r.py::test_pass\t",
        "timed-result\tfailed\ttests/test_r.py::test_fail\t",
        "timed-result\terror\ttests/test_r.py::test_error\t",
        "timed-result\tskipped\ttests/test_r.py::test_inner_skip\tlater"])), done.stdout


UNREACHED = ("import time\nfrom _timing import fastest\n"
             "class _Clock:\n    def lap(self):\n        s = time.perf_counter()\n        return time.perf_counter() - s\n"
             "def _best(f):\n    return fastest(f)\n"
             "def _used():\n    s = time.monotonic()\n    return time.monotonic() - s\n"
             "def test_uses():\n    assert _used() < 1\n")


def test_a_measuring_function_no_test_reaches_is_reported(tmp_path):
    """The guard's reading: the functions of a test file that measure time by the one rule and that no test of the
    file reaches; a test reaching one through a way the rule does not follow would leave it here"""
    from _timed import unreached_measurers
    assert unreached_measurers(UNREACHED) == {"_Clock::lap", "_best"}
    assert unreached_measurers(TIMED["a method of a helper class through an object"][0]) == set()
    toy = _toy(tmp_path)
    (toy / "tests" / "test_u.py").write_text(UNREACHED, encoding="utf-8")
    done = _lister("--unreached", str(toy))
    assert (done.returncode, done.stdout, done.stderr) == (
        0, "tests/test_u.py::_Clock::lap\ntests/test_u.py::_best\n", "")


def test_the_helper_modules_and_the_conftest_are_read_too(tmp_path):
    """MX-4 (g), review R2-L5 (b) and (c): a measuring function of a helper module (tests/_*.py) or of the conftest is
    reported, since the lister cannot follow an import; tests/_timing.py, which defines the helpers, is not read"""
    toy = _toy(tmp_path)
    (toy / "tests" / "_helper.py").write_text("import time\ndef lap():\n    s = time.perf_counter()\n"
                                              "    return time.perf_counter() - s\ndef plain():\n    return 1\n",
                                              encoding="utf-8")
    with open(toy / "tests" / "conftest.py", "a", encoding="utf-8") as conftest:
        conftest.write("\n\ndef _measured_fixture():\n    s = time.monotonic()\n    return time.monotonic() - s\n")
    done = _lister("--unreached", str(toy))
    assert (done.returncode, done.stdout, done.stderr) == (
        0, "tests/_helper.py::lap\ntests/conftest.py::_measured_fixture\n", ""), done.stdout


# The forms the reading cannot follow (MX-4 (g), review R2-L5 (d) and (e)): (source, its line, words of the sentence)
REFUSED_FORMS = {
    "a clock as an alias": ("import time\nnow = time.perf_counter\n", 2, "`time.perf_counter` is named without"),
    "a clock imported by name, as an alias": ("from time import monotonic\nclock = monotonic\n", 2,
                                              "`monotonic` is named without"),
    "a clock as an argument": ("import time\ndef test_a():\n    measure(time.perf_counter)\n", 3,
                               "call the clock where the reading is taken"),
    "a clock in a partial": ("import functools, time\nlap = functools.partial(min, time.monotonic)\n", 2,
                             "`time.monotonic` is named without"),
    "a clock as a class attribute": ("import time\nclass _S:\n    clock = staticmethod(time.perf_counter)\n", 3,
                                     "an alias, a partial, an argument, a class attribute"),
    "a timeit function named": ("import timeit\nrun = timeit.repeat\n", 2, "`timeit.repeat` is named without"),
    "a helper as an alias": ("from _timing import fastest\nbest = fastest\n", 2,
                             "`fastest` of tests/_timing.py is named without"),
    "a helper in a partial": ("import functools\nfrom _timing import fastest\n"
                              "quick = functools.partial(fastest, runs=3)\n", 3, "`fastest(work)`"),
    "a helper through the module, named": ("import _timing\ndef test_a():\n    run(_timing.in_turn)\n", 3,
                                           "`_timing.in_turn` of tests/_timing.py"),
    "time under another name": ("import time as _time\n", 1, "`time` is imported as `_time`"),
    # K7 L0, k7l0b-3: a cpu measure built outside every function
    "cpu as a module-level name": ("from _timing import assert_linear, cpu\nCPU = cpu(floor=0.05)\n"
                                   "def test_a():\n    assert_linear(make, run, [1, 4], CPU, where=HERE)\n", 2,
                                   "`cpu` of tests/_timing.py builds a timed measure outside a function"),
    "cpu as a class attribute": ("from _timing import cpu\nclass TestX:\n    measure = cpu(floor=0.05)\n"
                                 "    def test_a(self):\n        run(self.measure)\n", 3,
                                 "`cpu` of tests/_timing.py builds a timed measure outside a function"),
    "cpu in a list for parametrize": ("import pytest\nimport _timing\nMEASURES = [work(), _timing.cpu(floor=0.05)]\n"
                                      "@pytest.mark.parametrize('m', MEASURES)\ndef test_a(m):\n    run(m)\n", 3,
                                      "`_timing.cpu` of tests/_timing.py builds a timed measure outside a function"),
    "cpu in a lambda of the module": ("from _timing import cpu\nmeasure = lambda: cpu(floor=0.05)\n"
                                      "def test_a():\n    run(measure())\n", 2, "a lambda of the module"),
    "_timing under another name": ("import _timing as T\n", 1, "import it under its own name (`import _timing`)"),
    "a reading in an attribute": ("import time\nclass _S:\n    def __enter__(self):\n"
                                  "        self.t = time.perf_counter()\n", 4,
                                  "a clock reading is assigned to `self.t`"),
    "a reading in a tuple": ("import time\ndef test_a():\n    a, b = time.perf_counter(), 0\n", 3,
                             "assigned to `(a, b)`"),
    "an annotated reading": ("import time\ndef test_a():\n    t: float = time.perf_counter()\n", 3,
                             "assigned to `t`, which"),
    "a reading in a walrus": ("import time\ndef test_a():\n    if (t := time.monotonic()):\n        pass\n", 3,
                              "assigned to `t`, which"),
    "a reading in an item": ("import time\ndef test_a(d):\n    d['t'] = time.monotonic()\n", 3,
                             "assign it to a plain name in the function that subtracts it"),
    # MX-6 (review L-2 of matrix-edges): a reading handed out by a function, and a clock reached by a name
    "a clock wrapped in a lambda": ("import time\nnow = lambda: time.perf_counter()\n", 2,
                                    "a clock reading is returned by `lambda`"),
    "a function that returns a reading": ("import time\ndef now():\n    return time.perf_counter()\n", 3,
                                          "a clock reading is returned by `now`"),
    "a method that returns a reading": ("import time\nclass Clock:\n    def now(self):\n"
                                        "        return time.monotonic()\n", 4, "take the reading in the function"),
    "a fixture that yields a reading": ("import time\nimport pytest\n@pytest.fixture\ndef started():\n"
                                        "    yield time.monotonic()\n", 5, "is returned by `started`"),
    "a clock through getattr": ("import time\ndef test_a():\n    s = getattr(time, 'perf_counter')()\n", 3,
                                "`getattr(time, 'perf_counter')` reaches `time` by a name"),
    "time through __import__": ("def test_a():\n    s = __import__('time').perf_counter()\n", 2,
                                "`__import__('time')` reaches `time`"),
    "time through importlib": ("import importlib\ntimer = importlib.import_module('timeit')\n", 2,
                               "import it by name, `import timeit`"),
    "time through sys.modules": ("import sys\ndef test_a():\n    s = sys.modules['time'].monotonic()\n", 3,
                                 "`sys.modules['time']` reaches `time`"),
    "time through sys.modules.get": ("import sys\nclock = sys.modules.get('time')\n", 2, "reaches `time`"),
    "every name of time": ("from time import *\n", 1, "`from time import *` binds names"),
    "every helper of _timing": ("from _timing import *\n", 1, "import what it holds by name"),
    # MX-9 (review L-3 of guards-small): a reaching call read through the imports, as the Windows scan reads a call
    # (one resolver, tests/_resolved_names.py), a module's namespace read, and a reading inside what is handed out
    "importlib under another name": ("import importlib as il\ntimer = il.import_module('time')\n", 2,
                                     "`il.import_module('time')` reaches `time`"),
    "import_module under another name": ("from importlib import import_module as im\nclock = im('time')\n", 2,
                                         "`im('time')` reaches `time`"),
    "a clock through vars": ("import time\ndef test_a():\n    s = vars(time)['monotonic']()\n", 3,
                             "`vars(time)` reaches `time`"),
    "a clock through __dict__": ("import time\ndef test_a():\n    s = time.__dict__['perf_counter']()\n", 3,
                                 "`time.__dict__` reaches `time`"),
    "a reading inside a returned tuple": ("import time\ndef lap():\n    return 1, time.monotonic()\n", 3,
                                          "a clock reading is returned by `lap`"),
    "a reading inside a returned product": ("import time\ndef now():\n    return time.monotonic() * 1000\n", 3,
                                            "a clock reading is returned by `now`"),
    "a reading inside a returned lap": ("import time\ndef _lap(started):\n    return time.monotonic() - started\n", 3,
                                        "a clock reading is returned by `_lap`"),
    "a reading inside a returned deadline": ("import time\ndef _later():\n    return time.monotonic() + 5\n", 3,
                                             "a clock reading is returned by `_later`"),
    "a reading inside a yielded list": ("import time\nimport pytest\n@pytest.fixture\ndef started():\n"
                                        "    yield [time.monotonic()]\n", 5, "is returned by `started`"),
    "a reading inside a lambda's expression": ("import time\nnow = lambda: time.perf_counter() * 1000\n", 2,
                                               "a clock reading is returned by `lambda`"),
}
NOT_REFUSED = ("import os, sys, time\nfrom _timing import fastest\nfrom unittest import mock\nfrom os.path import *\n"
               "def test_a(path):\n    started = time.monotonic()\n    deadline = time.monotonic() + 5\n"
               "    old = time.time() - 3600\n    self_deadline = time.monotonic() + 1\n"
               "    with mock.patch('time.monotonic'):\n        pass\n    time.sleep(0.1)\n"
               "    assert fastest(sorted, [1]) < time.monotonic() - started\n"
               "def _left(deadline):\n    remaining = deadline - time.monotonic()\n    return remaining\n"
               "wait = lambda: time.sleep(0)\n"
               "uid = getattr(os, 'geteuid', None)\nname = __import__('os').name\nloaded = sys.modules.get('headrace')\n"
               # MX-9: the same forms on a module that is no clock's, and a name that only looks like one
               "import importlib as il\nfrom importlib import import_module as im\n"
               "json_module = il.import_module('json')\nre_module = im('re')\nnames = vars(os)\nheld = os.__dict__\n"
               "def _count(items):\n    return 1, len(items)\n"
               "def _elapsed():\n    started = time.perf_counter()\n    return time.perf_counter() - started, 1\n"
               "def test_b():\n    assert _elapsed()[0] < 1\n"
               "def _sleeps():\n    yield time.sleep(0)\n")


@pytest.mark.parametrize("name", sorted(REFUSED_FORMS))
def test_a_form_the_reading_cannot_follow_is_refused_with_what_to_write(tmp_path, name):
    source, line, words = REFUSED_FORMS[name]
    toy = _toy(tmp_path)
    (toy / "tests" / "test_r.py").write_text(source, encoding="utf-8")
    done = _lister("--unreached", str(toy))
    assert done.returncode == 1, done.stdout + done.stderr
    refusals = [row for row in done.stdout.splitlines() if row.startswith("tests/test_r.py:")]
    assert len(refusals) == 1 and refusals[0].startswith(f"tests/test_r.py:{line}: ") and words in refusals[0], refusals


def test_the_forms_the_reading_follows_are_not_refused(tmp_path):
    toy = _toy(tmp_path)
    (toy / "tests" / "test_r.py").write_text(NOT_REFUSED, encoding="utf-8")
    done = _lister("--unreached", str(toy))
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


# (file, function): measuring functions of a test file that no test reaches, each with its reason; none today
# UNREACHED_ALLOWED counts the measuring functions of a test file that no test reaches; an entry is added only by the
# lead, with a reason, seen by an independent look (L2).
UNREACHED_ALLOWED = {}


def test_the_lister_and_the_windows_scan_resolve_names_by_one_resolver(monkeypatch):
    """MX-9: a call is read by the name its imports give it in both guards of the tests' own text, by one resolver
    (not two readings that can drift apart). Asked of what each reads with, not of the name it imports (the look's
    M-1: a copy of the class used in place of the import kept both import names and two resolvers)"""
    import _resolved_names
    import _timed
    import _windows_marks
    module = _windows_marks.Module(_windows_marks.TESTS / "test_one_resolver.py", "import os\n")
    assert type(module.names) is _resolved_names.Names
    asked = []
    called = _resolved_names.Names.called
    monkeypatch.setattr(_resolved_names.Names, "called", lambda self, node: asked.append(node) or called(self, node))
    found = _timed.refused("import importlib as il\ndef f():\n    il.import_module('time')\n")
    assert found and asked, (found, asked)  # the refusal is made, and the one resolver was asked for it


def test_every_measuring_function_of_the_tests_is_reached_by_a_listed_test():
    """The guard of the class (review M1 of 322d96bc): a function of a test file that measures time and is reached
    by no test is a measurement the lister's following of calls has lost (a helper class through an object was one),
    so its test stays in the lanes under load; the allow-list can only name a function that is still there"""
    done = _lister("--unreached", str(ROOT))
    assert done.returncode == 0, done.stdout + done.stderr  # 1 with a line for each form it refuses (MX-4 (g))
    found = set(done.stdout.splitlines())
    assert sorted(found - set(UNREACHED_ALLOWED)) == []
    assert sorted(set(UNREACHED_ALLOWED) - found) == []


def test_the_signal_tests_of_the_transport_are_timed():
    """The instance of review M1: _Server.signal bounds the time from a signal to the server's end"""
    listed = set(_lister(str(ROOT), "tests/test_mcp_transport.py").stdout.splitlines())
    assert {"tests/test_mcp_transport.py::test_a_signal_ends_a_roots_session_at_once_and_cleanly",
            "tests/test_mcp_transport.py::test_a_signal_ends_a_session_with_headrace_project_set_as_before",
            "tests/test_mcp_transport.py::test_with_auto_sensing_on_sigint_ends_a_session_after_a_call_as_before"} <= listed



def test_the_signal_tests_of_the_matrix_are_timed():
    """Queue row matrix-exit-tests-under-load: the hangup and the second interrupt take two readings of a clock, from
    the signal to the end of the matrix run, and assert on their difference (at most 10 s and 8 s), so by the
    definition of docs/TESTING.md both functions, every parameter, are tests of measured time, deselected in the lanes
    and run alone after them. (Their red HUP items of gates 20, 27 to 29, runs that never ended, were not load: the
    suite ran with SIGHUP ignored, handed on to the script; gate 20's suite log of 2026-12-06 shows the same four
    items with the same signature: tests/test_matrix_exit.py)"""
    listed = set(_lister(str(ROOT), "tests/test_matrix_exit.py").stdout.splitlines())
    assert {"tests/test_matrix_exit.py::test_a_hangup_ends_the_run_and_its_suites",
            "tests/test_matrix_exit.py::test_a_second_interrupt_ends_the_wait_for_a_job_that_ignores_the_first"} <= listed

# MX-8: a test that judges a reading of the process's memory is taken out of the lanes and run alone by the same rule
# and the same reach as a test of measured time; the state of tracing alone (is_tracing, start, stop, reset_peak) or a
# limit (getrlimit, setrlimit) is no reading of what the process used
MEMORY = {
    "a peak through the module": ("import tracemalloc\ndef test_a():\n    tracemalloc.start()\n    f()\n"
                                  "    peak = tracemalloc.get_traced_memory()[1]\n    tracemalloc.stop()\n"
                                  "    assert peak < 1\n", {"test_a"}),
    "a reading imported by name, under an alias": ("from tracemalloc import get_traced_memory as traced\n"
                                                   "def test_a():\n    _, top = traced()\n    assert top < 1\n",
                                                   {"test_a"}),
    "a snapshot": ("import tracemalloc\ndef test_a():\n    assert tracemalloc.take_snapshot().statistics('lineno')\n",
                   {"test_a"}),
    "the usage of the process": ("import resource\ndef test_a():\n"
                                 "    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss < 1\n", {"test_a"}),
    "through a helper of the file, a nested function": (
        "import tracemalloc\n"
        "def _peak_increase(func):\n    before = tracemalloc.get_traced_memory()[0]\n    func()\n"
        "    return tracemalloc.get_traced_memory()[1] - before\n"
        "def test_a():\n    assert _peak_increase(lambda: f()) < 1\n"
        "def test_b():\n    def peak(n):\n        return tracemalloc.get_traced_memory()[1]\n    assert peak(2) < peak(8)\n"
        "def test_plain():\n    assert True\n", {"test_a", "test_b"}),
    "a method of a test class through self": (
        "import tracemalloc\nclass TestM:\n"
        "    def _top(self):\n        return tracemalloc.get_traced_memory()[1]\n"
        "    def test_c(self):\n        assert self._top() < 1\n"
        "    def test_d(self):\n        assert True\n", {"TestM::test_c"}),
    # FU-1 of the look at the late rounds: the product's reading of a process's resident memory, asked of the test's
    # own process
    "the resident size of its own process through the product's helper": (
        "import os\nfrom headrace import parse_isolation as iso\n"
        "def test_a():\n    before = iso._resident_bytes(os.getpid())\n    f()\n"
        "    assert iso._resident_bytes(os.getpid()) - before < 1\n", {"test_a"}),
    "the helper imported under another name, getpid by name": (
        "from os import getpid\n"
        "def _grown():\n    from headrace.ts_worker_io import resident_bytes as rss\n    return rss(getpid())\n"
        "def test_a():\n    assert _grown() < 1\n", {"test_a"}),
}

NOT_MEMORY = {
    "the state of tracing only": ("import tracemalloc\ndef test_a():\n    was = tracemalloc.is_tracing()\n"
                                  "    tracemalloc.start()\n    tracemalloc.reset_peak()\n    tracemalloc.stop()\n"
                                  "    assert not was\n"),
    "a limit, not a usage": ("import resource\ndef test_a():\n    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)\n"
                             "    resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))\n"),
    "words in a string": 'def test_a():\n    assert "tracemalloc.get_traced_memory() getrusage(" in DOC\n',
    "the resident size of a child": ("from headrace import ts_worker\n"
                                     "def test_a(proc):\n    assert ts_worker.resident_bytes(proc.pid) < 1\n"),
    "a skip condition that reads it": ("import os\nimport pytest\nfrom headrace import parse_isolation as iso\n"
                                       "@pytest.mark.skipif(iso._resident_bytes(os.getpid()) is None, reason='none')\n"
                                       "def test_a():\n    assert True\n"),
}


@pytest.mark.parametrize("name", sorted(MEMORY))
def test_a_test_that_judges_a_memory_reading_is_listed(name):
    source, expected = MEMORY[name]
    assert timed_tests(source) == expected


@pytest.mark.parametrize("name", sorted(NOT_MEMORY))
def test_a_test_that_reads_no_memory_is_not_listed(name):
    assert timed_tests(NOT_MEMORY[name]) == set()


# The tests of the repository that judge a reading of the process's memory (tracemalloc), each by its function or a
# function of its file that it calls (FOLLOW-UPS.md of the repair join, 2026-12-19, holds the table of every file that
# names tracemalloc); the first is the test of MX-8, red twice in a lane with no cause in the code
MEMORY_TESTS = {
    "tests/test_review9_iso_9c_prescreen.py::test_estimate_bounds_the_real_parser_memory",
    "tests/test_review9_iso_9c_prescreen.py::test_heavy_import_is_rejected_whatever_the_limit",
    "tests/test_review9_iso_9c_prescreen.py::test_memory_rule_stays_linear_and_small_on_adversarial_input",
    "tests/test_review9_iso_9b_prescreen.py::test_guard_rejects_a_huge_import_without_copying_it",
    "tests/test_review9_iso_9b_prescreen.py::test_prescreen_memory_stays_far_below_source_size",
    "tests/test_review9_iso_9d_guard.py::test_estimate_at_or_above_the_default_limit_is_rejected_without_a_child",
    "tests/test_review9_iso_file_budget.py::test_file_total_scan_stays_linear_and_small",
    "tests/test_review9_iso_file_budget.py::test_many_subbudget_names_are_rejected_as_a_file",
    "tests/test_review9_iso_int_reject.py::test_heavy_name_is_rejected_without_a_child",
    "tests/test_review9_iso_313_retention.py::test_in_process_parsing_of_distinct_names_retains_little",
    "tests/test_cpp_projects.py::test_a_small_database_is_read_without_a_buffer_of_the_cap",
    "tests/test_cpp_projects.py::test_a_database_just_over_the_cap_is_refused_without_a_buffer",
    "tests/test_cpp_symbols.py::test_a_deep_frame_stack_with_if_else_restores_takes_memory_linear_in_its_size",
    "tests/test_cpp_symbols.py::test_deep_braces_and_deep_ifs_take_memory_linear_in_their_depth",
    "tests/test_cpp_symbols.py::test_deep_type_and_namespace_nesting_takes_memory_linear_in_its_depth",
    "tests/test_csharp_symbols.py::test_nested_types_each_holding_an_enum_take_memory_linear_in_their_depth",
    "tests/test_csharp_symbols.py::test_open_blocks_take_memory_linear_in_their_depth",
    "tests/test_gitignore_linear.py::test_a_file_of_many_distinct_ranges_parses_in_bounded_memory",
    "tests/test_gitignore_linear.py::test_an_index_grows_linearly_with_the_text_it_reads",
    "tests/test_globs_path_pattern.py::test_the_memory_of_a_match_grows_with_the_glob_in_proportion",
    "tests/test_php_symbols.py::test_open_guards_take_memory_linear_in_their_depth",
    "tests/test_swift_package_model.py::test_a_hostile_project_file_takes_model_memory_linear_in_its_size_with_an_absolute_bound",
    "tests/test_swift_symbols.py::test_if_nesting_takes_memory_linear_in_its_depth",
    "tests/test_swift_symbols.py::test_open_blocks_take_memory_linear_in_their_depth",
    "tests/test_swift_xcode.py::test_a_deep_chain_of_groups_takes_memory_linear_in_its_length",
    "tests/test_swift_xcode.py::test_hostile_folders_take_memory_linear_in_the_input_with_an_absolute_bound",
    "tests/test_swift_xcode.py::test_reading_takes_memory_linear_in_the_input",
    # FU-1: the resident memory of the process, through parse_isolation._resident_bytes(os.getpid())
    "tests/test_review9_iso_int_reject.py::test_checking_many_distinct_heavy_files_does_not_accumulate",
    "tests/test_review9_iso_file_budget.py::test_checking_many_distinct_subbudget_files_does_not_accumulate",
}


def test_every_test_of_the_repository_that_judges_a_memory_reading_is_listed():
    """MX-8: the prescreen test (red at gate 10 and in a whole suite of 2026-12-19, green alone) and every other test
    that judges a reading of the process's memory are in the list the matrix runs alone"""
    listed = set(_lister(str(ROOT)).stdout.splitlines())
    assert sorted(MEMORY_TESTS - listed) == []


def test_the_conftest_leaves_out_the_memory_tests_when_the_matrix_says_so(tmp_path):
    """MX-8: under HEADRACE_NO_TIMED=1 the conftest deselects every test that judges a memory reading, each of its
    parameters (the prescreen test's six cases among them); collected only, nothing runs"""
    (tmp_path / "deselected_recorder.py").write_text(RECORDER, encoding="utf-8")
    record = tmp_path / "deselected"
    env = {**os.environ, "HEADRACE_NO_TIMED": "1", "DESELECTED_RECORD": str(record),
           "PYTHONPATH": os.pathsep.join([str(tmp_path), str(ROOT / "src")])}
    files = sorted({node.split("::")[0] for node in MEMORY_TESTS})
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                           "-p", "deselected_recorder", f"--basetemp={tmp_path / 'basetemp'}", *files],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    deselected = record.read_text(encoding="utf-8").splitlines() if record.exists() else []
    assert sorted(MEMORY_TESTS - {node.split("[")[0] for node in deselected}) == []
    assert {f"tests/test_review9_iso_9c_prescreen.py::test_estimate_bounds_the_real_parser_memory[{case}]"
            for case in ("ascii-32", "ascii-255", "astral-32", "astral-255", "nfkc-32", "nfkc-255")} <= set(deselected)


TOY_MEMORY = ("import tracemalloc\n"
              "def _peak(work):\n    tracemalloc.start()\n    try:\n        work()\n"
              "        return tracemalloc.get_traced_memory()[1]\n    finally:\n        tracemalloc.stop()\n"
              "def test_m():\n    assert _peak(list) >= 0\n"
              "def test_plain_m():\n    assert True\n")


def test_the_lister_and_the_conftest_take_a_memory_test_of_a_toy_repository(tmp_path):
    toy = _toy(tmp_path)
    (toy / "tests" / "test_m.py").write_text(TOY_MEMORY, encoding="utf-8")
    done = _lister(str(toy))
    assert (done.returncode, done.stdout) == (
        0, "tests/test_a.py::test_b\ntests/test_b.py::TestQuick::test_fast\ntests/test_m.py::test_m\n")
    assert _pytest(toy, "1").startswith("3 passed, 3 deselected in ")
    assert _pytest(toy, None).startswith("6 passed in ")


def test_a_memory_reading_no_test_reaches_is_reported(tmp_path):
    """--unreached knows the memory reading as it knows a clock: a fixture that reads it is reached by no call"""
    toy = _toy(tmp_path)
    (toy / "tests" / "test_u.py").write_text(
        "import pytest\nimport tracemalloc\n@pytest.fixture\ndef peak():\n"
        "    yield\n    assert tracemalloc.get_traced_memory()[1] < 1\n"
        "def test_uses(peak):\n    assert True\n", encoding="utf-8")
    done = _lister("--unreached", str(toy))
    assert (done.returncode, done.stdout, done.stderr) == (0, "tests/test_u.py::peak\n", "")


# The forms of a memory reading the reading cannot follow, as REFUSED_FORMS has them for a clock
MEMORY_REFUSED_FORMS = {
    "a memory reading as an alias": ("import tracemalloc\nread = tracemalloc.get_traced_memory\n", 2,
                                     "`tracemalloc.get_traced_memory` is named without being called"),
    "a reading imported by name, as an argument": ("from tracemalloc import take_snapshot\ndef test_a():\n"
                                                   "    measure(take_snapshot)\n", 3,
                                                   "call it where the reading is taken"),
    "the usage named": ("import resource\nusage = resource.getrusage\n", 2, "`resource.getrusage` is named without"),
    "tracemalloc under another name": ("import tracemalloc as tm\n", 1, "`tracemalloc` is imported as `tm`"),
    "resource under another name": ("import resource as rs\n", 1, "`resource` is imported as `rs`"),
    "tracemalloc through getattr": ("import tracemalloc\ndef test_a():\n"
                                    "    top = getattr(tracemalloc, 'get_traced_memory')()\n", 3,
                                    "reaches `tracemalloc` by a name"),
    "tracemalloc through importlib": ("import importlib\ntm = importlib.import_module('tracemalloc')\n", 2,
                                      "reaches `tracemalloc`"),
    "every name of tracemalloc": ("from tracemalloc import *\n", 1, "`from tracemalloc import *` binds names"),
    "a memory reading in a lambda of the module": ("import tracemalloc\npeak = lambda: tracemalloc.get_traced_memory()[1]\n",
                                                   2, "a memory reading is taken outside a function"),
    "a memory reading in a class body": ("import tracemalloc\nclass _S:\n    top = tracemalloc.get_traced_memory()\n", 3,
                                         "take it in the test or in a function of the test's own file"),
    # FU-1: the product's helper that reads a process's resident memory
    "a resident helper named without being called": ("from headrace import parse_isolation as iso\n"
                                                     "reading = iso._resident_bytes\n", 2,
                                                     "`iso._resident_bytes` is named without being called"),
    "a resident helper imported by name, as an argument": ("from headrace.ts_worker_io import resident_bytes\n"
                                                           "def test_a():\n    watch(resident_bytes)\n", 3,
                                                           "`resident_bytes` is named without being called"),
    "a resident helper through getattr": ("import os\nfrom headrace import parse_isolation as iso\ndef test_a():\n"
                                          "    getattr(iso, '_resident_bytes')(os.getpid())\n", 4,
                                          "reaches `_resident_bytes` by a name"),
    "a resident helper asked of a pid the reading cannot tell": ("from headrace import ts_worker\ndef test_a(pid):\n"
                                                                 "    assert ts_worker.resident_bytes(pid) < 1\n", 3,
                                                                 "pass `os.getpid()` where the reading is taken"),
}
MEMORY_NOT_REFUSED = ("import resource\nimport tracemalloc\nfrom tracemalloc import get_traced_memory\n"
                      "def _peak(work):\n    tracemalloc.start()\n    work()\n    _, top = tracemalloc.get_traced_memory()\n"
                      "    tracemalloc.stop()\n    return top\n"
                      "def _again():\n    return get_traced_memory()[1]\n"
                      "def test_a():\n    assert _peak(list) >= _again() - 1\n"
                      "def test_b():\n    was = tracemalloc.is_tracing()\n    tracemalloc.reset_peak()\n"
                      "    assert resource.getrlimit(resource.RLIMIT_NOFILE) and not was\n"
                      # FU-1: the helper asked of the process itself or of a child, aliased, or replaced by name
                      "import os\nfrom headrace import parse_isolation as iso\n"
                      "from headrace.ts_worker_io import resident_bytes as rss\n"
                      "def test_c(proc, monkeypatch):\n    monkeypatch.setattr(iso, '_resident_bytes', lambda pid: 0)\n"
                      "    assert iso._resident_bytes(os.getpid()) >= rss(proc.pid)\n")


@pytest.mark.parametrize("name", sorted(MEMORY_REFUSED_FORMS))
def test_a_memory_form_the_reading_cannot_follow_is_refused_with_what_to_write(tmp_path, name):
    source, line, words = MEMORY_REFUSED_FORMS[name]
    toy = _toy(tmp_path)
    (toy / "tests" / "test_r.py").write_text(source, encoding="utf-8")
    done = _lister("--unreached", str(toy))
    assert done.returncode == 1, done.stdout + done.stderr
    refusals = [row for row in done.stdout.splitlines() if row.startswith("tests/test_r.py:")]
    assert len(refusals) == 1 and refusals[0].startswith(f"tests/test_r.py:{line}: ") and words in refusals[0], refusals


def test_the_memory_forms_the_reading_follows_are_not_refused(tmp_path):
    toy = _toy(tmp_path)
    (toy / "tests" / "test_r.py").write_text(MEMORY_NOT_REFUSED, encoding="utf-8")
    done = _lister("--unreached", str(toy))
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


# The tests run alone BY NAME (the lead's ruling of 2026-12-19, on the designer's answer 10 of 2026-12-10, condition 3:
# "the test is repaired or quarantined before the next merge"): a test the reading does not list leaves the lanes and
# runs alone with the listed ones because the one table of tests/_timed.py, ALONE_BY_NAME, names it; it still runs, in
# every environment of the runs alone. A rule for the shape of the first such test (a wait for a child with a
# `timeout=` whose expiry is the test's failure) would have moved 20 to 28 tests out of the lanes, tests of the
# product's behaviour among them (counted on 5351bdf7), so the test is named instead. Each row says why, which queue
# row holds the cause and the day it is looked at again, and the table may only shrink: NAMED holds its rows
NAMED = {"tests/test_matrix_exit.py::test_an_interrupt_while_a_job_starts_ends_the_run_at_once"}
TOY_NAMED = "def _helper():\n    pass\ndef test_waits():\n    assert True\ndef test_beside():\n    assert True\n"
TOY_ROW = {"reason": "a toy row", "queue_row": "a-toy-row", "look_again": "2027-01-09"}


def _toy_with_a_table(tmp_path, rows):
    """The toy repository with a third test file, and a copy of the lister whose table holds rows"""
    toy = _toy(tmp_path)
    (toy / "tests" / "test_n.py").write_text(TOY_NAMED, encoding="utf-8")
    lister = toy / "tests" / "_timed.py"
    text = lister.read_text(encoding="utf-8")
    start = text.index("ALONE_BY_NAME = {")
    end = text.index("\n}\n", start) + len("\n}\n")
    lister.write_text(f"{text[:start]}ALONE_BY_NAME = {rows!r}\n{text[end:]}", encoding="utf-8")
    return toy, lister


def test_a_test_named_in_the_table_leaves_the_lanes_and_runs_alone_with_the_measured_ones(tmp_path):
    """One named test of three rows: the lister prints it with the two tests of measured time, the conftest leaves
    the three out of a lane, and without the lanes' variable the named test runs as any other (it is named, not
    skipped). A row of a test its file does not define, of a function that is no test, or of another file (whatever
    its test is called) names nothing to run (in the repository the guard below is red for such a row)"""
    toy, lister = _toy_with_a_table(tmp_path, {"tests/test_n.py::test_waits": TOY_ROW,
                                               "tests/test_n.py::test_gone": TOY_ROW,
                                               "tests/test_n.py::_helper": TOY_ROW,
                                               "tests/test_gone.py::test_beside": TOY_ROW})
    done = subprocess.run([sys.executable, "-I", str(lister), str(toy)], capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout, done.stderr) == (
        0, "tests/test_a.py::test_b\ntests/test_b.py::TestQuick::test_fast\ntests/test_n.py::test_waits\n", "")
    done = subprocess.run([sys.executable, "-I", str(lister), str(toy), "tests/test_n.py"], capture_output=True,
                          text=True, timeout=60)
    assert (done.returncode, done.stdout) == (0, "tests/test_n.py::test_waits\n")
    assert _pytest(toy, "1").startswith("3 passed, 3 deselected in ")
    assert _pytest(toy, None).startswith("6 passed in ")


def test_an_empty_table_names_nothing(tmp_path):
    toy, lister = _toy_with_a_table(tmp_path, {})
    done = subprocess.run([sys.executable, "-I", str(lister), str(toy)], capture_output=True, text=True, timeout=60)
    assert (done.returncode, done.stdout) == (0, "tests/test_a.py::test_b\ntests/test_b.py::TestQuick::test_fast\n")
    assert _pytest(toy, "1").startswith("4 passed, 2 deselected in ")


def test_the_table_of_tests_run_alone_by_name_only_shrinks_and_every_row_says_why():
    """The table is a list of quarantines, not a second rule: a row is one the lead ruled (NAMED: a new row changes
    this set too), names a test its file defines (the lister prints it), which the reading does not list already
    (then the row is not needed) and which carries no skip and no expected failure of its own (it runs, alone), and
    says in a sentence why, in which queue row the cause is held, and on which day the row is looked at again (a
    date, not a deadline: no test turns red on that day)"""
    import ast
    import datetime
    import re
    import _timed
    assert sorted(set(_timed.ALONE_BY_NAME) - NAMED) == []
    listed = set(_lister(str(ROOT)).stdout.splitlines())
    for node, row in _timed.ALONE_BY_NAME.items():
        path, name = node.split("::", 1)
        source = (ROOT / path).read_text(encoding="utf-8")
        assert node in listed, node
        assert name not in _timed.timed_tests(source), f"{node}: the reading lists it already, the row is not needed"
        assert sorted(row) == ["look_again", "queue_row", "reason"], node
        assert len(row["reason"].split()) >= 12 and row["reason"].rstrip().endswith("."), node
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)+", row["queue_row"]), node
        assert re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", row["look_again"]), node
        assert datetime.date.fromisoformat(row["look_again"]) > datetime.date(2026, 12, 19), node
        function = _timed._functions(ast.parse(source).body)[name]
        marks = {inner.attr for decorator in function.decorator_list for inner in ast.walk(decorator)
                 if isinstance(inner, ast.Attribute)}
        assert not marks & {"skip", "skipif", "xfail"}, node


RECORDER = """import os
def pytest_deselected(items):
    with open(os.environ["DESELECTED_RECORD"], "a", encoding="utf-8") as out:
        out.write("".join(item.nodeid + "\\n" for item in items))
"""


def test_the_lanes_leave_out_exactly_the_tests_the_lister_names(tmp_path):
    """The guard of the class (MX-2): for every test file the collection reaches, the tests the conftest deselects
    under HEADRACE_NO_TIMED=1 (parameters folded into their function) are the node ids tests/_timed.py prints"""
    (tmp_path / "deselected_recorder.py").write_text(RECORDER, encoding="utf-8")
    record = tmp_path / "deselected"
    env = {**os.environ, "HEADRACE_NO_TIMED": "1", "DESELECTED_RECORD": str(record),
           "PYTHONPATH": os.pathsep.join([str(tmp_path), str(ROOT / "src")])}
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
                           "-p", "deselected_recorder", f"--basetemp={tmp_path / 'basetemp'}", "tests"],
                          cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    selected = [line for line in done.stdout.splitlines() if line.startswith("tests/") and "::" in line]
    deselected = record.read_text(encoding="utf-8").splitlines() if record.exists() else []  # ids hold spaces
    collected = {node.split("::")[0] for node in selected + deselected}
    listed = {node for node in _lister(str(ROOT)).stdout.splitlines() if node.split("::")[0] in collected}
    assert {node.split("[")[0] for node in deselected} == listed
    assert len(listed) > 100  # the suite's tests of measured time are found (249 on f8ba4bf4)
