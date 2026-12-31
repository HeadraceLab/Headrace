"""The guard of the one runner of git (headrace.git_runs; design K8, F2): the closed lists of what is not yet moved onto
it, each entry a reading of git's failure that a caller still decides for itself. The lists only shrink: a new site fails
here, and so does an entry that is gone.

1. OWN_STARTS: the functions outside the runner that ask host_programs.git_command for git's program, to start it.
2. NOT_BOUND: the functions that decide that a call of the runner has no limit of time: they call git_answer, or a function
   that hands its own `seconds` on to it (cli_git.run_git, cli_git._objects), without `seconds` or with None. Each gets
   the limit together with what it is to say when git does not answer. None is left.
3. OWN_READINGS: the functions that catch git's failure (CalledProcessError) and say or do something of their own.

Blind to it: a call through a name bound at run time, a None that a variable holds or a conditional expression gives
(`seconds=git_seconds() if step else None`), and a failure caught as a wider class."""
import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
RUNNER = "git_runs.py"
OWN_STARTS = {
    ("baseline.py", "_asked_git"),  # on children, with a limit and words of its own (ledger row N-101)
}
NOT_BOUND = set()  # every call of the runner has the limit; those of OWN_STARTS are not on it
OWN_READINGS = {
    # a staged check's package names: the index source keeps the failure, for which pre-commit refuses
    ("checkers/package_names.py", "IndexSource.blob"),
    ("checkers/package_names.py", "IndexSource.read"),
    ("checkers/package_names.py", "_list_index"),  # outside a repository there is no index
    ("cli_baseline_moves.py", "git_moves"),  # the renames of baseline --update: their entries wait
    ("cli_git.py", "asked_or_refused"),  # the reads of pre-commit: one error line
    ("cli_git.py", "changed_since"),  # check --base: one line, exit status 2
    ("cli_git_revision.py", "_status"),  # the exit status is the answer of the questions that tell a first commit
    ("cli_git_revision.py", "head_commit"),
    # the view of a side: a status its caller names is an answer (a key that is not set, a git without the option), every
    # other failure is CannotRead
    ("cli_side_objects.py", "_answered"),
    # safe_write's questions on what git protects: absent, or a failure that refuses the write
    ("git_state.py", "_git_config_files"),
    ("git_state.py", "_git_directories"),
    ("git_state.py", "passed_over"),
    ("hooks.py", "GitHooks._git"),  # the hooks commands: one line, and nothing is done
    ("hooks.py", "GitHooks._look_nearer"),  # the same, of the question whether git passed over a nearer .git
}


def _name(node):
    return getattr(node, "attr", None) or getattr(node, "id", None)


def _handed(node, place):
    """What a call hands on as `seconds`, by the word or by its place among the arguments; None where it says nothing"""
    word = next((each.value for each in node.keywords if each.arg == "seconds"), None)
    return word if word is not None or place is None or place >= len(node.args) else node.args[place]


def _key(name: str, module: str) -> tuple:
    """A function by its name; one whose name begins with _ is its module's own (two modules have an _objects)"""
    return (module if str(name).startswith("_") else "", name)


def _hands_on(trees: dict) -> dict:
    """{the runner, and every function that hands its own `seconds` on to one of these (_key): the place of `seconds`
    among its arguments, None where it is by the word alone}; trees: {module: its syntax tree}"""
    found, before = {("", "git_answer"): None}, 0
    functions = [(module, each) for module, tree in trees.items() for each in ast.walk(tree)
                 if isinstance(each, ast.FunctionDef)]
    while len(found) != before:
        before = len(found)
        for module, function in functions:
            places = [each.arg for each in function.args.args]
            if "seconds" in places + [each.arg for each in function.args.kwonlyargs] and any(
                    isinstance(each, ast.Call) and _key(_name(each.func), module) in found
                    and getattr(_handed(each, found[_key(_name(each.func), module)]), "id", None) == "seconds"
                    for each in ast.walk(function)):
                found.setdefault(_key(function.name, module), places.index("seconds") if "seconds" in places else None)
    return found


class _Sites(ast.NodeVisitor):
    def __init__(self, module: str, hands_on: dict):
        self.module, self.stack, self.hands_on = module, [], hands_on
        self.starts, self.unbound, self.readings = set(), set(), set()

    def _scope(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = _scope

    def _site(self):
        return self.module, ".".join(self.stack) or "<module>"

    def visit_Call(self, node):
        name = _name(node.func)
        if name == "git_command":
            self.starts.add(self._site())
        if _key(name, self.module) in self.hands_on:
            seconds = _handed(node, self.hands_on[_key(name, self.module)])
            if seconds is None or isinstance(seconds, ast.Constant) and seconds.value is None:
                self.unbound.add(self._site())
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        names = {getattr(each, "attr", None) or getattr(each, "id", None) for each in ast.walk(node.type or node)
                 if isinstance(each, (ast.Name, ast.Attribute))} if node.type is not None else set()
        if names & {"CalledProcessError", "GitFailed"}:
            self.readings.add(self._site())
        self.generic_visit(node)


def _sites(tree, module: str, hands_on: dict) -> _Sites:
    found = _Sites(module, hands_on)
    found.visit(tree)
    return found


def _package():
    starts, unbound, readings = set(), set(), set()
    trees = {path.relative_to(PACKAGE).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
             for path in sorted(PACKAGE.rglob("*.py"))}
    hands_on = _hands_on(trees)
    for module, tree in trees.items():
        if module == RUNNER:
            continue
        found = _sites(tree, module, hands_on)
        starts, unbound, readings = starts | found.starts, unbound | found.unbound, readings | found.readings
    return starts, unbound, readings


def test_the_runner_starts_git_and_the_listed_functions_not_yet_moved():
    assert (PACKAGE / RUNNER).is_file(), "headrace.git_runs is the one runner of git"
    starts, unbound, readings = _package()
    assert sorted(starts - OWN_STARTS) == [], "ask git through headrace.git_runs"
    assert sorted(OWN_STARTS - starts) == [], "moved onto the runner: take them off OWN_STARTS"
    assert sorted(unbound - NOT_BOUND) == [], "give the call its limit: seconds=git_seconds(), cap=..."
    assert sorted(NOT_BOUND - unbound) == [], "bound now: take them off NOT_BOUND"
    assert sorted(readings - OWN_READINGS) == [], "let the failure reach the caller that says it, or list it with why"
    assert sorted(OWN_READINGS - readings) == [], "these readings are gone: take them off OWN_READINGS"


def test_the_finder_finds_each_kind():
    source = ("def a():\n    try:\n        run_git(['x'])\n    except (subprocess.CalledProcessError, OSError):\n        pass\n"
              "class B:\n    def c(self):\n        host_programs.git_command(); run_git(['x'], seconds=1)\n"
              "def d():\n    try:\n        pass\n    except ValueError:\n        pass\n"
              "def run_git(args, seconds=None):\n    return git_runs.git_answer(args, seconds=seconds)\n"
              "def _e(names, seconds):\n    run_git(names, seconds=seconds)\n"
              "def f():\n    _e([], None)\ndef g():\n    _e([], 5)\ndef h():\n    git_runs.git_answer(['x'])\n")
    tree = ast.parse(source)
    hands_on = _hands_on({"m.py": tree})
    assert hands_on == {("", "git_answer"): None, ("", "run_git"): 1, ("m.py", "_e"): 1}
    found = _sites(tree, "m.py", hands_on)
    assert (found.starts, found.readings) == ({("m.py", "B.c")}, {("m.py", "a")})
    assert found.unbound == {("m.py", name) for name in "afh"}
    assert _sites(ast.parse("def i():\n    _e(1)\n"), "another.py", hands_on).unbound == set()
