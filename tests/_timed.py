"""Which tests measure time or the memory of the process: the one answer the matrix, the conftest and the pregate share
(MX-2; the memory since MX-8).

A test measures time when its function, or a function or method of its own file that it calls (by name, or as
`<name>.<method>` whatever the name before the dot: `self`, `cls` or an object of a class of the file; followed
through the file), does one of these:
- calls a helper of tests/_timing.py (`fastest`, `fastest_and_result`, `in_turn`, and `cpu`, the measure of CPU time
  that `assert_linear` reads inside tests/_timing.py; its count measures `work`, `kept` and `calls` take no time),
  under any name it was imported as, or as `_timing.<helper>`;
- takes an elapsed time of its own: a subtraction of two clock readings, each a clock call (`time.perf_counter()`,
  `monotonic`, `process_time`, `thread_time`, `time`, each also as `*_ns`, `timeit.default_timer`, or the bare names
  after `from time import`) or a name the same function assigned from one (`time.monotonic() - started`);
- uses `timeit.timeit`, `timeit.repeat` or `timeit.Timer`.
A deadline (`time.monotonic() < deadline`, `time.monotonic() + 5`) or a file time (`time.time() - 3600`) is not a
measurement: under load it waits longer, it does not fail.
By the same reach, a test measures the memory of the process when it calls a reading of what the process uses
(MEMORY: `tracemalloc.get_traced_memory`, `tracemalloc.take_snapshot`, `resource.getrusage`, or the bare names after
`from tracemalloc import`), with any arguments, or a helper of the product that returns a process's resident memory
(RESIDENT, by its name under any import or alias: `parse_isolation._resident_bytes`, `ts_worker_io.resident_bytes`,
which `ts_worker` re-exports) asked of the test's own process, `os.getpid()`: a peak or a size of the process's whole
memory, which any other test of the same process (a thread it left, an allocation it caused) can move. A helper asked
of a child (`proc.pid`) reads another process, and a reading in a decorator (a skip condition) is not judged by the
test: neither is a measurement. The state of tracing (`is_tracing`, `start`, `stop`, `reset_peak`) or a limit
(`resource.getrlimit`) is not a reading. Such a test is listed with the tests of
measured time and runs alone as they do (it was red twice in a lane and green alone: queue row MX-8).
Last, a test may be listed by its name (ALONE_BY_NAME, below): a quarantine of one test that failed twice without a
cause, which leaves the lanes and still runs, alone, with the others; each row gives its reason, its queue row and
the day it is looked at again, and the table may only shrink.

`scripts/test-matrix.sh` sets HEADRACE_NO_TIMED=1 in its nine lanes, where tests/conftest.py deselects these tests,
and runs them alone after the lanes from the list this module prints:

    python tests/_timed.py <repository> [<test file> ...]

prints the node ids (`tests/test_x.py::test_y`, `tests/test_x.py::TestZ::test_y`) of the tests of measured time of
every tests/test_*.py of the repository, or of the files named (paths relative to the repository), sorted, one per
line. With `--unreached` first, it prints instead the functions that measure time by themselves and that no test of
their file reaches through the calls followed here, of those test files and, without files named, of the helper
modules `tests/_*.py` and `tests/conftest.py` as well (the lister cannot follow an import, so a measuring function
there is always reported; `tests/_timing.py` holds the helpers the rule names and is not read); then a line
`<file>:<line>: <what to write instead>` for every form of a clock, a helper or a memory reading the reading cannot
follow (REFUSED: a clock, a helper or a memory reading named without being called, a timed measure (`cpu`) built
outside every function, a memory reading taken outside every
function (a lambda or a class body of the module), a RESIDENT helper reached by `getattr` or asked of a pid that is
neither `os.getpid()` nor a child's `<process>.pid`, `time`, `timeit`, `_timing`, `tracemalloc` or `resource` imported
under another name, reached by
`getattr`, `vars`, `__dict__`, `__import__`, `importlib.import_module` or `sys.modules` (each call read by the name the
module's imports give it, under any alias: tests/_resolved_names.py, the Windows-mark scan's resolver too), or
star-imported, and a reading assigned to anything but a plain name or handed out by a function, a method, a fixture or
a lambda that returns or yields it or an expression that holds it, `return 1, time.monotonic()`, other than as a side
of an elapsed time the function takes itself, `return time.perf_counter() - started`),
and it exits with status 1 when it printed such a line (tests/test_timed_tests.py holds both lists empty). It needs
nothing but the standard library, so any interpreter can run it (with -I too).
"""
import ast
import sys
from pathlib import Path

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:  # run as a script under -I, the script's own directory is not on the path
    sys.path.insert(0, _HERE)
from _resolved_names import Names  # noqa: E402  (the one resolver of names, the Windows-mark scan's too: MX-9)

HELPERS = {"fastest", "fastest_and_result", "in_turn", "cpu"}  # cpu: K7 L0, k7l0-2
_CLOCKS = {"perf_counter", "monotonic", "process_time", "thread_time", "time"}
CLOCKS = _CLOCKS | {name + "_ns" for name in _CLOCKS} | {"default_timer"}
TIMEIT = {"timeit", "repeat", "Timer"}
MEMORY = {"tracemalloc": {"get_traced_memory", "take_snapshot"}, "resource": {"getrusage"}}  # MX-8: the readings
# FU-1: the functions of src/ and tests/_*.py that return a reading of a process's memory, each with where it is (found
# by a search for /proc/<pid>/statm, proc_pid_rusage, getrusage, ps, psutil and the like; the follow-ups' account)
RESIDENT = {"_resident_bytes": "headrace.parse_isolation", "resident_bytes": "headrace.ts_worker_io, re-exported by "
            "headrace.ts_worker"}
NO_TIMED_ENV = "HEADRACE_NO_TIMED"
RESULTS_ENV = "HEADRACE_TIMED_RESULTS"  # the conftest prints a timed-result line per test (the matrix's runs alone)


def _imports(tree):
    """(the local names of the _timing helpers, the local names of the clocks imported from time, the local names of
    the memory readings imported from tracemalloc or resource) of a module"""
    helpers, clocks, memory = set(), set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):  # a RESIDENT helper by name from any module, in a function too
            memory |= {alias.asname or alias.name for alias in node.names if alias.name in RESIDENT}
        if isinstance(node, ast.ImportFrom) and node.module in MEMORY:
            memory |= {alias.asname or alias.name for alias in node.names if alias.name in MEMORY[node.module]}
        elif isinstance(node, ast.ImportFrom) and node.module in ("_timing", "time", "timeit"):
            for alias in node.names:
                if node.module == "_timing" and alias.name in HELPERS:
                    helpers.add(alias.asname or alias.name)
                elif node.module != "_timing" and alias.name in CLOCKS:
                    clocks.add(alias.asname or alias.name)
    return helpers, clocks, memory


class _Reader:
    def __init__(self, tree):
        self.helpers, self.clocks, self.memory = _imports(tree)
        self.measures = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                         and node.module == "_timing" for alias in node.names if alias.name in MEASURES}
        self.resident = {alias.asname or alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                         for alias in node.names if alias.name in RESIDENT}

    def resident_call(self, node):
        """Whether node calls a RESIDENT helper (`<module>._resident_bytes(...)`, or a name imported from one)"""
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        if isinstance(func, ast.Attribute):
            return isinstance(func.value, ast.Name) and func.attr in RESIDENT
        return isinstance(func, ast.Name) and func.id in self.resident

    def is_memory(self, node):
        """Whether node calls a reading of the memory of the process: MEMORY with any arguments, or a RESIDENT
        helper asked of the process itself"""
        if self.resident_call(node):
            return _pid_of(node) == "own"
        if not isinstance(node, ast.Call):
            return False
        func = node.func
        if isinstance(func, ast.Attribute):
            return isinstance(func.value, ast.Name) and func.attr in MEMORY.get(func.value.id, ())
        return isinstance(func, ast.Name) and func.id in self.memory

    def is_clock(self, node):
        if not isinstance(node, ast.Call) or node.args or node.keywords:
            return False
        func = node.func
        if isinstance(func, ast.Attribute):
            return func.attr in CLOCKS and isinstance(func.value, ast.Name) and func.value.id in ("time", "timeit")
        return isinstance(func, ast.Name) and func.id in self.clocks

    def readings(self, function):
        """The names a function assigned from a clock call"""
        return {target.id for node in ast.walk(function) if isinstance(node, ast.Assign) and self.is_clock(node.value)
                for target in node.targets if isinstance(target, ast.Name)}

    def elapsed(self, node, readings):
        """Whether node takes an elapsed time: a subtraction of two readings (a clock call, or a name of readings)"""
        def reading(item):
            return self.is_clock(item) or (isinstance(item, ast.Name) and item.id in readings)
        return isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub) and reading(node.left) and reading(node.right)

    def marks(self, function):
        """(whether function measures time or the memory of the process by itself, the names it calls); a memory
        reading in a decorator (a skip condition) is not one the test judges"""
        readings = self.readings(function)
        decorated = {id(inner) for node in getattr(function, "decorator_list", ()) for inner in ast.walk(node)}
        measures, calls = False, set()
        for node in ast.walk(function):
            if self.elapsed(node, readings) or (self.is_memory(node) and id(node) not in decorated):
                measures = True
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if isinstance(func, ast.Name):
                measures = measures or func.id in self.helpers
                calls.add(func.id)
            elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
                owner = func.value.id
                measures = measures or (owner == "_timing" and func.attr in HELPERS) or (
                    owner == "timeit" and func.attr in TIMEIT)
                calls.add(func.attr)  # self.<name>, cls.<name>, and <object>.<name> of a class of the file
        return measures, calls


def _pid_of(call):
    """Whose memory a RESIDENT helper is asked of: "own" (`os.getpid()`, `getpid()`), "child" (`<process>.pid`), or
    None for a pid the reading cannot tell (a name, a parameter)"""
    first = call.args[0] if call.args else None
    if isinstance(first, ast.Call) and not first.args:
        func = first.func
        if (isinstance(func, ast.Attribute) and func.attr == "getpid" and isinstance(func.value, ast.Name)
                and func.value.id == "os") or (isinstance(func, ast.Name) and func.id == "getpid"):
            return "own"
    return "child" if isinstance(first, ast.Attribute) and first.attr == "pid" else None


def _functions(body, prefix=""):
    """{qualified name: node} of the functions of a module body, the methods of its classes as Class::name"""
    found = {}
    for node in body:
        if isinstance(node, ast.ClassDef):
            found.update(_functions(node.body, f"{prefix}{node.name}::"))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found[prefix + node.name] = node
    return found


def _read(source):
    """({qualified name: (whether it measures by itself, the file's functions it calls)}) of source"""
    tree = ast.parse(source)
    reader = _Reader(tree)
    functions = _functions(tree.body)
    by_short = {}
    for name in functions:
        by_short.setdefault(name.rsplit("::", 1)[-1], []).append(name)
    graph = {}
    for name, node in functions.items():
        measures, calls = reader.marks(node)
        graph[name] = (measures, {other for call in calls for other in by_short.get(call, ())})
    return graph


def timed_tests(source):
    """The qualified names (`test_y`, `TestZ::test_y`) of the test functions of source that measure time or the memory
    of the process"""
    graph = _read(source)
    timed = {name for name, (measures, _) in graph.items() if measures}
    grown = True
    while grown:
        grown = False
        for name, (_, callees) in graph.items():
            if name not in timed and callees & timed:
                timed.add(name)
                grown = True
    return {name for name in timed if _is_test(name)}


def unreached_measurers(source):
    """The functions of source that measure time or memory by themselves and that no test of source reaches through the calls
    this module follows: a measurement the reading has lost (the guard of tests/test_timed_tests.py holds it empty)"""
    graph = _read(source)
    reached = {name for name in graph if _is_test(name)}
    todo = list(reached)
    while todo:
        for other in graph[todo.pop()][1] - reached:
            reached.add(other)
            todo.append(other)
    return {name for name, (measures, _) in graph.items() if measures and name not in reached}


# What the reading cannot follow, each with the sentence that says what to write instead (queue row MX-4 (g); review
# R2-L5 of f0ab1ba9): a miss of the reading becomes a red guard instead of a timed test left in the lanes
REFUSED = {
    "clock": "{name} is named without being called (an alias, a partial, an argument, a class attribute), which the "
             "reading cannot follow: call the clock where the reading is taken, `started = time.perf_counter()`",
    "helper": "{name} of tests/_timing.py is named without being called (an alias, a partial, an argument, a class "
              "attribute), which the reading cannot follow: call it in the test or in a function of the test's own "
              "file, `fastest(work)`",
    "import": "`{module}` is imported as `{alias}`, which the reading cannot follow: import it under its own name "
              "(`import {module}`), or import what it holds by name (`from {module} import ...`)",
    "reading": "a clock reading is assigned to `{target}`, which the reading cannot follow: assign it to a plain name "
               "in the function that subtracts it, `started = time.perf_counter()`",
    # MX-6 (review L-2 of matrix-edges)
    "returned": "a clock reading is returned by `{name}` (a function, a method, a fixture or a lambda), which the "
                "reading cannot follow: take the reading in the function that subtracts it, "
                "`started = time.perf_counter()`",
    "reached": "`{text}` reaches `{module}` by a name (getattr, __import__, importlib, sys.modules, vars, __dict__), "
               "which the reading cannot follow: import it by name, `import {module}`, and call what it holds where the "
               "reading is taken",
    "star": "`from {module} import *` binds names the reading cannot see: import what it holds by name "
            "(`from {module} import ...`)",
    # MX-8: a reading of the memory of the process
    "memory": "{name} is named without being called (an alias, a partial, an argument, a class attribute), which the "
              "reading cannot follow: call it where the reading is taken, `top = tracemalloc.get_traced_memory()[1]`",
    # FU-1: a RESIDENT helper of the product
    "resident_pid": "`{text}` asks a reading of resident memory of a pid the reading cannot tell for the test's own "
                    "process or a child's: pass `os.getpid()` where the reading is taken, or the child's `proc.pid`",
    "resident_by_name": "`{text}` reaches `{name}` by a name, which the reading cannot follow: call it by its name "
                        "where the reading is taken, `iso._resident_bytes(os.getpid())`",
    # K7 L0, k7l0b-3: a helper called outside every function (a module-level name, a class attribute, a list for
    # parametrize, a lambda of the module) builds what a test measures with, where no test reaches it by a call
    "helper_outside": "{name} of tests/_timing.py builds a timed measure outside a function (a module-level name, a "
                      "class body, a list for parametrize, a lambda of the module), which no test reaches by a call "
                      "the reading follows: call it in the test or in a function of the test's own file, "
                      "`cpu(floor=0.1)`",
    "outside": "a memory reading is taken outside a function (a lambda or a class body of the module), which no test "
               "reaches by a call the reading follows: take it in the test or in a function of the test's own file, "
               "`top = tracemalloc.get_traced_memory()[1]`",
}
_MODULES = ("time", "timeit", "_timing", *MEMORY)  # the modules whose names the reading follows
NOT_READ = {"tests/_timing.py": "it defines the helpers the rule names"}  # files --unreached passes by, with the reason


def _named(reader, node):
    """"clock", "helper" or "memory" when node names a clock, a helper of tests/_timing.py or a memory reading, else
    None"""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        timeit = TIMEIT if node.value.id == "timeit" else set()
        if node.value.id in ("time", "timeit") and node.attr in CLOCKS | timeit:
            return "clock"
        if node.attr in MEMORY.get(node.value.id, ()) or node.attr in RESIDENT:
            return "memory"
        return "helper" if node.value.id == "_timing" and node.attr in HELPERS else None
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        kinds = (("clock", reader.clocks), ("helper", reader.helpers), ("memory", reader.memory | reader.resident))
        return next((kind for kind, names in kinds if node.id in names), None)
    return None


def _reading_target(reader, node):
    """The text of what a clock reading is assigned to when it is anything but a plain name, else None"""
    value = getattr(node, "value", None)
    values = value.elts if isinstance(value, ast.Tuple) else [value]
    if not any(reader.is_clock(item) for item in values if item is not None):
        return None
    if isinstance(node, ast.Assign):
        plain = isinstance(value, ast.Call) and all(isinstance(target, ast.Name) for target in node.targets)
        return None if plain else ", ".join(ast.unparse(target) for target in node.targets)
    return ast.unparse(getattr(node, "target", node))


MEASURES = {"cpu"}  # the helpers of tests/_timing.py that build a measure a test hands to assert_linear


def _is_measure(reader, func) -> bool:
    """Whether func names a helper that builds a timed measure (MEASURES), by its own name, an alias of it, or as
    `_timing.<name>` (k7l0b-3: such a measure built outside every function is refused; the other helpers measure when
    called, and a module-level lambda that calls them is read as before)"""
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
        return func.value.id == "_timing" and func.attr in MEASURES
    return isinstance(func, ast.Name) and func.id in reader.measures


def _constant(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


_BY_NAME = {"__import__", "importlib.import_module", "import_module", "sys.modules.get"}  # a module named by a string


def _reached(names, node):
    """The module of _MODULES a node reaches by a name the reading cannot follow, else None, each call read by the
    name its imports give it (Names, the Windows scan's resolver: `import importlib as il; il.import_module(...)`
    too): `getattr(time, ...)`, `vars(time)`, `time.__dict__`, `__import__("time")`, `importlib.import_module("time")`,
    `sys.modules["time"]`, `sys.modules.get("time")`"""
    module = None
    if isinstance(node, ast.Subscript) and names.called(node.value) == "sys.modules":
        module = _constant(node.slice)
    elif isinstance(node, ast.Attribute) and node.attr == "__dict__":
        module = names.dotted(node.value)
    elif isinstance(node, ast.Call) and node.args:
        func, first = names.called(node.func), node.args[0]
        if func in ("getattr", "vars"):
            module = names.dotted(first)
        elif func in _BY_NAME:
            module = _constant(first)
    return module if module in _MODULES else None


def _holds_a_reading(reader, node, readings=frozenset()) -> bool:
    """Whether an expression holds a clock call anywhere (`time.monotonic()`, `1, time.monotonic()`,
    `time.monotonic() * 1000`, `time.monotonic() - started` of a parameter) that is not a side of an elapsed time it
    takes itself (`time.perf_counter() - started` of a name the function read from a clock: a measurement by itself,
    which the lister follows to its callers)"""
    if node is None:
        return False
    taken = {id(side) for item in ast.walk(node) if reader.elapsed(item, readings) for side in (item.left, item.right)}
    return any(reader.is_clock(item) and id(item) not in taken for item in ast.walk(node))


def _returned(reader, function):
    """The line where a function or a lambda hands out a clock reading (its lambda body, a return or a yield holds a
    clock call anywhere in its expression: a reading the caller would use, which the reading of the caller cannot
    see), else None"""
    if isinstance(function, ast.Lambda):
        return function.lineno if _holds_a_reading(reader, function.body) else None
    todo, readings = list(function.body), reader.readings(function)
    while todo:  # its own body only: a function nested in it answers for itself
        node = todo.pop()
        if isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom)) and _holds_a_reading(reader, node.value, readings):
            return node.lineno
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            todo.extend(ast.iter_child_nodes(node))
    return None


def refused(source):
    """[(line, sentence)] of every form of a clock, a helper or a memory reading in source that the reading cannot
    follow (REFUSED)"""
    tree = ast.parse(source)
    reader, names = _Reader(tree), Names(tree)
    called = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    in_a_function = {id(inner) for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                     for inner in ast.walk(node)}
    found = set()
    for node in ast.walk(tree):
        if reader.is_memory(node) and id(node) not in in_a_function:
            found.add((node.lineno, REFUSED["outside"]))
        if isinstance(node, ast.Call) and id(node) not in in_a_function and _is_measure(reader, node.func):
            found.add((node.lineno, REFUSED["helper_outside"].format(name=f"`{ast.unparse(node.func)}`")))
        if reader.resident_call(node) and _pid_of(node) is None:
            found.add((node.lineno, REFUSED["resident_pid"].format(text=ast.unparse(node))))
        if isinstance(node, ast.Call) and names.called(node.func) == "getattr" and len(node.args) > 1 \
                and _constant(node.args[1]) in RESIDENT:
            found.add((node.lineno, REFUSED["resident_by_name"].format(text=ast.unparse(node),
                                                                        name=_constant(node.args[1]))))
        functions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
        line = _returned(reader, node) if isinstance(node, functions) else None
        if line is not None:
            found.add((line, REFUSED["returned"].format(name=getattr(node, "name", "lambda"))))
        if _reached(names, node):
            found.add((node.lineno, REFUSED["reached"].format(text=ast.unparse(node), module=_reached(names, node))))
        if isinstance(node, ast.ImportFrom) and node.module in _MODULES and any(a.name == "*" for a in node.names):
            found.add((node.lineno, REFUSED["star"].format(module=node.module)))
        if isinstance(node, ast.Import):
            found |= {(node.lineno, REFUSED["import"].format(module=alias.name, alias=alias.asname))
                      for alias in node.names if alias.name in _MODULES
                      and alias.asname not in (None, alias.name)}
        elif isinstance(node, (ast.Name, ast.Attribute)) and id(node) not in called and _named(reader, node):
            found.add((node.lineno, REFUSED[_named(reader, node)].format(name=f"`{ast.unparse(node)}`")))
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
            target = _reading_target(reader, node)
            if target is not None:
                found.add((node.lineno, REFUSED["reading"].format(target=target)))
    return sorted(found)


def _is_test(name):
    parts = name.split("::")
    return parts[-1].startswith("test") and (len(parts) == 1 or (len(parts) == 2 and parts[0].startswith("Test")))


# The tests run alone BY NAME: a test the reading above does not list (it takes no elapsed time and reads no memory)
# that leaves the lanes all the same and runs alone after them with the listed ones, in every environment of the runs
# alone. It is a quarantine, not a second rule: the designer's answer 10 of 2026-12-10, condition 3 (a second failure
# of a test of the repository's own tooling without a cause means "the test is repaired or quarantined before the next
# merge"), in the form the lead ruled on 2026-12-19: the test still runs, alone, and is never skipped. Each row says
# why (reason), which queue row holds the cause (queue_row) and the day the row is looked at again (look_again). The
# table may only shrink: tests/test_timed_tests.py holds its rows by name, each row's test in place and each row
# needed. (A rule for the shape of the first row's test, a wait for a child with a `timeout=` whose expiry is the
# test's failure, would have moved 20 to 28 tests out of the lanes, tests of the product's behaviour among them.)
ALONE_BY_NAME = {
    "tests/test_matrix_exit.py::test_an_interrupt_while_a_job_starts_ends_the_run_at_once": {
        "reason": "The test waits for the matrix script to end within 8 s of an interrupt, by the clock, 150 times "
                  "an item, and counts the expiry of that wait as its failure; one race of 150 of its item "
                  "[/usr/bin/bash-jobs-9] had not ended in time twice, each time in a Linux lane of a whole merge "
                  "gate (linuxts3.12 on 2026-12-09, linux3.10 on 2026-12-19), and the cause is not known.",
        "queue_row": "interrupt-while-a-job-starts-held-once",
        "look_again": "2027-01-09",
    },
}


def named_tests(relative, source):
    """The qualified names of the tests that ALONE_BY_NAME names in the file `relative` (its path in the repository,
    with `/`) and that source defines: a row of another file, of a test the file no longer holds, or of a function
    that is no test names nothing here"""
    wanted = {node.split("::", 1)[1] for node in ALONE_BY_NAME if node.split("::", 1)[0] == relative}
    if not wanted:
        return set()
    return wanted & {name for name in _functions(ast.parse(source).body) if _is_test(name)}


def alone_tests(relative, source):
    """The tests of the file `relative` that leave the lanes and run alone after them: those that measure time or
    the memory of the process (timed_tests) and those named (named_tests). The one answer of the lister and the
    conftest"""
    return timed_tests(source) | named_tests(relative, source)


def timed_node_ids(root, files=None):
    """The sorted node ids of the tests run alone (alone_tests) of root's tests/test_*.py, or of the files named"""
    root = Path(root)
    paths = sorted((root / "tests").glob("test_*.py")) if files is None else [root / f for f in files]
    found = []
    for path in paths:
        relative = path.relative_to(root).as_posix()
        found += [f"{relative}::{name}" for name in alone_tests(relative, path.read_text(encoding="utf-8"))]
    return sorted(found)


def _guarded_paths(root, files):
    """The files --unreached reads: those named, else every tests/test_*.py, tests/_*.py and tests/conftest.py of
    root but NOT_READ"""
    if files is not None:
        return [root / f for f in files]
    tests = root / "tests"
    found = sorted(set(tests.glob("test_*.py")) | set(tests.glob("_*.py")) | set(tests.glob("conftest.py")))
    return [path for path in found if path.relative_to(root).as_posix() not in NOT_READ]


def unreached_node_ids(root, files=None):
    """The sorted ids (`tests/test_x.py::_Helper::lap`) of the unreached measuring functions of the files
    _guarded_paths names, then the lines `<file>:<line>: <sentence>` of the forms they hold that are REFUSED"""
    root = Path(root)
    found, refusals = [], []
    for path in _guarded_paths(root, files):
        relative = path.relative_to(root).as_posix()
        source = path.read_text(encoding="utf-8")
        found += [f"{relative}::{name}" for name in unreached_measurers(source)]
        refusals += [f"{relative}:{line}: {sentence}" for line, sentence in refused(source)]
    return sorted(found) + refusals


def main(argv):
    unreached = bool(argv) and argv[0] == "--unreached"
    if unreached:
        argv = argv[1:]
    if not argv:
        print("usage: python tests/_timed.py <repository> [<test file> ...]\n"
              "       python tests/_timed.py --unreached <repository> [<test file> ...]", file=sys.stderr)
        return 2
    lines = (unreached_node_ids if unreached else timed_node_ids)(argv[0], argv[1:] or None)
    for line in lines:
        print(line)
    return 1 if any(line.split(":", 2)[1].isdigit() for line in lines) else 0  # a refused form (`<file>:<line>:`)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
