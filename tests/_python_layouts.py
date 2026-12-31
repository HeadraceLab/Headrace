"""Small projects whose directories hold an __init__.py or not, for the tests of the file a Python import loads
(register row C07-5): each a layout of a directory of its own, {path: text}, with the exit status that main gives (the
commit 2a3a383b4, measured) and the one that is right.

The names and the texts are those of the study of the row (the cells a to z); the rows m came with the first step of
its repair. LAYOUTS holds them all. A layout with a history has a first commit: the file `changed` holds `before` in it,
and the layout's own text in the change that is judged.

refused: main's exit status of both entry points (check and pre-commit --staged; with a history pre-commit --staged and
check --base HEAD): 1 or 0. right: the status that is right where nothing is stated about the project; None where that is
not decided."""
import ast
import json
import random
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Tuple

RULES = ".headrace/rules.yaml"
NO_LAYERS = "version: 1\nlayers: []\n"
LOAD = "def load():\n    return 1\n"
PAGE = "from app.repositories.repo import load\n\n\ndef page():\n    return load()\n"
FIRST_TEXT = "def g():\n    return 1\n"  # what the changed file holds in the first commit, but for the layouts that say another


class Layout(NamedTuple):
    files: Dict[str, str]
    refused: int
    right: Optional[int]
    changed: Optional[str] = None
    before: str = FIRST_TEXT


def _layers(*rows, extra: str = "") -> str:
    """The rules file of layers (name, pattern, the names of the layers it must not use)"""
    return "version: 1\nlayers:\n" + "".join(
        f'  - name: {name}\n    pattern: "{pattern}"\n    forbidden_dependencies: [{", ".join(forbidden)}]\n'
        for name, pattern, forbidden in rows) + extra


def _views(views: str, below: str, name: str = "repositories") -> str:
    """The rules under which the layer views must not use the layer name"""
    return _layers(("views", views, [name]), (name, below, []))


def _uses(module: str, name: str = "load") -> str:
    return f"from {module} import {name}\n\nX = {name}\n"


def _inits(root: str, *directories: str) -> Dict[str, str]:
    return {f"{root}{directory}/__init__.py": "" for directory in directories}


def _app(root: str, *inits: str, page: str = PAGE) -> Dict[str, str]:
    """app/views/page.py and app/repositories/repo.py below root"""
    return {root + "app/views/page.py": page, root + "app/repositories/repo.py": LOAD, **_inits(root, *inits),
            RULES: _views(root + "app/views/**", root + "app/repositories/**")}


def _siblings(*inits: str) -> Dict[str, str]:
    """views/ and repositories/ directly below backend/"""
    return {"backend/views/page.py": PAGE.replace("app.rep", "rep"), "backend/repositories/repo.py": LOAD,
            **_inits("backend/", *inits), RULES: _views("backend/views/**", "backend/repositories/**")}


def _core(*inits: str) -> Dict[str, str]:
    """app/ and core/ below backend/"""
    return {"backend/app/views/page.py": PAGE.replace("app.repositories", "core"), "backend/core/repo.py": LOAD,
            **_inits("backend/", *inits), RULES: _views("backend/app/views/**", "backend/core/**")}


def _redis(root: str, page: str, *inits: str) -> Dict[str, str]:
    """A directory of the project named as an installed package"""
    return {root + "app/views/page.py": page, root + "app/redis/client.py": LOAD, **_inits(root, *inits),
            RULES: _views(root + "app/views/**", root + "app/redis/**")}


def _inside_redis(*inits: str) -> Dict[str, str]:
    """The importing file lies inside the directory that is named as the installed package"""
    return {"app/redis/views/page.py": REDIS_CLIENT, "app/redis/client.py": LOAD, **_inits("", *inits),
            RULES: _views("app/redis/views/**", "app/redis/client.py")}


def _forbidden_package(*inits: str) -> Dict[str, str]:
    return {"backend/requests/views/page.py": "import requests.sessions\n\nX = requests.sessions\n",
            "backend/requests/sessions.py": LOAD, **_inits("backend/", *inits),
            RULES: "version: 1\nforbidden_packages: [requests]\n"}


def _mirror(*inits: str) -> Dict[str, str]:
    """A tree of tests that mirrors the package"""
    return {"app/repositories/repo.py": LOAD, "app/repositories/__init__.py": "from .repo import load\n",
            "app/__init__.py": "",
            "tests/app/views/test_page.py":
                "from app.repositories import load\n\n\ndef test_x():\n    assert load()\n",
            "tests/app/repositories/test_repo.py": "def test_y():\n    assert True\n",
            **_inits("tests/", *inits), RULES: _views("tests/app/views/**", "app/repositories/**")}


def _other_root(*inits: str) -> Dict[str, str]:
    """The file lies below a source root that is not on the way up from the importing file"""
    return {"services/web/src/web/views/page.py": PAGE.replace("app.rep", "core.rep"),
            "services/core/src/core/repositories/repo.py": LOAD, **_inits("services/", *inits),
            RULES: _views("services/web/src/web/views/**", "services/core/src/core/repositories/**")}


def _top_twin(*inits: str) -> Dict[str, str]:
    """The same names at the top, where the forbidden file lies, and below backend/"""
    return {**_app("backend/", *inits), **TWIN, RULES: _views("backend/app/views/**", "app/repositories/**")}


def _cycle(root: str, *inits: str) -> Dict[str, str]:
    """app/one/a.py and app/two/b.py below root import each other"""
    return {root + "app/one/a.py": "from app.two.b import g\n\n\ndef f():\n    return g\n",
            root + "app/two/b.py": "from app.one.a import f\n\n\ndef g():\n    return f\n",
            **_inits(root, *inits), RULES: NO_LAYERS}


def _calls(module: str, name: str, defined: str) -> str:
    """A module whose one function calls a function of another module"""
    return f"from {module} import {name}\n\ndef {defined}():\n    return {name}()\n"


def _sibling_cycle(*inits: str) -> Dict[str, str]:
    return {"backend/one/a.py": _calls("two.b", "g", "f"), "backend/two/b.py": _calls("one.a", "f", "g"),
            **_inits("backend/", *inits), RULES: NO_LAYERS}


def _two_roots(*inits: str) -> Dict[str, str]:
    """One namespace package over two roots, a layer for each"""
    return {"services/a/acme/web/page.py": _uses("acme.store.repo"), "services/b/acme/store/repo.py": LOAD,
            **_inits("", *inits), RULES: SERVICES}


ALL = ("app", "app/views", "app/repositories")
REDIS, REDIS_CLIENT = "import redis\n\nX = redis.Redis()\n", "from redis.client import Redis\n\nX = Redis()\n"
WITH_REDIS = ("app", "app/views", "app/redis")
CYCLE = ("app", "app/one", "app/two")
TWIN = {"app/repositories/repo.py": LOAD}
DECOY = {"backend/app/views/app/repositories/repo.py": LOAD}
NOT_WRITTEN = "from app.repositories.new import load\n\nX = load()\n"
SERVICES = _layers(("service_a", "services/a/**", ["service_b"]), ("service_b", "services/b/**", []))
AS_MODULE = "import app.repositories.repo\n\nX = app.repositories.repo.load()\n"
FROM_PACKAGE = "from app.repositories import repo\n\nX = repo.load()\n"
TOLD = "from app.views.page import X\n\nY = X\n"
# The checker's own project: app/ below backend/, and a page that only names what it imports
_BACKEND = {**_app("backend/", page=_uses("app.repositories.repo"))}
_BACKEND_ALL = {**_BACKEND, **_inits("backend/", *ALL)}
_NEW_TWIN = {**_BACKEND, "backend/app/views/page.py": _uses("app.repositories.new"), "app/repositories/old.py": LOAD,
             RULES: _layers(("views", "backend/app/views/**", ["repositories"]),
                            ("repositories", "backend/app/repositories/**", []), ("legacy", "app/repositories/**", []))}
_NAMESAKE = {"app/redis/views/page.py": "import redis\n\nX = redis.Redis()\n", "app/redis/cache.py": LOAD,
             RULES: _views("app/redis/views/**", "app/redis/**")}
_WRAPPERS = {"app/redis/client.py": "from redis.exceptions import ConnectionError\n\nclass Client:\n"
                                    "    lost = ConnectionError\n",
             "app/redis/exceptions.py": "from redis.client import Redis\n\nKIND = Redis\n", RULES: NO_LAYERS}
_WRAPPER = {"app/redis/__init__.py": "from .client import connect\n",
            "app/redis/client.py": "import redis\n\n\ndef connect():\n    return redis.Redis()\n", RULES: NO_LAYERS}
_TWO_SERVICES = {"services/a/app/views/page.py": _uses("app.config"), "services/b/app/config.py": LOAD, RULES: SERVICES}
_CORE_BELOW = {"services/web/src/web/page.py": _uses("core.repo"), "services/core/src/core/repo.py": LOAD,
               RULES: _views("services/web/**", "services/core/**", "core")}
_CORE_ELSEWHERE = {"apps/web/src/web/page.py": _uses("core.repo"), "libs/shared/src/core/repo.py": LOAD,
                   RULES: _views("apps/web/**", "libs/shared/**", "shared")}
# The rows m: main follows the package at the top, and a module of the imported name stands above the importing file
_CONFIG_ABOVE = {"app/__init__.py": "", "backend/app/config.py": "URL = 1\n",
                 "backend/app/views/page.py": "from app import config\n\n\ndef page():\n    return config\n"}
_MODULE_ELSEWHERE = {"backend/app/repositories/other.py": LOAD, "lib/app/repositories/repo.py": LOAD,
                     RULES: _views("backend/app/views/**", "backend/app/repositories/**")}

LAYOUTS: Dict[str, Layout] = {
    # The gap of the row: which __init__.py is missing
    "a1-control-inits": Layout(_app("backend/", *ALL), 1, 1),
    "a2-control-relative": Layout(_app("backend/", page=PAGE.replace("app.repositories", "..repositories")), 1, 1),
    "a3-none": Layout(_app("backend/"), 0, 1),
    "a4-top-init-only": Layout(_app("backend/", "app"), 0, 1),
    "a5-top-init-missing": Layout(_app("backend/", "app/views", "app/repositories"), 0, 1),
    "a6-views-init-missing": Layout(_app("backend/", "app", "app/repositories"), 0, 1),
    "a7-repositories-init-missing": Layout(_app("backend/", "app", "app/views"), 1, 1),
    "a8-from-the-top": Layout(_app("backend/", page=PAGE.replace("app.rep", "backend.app.rep")), 1, 1),
    "a9-backend-src": Layout(_app("backend/src/"), 0, 1),
    "c1-flat-none": Layout(_app(""), 1, 1),
    "c2-flat-gap": Layout(_app("", "app", "app/repositories"), 1, 1),
    "c3-src-none": Layout(_app("src/"), 1, 1),
    "c4-src-gap": Layout(_app("src/", "app"), 1, 1),
    # Other forms of the import; a module that is not written; a second tree of the same names
    "d1-import-module": Layout(_app("backend/", page=AS_MODULE), 0, 1),
    "d2-from-package": Layout(_app("backend/", page=FROM_PACKAGE), 0, 1),
    "d2c-from-package-inits": Layout(_app("backend/", *ALL, page=FROM_PACKAGE), 1, 1),
    "d3-not-written": Layout(_app("backend/", page=NOT_WRITTEN), 0, 1),
    "d3c-not-written-inits": Layout(_app("backend/", *ALL, page=NOT_WRITTEN), 0, 1),
    "d3f-not-written-flat": Layout(_app("", page=NOT_WRITTEN), 1, 1),
    "d4-twin-none": Layout({**_app("backend/"), **TWIN}, 0, 1),
    "d4c-twin-inits": Layout({**_app("backend/", *ALL), **TWIN}, 0, 1),
    "d5-decoy-inits": Layout({**_app("backend/", *ALL), **DECOY}, 0, 1),
    "d5n-decoy-none": Layout({**_app("backend/"), **DECOY}, 0, 1),
    "d6-siblings-none": Layout(_siblings(), 0, 1),
    "d6c-siblings-inits": Layout(_siblings("views", "repositories"), 1, 1),
    "d6v-siblings-views-init": Layout(_siblings("views"), 1, 1),
    "d6r-siblings-repositories-init": Layout(_siblings("repositories"), 0, 1),
    "d7-other-package-none": Layout(_core(), 0, 1),
    "d7g-other-package-gap": Layout(_core("app", "core"), 0, 1),
    "d7c-other-package-inits": Layout(_core("app", "app/views", "core"), 1, 1),
    "d8-other-package-told-by-another-import": Layout(
        {**_core(), "backend/app/main.py": "from app.views.page import page\n\nX = page()\n"}, 0, 1),
    "d9-siblings-told-by-another-import": Layout(
        {**_siblings(), "backend/repositories/all.py": "from repositories.repo import load\n\nX = load()\n"}, 0, 1),
    "d10-twin-top-is-the-forbidden-one-none": Layout(_top_twin(), 1, 0),
    "d11-twin-top-is-the-forbidden-one-inits": Layout(_top_twin(*ALL), 1, 0),
    # A directory of the project named as an installed package
    "e1-installed-name-flat-none": Layout(_redis("", REDIS), 0, 0),
    "e2-installed-name-flat-none-from": Layout(_redis("", REDIS_CLIENT), 0, 0),
    "e3-installed-name-flat-inits": Layout(_redis("", REDIS_CLIENT, *WITH_REDIS), 0, 0),
    "e4-installed-name-nested-none": Layout(_redis("backend/", REDIS_CLIENT), 0, 0),
    "e5-installed-name-nested-inits": Layout(_redis("backend/", REDIS_CLIENT, *WITH_REDIS), 0, 0),
    "e6-installed-name-flat-told": Layout({**_redis("", REDIS_CLIENT), "app/main.py": TOLD}, 0, 0),
    "e7-installed-name-nested-told": Layout({**_redis("backend/", REDIS_CLIENT), "backend/app/main.py": TOLD}, 0, 0),
    "e8-installed-name-told-by-relative": Layout(
        {**_redis("", REDIS_CLIENT), "app/views/other.py": "from ..redis.client import load\n\nY = load()\n"}, 1, 1),
    "e9-in-the-directory-itself": Layout(
        {**_redis("backend/", "X = 1\n"), "backend/app/redis/cache.py": REDIS_CLIENT}, 0, 0),
    "e10-inside-a-namesake-flat-none": Layout(_inside_redis(), 0, 0),
    "e11-inside-a-namesake-flat-app-init": Layout(_inside_redis("app"), 0, 0),
    "f1-forbidden-package-none": Layout(_forbidden_package(), 1, 1),
    "f2-forbidden-package-inits": Layout(_forbidden_package("requests", "requests/views"), 0, 0),
    "g1-mirror-none": Layout(_mirror(), 1, 1),
    "g2-mirror-inits": Layout(_mirror("app", "app/views", "app/repositories"), 1, 1),
    "h1-other-root-none": Layout(_other_root(), 0, 1),
    "h2-other-root-inits": Layout(
        _other_root("web/src/web", "web/src/web/views", "core/src/core", "core/src/core/repositories"), 0, 1),
    # Cycles of files, without layers
    "k1-cycle-nested-inits": Layout(_cycle("backend/", *CYCLE), 1, 1, "backend/app/two/b.py"),
    "k2-cycle-nested-none": Layout(_cycle("backend/"), 0, 1, "backend/app/two/b.py"),
    "k3-cycle-flat-none": Layout(_cycle(""), 1, 1, "app/two/b.py"),
    # The checker's projects
    "x1-backend-init-all": Layout({**_BACKEND_ALL, "backend/__init__.py": ""}, 0, 1),
    "x1b-backend-init-only": Layout({**_BACKEND, "backend/__init__.py": ""}, 0, 1),
    "x2-cycle-siblings-none": Layout(_sibling_cycle(), 0, 1, "backend/two/b.py"),
    "x2c-cycle-siblings-inits": Layout(_sibling_cycle("one", "two"), 1, 1, "backend/two/b.py"),
    "x3-namespace-over-two-roots": Layout(_two_roots(), 0, 1),
    "x3b-the-same-inits-below-acme": Layout(_two_roots("services/a/acme/web", "services/b/acme/store"), 0, 1),
    "x4-twin-not-written": Layout(_NEW_TWIN, 0, 1),
    "x4c-twin-written": Layout({**_NEW_TWIN, "backend/app/repositories/new.py": LOAD}, 0, 1),
    "x6-namesake-import-redis": Layout(_NAMESAKE, 0, 0),
    "x6b-namesake-from-redis-asyncio": Layout(
        {**_NAMESAKE, "app/redis/views/page.py": _uses("redis.asyncio", "Redis")}, 0, 0),
    "x7-cycle-twin": Layout(
        {"backend/app/one/a.py": _calls("app.two.b", "g", "f"), "backend/app/two/b.py": _calls("app.one.a", "f", "g"),
         "app/one/a.py": "def f():\n    return 1\n", "app/two/b.py": FIRST_TEXT, RULES: NO_LAYERS},
        0, 1, "backend/app/two/b.py"),
    "x9-wrappers-of-redis": Layout(_WRAPPERS, 0, 0, "app/redis/exceptions.py"),
    "x9i-the-same-app-init": Layout({**_WRAPPERS, **_inits("", "app", "app/redis")}, 0, 0, "app/redis/exceptions.py"),
    "x11-namesake-beside-inits": Layout(
        {"app/handlers/page.py": _uses("internal.repo"), "app/handlers/internal/repo.py": LOAD,
         "internal/repo.py": LOAD, **_inits("", "app", "app/handlers", "app/handlers/internal", "internal"),
         RULES: _layers(("handlers", "app/handlers/*.py", ["private"]), ("private", "app/handlers/internal/**", []))},
        0, 0),
    "y1-wrapper-package-inits": Layout({**_WRAPPER, "app/__init__.py": ""}, 0, 0, "app/redis/client.py"),
    "y1b-wrapper-package-app-none": Layout(_WRAPPER, 1, 0, "app/redis/client.py"),
    "y2-two-services-same-name": Layout({**_TWO_SERVICES, "services/a/app/config.py": LOAD}, 0, 0),
    "y3-two-services-not-written": Layout(_TWO_SERVICES, 0, 0),
    "y3c-the-same-inits": Layout({**_TWO_SERVICES, **_inits("services/", "a/app", "a/app/views", "b/app")}, 0, 0),
    "y5-celery-inits": Layout(
        {"proj/__init__.py": "",
         "proj/tasks.py": "from celery import shared_task\n\n\n@shared_task\ndef add():\n    return 1\n",
         "proj/celery.py":
             "from celery import Celery\nfrom proj.tasks import add\n\napp = Celery('proj')\nJOBS = [add]\n",
         RULES: NO_LAYERS}, 1, 0, "proj/tasks.py"),
    "y6-cycle-backend-init": Layout(
        {**_cycle("backend/", *CYCLE), "backend/__init__.py": ""}, 0, 1, "backend/app/two/b.py"),
    "y7-top-namesake-none": Layout(
        {"app/views/page.py": _uses("redis.client", "Redis"), "redis/client.py": LOAD,
         RULES: _views("app/views/**", "redis/**")}, 1, 0),
    "z1-wrapper-module": Layout(
        {"app/views/page.py": _uses("redis", "Redis"),
         "app/clients/redis.py": "import os\n\nURL = os.environ.get('U')\n",
         RULES: _views("app/views/**", "app/clients/**", "clients")}, 0, 0),
    "z1c-wrapper-module-cycle": Layout(
        {"app/core/settings.py": "from redis import Redis\n\nKIND = Redis\n",
         "app/clients/redis.py": "from app.core.settings import KIND\n\nX = KIND\n", RULES: NO_LAYERS},
        0, 0, "app/clients/redis.py", "X = 1\n"),
    "z2-masked-by-a-top-package": Layout({**_CORE_BELOW, "core/__init__.py": ""}, 0, 1),
    "z2b-masked-by-a-top-file": Layout({**_CORE_BELOW, "core/repo.py": LOAD}, 0, 1),
    "z3-stdlib-name": Layout(
        {"backend/views/page.py": _uses("platform.repo"), "backend/platform/repo.py": LOAD,
         **_inits("backend/", "views", "platform"), RULES: _views("backend/views/**", "backend/platform/**")}, 0, 1),
    "z4-tests-beside": Layout(
        {"backend/tests/app/test_page.py": _uses("app.repositories.repo"), "backend/app/repositories/repo.py": LOAD,
         RULES: _views("backend/tests/**", "backend/app/repositories/**")}, 0, 1),
    "z5-masked-package": Layout({**_CORE_ELSEWHERE, "core/__init__.py": ""}, 0, 1),
    "z5b-masked-file": Layout({**_CORE_ELSEWHERE, "core/repo.py": LOAD}, 0, 1),
    "z5c-control": Layout(_CORE_ELSEWHERE, 0, 1),
    "z6-other-tree-not-written": Layout(
        {**_CORE_ELSEWHERE, "apps/web/src/web/page.py": "from core.new import load\n\nX = load\n"}, 0, 1),
    # m1, m1i: the first name stands above the importing file, the module is written elsewhere alone
    "m1-written-elsewhere": Layout({**_MODULE_ELSEWHERE, "backend/app/views/page.py": PAGE}, 0, None),
    "m1i-written-elsewhere-import": Layout({**_MODULE_ELSEWHERE, "backend/app/views/page.py": AS_MODULE}, 0, None),
    # m2, m3: main follows the package at the top; a module of the imported name stands above the importing file
    "m2-package-at-the-top": Layout(
        {**_CONFIG_ABOVE, RULES: _views("backend/app/views/**", "app/**", "legacy")}, 1, 1),
    "m3-package-at-the-top-cycle": Layout(
        {**_CONFIG_ABOVE, "app/__init__.py": "from backend.app.views.page import page\n", RULES: NO_LAYERS},
        1, 1, "app/__init__.py", ""),
    # m4: the top itself holds an __init__.py, and two files fit
    "m4-top-init-two-files": Layout(
        {"__init__.py": "", "one/a.py": _calls("two.b", "g", "f"), "two/b.py": _calls("one.a", "f", "g"),
         "src/two/b.py": FIRST_TEXT, RULES: NO_LAYERS}, 0, None, "two/b.py"),
    # m5, m5f: the import names a directory without an __init__.py
    "m5-names-a-directory": Layout(_app("backend/", page=_uses("app", "repositories")), 0, 1),
    "m5f-names-a-directory-flat": Layout(_app("", page=_uses("app", "repositories")), 1, 1),
    # m6: scripts of one package that import each other by their bare names
    "m6-scripts-by-bare-names": Layout(
        {"tools/__init__.py": "", "tools/run.py": _calls("helper", "h", "r"), "tools/helper.py": _calls("run", "r", "h"),
         "backend/app/x.py": "X = 1\n", RULES: NO_LAYERS}, 1, 1, "tools/helper.py", "def h():\n    return 1\n"),
    # m8: a nearer package of the first name that lacks the module
    "m8-nearer-package-lacks-it": Layout({**_app("backend/"), "backend/app/views/app/__init__.py": ""}, 0, 1),
}


def absolute_imports(text: str) -> List[Tuple[str, Tuple[str, ...]]]:
    """The absolute imports of a Python text, each once, in its order: (the module as written, its readings, the preferred
    first: pkg.name and pkg for a name of `from pkg import name`, pkg alone for `import pkg` and a star import)"""
    found = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found += [(alias.name, (alias.name,)) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            found += [(node.module, (node.module,) if alias.name == "*" else (f"{node.module}.{alias.name}", node.module))
                      for alias in node.names]
    return list(dict.fromkeys(found))


def main_s_table() -> dict:
    """What main gives for LAYOUTS (tests/python_lookup_on_main.json, written by the product at the commit 2a3a383b4):
    {layout: {"imports": {importing file: {module as written: {reading: the project file, or None}}}, "edges": [[importing
    file, imported file]], "exit": the statuses of the two commands (LAYOUTS says which)}}"""
    return json.loads((Path(__file__).parent / "python_lookup_on_main.json").read_text(encoding="utf-8"))


# ---------- trees that no layout has ----------

SEED, TREES = 20261228, 2000
NAMES = ("a", "b", "app", "src", "pkg")


def _made_tree(source: random.Random) -> list:
    """Two to ten Python files, up to three directories deep, some of them an __init__.py"""
    files = set()
    for _ in range(source.randint(2, 10)):
        directory = [source.choice(NAMES) for _ in range(source.randint(0, 3))]
        files.add("/".join([*directory, source.choice(NAMES + ("__init__", "__init__")) + ".py"]))
    return sorted(files)


def made_imports():
    """(the files of a made tree, an importing file, a module): the importing files are every file of the tree, and one
    at the top and one in src/ besides; the modules, one to three names long, are half drawn from the tree's own paths"""
    source = random.Random(SEED)
    for _ in range(TREES):
        files = sorted({*_made_tree(source), "at_the_top.py", "src/in_src.py"})
        for importer in files:
            for _ in range(4):
                module = [source.choice(NAMES) for _ in range(source.randint(1, 3))]
                if source.random() < 0.5:
                    path = source.choice(files)[:-len(".py")].split("/")
                    path = path[:-1] if path[-1] == "__init__" else path
                    module = path[-source.randint(1, 3):] or module
                yield files, importer, ".".join(module)
