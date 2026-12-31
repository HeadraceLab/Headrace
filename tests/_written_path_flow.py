"""Where a text that a file of the project writes is made into a path: the search behind
tests/test_written_paths_whole_list.py (K2 line 3). It reads the source of the package as syntax trees and runs none of
it.

WHAT IS KNOWN OF IT IS ITS CASES, small modules in three tables of the test file, under the numbers below:
- WAYS (W, S): shapes in which it is known to follow a written text from the reader of a file (W) to where a path is made of
  it (S). A test for each case; and each case was seen to fail when its way is taken out of the code below (2026-12-25, by a
  script outside the repository);
- LOST (L): shapes in which it is known to lose the text, or to take what it meets for no text. A test for each case;
- TOO_MUCH (N): shapes in which it is known to name a function that makes no path of the text. A test for each case.
OF ANOTHER SHAPE NOTHING IS CLAIMED: it may be followed, or lost. What stands beside a number is a name for its cases and says
no more than they do.

WAYS: a text is followed through
W1  the answer of a reader
W2  an assignment
W3  a name of the outer function, or of the module
W4  the target of a loop
W5  a part of an expression
W6  an item by its key, and the default of a get
W7  a container, by a key in a variable or by its keys
W8  a container that is filled
W9  a field
W10 what a function gives back
W11 the parameter of a function
W12 the object of a class, by its __init__ or its annotated fields
W13 what is taken from a text
W14 the answer of another call
W15 the parameter of a lambda
W16 a function handed as a value, to map and its like
W17 a keyword with the name of a field, where the class has no __init__ of its own
and is seen at
S1  a join, a normalisation
S2  a reader of files
S3  Path, open
S4  "/".join and "{}/{}".format
S5  a look by a function of the package
S6  a look at the file system
S7  "%s/%s"
S8  the / of a Path
S9  "/" +
S10 an f-string
S11 a separator by its name

LOST, as of 2026-12-25. Where such shapes stood in the package on that day was counted once, outside the repository, and is no
part of what this file claims.
L1  a record read by values() or by a key in a variable
L2  a property
L3  an __init__ of the base: handed by place, or with a field of another name than its parameter
L4  with, match
L5  a list that the caller hands in to be filled
L6  a list of the outer function, filled by the inner
L7  setdefault(...).append
L8  a name of the module, set in one function and read in another
L9  an object that comes through a second module
L10 a function that is imported through a second module
L11 the * and the ** of a function
L12 the * and the ** of an object
L13 update by keyword
L14 a lambda kept in a variable
L15 the default of a lambda's parameter
L16 a function handed to a call that is not in _APPLIES
L17 starmap, the second of reduce, a partial by keyword, min with the text second, sort with reverse, a lambda in a partial, a
    partial called where it stands, what map gives back
L18 the * and the ** of a lambda
L19 a method with a name of _BUILT_IN
L20 a function with a name of _ANSWERS
L21 a number as the key of a record
L22 the key that a get is asked for
L23 a field set in the body of its class
L24 a class inside a function
L25 two functions of one name in a module: the first is not read
L26 a method called on its class
L27 a text in a dictionary, handed by ** or to a %
L28 what is no text: a comparison, a not, the condition of an if-else, an answer of _ANSWERS
L29 a kind that the call of the reader does not name
L30 a reader under another name
L31 an import without a dot
L32 a look that LOOKS does not hold: getsize; and of getmtime, getatime, getctime, samefile, ismount and isjunction the same can
    be read there
L33 a call that makes a path and is in no table
L34 a function of the package that looks at a file and is not in OWN_LOOKS, or comes through utils
L35 a text before the slash
L36 another spelling of a join
L37 a / and a blank in one constant
L38 a separator kept elsewhere
L39 an imported name changed by as

TOO_MUCH, as of 2026-12-25.
N1  a key put together with a slash
N2  a name of the function that a lambda or a comprehension uses too
N3  a value with the name of a look
N4  a keyword that is no path
N5  a method with the name of a look
N6  a name that hides a constant of the module

WHAT IT IS NOT ASKED TO FIND, and who holds that instead:
- a path written in a source file (an import, an include, a #[path], a source()): the table of
  test_written_paths_one_rule.py, and its CALLERS;
- a value of the rules file: test_written_paths_whole_list.py, by the keys;
- a file named on Headrace's own command line, by a tool's argument or by the environment: a person names it, no file;
- the modules left out by name, for the reasons at the constants _SURFACE, _MAP, _OF_SOURCE and _THROUGH (the pattern of
  _OF_SOURCE takes source_walk, source_walk_r and checkers/coverage_walk too, which look at the disk), and those that _near does
  not reach from a module that reads a file of a written kind;
- a second text in a function that is listed already for the same calls, and a new caller of a helper that is listed already and
  joins, looks or reads for its caller (js_workspaces._join and _read, swift_packages._is_dir, js_aliases._Reader.regular,
  cpp_projects._abs and their like): nobody holds these."""
import ast
import re
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"
READERS = {"read_repository_file", "read_repository_text", "load_repository_file", "read_source_file"}
# The kinds of file that write no path of the project for a reader to follow: a source file (see above), Headrace's own
# state, git's files, a graph, a program, and a file a person names
OTHER_KINDS = {"source", "scan_cache", "team_data", "named_input", "history", "git_pointer", "git_config", "git_hook",
               "gitignore", "graph_json", "named_graph_json", "graph_json_validate", "graph_export", "program", "baseline",
               "rules_file", "named_rules_file", "rules_like", "rules_preview"}
RULE = {"absolute_as_written", "join_made", "join_written", "drive_on_this_host"}
JOINS = {"join", "normpath", "abspath", "realpath", "relpath", "joinpath"}
LOOKS = {"isfile", "isdir", "exists", "lexists", "islink", "stat", "lstat", "scandir", "listdir", "is_file", "is_dir",
         "is_symlink", "iterdir", "presence", "walk", "fwalk", "glob", "iglob", "rglob", "access", "readlink"}
# Functions of the package that look at a file or a directory, or read one, by the name they are handed: they stand in
# modules that are not searched (_THROUGH), so the call is the look. Not all of them: see L34
OWN_LOOKS = {
    "repository_files": {"look_repository_file"},
    "safe_io": {"path_exists", "path_is_file", "path_is_dir", "path_is_symlink", "is_real_dir", "verified_dir", "same_entry",
                "safe_read_text", "read_text_in_dir", "read_small_file", "read_small_file_within"},
    "unsearchable": {"listing", "directory_presence", "searchable", "told_or_refused", "untold", "untold_state",
                     "untold_within", "untold_state_within", "within_or_refused", "stays_within"},
    "project_place": {"same_file", "named_place"},
}
_PATH_MODULES = {"os.path", "posixpath", "ntpath", "path"}
# Calls whose answer is no text of what they are handed
_ANSWERS = {"len", "int", "float", "bool", "isinstance", "hash", "id", "any", "all", "sum", "type", "range", "ord",
            "startswith", "endswith", "count", "find", "index", "isalpha", "isdigit", "match_rel_path"} | RULE
# Method names of the built-in types, never looked up as a method of the package
_BUILT_IN = {"get", "items", "keys", "values", "append", "add", "extend", "update", "setdefault", "pop", "split", "join",
             "strip", "lstrip", "rstrip", "replace", "format", "encode", "decode", "partition", "rpartition", "lower",
             "upper", "sort", "copy", "discard", "remove", "insert", "group", "groups", "match", "search", "finditer",
             "sub", "splitlines", "read", "write", "close", "clear"}
# The modules a text only passes through: the reader and what it is built on, the rule, the log. Not searched; a call
# of theirs gives back what it is handed
_THROUGH = {"repository_files", "safe_io", "unsearchable", "project_paths", "project_place", "log", "visible", "budgets",
            "result_notes", "yaml_reading"}
# The project map, which holds the models beside the entries of the scan: what comes out of it are names of the project
_MAP = {"project_map", "resolution", "subprojects", "dep_graph", "gitignore", "gitignore_patterns", "globs"}
# What answers a person: a setting is held by its key (test_written_paths_whole_list.py), a file named to a command or
# a tool is a person's, and a graph file is no configuration
_SURFACE = re.compile(r"(tools/|cli|core|config|mcp_|sync|graph_|visualization|rule_ui|rule_templates|utils|guard|checker$|__init__)")
# The readers of source text, which a manifest's text is handed to as well (Package.swift, a NAMESPACE): the same
_OF_SOURCE = re.compile(r"(masking|c_family|scan_entries/|checkers/dangerous_calls/|swift_tokens|r_reader)|_(walk|symbols|syntax|lexicon)")
# The calls that call what they are handed: map(os.path.isfile, texts), sorted(texts, key=look)
_APPLIES = {"map", "filter", "filterfalse", "starmap", "takewhile", "dropwhile", "reduce", "groupby", "partial", "submit",
            "sorted", "min", "max", "sort"}
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


class Function(NamedTuple):
    module: str
    name: str          # Class.method, outer.inner
    node: ast.AST
    outer: Optional[Tuple[str, str]]
    parameters: Tuple[str, ...]
    method: bool

    @property
    def key(self):
        return self.module, self.name


def called(func) -> str:
    """The last name of what is called: join of posixpath.join; "" for what has no name"""
    return func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""


def _handed(node: ast.Call) -> list:
    """What a call is handed, by place and by keyword"""
    return [*node.args, *(word.value for word in node.keywords)]


def _applied(node) -> List[ast.Call]:
    """The calls that a call of _APPLIES makes of the functions it is handed: os.path.isfile(texts) of
    map(os.path.isfile, texts), and os.path.join(root, texts) of map(partial(os.path.join, root), texts). All it is handed, by
    place, which is not how each of them calls it: see L17"""
    if not isinstance(node, ast.Call) or called(node.func) not in _APPLIES:
        return []
    handed = _handed(node) + ([node.func.value] if called(node.func) == "sort" and isinstance(node.func, ast.Attribute) else [])
    made = []
    for item in handed:
        others = [other for other in handed if other is not item]
        if isinstance(item, ast.Call) and called(item.func) == "partial" and item.args:
            item, others = item.args[0], [*item.args[1:], *others]
        if isinstance(item, (ast.Name, ast.Attribute)):
            made.append(ast.Call(func=item, args=others, keywords=[]))
    return made


def _spells_a_path(node) -> bool:
    """Whether a constant text holds a / and no blank, as the pattern of a path does and a sentence does not"""
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and "/" in node.value \
        and not any(letter.isspace() for letter in node.value)


def trees(package: Path = PACKAGE) -> Dict[str, ast.AST]:
    return {path.relative_to(package).as_posix()[:-3]: ast.parse(path.read_text(encoding="utf-8"))
            for path in sorted(package.rglob("*.py"))}


def _own(node):
    """The nodes of a function (or a module) that no function inside it holds"""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        child = stack.pop()
        yield child
        if not isinstance(child, _DEFS):
            stack.extend(ast.iter_child_nodes(child))


class _Flow:
    def __init__(self, modules: Dict[str, ast.AST]):
        self.functions: Dict[Tuple[str, str], Function] = {}
        self.by_method: Dict[str, List[Function]] = {}
        self.classes: Dict[Tuple[str, str], Tuple[str, ...]] = {}
        self.constants = {module: {target.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                                   for target in node.targets if isinstance(target, ast.Name)}
                          for module, tree in modules.items()}   # module -> its names set at the top -> what they hold
        whole = {module: tree for module, tree in modules.items() if module not in _THROUGH | _MAP and not _OF_SOURCE.search(module)
                 and not _SURFACE.match(module)}
        self.imported = {module: self._imports(module, tree) for module, tree in whole.items()}
        modules = self._near(whole)
        self.imported = {module: self.imported[module] for module in modules}
        for module, tree in modules.items():
            self._collect(module, tree, "", None, False)
        self.written: Set[tuple] = set()    # (module, function, name), ("field", module, name),
        # ("item", module, key) and ("gives", module, function)
        # A field and a method are looked up in the module that uses them and in the modules it imports from; an item of a
        # record everywhere, as a model goes from module to module through the project map
        self.seen = {module: {module, *(at for source, name in found.values() for at in (source, f"{source}/{name}".strip("/"))
                                        if at in modules)} for module, found in self.imported.items()}
        self.nodes = {function.key: [made for node in _own(function.node) for made in (node, *_applied(node))]
                      for function in self.functions.values()}

    def _near(self, modules):
        """The modules that read a file of a written kind, those they import from, and those that import from them"""
        holds = {}
        for module in modules:
            holds[module] = {at for source, name in self.imported[module].values() for at in (source, f"{source}/{name}".strip("/")) if at in modules}
        whole = {module: Function(module, "", tree, None, (), False) for module, tree in modules.items()}
        self.readers = {module for module, tree in modules.items() for node in ast.walk(tree) if isinstance(node, ast.Call)
                        and called(node.func) in READERS and self._of_a_written_kind(whole[module], node)}
        near = {module for module in modules if module in self.readers or holds[module] & self.readers
                or any(module in holds[reader] for reader in self.readers)}
        return {module: modules[module] for module in modules if module in near}

    def _imports(self, module, tree):
        here = module.split("/")[:-1]
        found = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                base = here[:len(here) - node.level + 1] if node.level > 1 else here
                source = "/".join([*base, *(node.module or "").split(".")]).strip("/")
                for alias in node.names:
                    found[alias.asname or alias.name] = (source, alias.name)
        return found

    def _collect(self, module, node, holder, outer, in_class):
        if isinstance(node, ast.Module):
            self.functions[(module, "")] = Function(module, "", node, None, (), False)
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                name = f"{holder}.{child.name}" if holder else child.name
                self.classes[(module, child.name)] = tuple(
                    item.target.id for item in child.body if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name))
                self._collect(module, child, name, outer, True)
            elif isinstance(child, _DEFS):
                name = f"{holder}.{child.name}" if holder else child.name
                spec = child.args
                names = [item.arg for item in [*spec.posonlyargs, *spec.args]]
                static = any(isinstance(item, ast.Name) and item.id == "staticmethod" for item in child.decorator_list)
                bound = in_class and not static
                extra = [item.arg for item in [*spec.kwonlyargs, spec.vararg, spec.kwarg] if item]
                function = Function(module, name, child, outer, tuple(names[1:] if bound else names) + ("*", *extra), in_class)
                self.functions[function.key] = function
                if in_class:
                    self.by_method.setdefault(child.name, []).append(function)
                self._collect(module, child, name, function.key, False)
            else:
                self._collect(module, child, holder, outer, in_class)

    # --- what a call names
    def _targets(self, function: Function, func) -> List[Function]:
        if isinstance(func, ast.Name):
            at = function
            while at is not None:
                inner = self.functions.get((at.module, f"{at.name}.{func.id}" if at.name else func.id))
                if inner is not None:
                    return [inner]
                at = self.functions.get(at.outer) if at.outer else None
            module, name = self.imported[function.module].get(func.id, (function.module, func.id))
            found = self.functions.get((module, name))
            return [found] if found else []
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name) and func.value.id in self.imported[function.module]:
                source, name = self.imported[function.module][func.value.id]
                found = self.functions.get((f"{source}/{name}".strip("/"), func.attr))
                if found:
                    return [found]
            if func.attr not in _BUILT_IN:
                return [one for one in self.by_method.get(func.attr, []) if one.module in self.seen[function.module]]
        return []

    def _class_of(self, function, func):
        if not isinstance(func, ast.Name):
            return None
        key = self.imported[function.module].get(func.id, (function.module, func.id))
        return key if key in self.classes else None

    def _looks_by_the_package(self, function, func) -> bool:
        """Whether a function of OWN_LOOKS is called, imported from its own module, or as an attribute of that module"""
        imported = self.imported[function.module]
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id in imported:
            return func.attr in OWN_LOOKS.get("/".join(filter(None, imported[func.value.id])), ())
        source, name = imported.get(func.id, ("", "")) if isinstance(func, ast.Name) else ("", "")
        return name in OWN_LOOKS.get(source, ())

    # --- a constant part of a path
    def _spelled(self, function, node):
        """The constant that a name of the module, or one it imports, stands for, and "/" for os.sep; else node itself"""
        if isinstance(node, ast.FormattedValue):
            return self._spelled(function, node.value)
        if isinstance(node, ast.Attribute) and node.attr == "sep" and ast.unparse(node.value) in _PATH_MODULES | {"os"}:
            return ast.Constant("/")
        if isinstance(node, ast.Name):
            module, name = self.imported[function.module].get(node.id, (function.module, node.id))
            held = self.constants.get(module, {}).get(name)
            return node if held is None or isinstance(held, ast.Name) else self._spelled(function, held)
        return node

    def _ends_with_a_slash(self, function, node) -> bool:
        node = self._spelled(function, node)
        if isinstance(node, ast.BinOp):
            return isinstance(node.op, ast.Add) and self._ends_with_a_slash(function, node.right)
        return _spells_a_path(node) and node.value.endswith("/")

    # --- whether an expression is written
    def is_written(self, function: Function, node) -> bool:
        if node is None or isinstance(node, (ast.Constant, ast.Compare, ast.Lambda)):
            return False
        ask = lambda item: self.is_written(function, item)  # noqa: E731
        if isinstance(node, ast.Name):
            at = function
            while at is not None:
                if (at.module, at.name, node.id) in self.written:
                    return True
                at = self.functions.get(at.outer) if at.outer else None
            return (function.module, "", node.id) in self.written
        if isinstance(node, ast.Attribute):
            return self._held("field", function, node.attr) or ask(node.value)
        if isinstance(node, ast.Subscript):
            return self._item(function, node.slice) or ask(node.value)
        if isinstance(node, ast.Dict):   # a record: each of its items for itself
            return any(ask(value) for key, value in zip(node.keys, node.values) if not isinstance(key, ast.Constant)) or \
                any(ask(key) for key in node.keys if key is not None)
        if isinstance(node, ast.Call):
            return self._call_is_written(function, node)
        if isinstance(node, ast.IfExp):
            return ask(node.body) or ask(node.orelse)
        if isinstance(node, ast.UnaryOp):
            return not isinstance(node.op, ast.Not) and ask(node.operand)
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp)):
            return ask(node.elt)
        if isinstance(node, ast.DictComp):
            return ask(node.key) or ask(node.value)
        if isinstance(node, ast.NamedExpr):
            return ask(node.value)
        return any(ask(child) for child in ast.iter_child_nodes(node) if isinstance(child, (ast.expr, ast.FormattedValue)))

    def _held(self, kind, function, name):
        return any((kind, module, name) in self.written for module in (self.imported if kind == "item" else self.seen[function.module]))

    def _item(self, function, key):
        return isinstance(key, ast.Constant) and isinstance(key.value, str) and self._held("item", function, key.value)

    def _call_is_written(self, function, node):
        func, name = node.func, called(node.func)
        if name in READERS:
            return self._of_a_written_kind(function, node)
        if name in _ANSWERS:
            return False
        targets = self._targets(function, func)
        if targets:
            return any(("gives", *target.key) in self.written for target in targets)
        if self._class_of(function, func):
            return False    # an object: its fields hold what is written
        if isinstance(func, ast.Attribute) and self.is_written(function, func.value):
            return True
        if name in ("get", "pop", "setdefault") and node.args:   # the key names no value of its own
            return self._item(function, node.args[0]) or any(self.is_written(function, item) for item in node.args[1:])
        return any(self.is_written(function, item) for item in _handed(node))

    def _of_a_written_kind(self, function, node):
        """Whether the reader is asked for a file of a written kind. read_source_file reads a source file unless it is handed
        a kind. A kind kept in a constant of the module is read there; one the call does not name is taken from the other kinds
        its function names, and with none there the text is written"""
        if called(node.func) == "read_source_file" and len(node.args) < 4 and all(word.arg != "kind" for word in node.keywords):
            return False
        def kinds(tree):
            return {one.value for item in ast.walk(tree) if isinstance(item, ast.Subscript)
                    and ast.unparse(item.value).endswith("FILE_KINDS") for one in ast.walk(item.slice)
                    if isinstance(one, ast.Constant) and one.value is not None}
        named = set().union(*(kinds(self._spelled(function, item)) for item in _handed(node)))
        named = named or kinds(function.node if function.name else node)
        return not named or not named <= OTHER_KINDS

    # --- one pass over a function
    def _put(self, function, target, more):
        if isinstance(target, ast.Name):
            more.add((function.module, function.name, target.id))
        elif isinstance(target, ast.Attribute):
            more.add(("field", function.module, target.attr))
        elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and isinstance(target.slice.value, str):
            more.add(("item", function.module, target.slice.value))
        elif isinstance(target, (ast.Subscript, ast.Starred)):
            self._put(function, target.value, more)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for item in target.elts:
                self._put(function, item, more)

    def _assign(self, function, target, value, more):
        if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)) \
                and len(target.elts) == len(value.elts):
            for one, other in zip(target.elts, value.elts):
                self._assign(function, one, other, more)
        elif self.is_written(function, value):
            self._put(function, target, more)

    def _pass(self, function: Function) -> Set[tuple]:
        more: Set[tuple] = set()
        for node in self.nodes[function.key]:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self._assign(function, target, node.value, more)
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
                self._assign(function, node.target, node.value, more)
            elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                if self.is_written(function, node.iter):
                    self._put(function, node.target, more)
            elif isinstance(node, (ast.Return, ast.Yield, ast.YieldFrom)):
                if function.name and self.is_written(function, node.value):
                    more.add(("gives", *function.key))
            elif isinstance(node, ast.Dict):
                more.update(("item", function.module, key.value) for key, value in zip(node.keys, node.values)
                            if isinstance(key, ast.Constant) and isinstance(key.value, str) and self.is_written(function, value))
            elif isinstance(node, ast.Call):
                self._hand(function, node, more)
        return more

    def _hand(self, function, node, more):
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in ("append", "add", "extend", "update", "insert", "setdefault") \
                and any(self.is_written(function, item) for item in node.args):
            self._put(function, func.value, more)
        beside = [*_handed(node), *([func.value] if isinstance(func, ast.Attribute) else [])]
        for one in [*_handed(node), func]:
            if isinstance(one, ast.Lambda) and any(self.is_written(function, item) for item in beside if item is not one):
                spec = one.args   # a parameter with a default (root=root) is not what the lambda is called with
                names = [*spec.posonlyargs, *spec.args]
                more.update((function.module, function.name, item.arg)
                            for item in [*names[:len(names) - len(spec.defaults)], spec.vararg] if item)
        for target in self._targets(function, func):
            plain = target.parameters[:target.parameters.index("*")]
            for place, item in enumerate(node.args):
                if self.is_written(function, item):
                    names = plain if isinstance(item, ast.Starred) else plain[place:place + 1] or target.parameters[-1:]
                    more.update((*target.key, name) for name in names if name != "*")
            for word in node.keywords:
                if self.is_written(function, word.value):
                    more.update((*target.key, name) for name in ([word.arg] if word.arg in target.parameters else plain))
        held = self._class_of(function, func)
        if held:
            maker = self.functions.get((held[0], f"{held[1]}.__init__"))
            fields = maker.parameters if maker else self.classes[held]
            pairs = [*zip(fields, node.args), *((word.arg, word.value) for word in node.keywords if word.arg)]
            for name, item in pairs:
                if self.is_written(function, item):
                    more.add((*maker.key, name) if maker else ("field", held[0], name))

    def settle(self) -> "_Flow":
        grown = True
        while grown:
            grown = False
            for function in self.functions.values():
                more = self._pass(function) - self.written
                self.written |= more
                grown = grown or bool(more)
        return self

    # --- the sites
    def _makes_a_path(self, function, node) -> Optional[str]:
        written = lambda item: self.is_written(function, item)  # noqa: E731
        spells = lambda item: _spells_a_path(self._spelled(function, item))  # noqa: E731
        if isinstance(node, ast.Call):
            func, name, handed = node.func, called(node.func), _handed(node)
            of_paths = ast.unparse(func.value) in _PATH_MODULES if isinstance(func, ast.Attribute) else \
                not self._targets(function, func)   # join by itself, imported from posixpath
            if name in JOINS and (of_paths or name == "joinpath") and any(map(written, handed)):
                return name
            if name in READERS and any(map(written, handed)):   # the file a text names, opened with no join before
                return "read"
            if name in ("Path", "PurePath", "PurePosixPath", "open") and any(map(written, handed)):
                return name
            if name in ("join", "format") and isinstance(func, ast.Attribute) and spells(func.value) \
                    and any(map(written, handed)):
                return "text"   # "/".join(parts), "{}/{}".format(directory, text)
            if self._looks_by_the_package(function, func) and any(map(written, handed)):
                return name
            if name in LOOKS and ast.unparse(func) != "ast.walk" \
                    and (any(map(written, handed)) or isinstance(func, ast.Attribute) and written(func.value)):
                return name
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod) and spells(node.left) and written(node.right):
            return "text"   # "%s/%s" % (directory, text)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div) and written(node.right):
            return "/"
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) \
                and self._ends_with_a_slash(function, node.left) and written(node.right):
            return "+"
        if isinstance(node, ast.JoinedStr) and any(self._ends_with_a_slash(function, one) and written(other)
                                                   for one, other in zip(node.values, node.values[1:])):
            return "f"
        return None

    def sites(self) -> Dict[Tuple[str, str], Set[str]]:
        found: Dict[Tuple[str, str], Set[str]] = {}
        for function in self.functions.values():
            for node in self.nodes[function.key]:
                made = self._makes_a_path(function, node)
                if made:
                    found.setdefault(function.key, set()).add(made)
        return found

    def asks_the_rule(self, key) -> bool:
        return any(called(node) in RULE for node in self.nodes[key])


def flow(modules: Optional[Dict[str, ast.AST]] = None) -> _Flow:
    return _Flow(modules if modules is not None else trees()).settle()
