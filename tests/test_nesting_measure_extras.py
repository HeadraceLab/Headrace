"""The constructs of the nesting measure that only some grammar languages have (design-nesting-and-detection-20261128
section 1; stream q24a): Swift's guard, Go's select and type switch, Java's try-with-resources, C#'s lock and fixed,
C++'s test sections, the functions a grammar records on their own, and what is no level."""
import pytest

from test_ts_nesting import _grammar, depths

EXTRAS = [
    ("swift", "func f() {\nguard a else {\nif b {\ng()\n}\nreturn\n}\n}\n", {"f": 2}),
    ("go", "package p\n\nfunc f() {\nselect {\ncase <-c:\nif a {\ng()\n}\n}\n}\n", {"f": 2}),
    ("go", "package p\n\nfunc f() {\nswitch v := x.(type) {\ncase int:\ng(v)\n}\n}\n", {"f": 1}),
    ("go", "package p\n\nfunc f() {\ndefer func() {\nif a {\ng()\n}\n}()\n}\n", {"f": 2}),
    ("java", "class A {\nvoid f() {\ntry (var r = open()) {\ng();\n}\n}\n}\n", {"f": 1}),
    ("csharp", "class A {\nvoid f() {\nlock (this) {\nfixed (int* p = xs) {\ng();\n}\n}\n}\n}\n", {"f": 2}),
    ("csharp", "class A {\nvoid f() {\nvar v = a switch { 1 => 2, _ => 3 };\n}\n}\n", {"f": 1}),
    ("csharp", "class A {\nvoid f() {\nAction m = delegate {\ng();\n};\n}\n}\n", {"f": 1}),
    ("csharp", "class A {\nvoid f() {\n#if DEBUG\ng();\n#endif\n{\ng();\n}\n}\n}\n", {"f": 0}),
    ("cpp", 'TEST_CASE("t") {\nSECTION("s") {\nSECTION("u") {\ng();\n}\n}\n}\n', None),
    ("cpp", "void f() {\nif (a) for (;;) g();\n}\n", {"f": 2}),
    ("cpp", "void f() {\n#if X\nif (a) {\ng();\n}\n#endif\n}\n", {"f": 1}),
    ("kotlin", "fun f() {\nval r = object : Runnable {\noverride fun run() {\nif (a) {\ng()\n}\n}\n}\n}\n",
     {"f": 0, "run": 1}),
    ("kotlin", "fun f() {\nval v = when (a) {\n1 -> 2\nelse -> 3\n}\n}\n", {"f": 1}),
    ("rust", "fn f() {\nif let Some(x) = o {\nwhile let Some(y) = p {\ng();\n}\n}\nunsafe {\ng();\n}\n}\n", {"f": 2}),
    ("php", "<?php\nfunction f() {\n$v = match($a) {\n1 => 2,\ndefault => 3,\n};\n}\n", {"f": 1}),
    ("javascript", "function f() {\nconst inner = () => {\nif (a) {\ng();\n}\n};\nxs.map(function () {\ng();\n});\n}\n",
     {"f": 1, "inner": 1}),
    ("javascript", "function f() {\nconst h = function named() {\nif (a) {\ng();\n}\n};\n}\n", {"f": 0, "h": 1}),
    ("javascript", "function f() {\nif (a) {\ng();\n} else /* note */ if (b) {\ng();\n}\n}\n", {"f": 1}),
    ("typescript", "function f(): void {\nfor (const x of xs) {\nconst o = { m() { if (x) { g(); } } };\n}\n}\n",
     {"f": 3}),
]


@pytest.mark.parametrize("language, code, expected", EXTRAS, ids=[f"{item[0]}-{n}" for n, item in enumerate(EXTRAS)])
def test_a_construct_of_some_languages(language, code, expected):
    pytest.importorskip("tree_sitter")
    _grammar(language)
    found = depths(language, code)
    if expected is None:  # a C++ test: two sections, one inside the other, under the test's recorded name
        assert sorted(found.values()) == [2]
    else:
        assert {name: found[name] for name in expected} == expected
