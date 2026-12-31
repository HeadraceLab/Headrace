"""The directories above the importing file, in the layer check (register row C07-5, step 3; the designer, 2026-12-28, point
2 (d)), as data: the layouts of this step beside those of tests/_python_layouts.py, and the exit status that is due where
nothing is stated about the project, for every layout whose status is no longer main's.

A layout here is that file's Layout: `refused` is the status that main gives (measured at the commit 1508e9a72)."""
from typing import Dict

from _python_layouts import (LAYOUTS, LOAD, REDIS, REDIS_CLIENT, RULES, _CORE_BELOW, Layout, _app, _layers, _redis, _uses,
                             _views)

_VIEWS = _views("backend/app/views/**", "backend/app/repositories/**")
_TWO = {"one/page.py": _uses("two.repo"), "two/repo.py": LOAD, "src/two/repo.py": LOAD,
        RULES: _layers(("views", "one/**", ["low"]), ("ok", "two/**", []), ("low", "src/two/**", []))}
_COPY = {"old/app/repositories/new.py": LOAD}
_UNWRITTEN_NAME = {"backend/app/views/page.py": _uses("app.repositories", "new"), "backend/app/repositories/old.py": LOAD,
                   RULES: _VIEWS}
_LOW_ABOVE = {"low/a.py": "def f():\n    return 1\n", "app/low/__init__.py": "", RULES: _views("app/views/**", "app/low/**", "low")}
TYPE_CHECKING_PAGE = ("from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
                      "    from app.repositories.repo import load\n\n\ndef page():\n    return load()\n")

ABOVE: Dict[str, Layout] = {
    # the top and src/ hold a file each
    "n1-top-and-src": Layout(_TWO, 0, 1),
    "n2-top-and-src-with-an-init": Layout({**_TWO, "src/__init__.py": ""}, 0, 1),
    # the import names a directory above; a package of the first name stands at the top
    "n3-a-directory-above-a-package-at-the-top": Layout(
        {**_app("backend/", page=_uses("app", "repositories")), "app/__init__.py": ""}, 0, 1),
    # a module that is not written above has a copy in a directory that is no start
    "n4-not-written-a-copy-elsewhere": Layout({**LAYOUTS["d3-not-written"].files, **_COPY}, 0, 1),
    "n5-not-written-inits-a-copy-elsewhere": Layout({**LAYOUTS["d3c-not-written-inits"].files, **_COPY}, 0, 1),
    "n6-two-source-trees": Layout(_CORE_BELOW, 0, None),
    # n6 with a module file of the first name at the top, which lacks the module
    "n18-two-source-trees-a-module-at-the-top": Layout({**_CORE_BELOW, "core.py": LOAD}, 0, None),
    # two names on one line: main follows the first, the second stands above
    "n7-main-s-finding-goes-first": Layout(
        {"app/views/page.py": "from low import a, b\n\nX = a, b\n", "low/a.py": LOAD, "app/low/b.py": LOAD,
         RULES: _views("app/views/**", "low/**, app/low/**", "low")}, 1, 1),
    # the importing file's own directory is a package: no start
    "n8-own-directory-with-an-init": Layout(
        {"pkg/__init__.py": "", "pkg/page.py": _uses("repo"), "pkg/repo.py": LOAD, "repo.py": LOAD,
         RULES: _views("pkg/page.py", "pkg/repo.py")}, 0, None),
    "n9-written-at-the-top-not-above": Layout(
        {"backend/app/views/page.py": _uses("app.repositories.new"), "backend/app/repositories/old.py": LOAD,
         "app/repositories/new.py": LOAD, RULES: _VIEWS}, 0, None),
    "n10-type-checking": Layout(_app("backend/", page=TYPE_CHECKING_PAGE), 0, 1),
    # the imported name is the module that is not written; its directory stands above
    "n11-the-name-is-not-written": Layout(_UNWRITTEN_NAME, 0, 1),
    "n12-the-name-is-written-at-the-top": Layout({**_UNWRITTEN_NAME, "app/repositories/new.py": LOAD}, 0, None),
    "n13-a-copy-elsewhere-a-package-at-the-top": Layout(
        {**LAYOUTS["d3-not-written"].files, **_COPY, "app/__init__.py": ""}, 0, None),
    "n13c-the-same-without-the-copy": Layout({**LAYOUTS["d3-not-written"].files, "app/__init__.py": ""}, 0, 1),
    "n14-not-written-at-the-top-nor-in-src": Layout(
        {"one/page.py": _uses("two.new"), "two/old.py": LOAD, "src/two/old.py": LOAD, RULES: _TWO[RULES]}, 0, 1),
    "n15-a-directory-of-another-language": Layout(
        {"app/views/page.py": REDIS, "app/redis/x.js": "var a = 1\n", RULES: _views("app/views/**", "app/redis/**", "low")},
        0, 0),
    "n16-installed-name-with-an-init": Layout(_redis("", REDIS_CLIENT, "app/redis"), 0, 0),
    "n17-a-package-above-lacks-the-name": Layout({**_LOW_ABOVE, "app/views/page.py": _uses("low", "a")}, 0, None),
    "n17m-the-module-itself-is-written-at-the-top": Layout({**_LOW_ABOVE, "app/views/page.py": _uses("low.a", "f")}, 0, None),
}


def named(short: str) -> str:
    """The layout of a short name: a3, d6, n1"""
    return next(name for name in (*LAYOUTS, *ABOVE) if name.partition("-")[0] == short)


# Refused by the designer's choice: a directory above the importing file that is named as an installed package is the
# project's own until the project states the name
BY_CHOICE = tuple(map(named, "e1 e2 e4 e6 e7 e10 x6 x6b".split()))
# The status that is due where it is not main's. A directory above holds the module, or the directory the import names; and
# from d3 on the module is written in no directory above, and its first name stands in one:
DUE: Dict[str, int] = dict.fromkeys((*BY_CHOICE, *map(named, (
    "a3 a4 a5 a6 a9 d1 d2 d4 d4c d5 d5n d6 d6r d7 d7g d8 d9 x4c z4 m5 m8 n1 n3 n10 n15 n16 n17 "
    "d3 d3c x4 m1 m1i n4 n5 n6 n11 n13c n14 n2").split())), 1)
# Layouts of tests/_python_statements.py: a3 with a script beside app/, with a directory lib/, with a directory app/ at the top
DUE.update(dict.fromkeys(("a3-script-beside", "a3-with-lib", "a3-app-at-the-top"), 1))

# The layouts whose status rests on an answer of the designer of 2026-12-29. P6 (c): a module that no directory above holds is
# written elsewhere; "by the package with __init__.py or module file standing above": only the directories in which the first
# name is one of the two are judged then, if there is one. z2, n13 and n18 pass, the others are refused; n6, the import of
# one source tree from another, is the refusal with nothing stated whose cost CONFIG.md names
ANSWERED: Dict[str, str] = dict.fromkeys(map(named, "m1 m1i z2 n4 n5 n6 n13 n18".split()), "P6 (c)")
# P7 (a): the top and src/ count as starts whatever they hold
ANSWERED[named("n2")] = "P7 (a)"


def layout_of(name: str) -> Layout:
    return ABOVE.get(name) or LAYOUTS[name]


def due(name: str) -> int:
    return DUE.get(name, layout_of(name).refused)
