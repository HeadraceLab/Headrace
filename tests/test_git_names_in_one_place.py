"""The guard of the one place that hands git a revision as a person typed it (cli_git.commit_named; ledger rows N-502 and
02-11). Read from the syntax tree of every module of the package, but for the runner itself (git_runs): each call of the
runner, and of a function that hands its arguments on to it (ASKS), and in the arguments for git each element that is no
constant.

- An element passes where it is `full_id(...)`, or that with a constant after it (`f"{full_id(commit)}^{{tree}}"`): full_id gives
  back a full id of a commit and nothing else, and git cannot read one as an option.
- Every other one stands in NOT_AN_OPTION, with why git cannot read it as an option. The list only shrinks: a new site
  fails here, and so does an entry that is gone.
- Arguments that the finder cannot follow fail; they are never passed over. So does the name of one of these functions that is
  used as a value and not called, but for HANDED_AS_VALUES, and an import of it under another name.
- The text --end-of-options stands in the one place alone, its reasons included: git 2.20.1 refuses the option at
  other questions (measured for diff, ls-tree, read-tree, rev-list, reflog, symbolic-ref, for-each-ref and ls-files).

Followed: a list written at the call, one that a variable of the same function holds (assigned, added to, appended to), a
constant of a module, `+`, `*`, a slice, `list(...)` and both sides of a conditional.

Blind to it: a list that is changed through a second name for it or by a function it was given to; a function that
hands on what its caller gives it by a name bound at run time (getattr); a name that hides a constant of the module and
is no variable of the function that makes the call, a variable of an outer function or the parameter of a lambda;
another function put in the place of full_id under that name (`full_id = str`), since only a `def` of it is counted;
the directory a call is made in (the value of -C, which git reads as a path) and what goes to git by standard input or
by the environment, where nothing is read as an option; and a git that is started without the runner, which
tests/test_git_starts_once.py holds."""
import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
RUNNER = "git_runs.py"
FULL_ID = "full_id"
OPTION, THE_ONE_PLACE = "--end-of-options", ("cli_git.py", "commit_named")
LIST, WORDS, NONE = "a list", "words", "no argument for git"
# (the module that defines it, the function) -> (how it takes the arguments for git, the first place among its own
# arguments at a call: a method's without self)
ASKS = {
    (RUNNER, "git_answer"): (LIST, 0),
    (RUNNER, "Contents"): (NONE, 0),  # its questions go by standard input
    (RUNNER, "Fed"): (LIST, 2),  # the command alone: its questions go by standard input
    ("cli_git.py", "run_git"): (LIST, 0),
    ("cli_git.py", "_bound"): (LIST, 0),
    ("cli_git_revision.py", "_ask"): (LIST, 1),
    ("cli_git_revision.py", "_status"): (LIST, 1),
    ("cli_side_objects.py", "asked_of_git"): (LIST, 0),
    ("baseline.py", "_asked_git"): (LIST, 1),
    ("hooks.py", "_ask"): (WORDS, 0),
    ("hooks.py", "_git"): (WORDS, 1),
    ("git_state.py", "_run_git"): (WORDS, 1),
    ("git_state.py", "ask"): (WORDS, 0),  # the parameter of passed_over: one of the two of HANDED_AS_VALUES
}
NAMES = {name for _, name in ASKS}
NOT_AN_OPTION = {
    ("cli_git.py", "commit_named", "revision"):
        "the one place: after --end-of-options, which git 2.20.1 tolerates at rev-parse; what comes back passes full_id",
    ("cli_git_revision.py", "_no_commit_yet", "branch"): "the full name of a branch, refs/heads/..., as git gave it",
    ("cli_git_revision.py", "_holds_an_entry", 'f"logs/{branch}"'): "it begins with logs/",
    ("cli_git_revision.py", "extract_revision", "f\"--prefix={into.as_posix().rstrip('/')}/\""): "joined to its option",
    ("cli_git_revision.py", "extract_index", "f\"--prefix={into.as_posix().rstrip('/')}/\""): "joined to its option",
    ("cli_baseline_moves.py", "_git_renames", "prefix + rel"): "a path, after --",
    ("cli_side_view.py", "_record_of", "key"): "one of the view's own names of a key: it begins with core.",
    ("cli_side_view.py", "_runs", "key"): "it begins with filter.",
    ("baseline.py", "_rule_of", "rel"): "a path, after --",
    ("git_state.py", "passed_over", "place"): "the place of a .git: .git, ../.git and so on (unsearchable.nearest_git)",
}
# Handed on as a value: to passed_over, whose calls of it (ask) are read like every other
HANDED_AS_VALUES = {("git_state.py", "_git_directories", "_run_git"), ("hooks.py", "GitHooks._look_nearer", "self._ask")}
UNFOLLOWED = "cannot be followed: "


def _form(text) -> str:
    """An expression, by its tree: the same whatever the interpreter writes for it"""
    return ast.dump(ast.parse(text, mode="eval").body if isinstance(text, str) else text)


def _name(node):
    return getattr(node, "attr", None) or getattr(node, "id", None)


def _module_values(tree) -> dict:
    """{name: the values assigned to it at the top of a module}"""
    found = {}
    for each in tree.body:
        for target in each.targets if isinstance(each, ast.Assign) else ():
            if isinstance(target, ast.Name):
                found.setdefault(target.id, []).append(each.value)
    return found


def _imported(tree) -> dict:
    """{name: (module of the package, its name there)} of the imports from modules of the package"""
    return {each.asname or each.name: (f"{(node.module or '').rsplit('.', 1)[-1]}.py", each.name)
            for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) for each in node.names}


class _Finder(ast.NodeVisitor):
    """sites: {(module, function, expression by its tree): its lines} of the elements that do not pass by themselves;
    values: {(module, function, expression as written)} of the functions used as values; seen: the functions called"""

    def __init__(self, module: str, trees: dict):
        self.module, self.trees = module, trees
        self.stack, self.functions = [], []
        self.sites, self.values, self.seen = {}, set(), set()
        self.shown, self.line = {}, 0  # the line of the call that is read

    def _site(self) -> str:
        return ".".join(self.stack) or "<module>"

    def visit_ClassDef(self, node):
        self.stack.append(node.name)
        self.generic_visit(node)
        self.stack.pop()

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.functions.append(node)
        for each in [*node.decorator_list, *node.args.defaults, *(each for each in node.args.kw_defaults if each), *node.body]:
            self.visit(each)  # not its annotations: a type is no call
        self.functions.pop()
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_AnnAssign(self, node):
        self.visit(node.target)
        if node.value is not None:
            self.visit(node.value)

    def visit_ImportFrom(self, node):
        for each in node.names:
            if each.name in NAMES and each.asname not in (None, each.name):
                self._fail(node, f"import of {each.name} as {each.asname}")

    def visit_Name(self, node):
        if self._asks(node) and isinstance(node.ctx, ast.Load):
            self.values.add((self.module, self._site(), ast.unparse(node)))
        self.generic_visit(node)

    visit_Attribute = visit_Name

    def _asks(self, node):
        """The entry of ASKS that a name stands for in this module; None where it is none of them"""
        name = _name(node)
        if name not in NAMES:
            return None
        if (self.module, name) in ASKS:
            return self.module, name
        if name == "ask":  # an ordinary word elsewhere
            return None
        known = [key for key in ASKS if key[1] == name]
        taken = _imported(self.trees[self.module]).get(name)
        return taken if taken in known else known[0]

    def visit_Call(self, node):
        asked = self._asks(node.func)
        if asked is None:
            return self.generic_visit(node)
        self.seen.add(asked)
        self.line = node.lineno
        kind, first = ASKS[asked]
        given = node.args[first:]
        if kind == LIST:
            given = given[:1] or [each.value for each in node.keywords if each.arg in ("args", "words")]
            if given:
                self._list(given[0])
            else:
                self._fail(node, ast.unparse(node))
        elif kind == WORDS:
            for each in given:
                self._list(each.value) if isinstance(each, ast.Starred) else self._element(each)
        for each in ast.iter_child_nodes(node):
            if each is not node.func:
                self.visit(each)
        if isinstance(node.func, ast.Attribute):
            self.visit(node.func.value)

    def _fail(self, node, what: str) -> None:
        self.sites.setdefault((self.module, self._site(), UNFOLLOWED + what), set()).add(node.lineno)

    def _list(self, node, within=()) -> None:
        """The elements of an expression that gives a list of arguments"""
        if isinstance(node, (ast.List, ast.Tuple)):
            for each in node.elts:
                self._list(each.value, within) if isinstance(each, ast.Starred) else self._element(each)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            self._list(node.left, within)
            self._list(node.right, within)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            self._list(node.left, within)
        elif isinstance(node, ast.IfExp):
            self._list(node.body, within)
            self._list(node.orelse, within)
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Slice):
            self._list(node.value, within)
        elif isinstance(node, ast.Call) and getattr(node.func, "id", None) in ("list", "tuple") and len(node.args) == 1:
            self._list(node.args[0], within)
        elif isinstance(node, ast.Name) and node.id not in within:
            self._variable(node, within + (node.id,))
        elif not isinstance(node, ast.Name):
            self._fail(node, ast.unparse(node))

    def _variable(self, node, within) -> None:
        function = self.functions[-1] if self.functions else None
        if function is not None and self._own(node.id, function):
            return
        values = self._local(node.id, function) if function is not None else []
        if values is None:
            return self._fail(node, node.id)
        if not values:
            values = self._constant(self.module, node.id)
        if not values:
            return self._fail(node, node.id)
        for value, one in values:
            self._element(value) if one else self._list(value, within)

    def _own(self, name: str, function) -> bool:
        """Whether name is the parameter by which a function of ASKS takes the arguments for git: its callers are read"""
        asked = ASKS.get((self.module, function.name))
        stored = any(isinstance(each, ast.Name) and each.id == name and not isinstance(each.ctx, ast.Load)
                     for each in ast.walk(function))
        if asked is None or stored:
            return False
        if asked[0] == WORDS:
            return getattr(function.args.vararg, "arg", None) == name
        places = [each.arg for each in function.args.args]
        return asked[0] == LIST and places[asked[1]:asked[1] + 1] == [name]

    @staticmethod
    def _local(name: str, function):
        """[(value, whether it is one element)] of what a function puts into its variable; None where that cannot be followed,
        [] where the function has no such variable"""
        found, known = [], 0
        parameters = function.args
        if name in [each.arg for each in (*parameters.posonlyargs, *parameters.args, *parameters.kwonlyargs, parameters.vararg,
                                          parameters.kwarg) if each is not None]:
            return None
        for each in ast.walk(function):
            targets = each.targets if isinstance(each, ast.Assign) else [getattr(each, "target", None)] if isinstance(
                each, (ast.AnnAssign, ast.AugAssign)) else []
            for target in targets:
                if getattr(target, "id", None) == name:
                    if each.value is None or isinstance(each, ast.AugAssign) and not isinstance(each.op, ast.Add):
                        return None
                    known += 1
                    found.append((each.value, False))
                elif isinstance(target, ast.Subscript) and getattr(target.value, "id", None) == name:
                    return None
            if isinstance(each, ast.Call) and getattr(getattr(each.func, "value", None), "id", None) == name:
                if each.func.attr not in ("append", "extend", "insert") or each.keywords:
                    return None
                found.append((each.args[-1], each.func.attr != "extend"))
        stored = sum(isinstance(each, ast.Name) and each.id == name and not isinstance(each.ctx, ast.Load)
                     for each in ast.walk(function))
        return found if stored == known else None

    def _constant(self, module: str, name: str) -> list:
        """[(value, False)] of a name that a module of the package binds at its top, or imports from another one"""
        tree = self.trees.get(module)
        if tree is None:
            return []
        values = _module_values(tree).get(name)
        if values is not None:
            return [(value, False) for value in values]
        taken = _imported(tree).get(name)
        return self._constant(*taken) if taken is not None and taken != (module, name) else []

    def _element(self, node) -> None:
        if isinstance(node, ast.Constant) or self._full_id(node):
            return
        if isinstance(node, ast.JoinedStr):
            if all(isinstance(each, ast.Constant) for each in node.values) or (
                    isinstance(node.values[0], ast.FormattedValue) and node.values[0].conversion == -1
                    and node.values[0].format_spec is None and self._full_id(node.values[0].value)
                    and all(isinstance(each, ast.Constant) for each in node.values[1:])):
                return
        if isinstance(node, ast.Name) and not (self.functions and self._local(node.id, self.functions[-1]) != []):
            values = self._constant(self.module, node.id)
            if values and all(isinstance(value, ast.Constant) for value, _ in values):
                return
        site = self.module, self._site().rsplit(".", 1)[-1], _form(node)
        self.sites.setdefault(site, set()).add(self.line or node.lineno)
        self.shown[site] = ast.unparse(node)

    @staticmethod
    def _full_id(node) -> bool:
        return isinstance(node, ast.Call) and _name(node.func) == FULL_ID and len(node.args) == 1 and not node.keywords


def _package() -> dict:
    return {path.relative_to(PACKAGE).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
            for path in sorted(PACKAGE.rglob("*.py"))}


def _found(trees: dict) -> tuple:
    """({site: ["module:line function: expression", one for each call]}, the functions used as values, the functions called) of the package"""
    sites, values, seen = {}, set(), set()
    for module, tree in trees.items():
        if module == RUNNER:
            continue
        finder = _Finder(module, trees)
        finder.visit(tree)
        sites.update({site: [f"{site[0]}:{line} {site[1]}: {finder.shown.get(site, site[2])}" for line in sorted(lines)]
                      for site, lines in finder.sites.items()})
        values, seen = values | finder.values, seen | finder.seen
    return sites, values, seen


def test_a_revision_reaches_git_as_a_full_id_and_as_typed_in_one_place_alone():
    sites, values, seen = _found(_package())
    listed = {(module, function, _form(text)): (module, function, text) for module, function, text in NOT_AN_OPTION}
    found = sorted(line for site, shown in sites.items() if site not in listed for line in shown)
    assert not found, ("hand git full_id(commit), the id that cli_git.commit_named gave, or say in NOT_AN_OPTION why git cannot "
                       "read it as an option:\n" + "\n".join(found))
    assert sorted(entry for site, entry in listed.items() if site not in sites) == [], "gone: take them off NOT_AN_OPTION"
    assert sorted(values - HANDED_AS_VALUES) == [], "call it with its arguments, so that they can be read"
    assert sorted(HANDED_AS_VALUES - values) == [], "gone: take them off HANDED_AS_VALUES"
    assert sorted(set(ASKS) - seen) == [], "called nowhere: take them off ASKS"


def _holders(trees: dict) -> set:
    """{(module, function)} of the texts that hold the option"""
    found = set()

    def look(node, module, function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and OPTION in node.value:
            found.add((module, function))
        for each in ast.iter_child_nodes(node):
            look(each, module, function)
    for module, tree in trees.items():
        look(tree, module, "<module>")
    return found


def test_the_option_that_older_gits_do_not_know_stands_in_one_function():
    assert _holders(_package()) == {THE_ONE_PLACE}
    made = {"cli_git.py": ast.parse(f"def commit_named():\n    _bound(['rev-parse', '{OPTION}'])\n"),
            "another.py": ast.parse(f"def f():\n    _ask(1, ['ls-tree', '{OPTION}'])\nX = f'{OPTION} {{1}}'\n")}
    assert _holders(made) == {THE_ONE_PLACE, ("another.py", "f"), ("another.py", "<module>")}


def test_full_id_is_one_function():
    """The guard knows it by its name"""
    assert [module for module, tree in _package().items() for each in ast.walk(tree)
            if isinstance(each, ast.FunctionDef) and each.name == FULL_ID] == ["cli_git.py"]


def _made(body: str, module: str = "cli_git.py", more: str = "") -> tuple:
    """(what does not pass, the functions used as values) in a made module of one function f"""
    lines = "".join(f"    {line}\n" for line in body.splitlines())
    sites, values, _ = _found({module: ast.parse(f"{more}def f(top, revision, commit, asked):\n{lines}")})
    return [line.split(" f: ", 1)[-1] for shown in sites.values() for line in shown], values


def test_the_finder_finds_each_kind():
    for body, found in {
        "_bound(['diff', '--raw', revision, '--'], top)": ["revision"],
        "_bound(['diff', '--raw', full_id(commit), '--'], top)": [],
        "_bound(['diff', '--raw', cli_git.full_id(commit), '--'], top)": [],
        "args = ['diff'] + (['--cached'] if top else [])\nrun_git(args + [revision, '--'], top)": ["revision"],
        "args = ['diff']\nargs.append(revision)\nrun_git(args, top)": ["revision"],
        "args = ['diff']\nargs += [revision]\ngit_runs.git_answer(args[:1] + ['-z'] + args[1:])": ["revision"],
        "_bound(['ls-tree', f'{revision}^{{tree}}'], top)": ["f'{revision}^{{tree}}'"],
        "_bound(['ls-tree', f'{full_id(commit)}^{{tree}}'], top)": [],
        "_bound(['ls-tree', f'--{full_id(commit)}'], top)": ["f'--{full_id(commit)}'"],
        "_bound(['ls-tree', f'{full_id(commit)}{revision}'], top)": ["f'{full_id(commit)}{revision}'"],
        "_bound(['ls-tree', full_id(commit) + revision], top)": ["full_id(commit) + revision"],
        "_bound(['diff', *revision], top)": [UNFOLLOWED + "revision"],
        "_bound(top.split(), top)": [UNFOLLOWED + "top.split()"],
        "_bound([each for each in top], top)": [UNFOLLOWED + "[each for each in top]"],
        "for args in top:\n    _bound(args, top)": [UNFOLLOWED + "args"],
        "args = ['diff']\nargs[0] = revision\n_bound(args, top)": [UNFOLLOWED + "args"],
        "_bound(COMMAND + [FILTER], top)": [],
        "_bound(MADE, top)": ["str(1)"],
        "_bound(where=top)": [UNFOLLOWED + "_bound(where=top)"],
    }.items():
        assert _made(body, more="COMMAND = ['diff', '-z']\nFILTER = '--cached'\nMADE = [str(1)]\n")[0] == [
            each if each.startswith(UNFOLLOWED) else ast.unparse(ast.parse(each)) for each in found], body


def test_the_finder_fails_on_a_function_that_is_not_called_where_it_stands():
    assert _made("asked.submit(run_git, ['diff', revision])") == ([], {("cli_git.py", "f", "run_git")})
    assert _made("ask = git_runs.git_answer\nask(['diff', revision])") == ([], {("cli_git.py", "f", "git_runs.git_answer")})
    assert _made("pass", more="from headrace.git_runs import git_answer as ask_git\n")[0] == [
        f"cli_git.py:1 <module>: {UNFOLLOWED}import of git_answer as ask_git"]


def test_the_finder_reads_the_words_of_a_method():
    assert _made("self._git('the hooks directory', 'rev-parse', revision)", "hooks.py")[0] == ["revision"]
    assert _made("self._ask(*revision)", "hooks.py")[0] == [UNFOLLOWED + "revision"]
