"""The body hash keeps an identifier literal after a member operator of its family (R's $, @, ::, ::: for the family r;
., ?., !!., ->, :: for the others) and before a ( in content_hash._normalise, the one caller of content_hash._literal,
before it asks _literal at all (stream lang-guard-family, its closing branch: the look's M1 and the lead's ruling).

So the first clause _literal held, the same test of the same member set and of a following (, could not be true where it
was asked: _normalise asks _literal only when `previous in members or following == "("` is False (the `or` stops
before the call), members is the fifth value of _family_rules(language) and the family passed to _literal its first, so
the clause's set is members; and _literal is asked only for a following token of _CONTEXT_FOLLOWING, which holds no (.
The clause was removed. The normalised tokens below are pinned for R's member operators and for the other families'
(the answers of the program, the same before and after the removal); the direct call of _literal on the path no
product code reaches is pinned apart, DIFFERS FROM MAIN.
"""
import pytest

from headrace import content_hash

SAMPLES = [
    ("r", "f", "f <- function(x) {\n  y <- x$a + x@b + pkg::g(x) + pkg:::h + base::c\n  x$k = list(a = x$b, c = obj@s)\n  z <- x$m(1)\n  f(y)\n}"),
    ("r", "g", "g <- function(d) {\n  d$v: 1\n  q <- d@w < 2\n  stats::sd(d$v)!\n}"),
    ("kotlin", "f", "fun f(a: A) {\n  a?.b = c\n  val m = a.x(1) + a!!.y\n  g(n = a.z)\n}"),
    ("rust", "f", "fn f(s: S) {\n  let v = s.m!(x);\n  T::new::<u8>(1);\n  println!(\"{}\", s.k);\n}"),
    ("cpp", "f", "int f(A* a) {\n  a->b = c;\n  return N::g<T>(a->x) + a.y;\n}"),
]
# The normalised tokens of each sample, written out (main's answers: e3dbc713 and the head give the same)
TOKENS = {
    ('r', 'f'): ['<-', 'function', '(', '$1', ')', '{', '$2', '<-', '$1', '$', 'a', '+', '$1', '@', 'b', '+', '$3', '::', 'g', '(', '$1', ')', '+', '$3', ':::', 'h', '+', '$4', '::', 'c', '$1', '$', 'k', '=', 'list', '(', 'a', '=', '$1', '$', 'b', ',', 'c', '=', '$5', '@', 's', ')', '$6', '<-', '$1', '$', 'm', '(', 'N', ')', '$F', '(', '$2', ')', '}'],
    ('r', 'g'): ['<-', 'function', '(', '$1', ')', '{', '$1', '$', 'v', ':', 'N', '$2', '<-', '$1', '@', 'w', '<', 'N', '$3', '::', 'sd', '(', '$1', '$', 'v', ')', '!', '}'],
    ('kotlin', 'f'): ['(', '$1', ':', '$2', ')', '{', '$1', '?.', 'b', '=', '$3', 'val', '$4', '=', '$1', '.', 'x', '(', 'N', ')', '+', '$1', '!!.', 'y', 'g', '(', 'n', '=', '$1', '.', 'z', ')', '}'],
    ('rust', 'f'): ['(', '$1', ':', '$2', ')', '{', 'let', '$3', '=', '$1', '.', 'm', '!', '(', '$4', ')', ';', '$5', '::', 'new', '::', '<', '$6', '>', '(', 'N', ')', ';', 'println', '!', '(', '"', '{', '}', '"', ',', '$1', '.', 'k', ')', ';', '}'],
    ('cpp', 'f'): ['(', '$1', '*', '$2', ')', '{', '$2', '->', 'b', '=', '$3', ';', 'return', '$4', '::', 'g', '<', '$5', '>', '(', '$2', '->', 'x', ')', '+', '$2', '.', 'y', ';', '}'],
}


@pytest.mark.parametrize("language,name,code", SAMPLES, ids=[f"{language}-{name}" for language, name, _ in SAMPLES])
def test_an_identifier_after_a_member_operator_or_before_a_call_stays_literal(language, name, code):
    assert content_hash._normalise(code, code.split("\n"), name, language) == TOKENS[(language, name)]


@pytest.mark.parametrize("family,previous", [("r", "$"), ("r", "@"), ("r", "::"), ("r", ":::"), ("rust", "::"),
                                             ("jvm", "?."), ("cpp", "->")])
def test_literal_called_directly_after_a_member_operator_differs_from_main(family, previous):
    """DIFFERS FROM MAIN, on purpose: called directly (no product code does), _literal no longer answers True for an
    identifier after a member operator of the family, or before a (, which main's first clause did; _normalise decides
    those before it asks _literal, and its answers are pinned above"""
    spans = [("o", previous, 0), ("i", "x", 1), ("o", ";", 2)]
    assert content_hash._literal(spans, 1, previous, ";", [], family) is False
    assert content_hash._literal([("i", "x", 0), ("o", "(", 1)], 0, "", "(", [], family) is False
