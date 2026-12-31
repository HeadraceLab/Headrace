"""The pairs of one kind of bracket in a text (headrace.bracket_pairs, the first look at line rd3, F7: the leaf is named
for what it is and takes the pair): one function; its round brackets are used under their own names by the C# syntax
helpers (_paren_pairs: the header of every for statement) and by the reader of R's NAMESPACE
(_closings: the closing bracket of every directive).

It was written twice: the repair of finding 17-13 on line R-D of the repair gave the R reader a second body, the
repository's check of itself reported the two as one body, and the lead ruled one source on 2026-12-17 (no module
of the package had the bracket pairs of a plain text as its stated responsibility and could be imported by both
readers as a leaf; source_closure, which says where code does not close, imports the maskers of every language).
"""
import ast
from pathlib import Path

from _split import headrace_imports

from headrace import csharp_symbols, csharp_syntax, r_manifests
from headrace import bracket_pairs as module
from headrace.bracket_pairs import bracket_pairs, round_bracket_pairs


def test_each_closed_bracket_gives_the_index_after_its_closing_one():
    """What the module's docstring promises. Mutants: the index of the ) itself; an unclosed ( given the end of the
    text; a ) that closes nothing kept on the stack"""
    assert round_bracket_pairs("f(a, g(b), h())") == {1: 15, 6: 9, 12: 14}
    assert round_bracket_pairs("") == {} and round_bracket_pairs("no brackets") == {}
    assert round_bracket_pairs("a(b") == {}           # an unclosed ( has no entry
    assert round_bracket_pairs("(a (b)") == {3: 6}    # the inner one closes, the outer one does not
    assert round_bracket_pairs(") a (b)") == {4: 7}   # a ) that closes nothing is passed over
    assert round_bracket_pairs("())(") == {0: 2}


def test_the_leaf_takes_the_pair_of_brackets():
    """F7 (w72 point 8): the fact is the pairs of an opening and a closing character, not of the round ones; the round
    brackets are one pair it is asked for. Mutants: the pair ignored; the round brackets found whatever the pair"""
    assert bracket_pairs("a[b[c]](d)", "[", "]") == {1: 7, 3: 6}
    assert bracket_pairs("{a{b}}(c)", "{", "}") == {0: 6, 2: 5}
    assert bracket_pairs("f(a)", "[", "]") == {}
    assert round_bracket_pairs("f(a[b])") == bracket_pairs("f(a[b])", "(", ")") == {1: 7}


def test_the_two_readers_use_the_one_function_under_their_own_names():
    """One body: the names the two readers keep are the very same object, and neither module defines a function of
    that name, so a second body cannot come back unseen. Mutant: either module defining its own again"""
    assert csharp_syntax._paren_pairs is round_bracket_pairs
    assert r_manifests._closings is round_bracket_pairs
    assert csharp_symbols._paren_pairs is round_bracket_pairs  # the re-export of the split (tests/test_split_c.py)
    for reader in (csharp_syntax, r_manifests):
        tree = ast.parse(Path(reader.__file__).read_text(encoding="utf-8"))
        defined = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert not defined & {"_paren_pairs", "_closings"}, reader.__name__


def test_the_module_is_a_leaf():
    """It imports nothing from the package, so the R package model, which the scanner, the resolver and the checker
    all use, may import it (tests/test_r_packages.py holds that model's imports), and the C# syntax helpers too
    (tests/test_split_c.py). Mutant: an import of a masker"""
    assert headrace_imports(module.__file__) == set()
