"""forbidden_patterns: the binding forms of Python scopes. A name declared global or nonlocal in a scope is not a
binding of that scope (a global name is looked up in the module only, a nonlocal name in the functions around the
scope), while the name of an except handler, the capture names of match patterns, and the targets of assignment
expressions are bindings; an assignment expression inside a comprehension binds its target in the scope around the
comprehension (the function, lambda, or module), as Python does."""
from pathlib import Path

import pytest

import _changelog
from headrace.checkers.patterns import ForbiddenPatternChecker


def _found(code):
    checker = ForbiddenPatternChecker({"dangerous_calls": True})
    return [(v.line, v.message) for v in checker.check(code, "python", file_path="a")]


def _dangerous(name):
    return f"forbidden pattern '{name}': dangerous call"


# ---------- global and nonlocal ----------

@pytest.mark.parametrize("code, line", [
    # The assignment after global os rebinds the module's os, so the call is still os.system of the import
    ("import os\n\ndef refresh(cmd):\n    global os\n    os = reload(os)\n    os.system(cmd)\n", 6),
    # global skips the functions around the scope: the local os of outer does not hide the module's import
    ("import os\n\ndef outer():\n    os = make()\n    def inner(cmd):\n        global os\n        os.system(cmd)\n"
     "    return inner\n", 7),
    # nonlocal refers to the binding of the function around the scope, here an import
    ("def outer(cmd):\n    import os\n    def inner():\n        nonlocal os\n        os = patched(os)\n"
     "        os.system(cmd)\n    return inner\n", 6),
    # A class body that declares global binds the module's name as well
    ("import os\n\nclass Runner:\n    global os\n    os = wrap(os)\n    os.system('ls')\n", 6),
    # A function that declares a built-in name global and binds it nowhere still calls the built-in
    ("def run(s):\n    global eval\n    return eval(s)\n", 3),
])
def test_names_declared_global_or_nonlocal_are_not_bindings_of_the_scope(code, line):
    name = "os.system" if "os" in code else "eval"
    assert _found(code) == [(line, _dangerous(name))]


def test_global_at_module_level_leaves_the_module_binding_in_place():
    assert _found("global os\nos = make()\nos.system(cmd)\n") == []
    assert _found("global os\nimport os\nos.system(cmd)\n") == [(3, _dangerous("os.system"))]


def test_global_in_a_function_whose_module_shadows_the_name():
    code = "os = make()\n\ndef run(cmd):\n    global os\n    os.system(cmd)\n"
    assert _found(code) == []


@pytest.mark.parametrize("code, expected", [
    # The outer function binds eval to something else; global eval in inner refers to the built-in eval
    ("def outer():\n    eval = make()\n    def inner(s):\n        global eval\n        return eval(s)\n"
     "    return inner\n", [(5, _dangerous("eval"))]),
    # The outer function imports os; global os in inner refers to a module-level os the module never binds
    ("def outer():\n    import os\n    def inner(cmd):\n        global os\n        os.system(cmd)\n"
     "    return inner\n", []),
    # The outer function imports system as eval; global eval in inner refers to the built-in eval
    ("def outer():\n    from os import system as eval\n    def inner(s):\n        global eval\n"
     "        return eval(s)\n    return inner\n", [(5, _dangerous("eval"))]),
])
def test_global_name_the_module_does_not_bind_skips_the_functions_around_it(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # An import in a function that declares the name global binds the module's name
    ("def setup(cmd):\n    global os\n    import os\n    os.system(cmd)\n", [(4, _dangerous("os.system"))]),
    # ... seen by another function that declares the name global
    ("def load():\n    global os\n    import os\n\ndef run(cmd):\n    global os\n    os.system(cmd)\n",
     [(7, _dangerous("os.system"))]),
    # ... and by calls at module level
    ("def load():\n    global os\n    import os\n\nos.system(cmd)\n", [(5, _dangerous("os.system"))]),
    # ... from a function nested in another one
    ("def outer():\n    def load():\n        global os\n        import os\n    load()\n\n"
     "def run(cmd):\n    global os\n    os.system(cmd)\n", [(9, _dangerous("os.system"))]),
    # ... and from a class body that declares the name global
    ("class Loader:\n    global os\n    import os\n\ndef run(cmd):\n    global os\n    os.system(cmd)\n",
     [(7, _dangerous("os.system"))]),
    ("def load():\n    global subprocess\n    import subprocess\n\n"
     "def run(cmd):\n    global subprocess\n    subprocess.run(cmd, shell=True)\n",
     [(7, _dangerous("subprocess.run with shell=True"))]),
    # A from-import in such a function binds the module's name to the imported name
    ("def load():\n    global loads\n    from pickle import loads\n\n"
     "def run(data):\n    global loads\n    return loads(data)\n", [(7, _dangerous("pickle.loads"))]),
    ("def setup(s):\n    global builtins\n    import builtins\n    return builtins.eval(s)\n",
     [(4, _dangerous("eval"))]),
    # Any other binding of such a name binds the module's name otherwise. For a built-in the check knows, the
    # built-in still answers where the module's own body has not bound the name above the place that is read,
    # whatever ANOTHER body assigns under global (the designer's reading of 2026-12-24 on a name another body binds,
    # his row 12; K10 line A1; the previous release reported nothing in these three, and the CHANGELOG says so). The
    # body that makes the call is no other body: its own binding above the call answers, by the value it gives (his
    # answer of 2026-12-25), which in the third case is the built-in itself
    ("def setup():\n    global eval\n    eval = make()\n\ndef run(s):\n    global eval\n    return eval(s)\n",
     [(7, _dangerous("eval"))]),
    ("def setup():\n    global exec\n    exec = make()\n\nexec(s)\n", [(5, _dangerous("exec"))]),
    ("def run(s):\n    global eval\n    eval = eval\n    return eval(s)\n", [(4, _dangerous("eval"))]),
    # ... while a name that is no such built-in names nothing there, as before
    ("def setup():\n    global os\n    os = make()\n\nos.system(cmd)\n", []),
    # Where such a function also imports the name, the import counts, as in one scope
    ("def setup():\n    global eval\n    eval = make()\n    from os import system as eval\n\nexec(s)\neval(cmd)\n",
     [(6, _dangerous("exec")), (7, _dangerous("os.system"))]),
    # A function that binds the name without declaring it global binds its own name only
    ("def load():\n    import os\n\ndef run(cmd):\n    global os\n    os.system(cmd)\n", []),
    ("def load():\n    eval = make()\n\ndef run(s):\n    global eval\n    return eval(s)\n",
     [(6, _dangerous("eval"))]),
])
def test_bindings_of_a_global_name_in_a_function_are_bindings_of_the_module(code, expected):
    assert _found(code) == expected



@pytest.mark.parametrize("code, expected", [
    # The module's own import of a name wins over an import a function makes of it under global
    ("import pickle\n\ndef use_dill():\n    global pickle\n    import dill as pickle\n\npickle.loads(b'x')\n",
     [(7, _dangerous("pickle.loads"))]),
    ("import os\n\ndef fake():\n    global os\n    import fakeos as os\n\ndef run(cmd):\n    os.system(cmd)\n",
     [(8, _dangerous("os.system"))]),
    # ... wherever the module's import stands in the source
    ("def fake():\n    global os\n    import fakeos as os\n\nimport os\n\ndef run(cmd):\n    global os\n"
     "    os.system(cmd)\n", [(9, _dangerous("os.system"))]),
    # When the module does not import the name, the last of the functions' imports in the source counts
    ("def load():\n    global os\n    import os\n\ndef fake():\n    global os\n    import fakeos as os\n\n"
     "def run(cmd):\n    os.system(cmd)\n", []),
    ("def fake():\n    global os\n    import fakeos as os\n\ndef load():\n    global os\n    import os\n\n"
     "def run(cmd):\n    os.system(cmd)\n", [(10, _dangerous("os.system"))]),
    # ... and it counts over a binding the module makes otherwise, as an import does in one scope
    ("os = make()\n\ndef load():\n    global os\n    import os\n\nos.system(cmd)\n", [(7, _dangerous("os.system"))]),
])
def test_the_modules_own_import_wins_over_an_import_under_global(code, expected):
    assert _found(code) == expected


# A relative import (from . import os) and an absolute import under an alias (import safe.os as os) are spelled
# differently; each is a scope's own import, and the nearest scope that imports the name decides
RELATIVE = "from . import os"
ALIASED = "import safe.os as os"


@pytest.mark.parametrize("own", [RELATIVE, ALIASED])
@pytest.mark.parametrize("code", [
    # The module's own import wins over an import a function makes under global
    "{own}\n\ndef load():\n    global os\n    import os\n\nos.system(cmd)\n",
    "{own}\n\ndef load():\n    global os\n    import os\n\ndef run(cmd):\n    os.system(cmd)\n",
    # ... and the enclosing function's own import over an import an inner function makes under nonlocal
    "def outer(cmd):\n    {own}\n    def inner():\n        nonlocal os\n        import os\n    os.system(cmd)\n",
    # A function's own import wins over the module-level import
    "import os\n\ndef run(cmd):\n    {own}\n    os.system(cmd)\n",
    # A module-level import applies in a function that has none
    "{own}\n\ndef run(cmd):\n    os.system(cmd)\n",
    # Of several imports of a name in one scope, the last in the source counts, a relative or aliased one as an
    # absolute one: the import of os before it is hidden
    "import os\n{own}\nos.system(cmd)\n",
    "def run(cmd):\n    import os\n    {own}\n    os.system(cmd)\n",
])
def test_the_nearest_import_wins_relative_and_absolute_alike(own, code):
    assert _found(code.format(own=own)) == []


@pytest.mark.parametrize("own", [RELATIVE, ALIASED])
@pytest.mark.parametrize("code, line", [
    # The function's own import of os wins over the module-level import
    ("{own}\n\ndef run(cmd):\n    import os\n    os.system(cmd)\n", 5),
    # The module-level import of os applies in a function that has none, whatever another function imports
    ("import os\n\ndef other():\n    {own}\n\ndef run(cmd):\n    os.system(cmd)\n", 7),
    # Of several imports of a name in one scope, the last in the source counts: an import of os after the other
    # one is reported
    ("{own}\nimport os\nos.system(cmd)\n", 3),
    ("def run(cmd):\n    {own}\n    import os\n    os.system(cmd)\n", 4),
])
def test_the_nearest_import_of_os_is_reported_relative_and_absolute_alike(own, code, line):
    assert _found(code.format(own=own)) == [(line, _dangerous("os.system"))]


@pytest.mark.parametrize("code, expected", [
    # The bindings an inner function makes of a nonlocal name are bindings of the function that binds the name
    ("def outer(cmd):\n    os = None\n    def inner():\n        nonlocal os\n        import os\n"
     "        os.system(cmd)\n    return inner\n", [(6, _dangerous("os.system"))]),
    ("def outer(cmd):\n    os = None\n    def inner():\n        nonlocal os\n        import os\n    inner()\n"
     "    os.system(cmd)\n", [(7, _dangerous("os.system"))]),
    # ... through a function that declares the name nonlocal in turn
    ("def outer(cmd):\n    os = None\n    def middle():\n        nonlocal os\n        def inner():\n"
     "            nonlocal os\n            import os\n    os.system(cmd)\n", [(8, _dangerous("os.system"))]),
    # ... past a class body, which is not a scope of the functions it holds
    ("def outer(cmd):\n    os = None\n    class Holder:\n        def inner(self):\n            nonlocal os\n"
     "            import os\n    os.system(cmd)\n", [(7, _dangerous("os.system"))]),
    # ... even when the class body binds the name itself
    ("def outer(cmd):\n    os = None\n    class Holder:\n        os = None\n        def inner(self):\n"
     "            nonlocal os\n            import os\n    os.system(cmd)\n", [(8, _dangerous("os.system"))]),
    # ... and from a class body that declares the name nonlocal
    ("def outer(cmd):\n    os = None\n    class Holder:\n        nonlocal os\n        import os\n"
     "    os.system(cmd)\n", [(6, _dangerous("os.system"))]),
    # The enclosing function's own import wins, as the module's does under global
    ("def outer(cmd):\n    import os\n    def inner():\n        nonlocal os\n        import fakeos as os\n"
     "    os.system(cmd)\n", [(6, _dangerous("os.system"))]),
    # Any other binding of a nonlocal name binds the name of the enclosing function otherwise
    ("def outer(s):\n    def inner():\n        nonlocal eval\n        eval = make()\n    eval = None\n"
     "    return eval(s)\n", []),
    # Only the nearest function that binds the name receives the bindings; the module keeps the built-in
    ("def outer(cmd):\n    os = None\n    def inner():\n        nonlocal os\n        import os\n    return inner\n\n"
     "def run(cmd):\n    global os\n    os.system(cmd)\n", []),
    ("def outer(s):\n    eval = None\n    def inner():\n        nonlocal eval\n        from os import system as eval\n"
     "    return inner\n\neval(s)\n", [(8, _dangerous("eval"))]),
])
def test_bindings_of_a_nonlocal_name_are_bindings_of_the_enclosing_function(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code, expected", [
    # The search starts at the innermost function around the body: middle binds os, so it receives the import and
    # outer keeps its own os
    ("def outer(cmd):\n    os = None\n    def middle():\n        os = None\n        def inner():\n"
     "            nonlocal os\n            import os\n        os.system(cmd)\n    os.system(cmd)\n",
     [(8, _dangerous("os.system"))]),
    # A middle function that only imports the name binds it: it receives the bindings, and its own import wins
    ("def outer(cmd):\n    os = None\n    def middle():\n        import fakeos as os\n        def inner():\n"
     "            nonlocal os\n            import os\n        os.system(cmd)\n    os.system(cmd)\n", []),
    # A middle function that does not bind the name is passed over: outer receives the import
    ("def outer(cmd):\n    os = None\n    def middle():\n        def inner():\n            nonlocal os\n"
     "            import os\n        os.system(cmd)\n    os.system(cmd)\n",
     [(7, _dangerous("os.system")), (8, _dangerous("os.system"))]),
    # A del statement binds the name in its scope, as Python treats it: outer receives the import of inner
    ("import fakeos as os\n\ndef outer(cmd):\n    def inner():\n        nonlocal os\n        import os\n"
     "    inner()\n    os.system(cmd)\n    del os\n", [(8, _dangerous("os.system"))]),
    # A middle function that declares the name nonlocal in turn is passed over, even though it imports the name:
    # outer receives both imports, and the last in the source wins
    ("def outer(cmd):\n    os = None\n    def middle():\n        nonlocal os\n        import os\n"
     "        def inner():\n            nonlocal os\n            import fakeos as os\n        os.system(cmd)\n"
     "    os.system(cmd)\n", []),
])
def test_the_nearest_enclosing_function_that_binds_a_nonlocal_name_receives_its_bindings(code, expected):
    assert _found(code) == expected


@pytest.mark.parametrize("code", [
    # A del statement makes the name local to its function, so the module's import does not reach the call
    "import os\n\ndef run(cmd):\n    os.system(cmd)\n    del os\n",
    "import os\n\ndef run(cmd):\n    os.system(cmd)\n    del (os, cmd)\n",
])
def test_a_del_statement_binds_the_name_in_its_scope(code):
    assert _found(code) == []


@pytest.mark.parametrize("code, expected", [
    # An async function binds a name it declares global for the module, as a function does
    ("async def setup(cmd):\n    global os\n    import os\n    os.system(cmd)\n", [(4, _dangerous("os.system"))]),
    ("async def setup():\n    global os\n    import os\n\ndef run(cmd):\n    global os\n    os.system(cmd)\n",
     [(7, _dangerous("os.system"))]),
    # ... and a name it declares nonlocal for the function around it
    ("def outer(cmd):\n    os = None\n    async def inner():\n        nonlocal os\n        import os\n"
     "    os.system(cmd)\n", [(6, _dangerous("os.system"))]),
    ("async def outer(cmd):\n    os = None\n    def inner():\n        nonlocal os\n        import os\n"
     "    os.system(cmd)\n", [(6, _dangerous("os.system"))]),
])
def test_async_functions_bind_global_and_nonlocal_names_as_functions_do(code, expected):
    assert _found(code) == expected


# ---------- except handlers, match patterns, assignment expressions ----------

@pytest.mark.parametrize("code", [
    # The name of an except handler
    "def run(cmd):\n    try:\n        go()\n    except Error as exec:\n        return exec(cmd)\n",
    "try:\n    go()\nexcept Error as eval:\n    eval(s)\n",
    # Capture names of match patterns: a name pattern, an as pattern, a star pattern, and the rest of a mapping
    "def run(cmd, value):\n    match value:\n        case Handler() as eval:\n            return eval(cmd)\n",
    "def run(cmd, value):\n    match value:\n        case [first, *exec]:\n            return exec(cmd)\n",
    "def run(cmd, value):\n    match value:\n        case {'k': 1, **compile}:\n            return compile(cmd)\n",
    "def run(cmd, value):\n    match value:\n        case {'k': eval}:\n            return eval(cmd)\n",
    # An assignment expression in a comprehension binds its target in the function around it
    "def run(items, s):\n    found = [x for x in items if (eval := pick(x))]\n    return eval(s)\n",
    "def run(items):\n    return [eval(i) for i in items if (eval := pick(i))]\n",
    "def run(rows, s):\n    [[c for c in row if (exec := c)] for row in rows]\n    return exec(s)\n",
    # ... and at module level in the module
    "found = [x for x in items if (exec := pick(x))]\nexec(s)\n",
    "found = {k: v for k, v in pairs if (compile := v)}\ncompile(s, 'f', 'exec')\n",
])
def test_except_names_match_captures_and_comprehension_targets_are_bindings(code):
    assert _found(code) == []


@pytest.mark.parametrize("code, line, name", [
    # An assignment expression inside a lambda binds the lambda's own scope, not the module
    ("f = lambda xs: [x for x in xs if (eval := x)]\neval(s)\n", 2, "eval"),
    # An assignment expression inside a nested function binds that function only
    ("def outer(s):\n    def inner(xs):\n        return [x for x in xs if (exec := x)]\n    return exec(s)\n", 4,
     "exec"),
    # An assignment expression inside a lambda inside a comprehension binds the lambda's own scope
    ("def run(xs, s):\n    fs = [lambda: (eval := x) for x in xs]\n    return eval(s)\n", 3, "eval"),
    # A comprehension variable stays inside the comprehension
    ("def run(items, s):\n    [eval for eval in items]\n    return eval(s)\n", 3, "eval"),
    # An except handler without a name and a wildcard pattern bind nothing
    ("def run(cmd, value):\n    try:\n        go()\n    except Error:\n        pass\n    match value:\n"
     "        case [*_]:\n            pass\n        case _:\n            pass\n    return eval(cmd)\n", 11, "eval"),
])
def test_bindings_of_other_scopes_still_leave_the_built_in(code, line, name):
    assert _found(code) == [(line, _dangerous(name))]


# ---------- the documentation ----------

ROOT = Path(__file__).resolve().parent.parent
OWN_SCOPE = "counts only in its own scope and in the functions, lambdas, and comprehensions it encloses"
DECLARED = "A name declared `global` or `nonlocal` is not a binding of the scope that declares it"
COMPREHENSION_TARGET = ("an assignment expression inside a comprehension binds its target in the function, lambda, "
                        "or module around the comprehension")
OTHER_BINDINGS = ("the name of an except handler (`except Error as e`), the capture names of `match` patterns, "
                  "and the targets of assignment expressions")
SHADOWED = "`os = make()` followed by `os.system(x)` in the same scope is not reported"
SHADOWED_IN_FUNCTION = ("under a module-level `import os`, `os = make()` followed by `os.system(x)` in a function "
                        "is not reported")
IMPORT_COUNTS = "a scope both imports a name and binds it otherwise, the import counts"
# The import no longer counts over another binding of the name in a scope the reader places (K10 A1; the designer's
# letter 4 (c) of 2026-12-23, his condition 1: CONFIG.md's sentence IMPORT_COUNTS changes in the same change; the 0.1.1
# entry of the CHANGELOG, released, keeps it): the rule CONFIG.md states instead
LAST_OTHER_BINDING = ("the last binding of it above the call of another form than an assignment says what the name is "
                      "from there on")
GLOBAL_IN_MODULE_ONLY = ("a global name is looked up in the module only, and one the module does not bind is the "
                         "built-in of that name, whatever the functions around the scope bind")
GLOBAL_BINDS_MODULE = ("the bindings a function or class body makes of a name it declares global are bindings of "
                       "the module: an import there counts as a module-level import of the name, and any other "
                       "binding as a module-level binding")
MODULE_IMPORT_WINS = ("the module's own import of a name wins over an import a function makes under global; "
                      "nonlocal names are bound in the enclosing function the same way")
DEL_TARGET = "a function or class definition, an assignment, loop, or `del` target, a parameter"
RELATIVE_IMPORT_WINS = ("A relative import (`from . import os`) is a scope's own import as an absolute one is: "
                        "under a module-level `from . import os`, `global os` followed by `import os` in a function "
                        "leaves `os.system(cmd)` unreported")
IMPORT_TIMING = "when a function body that makes such an import runs is not tracked"
LAST_IMPORT_COUNTS = "of several imports of one name in a scope, relative ones included, the last one counts"
LAST_IMPORT_ORDER = ("`import os` followed by `from . import os` leaves `os.system(cmd)` unreported, and the reverse "
                     "order reports it")


def _config_section_11():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("\n## 11. ")
    return text[start:text.index("\n## 12. ", start)]


def _changelog_011():
    return _changelog.section("internal 0.1.1")


@pytest.mark.parametrize("phrase", [OWN_SCOPE, DECLARED, COMPREHENSION_TARGET, OTHER_BINDINGS, SHADOWED,
                                    GLOBAL_IN_MODULE_ONLY, GLOBAL_BINDS_MODULE, MODULE_IMPORT_WINS,
                                    RELATIVE_IMPORT_WINS, DEL_TARGET, LAST_OTHER_BINDING])
def test_config_section_11_states_the_binding_forms(phrase):
    assert phrase in _config_section_11()


@pytest.mark.parametrize("phrase", [OWN_SCOPE, DECLARED, COMPREHENSION_TARGET, SHADOWED_IN_FUNCTION, IMPORT_COUNTS,
                                    GLOBAL_IN_MODULE_ONLY, GLOBAL_BINDS_MODULE, MODULE_IMPORT_WINS])
def test_changelog_states_the_binding_forms(phrase):
    assert phrase in _changelog_011()


def _changelog_unreleased():
    return _changelog.section("internal 0.1.2")


def test_config_known_limitation_counts_a_relative_import_among_the_imports_of_a_scope():
    """Of several imports of one name in a scope, the last one counts, a relative import among them: the known
    limitation says so with both orders, and the CHANGELOG entry on relative imports gives the same-scope outcome"""
    section = _config_section_11()
    start = section.index("**Known limitation**")
    paragraph = section[start:section.index("\n", start)]
    assert LAST_IMPORT_COUNTS in paragraph and LAST_IMPORT_ORDER in paragraph
    entry = next(line for line in _changelog_unreleased().splitlines()
                 if line.startswith("- Python forbidden patterns: a relative import"))
    assert LAST_IMPORT_COUNTS in entry and LAST_IMPORT_ORDER in entry


def test_config_known_limitation_states_that_import_timing_is_not_tracked():
    section = _config_section_11()
    start = section.index("**Known limitation**")
    assert IMPORT_TIMING in section[start:section.index("\n", start)]


def test_changelog_describes_shadowing_in_a_function_only():
    """Where one scope both imports a name and binds it otherwise, the import counts, so the changelog describes the
    binding in a function that hides a module-level import rather than an import and a binding in the same scope"""
    assert SHADOWED not in _changelog_011()
