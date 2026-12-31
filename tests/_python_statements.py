"""What a project can state of its Python imports (`import_roots` and `installed_names`; register row C07-5, step 2), as
data: for the layouts of tests/_python_layouts.py, and for a few of its own (OWN), the two lists, the exit status that is
due with them in this step, main's status without them, and the entry that a line of the result names.

An id is a layout, or layout@tag for a second or a false statement. main: measured at the commit 1508e9a72 for OWN, and
held by tests/python_lookup_on_main.json for the others; the controls of tests/test_python_statements.py run each again."""
from typing import Dict, NamedTuple, Optional, Tuple

from _python_layouts import LAYOUTS, LOAD, NOT_WRITTEN, Layout
from test_python_lookup_beside import NOT_WRITTEN_BELOW_SRC

TOP, BACKEND = (".",), ("backend",)
WEB_AND_CORE = ("services/web/src", "services/core/src")
WEB_AND_SHARED = ("apps/web/src", "libs/shared/src")
SERVICES = ("services/a", "services/b")
PARTS = tuple({"files": service, "roots": [service]} for service in SERVICES)
# The kinds of a line: an entry took main's answer away; an entry has no effect; two roots of the file hold the module
TAKEN, NO_EFFECT, TWO_FILES = "taken", "no effect", "two files"


class Stated(NamedTuple):
    layout: str
    roots: Tuple = ()
    names: Tuple[str, ...] = ()
    due: int = 0  # the status in this step, of both commands
    main: int = 0
    entry: Optional[str] = None  # what the line names: "import_roots: backend"
    kind: Optional[str] = None


TYPE_CHECKING_PAGE = ("from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
                      "    from app.repositories.repo import load\n\n\ndef page():\n    return load()\n")
OWN: Dict[str, Layout] = {
    # app/ holds an __init__.py, and the module is not written: main follows no file and refuses by the path
    "c2-not-written": Layout({**LAYOUTS["c2-flat-gap"].files, "app/views/page.py": NOT_WRITTEN}, 1, 1),
    # the layer check reads an import under `if TYPE_CHECKING:`; the scan does not record it
    "c1-type-checking": Layout({**LAYOUTS["c1-flat-none"].files, "app/views/page.py": TYPE_CHECKING_PAGE}, 1, 1),
    "d3f-with-lib": Layout({**LAYOUTS["d3f-not-written-flat"].files, "lib/x.py": LOAD}, 1, 1),
    "l3-not-written-below-src": NOT_WRITTEN_BELOW_SRC,
    # a script beside app/, from whose own directory main finds the module; app/ holds no __init__.py
    "a3-script-beside": Layout({**LAYOUTS["a3-none"].files, "backend/run.py": "from app.repositories.repo import load\n\nX = load\n"},
                               0, None),
    "a3-with-lib": Layout({**LAYOUTS["a3-none"].files, "lib/x.py": LOAD}, 0, 1),
    "a3-app-at-the-top": Layout({**LAYOUTS["a3-none"].files, "app/other.py": LOAD}, 0, 1),
}


def layout_of(name: str) -> Layout:
    return LAYOUTS.get(name) or OWN[name]


def _short(name: str) -> str:
    return name.partition("-")[0]


def _named(short: str) -> str:
    return next(name for name in LAYOUTS if _short(name) == short)


def _right(shorts: str, roots, names=()) -> Dict[str, Stated]:
    """Layouts of the study with their right statement: the status that is right is due"""
    found = {}
    for short in shorts.split():
        name = _named(short)
        layout = LAYOUTS[name]
        found[name] = Stated(name, tuple(roots), tuple(names), layout.right, layout.refused, *_LINES.get(short, ()))
    return found


# The layouts that have a line with their right statement: main's file, or its layer by an unwritten path, goes
_LINES = {
    **dict.fromkeys(("d10", "d11", "m2", "m3", "d4", "d5n", "x4", "x4c", "x7"), ("import_roots: backend", TAKEN)),
    **dict.fromkeys(("y1b", "y7"), ("installed_names: redis", TAKEN)), "y5": ("installed_names: celery", TAKEN),
    "z2b": ("import_roots: services/core/src", TAKEN), "z5b": ("import_roots: libs/shared/src", TAKEN),
    # a place above the importing file goes, which is judged where nothing is stated (step 3 of the row)
    **dict.fromkeys("e1 e2 e4 e6 e7 e8 e9 e10 x6 x6b x9".split(), ("installed_names: redis", TAKEN)),
    **dict.fromkeys(("g2", "m4"), ("import_roots: .", TAKEN)), "d4c": ("import_roots: backend", TAKEN),
    **dict.fromkeys(("x3", "x3b"), ("import_roots: services/b", TAKEN)),
}

# (b) every layout of the study that its own table of statements (D/round-2-runs/stated.py) states rightly: 76
STUDY: Dict[str, Stated] = {
    **_right("a8 c1 c2 d3f g1 g2 k3 x11", TOP),
    **_right("a9", ("backend/src",)), **_right("c3 c4", ("src",)),
    **_right("e4 e5 e7 e9", BACKEND, ("redis",)),
    **_right("e8 e1 e2 e3 e6 e10 e11 x6 x6b x9 x9i y1 y1b y7", TOP, ("redis",)),
    **_right("h1 h2", WEB_AND_CORE), **_right("x3 x3b", SERVICES), **_right("y2 y3 y3c", PARTS),
    **_right("y5", TOP, ("celery",)),
    **_right("a1 a2 a3 a4 a5 a6 a7 d1 d2 d2c d3 d3c d4 d4c d5 d5n d6 d6c d6v d6r d7 d7g d7c d8 d9 d10 d11 f1 f2 k1 k2 "
             "x1 x1b x2 x2c x4 x4c x7 y6", BACKEND),
}
# (a) the twelve cases of the question to the designer, by their number
TWELVE = {1: ("a1",), 2: ("a5", "a6"), 3: ("k2",), 4: ("d6",), 5: ("x1",), 6: ("d4c",), 7: ("e2",), 8: ("x9",), 9: ("y5",),
          10: ("y1",), 11: ("y3",), 12: ("y2",)}
# (c) the ten layouts z; z3 (a name of the standard library) and z6 (a module written nowhere) are stated limits
STATED_LIMITS = ("z3", "z6")
Z: Dict[str, Stated] = {
    **_right("z2 z2b", WEB_AND_CORE), **_right("z5 z5b z5c", WEB_AND_SHARED), **_right("z4", BACKEND),
    **_right("z1 z1c", TOP, ("redis",)),
    _named("z3"): Stated(_named("z3"), BACKEND, (), 0, 0), _named("z6"): Stated(_named("z6"), WEB_AND_SHARED, (), 0, 0),
}
# (d) the nine layouts m
M: Dict[str, Stated] = {
    **{_named(short): Stated(_named(short), BACKEND, (), due, main, *_LINES.get(short, ())) for short, due, main in (
        ("m1", 1, 0), ("m1i", 1, 0), ("m5", 1, 0), ("m8", 1, 0), ("m2", 0, 1), ("m3", 0, 1), ("m6", 1, 1))},
    **{_named(short): Stated(_named(short), TOP, (), 1, main, *_LINES.get(short, ())) for short, main in (("m4", 0), ("m5f", 1))},
}


def _other(short_or_name: str, tag: str, roots, names, due: int, entry: Optional[str] = None,
           kind: Optional[str] = None) -> Tuple[str, Stated]:
    name = short_or_name if short_or_name in OWN else _named(short_or_name)
    return f"{name}@{tag}", Stated(name, tuple(roots), tuple(names), due, layout_of(name).refused, entry, kind)


# (e) statements that are false or incomplete, and those that tell one part and one order of the roots from another
INNER = {"files": "backend/app", "roots": ["backend"]}
ANSWERED = "m6@name-under-no-root"  # the one status that rests on the designer's answer P1 (a) of 2026-12-29
OTHER: Dict[str, Stated] = dict((
    _other("a1", "false-name", BACKEND, ("app",), 1, "installed_names: app", NO_EFFECT),
    _other("a1", "false-name-alone", (), ("app",), 1, "installed_names: app", NO_EFFECT),
    _other("c2-not-written", "false-name-alone", (), ("app",), 1, "installed_names: app", NO_EFFECT),
    _other("c1", "false-name", TOP, ("app",), 0, "installed_names: app", TAKEN),
    _other("c1-type-checking", "false-name", TOP, ("app",), 0, "installed_names: app", TAKEN),
    _other("a1", "both-false", TOP, ("app",), 0, "installed_names: app", TAKEN),
    _other("y7", "name-alone", (), ("redis",), 0, "installed_names: redis", TAKEN),
    _other("y1b", "name-alone", (), ("redis",), 1, "installed_names: redis", NO_EFFECT),
    _other("y5", "name-alone", (), ("celery",), 1, "installed_names: celery", NO_EFFECT),
    _other("y5", "roots-alone", TOP, (), 1),  # main's answer stays until step 6
    *(_other(short, "wrong-top", TOP, (), due) for short, due in (("a3", 1), ("d6", 1), ("k2", 0), ("x1", 0))),
    _other("y3", "no-parts", SERVICES, (), 1, "import_roots: services/b", TAKEN),
    _other("d3f-with-lib", "root-lib", ("lib",), (), 1),
    _other("d4", "top-first", (".", "backend"), (), 0, "import_roots: ., backend", TWO_FILES),
    _other("d4", "backend-first", ("backend", "."), (), 1, "import_roots: backend", TAKEN),
    _other("m6", "name-under-no-root", BACKEND, ("helper",), 1, "installed_names: helper", NO_EFFECT),
    _other("l3-not-written-below-src", "root-src", ("src",), (), 1),
    # the innermost part speaks; a part speaks in place of the roots for the whole project, also one of the whole project
    _other("d4", "part-in-a-part", ({"files": "backend", "roots": ["."]}, INNER), (), 1, "import_roots: backend", TAKEN),
    _other("d4", "part-beside-roots", (".", {"files": "backend", "roots": ["backend"]}), (), 1, "import_roots: backend", TAKEN),
    _other("d4", "whole-as-a-part", ("backend", {"files": ".", "roots": ["."]}), (), 0, "import_roots: .", TAKEN),
    # a root of the file goes before another stated root, which holds the module too
    _other("y2", "no-parts", SERVICES, (), 0),
    # no stated root holds the page: the places above it are judged as with nothing stated
    _other("a3-with-lib", "root-lib", ("lib",), (), 1),
    # the way out that the message of a place above prints: the installed name alone
    *(_other(short, "name-alone", (), ("redis",), 0, "installed_names: redis", TAKEN)
      for short in "e1 e2 e4 e6 e7 e10 x6 x6b".split()),
    # a false name or a wrong root takes a finding of a place above away, and the line shows it
    _other("a3", "false-name-alone", (), ("app",), 0, "installed_names: app", TAKEN),
    _other("a4", "false-name-alone", (), ("app",), 1, "installed_names: app", NO_EFFECT),
    _other("a3-app-at-the-top", "wrong-top", TOP, (), 0, "import_roots: .", TAKEN),
    # both lists name app, and backend/app/ holds no __init__.py: the installed name wins
    _other("a3-script-beside", "both-name-it", BACKEND, ("app",), 0, "installed_names: app", TAKEN),
))
OTHER[ANSWERED] = OTHER.pop(f"{_named('m6')}@name-under-no-root")
STATEMENTS: Dict[str, Stated] = {**STUDY, **Z, **M, **OTHER}


def rules_text(rules: str, roots=(), names=()) -> str:
    """The rules file of a layout with the two lists added"""
    import yaml
    stated = {**({"import_roots": list(roots)} if roots else {}), **({"installed_names": list(names)} if names else {})}
    return rules + (yaml.safe_dump(stated, sort_keys=False, width=1000) if stated else "")
