"""Every program Headrace starts is found in one place (line R-B, part two, after the independent look of 2026-12-12,
its finding M2). The second opinion's program was looked up with shutil.which outside Windows, beside host_programs,
the one lookup git and init use, and shutil.which takes an empty or relative entry of PATH: a reviewer the repository
holds ran in place of the host's. This guard keeps a second way of finding or starting a program from coming back.

It reads every module of src/headrace with ast and holds three things:
1. No other way: none of OTHER_WAYS is called anywhere (shutil.which, os.system, the exec and spawn families, ...), no
   module but host_programs reads the search path (PATH from the environment, os.defpath, os.get_exec_path), and
   subprocess is imported only as itself.
2. Every start (subprocess.run, Popen, call, check_call, check_output) is listed in STARTS by its module and
   function, with the function that gives its program; a start not listed fails, and so does a listed one that is
   gone. The function that holds the start (or the one named as "via", which hands the program to it) calls that
   function.
3. Each function that gives a program is of a kind of ORIGINS: LOOKUP, defined in host_programs or calling a function
   of it; INTERPRETER, Headrace's own interpreter (sys.executable, or a function of this kind); SYSTEM, the one
   program named by its absolute path under the system's own directory (taskkill on Windows), with no lookup.

Blind to it: which value a start really receives (the behaviour tests of tests/test_git_program.py hold that for git
and the second opinion), a start through a name bound at run time (getattr), and a third-party library that starts a
program."""
import ast
import collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "src" / "headrace"
LOOKUP_MODULE = "host_programs.py"

STARTERS = {"run", "Popen", "call", "check_call", "check_output"}
# Every other way of finding or starting a program, by its owner and name
OTHER_WAYS = {
    "shutil": {"which"},
    "os": {"system", "popen", "startfile", "get_exec_path", "posix_spawn", "posix_spawnp", "execl", "execle", "execlp",
           "execlpe", "execv", "execve", "execvp", "execvpe", "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv",
           "spawnve", "spawnvp", "spawnvpe"},
    "subprocess": {"getoutput", "getstatusoutput"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
    "pty": {"spawn"},
    "webbrowser": {"open", "open_new", "open_new_tab", "get"},
    "spawn": {"find_executable", "spawn"},  # distutils.spawn
}

# The one start of a process (line K8 L1, the design of 2026-12-22, F1): children.start, whose program is the first
# element of the argument list its caller gives; its callers are listed in STARTS like every start, by the call of
# children.start or children.run_once, with the function that gives their program
ROOT = ("children.py", "start")
CHILDREN_STARTERS = {"start", "run_once"}

# The starts of the package: (module, function) -> the function that gives the program ("module:function"), and the
# function that hands it to the start when that is not the start's own function
STARTS = {
    # whether git ignores the baseline, asked by rules check (the designer's choice (a) of 2026-12-21, section 2) and
    # by headrace baseline
    ("baseline.py", "_asked_git"): {"program": "host_programs.py:git_command"},
    ("core_second_opinion_run.py", "_started"): {"program": "core_second_opinion_run.py:program_of",
                                                 "via": "core_second_opinion_run.py:run_program"},
    ("core_second_opinion_run_tree.py", "_taskkill"): {"program": "core_second_opinion_run_tree.py:taskkill_program"},
    # the one git that is asked question after question (cat-file): for the contents of a staged check, and for the view
    # of a side of git (design K1 line B, shape V), its contents, and its kinds and sizes
    ("git_runs.py", "Fed._start"): {"program": "host_programs.py:git_command"},
    ("git_runs.py", "git_answer"): {"program": "host_programs.py:git_command"},
    ("parse_isolation.py", "python_child_check"): {"program": "parse_isolation.py:isolated_python"},
    ("parse_isolation.py", "trial_parse"): {"program": "parse_isolation.py:isolated_python"},
    # line R-D (repair/rd3): the one exchange with a limited child, which the regex probe and the R patterns use
    ("repository_regex.py", "ask_limited_children"): {"program": "parse_isolation.py:isolated_python"},
    ("ts_worker.py", "TreeSitterWorker._ensure_started"): {"program": "ts_worker.py:worker_command"},
}
# The kind of each function that gives a program
ORIGINS = {
    "host_programs.py:git_command": "LOOKUP",
    "core_second_opinion_run.py:program_of": "LOOKUP",
    "parse_isolation.py:isolated_python": "INTERPRETER",
    "ts_worker.py:worker_command": "INTERPRETER",
    "core_second_opinion_run_tree.py:taskkill_program": "SYSTEM",
}
SYSTEM_PROGRAMS = {"core_second_opinion_run_tree.py:taskkill_program"}  # taskkill.exe under %SystemRoot%\System32


def _is_path_read(node) -> bool:
    """os.environ["PATH"], os.environ.get("PATH"), os.getenv("PATH") or os.defpath"""
    if isinstance(node, ast.Attribute) and node.attr == "defpath":
        return True
    if isinstance(node, ast.Subscript) and _is_environ(node.value):
        return isinstance(node.slice, ast.Constant) and node.slice.value == "PATH"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args:
        first = node.args[0]
        named = isinstance(first, ast.Constant) and first.value == "PATH"
        return named and ((node.func.attr == "get" and _is_environ(node.func.value)) or node.func.attr == "getenv")
    return False


def _is_environ(node) -> bool:
    return isinstance(node, ast.Attribute) and node.attr == "environ"


class _Finder(ast.NodeVisitor):
    def __init__(self, module: str):
        self.module, self.stack, self.starts, self.other = module, [], [], []

    def _scope(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def _where(self) -> str:
        return ".".join(self.stack) or "<module>"

    def visit_Call(self, node):
        func = node.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            owner, name = func.value.id, func.attr
            if owner == "subprocess" and name in STARTERS:
                self.starts.append((self.module, self._where()))
            elif owner == "children" and name in CHILDREN_STARTERS:
                self.starts.append((self.module, self._where()))
            elif name in OTHER_WAYS.get(owner, ()):
                self.other.append((self.module, self._where(), f"{owner}.{name}"))
        self.generic_visit(node)

    def visit_ImportFrom(self, node):
        if node.module in ("subprocess", "shutil", "os", "pty", "asyncio", "webbrowser"):
            for alias in node.names:
                if alias.name in STARTERS | {way for ways in OTHER_WAYS.values() for way in ways}:
                    self.other.append((self.module, self._where(), f"from {node.module} import {alias.name}"))

    def visit_Import(self, node):
        for alias in node.names:
            if alias.name == "subprocess" and alias.asname not in (None, "subprocess"):
                self.other.append((self.module, self._where(), f"import subprocess as {alias.asname}"))

    def generic_visit(self, node):
        if self.module != LOOKUP_MODULE and _is_path_read(node):
            self.other.append((self.module, self._where(), "a read of the search path"))
        super().generic_visit(node)


def found(source: str, module: str) -> _Finder:
    finder = _Finder(module)
    finder.visit(ast.parse(source))
    return finder


def _package() -> list:
    return [found(path.read_text(encoding="utf-8"), path.relative_to(PACKAGE).as_posix())
            for path in sorted(PACKAGE.rglob("*.py"))]


def _function(name: str):
    module, qualified = name.split(":")
    node = ast.parse((PACKAGE / module).read_text(encoding="utf-8"))
    for part in qualified.split("."):
        node = next(child for child in ast.iter_child_nodes(node)
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and child.name == part)
    return node


def _calls(node, name: str) -> bool:
    return any(isinstance(call, ast.Call) and (getattr(call.func, "id", None) == name
                                               or getattr(call.func, "attr", None) == name)
               for call in ast.walk(node))


def _lookup_functions() -> set:
    tree = ast.parse((PACKAGE / LOOKUP_MODULE).read_text(encoding="utf-8"))
    return {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}


def test_no_program_is_found_or_started_another_way():
    other = [site for finder in _package() for site in finder.other]
    assert other == [], "find a program with host_programs and start it with subprocess, listed in STARTS"


def test_every_start_is_listed_with_the_function_that_gives_its_program():
    starts = collections.Counter(site for finder in _package() for site in finder.starts)
    assert starts[ROOT] == 1, "children.start holds the one start of a process"
    del starts[ROOT]
    assert sorted(set(starts) - set(STARTS)) == [], "list each new start in STARTS with the function of its program"
    assert sorted(set(STARTS) - set(starts)) == [], "these starts are no longer there"


def test_each_start_takes_its_program_from_its_listed_function():
    for (module, function), entry in STARTS.items():
        holder = _function(entry.get("via", f"{module}:{function}"))
        assert _calls(holder, entry["program"].split(":")[1]), (module, function, entry)
        if "via" in entry:
            assert _calls(holder, function.split(".")[-1]), (module, function, entry)


def test_each_program_comes_from_the_lookup_the_interpreter_or_the_system_s_own_directory():
    lookups = _lookup_functions()
    assert {entry["program"] for entry in STARTS.values()} <= set(ORIGINS)
    for name, kind in ORIGINS.items():
        node = _function(name)
        if kind == "LOOKUP":
            assert name.startswith(LOOKUP_MODULE + ":") or any(_calls(node, lookup) for lookup in lookups), name
        elif kind == "INTERPRETER":
            uses_executable = any(isinstance(item, ast.Attribute) and item.attr == "executable"
                                  and getattr(item.value, "id", None) == "sys" for item in ast.walk(node))
            assert uses_executable or _calls(node, "isolated_python"), name
        else:
            assert kind == "SYSTEM" and name in SYSTEM_PROGRAMS, name


def test_the_finder_finds_each_other_way_and_each_start():
    source = (
        "import subprocess as sp\n"
        "from shutil import which\n"
        "def a(p):\n"
        "    shutil.which('git'); os.system('x'); os.execvp('git', []); os.posix_spawnp('git', [], {})\n"
        "    os.environ.get('PATH'); os.environ['PATH']; os.getenv('PATH'); os.defpath; os.get_exec_path()\n"
        "    asyncio.create_subprocess_exec('git'); pty.spawn('git'); subprocess.getoutput('git')\n"
        "def b(p):\n"
        "    subprocess.run([p]); subprocess.Popen([p]); os.environ.get('HOME'); shutil.copy(p, p)\n"
        "def c(p):\n"
        "    children.start([p]); children.run_once([p], seconds=1, cap=1); children.end(p, 'done')\n"
    )
    finder = found(source, "m.py")
    assert [what for _, _, what in finder.other] == [
        "import subprocess as sp", "from shutil import which", "shutil.which", "os.system", "os.execvp",
        "os.posix_spawnp", "a read of the search path", "a read of the search path", "a read of the search path",
        "a read of the search path", "os.get_exec_path", "asyncio.create_subprocess_exec", "pty.spawn",
        "subprocess.getoutput"]
    assert finder.starts == [("m.py", "b"), ("m.py", "b"), ("m.py", "c"), ("m.py", "c")]
    assert found("import os\ndef c():\n    os.environ.get('PATH')\n", LOOKUP_MODULE).other == []
