"""No new hand-made singular or plural (guard 8 of the systemic guards plan, class K: number agreement): a sentence
for a person writes a counted noun and its verb through headrace.visible.count_noun, noun_for and verb_for, the one rule
of number. The search below finds the places that choose a word by a count themselves; REMAINING lists the ones left,
file by file, each with its reason, and a file's count may only shrink: a new site anywhere fails, and a site moved to
the helper lowers its file's count here in the same change.

A hand-made site (the search, by the syntax tree of every module of src/headrace and of the Python hook scripts that
hooks.py writes; headrace/visible.py, the helper itself, is left out). A comparison of a count with 1 (== 1, != 1, > 1,
<= 1) or 2 (< 2, >= 2) is the count test; a text is a string, an f-string, a text's .format(...), a sum holding a text,
a tuple, list or dict of texts, or the name of a module-level text constant of the package (ONE_FILE = "1 file"):
- a conditional expression on a count test whose two branches are text ('file' if n == 1 else 'files'; ("exists",
  "its") if ... else ("exist", "their")), whose branch reads a table of plurals (a name with PLURAL in it), or whose
  two branches are parameters of the function it sits in (a plural helper of a module: def plural(n, one, many));
- an index, a slice or a .get by a count test (SENTENCES[count != 1], "s"[n == 1:], WORDS.get(n == 1));
- a text times a count test ('s' * (n != 1));
- and/or used as a choice: a count test and a text (n == 1 and "file" or "files");
- an if statement on a count test of which any statement of its body returns, assigns or passes a text, or returns a
  parameter (a plural helper by if);
- a match whose case 1 returns, assigns or passes a text;
- a replace of a text that holds a 1 and a plural ('.replace(" 1 functions ", " 1 function ")').
The forms the review of plural-helper found missed (L2) were added on 2026-12-02; on that day's tree they flagged three
places that are not agreement (listed below with their reasons): a branch built with .format (checkers/path_globs.py),
a named constant (tools/explain_tools.py) and an if whose text is not its first statement (mcp_notes.py); the other
added forms flagged nothing. No form was left out.
"""
import ast
import re
from collections import Counter
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
HELPER = "count_noun, noun_for and verb_for of headrace.visible (from headrace.visible import count_noun)"

# Held by a stream in flight tonight (2026-12-02): its files stay as they are and the site moves after its merge
_SIZE = "CN-1: the sentence templates live in core_second_opinion_reasons.py and its tests format them directly"
# Not a counted noun: a count decides something else than the number of a word
_NOT_A_NOUN = "not a counted noun: the count chooses a value or a path, not the number of a word"
_ALL = "not agreement alone: 'all' is said of many ('1 file passes', 'all 3 files pass')"
_OTHER_SENTENCE = "not agreement: one and many are two different sentences"
_HOOK = ("the post-commit hook script, a program of its own written into .git/hooks: its text is the installed hook, "
         "and a change of it reads as an older hook")

_QUOTED = ("queue row DQ-1: docs/API.md quotes both sentences in full, and tests/test_doc_quotes_match_source.py "
           "holds each quote as a literal of the source")

# REMAINING counts, file by file, the sites that choose a singular or plural by hand; an entry is added only by the
# lead, with a reason, seen by an independent look (L2).
REMAINING = {
    "checkers/dependency_packages.py": (1, _OTHER_SENTENCE),
    "checkers/path_globs.py": (1, "not agreement: the hint 'did you mean' is given only when one directory is close"),
    "checkers/r_globals.py": (2, "not agreement: 'only' is said of a single definer (its verb agrees through verb_for), "
                                 "and one and many definers are two different sentences"),
    "cli_init_proposals.py": (2, "not agreement: one and many are two different sentences ('Remove it' against "
                                 "'Remove an entry'; 'the proposal' against 'the 3 proposals', the count said for many "
                                 "alone)"),
    "core_directory.py": (1, _ALL),
    "core_not_checked.py": (2, _ALL + "; and 'it was' against '<n> of them', two sentences"),
    "core_second_opinion.py": (1, _SIZE),
    "hooks.py": (1, _OTHER_SENTENCE),
    "hooks.py (post-commit script)": (2, _HOOK),
    "mcp_notes.py": (1, "not agreement: two or more files that cannot be loaded are folded into one sentence "
                        "('{first} and {more} more'), one file has a sentence of its own"),
    "rule_templates_r.py": (1, _NOT_A_NOUN),
    "rust_ancestor_names.py": (1, _NOT_A_NOUN),
    "rust_lints.py": (1, _NOT_A_NOUN),
    "swift_walk.py": (1, _NOT_A_NOUN),
    "tools/check_tools.py": (1, _OTHER_SENTENCE),
    "tools/explain_tools.py": (1, "not agreement: files of several language groups (or none) take the neutral fix"),
    "tools/scan_tools.py": (1, _OTHER_SENTENCE),
    "tree_sitter_parser.py": (1, _QUOTED),
}


def _count_test(node) -> bool:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1:
        return False
    op, sides = type(node.ops[0]), (node.left, node.comparators[0])
    if isinstance(sides[0], ast.Constant):  # 1 == n: read as n == 1
        op = {ast.Gt: ast.Lt, ast.Lt: ast.Gt, ast.GtE: ast.LtE, ast.LtE: ast.GtE}.get(op, op)
        sides = sides[::-1]
    value = sides[1].value if isinstance(sides[1], ast.Constant) and type(sides[1].value) is int else None
    return (value == 1 and op in (ast.Eq, ast.NotEq, ast.Gt, ast.LtE)) or (value == 2 and op in (ast.Lt, ast.GtE))


def _text(node, constants=frozenset()) -> bool:
    """Whether node is a text: a string, an f-string, a sum holding one, a tuple, list or dict of texts, a choice of
    two texts, a text's .format(...) or a name of a module-level text constant of the package (constants)"""
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str)
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.Name):
        return node.id in constants
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        return _text(node.func.value, constants)
    if isinstance(node, ast.BinOp):
        return _text(node.left, constants) or _text(node.right, constants)
    if isinstance(node, (ast.Tuple, ast.List)):
        return bool(node.elts) and all(_text(element, constants) for element in node.elts)
    if isinstance(node, ast.Dict):
        return bool(node.values) and all(_text(value, constants) for value in node.values)
    if isinstance(node, ast.IfExp):
        return _text(node.body, constants) and _text(node.orelse, constants)
    return False


def _plural_table(node) -> bool:
    return any(isinstance(inner, ast.Name) and "PLURAL" in inner.id.upper() for inner in ast.walk(node))


_ONE_AND_A_PLURAL = re.compile(r"(?:^|\W)1 [a-z]+s\b")


def _gives_text(statement, chosen) -> bool:
    """Whether a statement returns, assigns or passes a text, or returns one of the names in chosen (a plural helper's
    parameters)"""
    value = getattr(statement, "value", None)
    if isinstance(statement, ast.Return) and isinstance(value, ast.Name) and value.id in chosen:
        return True
    return value is not None and (chosen.texts(value) or isinstance(value, ast.Call) and any(map(chosen.texts,
                                                                                                value.args)))


def _is_one(pattern) -> bool:
    if isinstance(pattern, ast.MatchOr):
        return any(map(_is_one, pattern.patterns))
    return isinstance(pattern, ast.MatchValue) and isinstance(pattern.value, ast.Constant) and pattern.value.value == 1


class _Scope(frozenset):
    """The parameters of the function a node sits in, with the package's text constants (texts)"""
    def __new__(cls, parameters=(), constants=frozenset()):
        scope = super().__new__(cls, parameters)
        scope.constants = constants
        return scope

    def texts(self, node) -> bool:
        return _text(node, self.constants)


def _site(node, scope=_Scope()) -> bool:
    texts = scope.texts
    if isinstance(node, ast.IfExp) and _count_test(node.test):
        return ((texts(node.body) and texts(node.orelse)) or _plural_table(node.body) or _plural_table(node.orelse)
                or all(isinstance(side, ast.Name) and side.id in scope for side in (node.body, node.orelse)))
    if isinstance(node, ast.Subscript):
        index = node.slice
        return _count_test(index) or isinstance(index, ast.Slice) and any(
            _count_test(bound) for bound in (index.lower, index.upper, index.step) if bound is not None)
    if isinstance(node, ast.If) and _count_test(node.test):
        return any(_gives_text(statement, scope) for statement in node.body)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "replace":
        return any(isinstance(a, ast.Constant) and isinstance(a.value, str) and _ONE_AND_A_PLURAL.search(a.value)
                   for a in node.args[:1])
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get":
        return bool(node.args) and _count_test(node.args[0])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        return any(_count_test(one) and texts(other) for one, other in ((node.left, node.right),
                                                                         (node.right, node.left)))
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And):
        return any(map(_count_test, node.values[:-1])) and texts(node.values[-1])
    if isinstance(node, ast.Match):
        return any(_is_one(case.pattern) and any(_gives_text(inner, scope) for statement in case.body
                                                 for inner in ast.walk(statement) if isinstance(inner, ast.stmt))
                   for case in node.cases)
    return False


def _sites(tree, constants=frozenset()) -> int:
    scopes = {}
    for function in (node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))):
        parameters = {argument.arg for argument in function.args.args + function.args.kwonlyargs}
        for inner in ast.walk(function):  # an inner function comes later in the walk and wins
            scopes[id(inner)] = _Scope(parameters, constants)
    module = _Scope((), constants)
    return sum(1 for node in ast.walk(tree) if _site(node, scopes.get(id(node), module)))


def text_constants(trees) -> frozenset:
    """The names of the module-level text constants of the package (NAME = "..." at the top of a module)"""
    return frozenset(target.id for tree in trees for statement in tree.body if isinstance(statement, ast.Assign)
                     and _text(statement.value) for target in statement.targets if isinstance(target, ast.Name)
                     and target.id.isupper())


def _hook_scripts(tree):
    """The Python hook scripts a module holds as text (a string that starts with a Python shebang), placeholders such
    as @PLAIN_TABLE@ read as None"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and str(node.value).startswith("#!/usr/bin/env python"):
            yield ast.parse(re.sub(r"@[A-Z_]+@", "None", node.value))


def hand_made_sites(package: Path = PACKAGE) -> Counter:
    """The number of hand-made sites per file of package (and per hook script, as '<file> (post-commit script)')"""
    trees = {path.relative_to(package).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
             for path in sorted(package.rglob("*.py"))}
    trees.pop("visible.py", None)
    constants = text_constants(trees.values())
    found = Counter()
    for name, tree in trees.items():
        found[name] += _sites(tree, constants)
        for script in _hook_scripts(tree):
            found[f"{name} (post-commit script)"] += _sites(script, constants)
    return +found


def test_no_new_hand_made_singular_or_plural():
    found = hand_made_sites()
    grown = {name: (count, REMAINING.get(name, (0, ""))[0]) for name, count in found.items()
             if count > REMAINING.get(name, (0, ""))[0]}
    assert not grown, (f"a hand-made singular or plural (found, allowed) in {grown}: write the counted noun and its "
                       f"verb with {HELPER}, the one rule of number (class K)")


def test_the_list_of_hand_made_sites_only_shrinks():
    found = hand_made_sites()
    stale = {name: (found.get(name, 0), allowed) for name, (allowed, _) in REMAINING.items()
             if found.get(name, 0) < allowed}
    assert not stale, f"fewer hand-made sites than REMAINING allows (found, allowed) in {stale}: lower the list"


def test_each_remaining_site_has_its_reason():
    assert all(isinstance(count, int) and count > 0 and reason for count, reason in REMAINING.values())


def test_the_search_finds_each_form(tmp_path):
    forms = ['a = "file" if n == 1 else "files"', 'a = f"{n} file{\'\' if n == 1 else \'s\'}"',
             'a = ("is", "its") if len(x) == 1 else ("are", "their")', 'a = "s" if 1 != n else ""',
             'a = "files" if n > 1 else "file"', 'a = "file" if n < 2 else "files"', 'a = SENTENCES[n != 1]',
             'def f(n):\n    if n == 1:\n        return "1 pair"\n    return f"{n} pairs"',
             'a = t.format(n=n).replace(" 1 functions ", " 1 function ")',
             'a = name if n == 1 else _PLURALS.get(name)',
             'S = """#!/usr/bin/env python\nP = @T@\nprint(f"{n} node{\'\' if n == 1 else \'s\'}")\n"""']
    for index, form in enumerate(forms):
        (tmp_path / f"m{index}.py").write_text(form + "\n", encoding="utf-8")
    (tmp_path / "visible.py").write_text('a = "file" if n == 1 else "files"\n', encoding="utf-8")
    (tmp_path / "not_sites.py").write_text("\n".join([
        'a = x[0] if len(x) == 1 else None', 'a = ", ".join(x) if len(x) > 3 else ""', 'a = "a" if n == 0 else "b"',
        'a = count_noun(n, "file")', 'a = t.replace(" 10 files", "")']) + "\n", encoding="utf-8")
    found = hand_made_sites(tmp_path)
    assert sorted(found) == sorted([f"m{index}.py" for index in range(len(forms) - 1)]
                                   + [f"m{len(forms) - 1}.py (post-commit script)"])
    assert set(found.values()) == {1}


# The forms the review of plural-helper found missed (L2, class B), each found by its own case (the lead's ruling,
# 2026-12-02)
MISSED_FORMS = {
    "a text times a comparison": 'a = f"{n} file{\'s\' * (n != 1)}"',
    "a comparison times a text": 'a = "file" + (n != 1) * "s"',
    "a get by a comparison": 'a = WORDS.get(n == 1)',
    "a subscript by a comparison": 'a = {True: "file", False: "files"}[len(x) == 1]',
    "a plural helper of a module": 'def plural(n, one, many):\n    return one if n == 1 else many',
    "a plural helper by if": 'def plural(n, one, many):\n    if n == 1:\n        return one\n    return many',
    "and and or as a choice": 'a = n == 1 and "file" or "files"',
    "a slice by a comparison": 'a = "file" + "s"[n == 1:]',
    "branches built with format": 'a = "1 file".format() if n == 1 else "{} files".format(n)',
    "branches that are named constants":
        'ONE_FILE = "1 file"\nMANY_FILES = "{n} files"\na = ONE_FILE if n == 1 else MANY_FILES',
    "match": ('def f(n):\n    match n:\n        case 1:\n            return "1 file"\n        case _:\n'
              '            return f"{n} files"'),
    "an if whose text is not the first statement":
        'def f(n):\n    if n == 1:\n        n += 0\n        return "1 file"\n    return f"{n} files"',
}


@pytest.mark.parametrize("form", sorted(MISSED_FORMS))
def test_the_search_finds_a_form_the_review_found_missed(tmp_path, form):
    (tmp_path / "m.py").write_text(MISSED_FORMS[form] + "\n", encoding="utf-8")
    assert hand_made_sites(tmp_path) == {"m.py": 1}


def test_the_changelog_says_what_is_true_of_the_helper():
    # the review of plural-helper, L3 (class I): not every counted noun goes through the helper; the moved sites do,
    # and this test lists the sites that are left and stops new ones
    changelog = (PACKAGE.parent.parent / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    entry = next(line for line in changelog.splitlines() if "`count_noun`" in line)
    assert "Every counted noun" not in entry
    assert "tests/test_counted_nouns_hygiene.py" in entry and "left" in entry
