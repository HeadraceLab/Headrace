"""The scan for the places that write a kind of finding's name (stage S2 of the structure plan): every string constant
of src/headrace equal to the name of a kind of the table (headrace.core_findings), in a context that makes it a kind:

1. the `type=` keyword of a call, or the first argument of a call of `Violation` (a finding is made);
2. a comparison whose other side reads a type, a kind, a check name or an exemption (`v.type == "size"`,
   `"naming" not in exempt`);
3. a literal tuple, list, set or the keys of a literal dict holding at least two names of kinds, one of them a name
   that is no key of the rules file (a list of kinds; `("naming", "size")` alone is two sections of the rules file),
   or the keys of a dict, displayed or called (`dict(naming=10, size=10)`), whose values are all plain values (a
   number, a string, a name, a tuple, a lambda: `{"naming": 10, "size": 10}`, a table per kind);
4. a `case` value of a `match` whose subject reads a type, a kind or a check (`match v.type: case "naming"`);
5. any constant equal to a name that is no key of the rules file (`duplicate_content`, `parse_error`, ...).

Known limits (review of S2, finding F3): a tuple of names that are all keys of the rules file (`("file", "path")`),
a comparison through a local name or a default argument (`t = v.type; t == "naming"`), and a test of a string's
beginning (`str(v.type).startswith("naming")`) are not seen.

The names that are also keys of the rules file or of its entries (`naming`, `size`, `duplication`, `test_presence`,
`pattern`, `file`, `path`) are counted only in contexts 1 to 4: as plain strings they are the configuration's (stage
S4). The innermost definition that holds a constant is its owner; a place is (module, owner, kind)."""
import ast
import re
from pathlib import Path
from typing import Dict, Iterable, Set, Tuple

# The names of kinds that are also keys of the rules file or of its entries
# (second_opinion: the section of the rules file and the field of a result bear the kind's name, answer 40)
SHARED_WITH_KEYS = frozenset({"naming", "size", "duplication", "test_presence", "pattern", "file", "path",
                              "second_opinion"})
_READS_A_KIND = re.compile(r"\btype\b|\bkind\b|violation_type|exempt|partial|\bcheck\b")


def _owners(tree) -> Dict[int, str]:
    """id of a node -> the name of the innermost function, class or assignment that holds it (one file's tree alive)"""
    owners: Dict[int, Tuple[str, int]] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign)):
            name = getattr(node, "name", None) or ast.unparse(node.targets[0] if isinstance(node, ast.Assign)
                                                              else node.target)
            span = (node.end_lineno or node.lineno) - node.lineno
            for child in ast.walk(node):
                if id(child) not in owners or span <= owners[id(child)][1]:
                    owners[id(child)] = (name, span)
    return {key: name for key, (name, _) in owners.items()}


def _kinds_in(node, names) -> Set[str]:
    items = node.keys if isinstance(node, ast.Dict) else node.elts
    return {item.value for item in items if isinstance(item, ast.Constant) and item.value in names}


def _values_per_kind(node) -> bool:  # node: a dict display or a dict(...) call
    """Whether node is a dict whose values are all plain values (a number, a string, a name): a table per kind, such as
    points per kind, which a section of the rules file (whose value is a mapping or a list) never is"""
    values = node.values if isinstance(node, ast.Dict) else [k.value for k in node.keywords]
    return all(isinstance(value, _PLAIN) for value in values)


# The values of a table per kind: a number, a string, a name, a tuple of them, a lambda
_PLAIN = (ast.Constant, ast.Name, ast.Attribute, ast.Tuple, ast.Lambda)


def _found_in(tree, names) -> Iterable[ast.Constant]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            callee = getattr(node.func, "id", getattr(node.func, "attr", ""))
            args = [k.value for k in node.keywords if k.arg == "type"] + (node.args[:1] if callee == "Violation" else [])
            yield from (a for a in args if isinstance(a, ast.Constant) and a.value in names)
            named = [k for k in node.keywords if k.arg in names]
            if callee == "dict" and len(named) >= 2 and _values_per_kind(node):  # dict(naming=10, size=10)
                yield from named
        elif isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            if any(_READS_A_KIND.search(ast.unparse(side)) for side in sides if not isinstance(side, ast.Constant)):
                for side in sides:
                    if isinstance(side, ast.Constant) and side.value in names:
                        yield side
                    elif isinstance(side, (ast.Tuple, ast.List, ast.Set)):
                        yield from (e for e in side.elts if isinstance(e, ast.Constant) and e.value in names)
        elif isinstance(node, ast.Match) and _READS_A_KIND.search(ast.unparse(node.subject)):
            for case in node.cases:
                yield from (p.value for p in ast.walk(case.pattern) if isinstance(p, ast.MatchValue)
                            and isinstance(p.value, ast.Constant) and p.value.value in names)
        elif isinstance(node, (ast.Tuple, ast.List, ast.Set, ast.Dict)):
            kinds = _kinds_in(node, names)
            if len(kinds) >= 2 and (kinds - SHARED_WITH_KEYS or isinstance(node, ast.Dict) and _values_per_kind(node)):
                items = node.keys if isinstance(node, ast.Dict) else node.elts
                yield from (i for i in items if isinstance(i, ast.Constant) and i.value in names)
        elif isinstance(node, ast.Constant) and node.value in names and node.value not in SHARED_WITH_KEYS:
            yield node


def scan(src: Path, names, skip: Iterable[str] = ()) -> Set[Tuple[str, str, str]]:
    """(module path relative to src, owner, kind) of every place of src that writes a kind's name; the modules of
    skip (relative paths) left out"""
    places = set()
    for path in sorted(src.rglob("*.py")):
        rel = path.relative_to(src).as_posix()
        if rel in skip:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owners = _owners(tree)
        places |= {(rel, owners.get(id(node), "<module>"), node.arg if isinstance(node, ast.keyword) else node.value)
                   for node in _found_in(tree, set(names))}
    return places
