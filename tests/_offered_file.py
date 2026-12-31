"""Files that are offered to a check before they are written (register row N-556), as data: a small project, the path and the
text offered, the rules, and whether the text is let through. The names with "on-the-disk" offer another text for a file that stands. The answer is one: that of the tools that are offered the file, and
that of `check .` and `pre-commit --staged` once the same file is written."""
from typing import Dict, NamedTuple

from _python_layouts import LOAD, _layers, _uses

TOOL = {"tool.py": LOAD}
REDIS = _uses("redis.asyncio", "Redis")


class Offer(NamedTuple):
    files: Dict[str, str]
    path: str
    text: str
    rules: str
    words: str = ""  # words of the finding that refuses it; "" where it is let through


def _rules(views: str, low: str, extra: str = "") -> str:
    return _layers(("views", views, ["low"]), ("low", low, []), extra=extra)


def _shown(module: str, name: str = "load") -> str:
    return f"from {module} import {name}"


def _python(base: str) -> Dict[str, Offer]:
    """The offers of a package app/ that stands below base ("" for the project's top)"""
    rules = _layers(("views", f"{base}app/api/**", ["low"]), ("mid", f"{base}app/services/**", []),
                    ("low", f"{base}app/repositories/**", []))
    written = {**TOOL, f"{base}app/repositories/orders.py": LOAD}
    other = {f"{base}app/api/other.py": LOAD}
    page, deep = f"{base}app/api/page.py", f"{base}app/api/v1/users/page.py"
    plain = _rules(f"{base}app/api/", f"{base}app/repositories/")
    init, own = f"{base}app/__init__.py", _rules(f"{base}app/__init__.py", f"{base}app/repositories/**")
    new, orders = _uses("app.repositories.new"), _uses("app.repositories.orders")
    says_new, says_orders = _shown("app.repositories.new"), _shown("app.repositories.orders")
    return {
        # nothing of the import's first name stands but the file that is offered
        "one-file": Offer(TOOL, f"{base}app/main.py", new, _rules(f"{base}app/main.py", f"{base}app/repositories/**"), says_new),
        "first": Offer(TOOL, page, new, rules, says_new),
        "first-deep": Offer(TOOL, deep, new, rules, says_new),
        "first-plain-pattern": Offer(TOOL, page, new, plain, says_new),
        "first-any-depth-pattern": Offer(TOOL, page, new, _rules("**/api/**", "**/repositories/**"), says_new),
        "first-import": Offer(TOOL, page, "import app.repositories.new\n\nX = app.repositories.new\n", rules,
                              "import app.repositories.new"),
        "first-init": Offer(TOOL, init, new, own, says_new),
        # a second file of the first name, or the target or its directory, stands
        "target-written": Offer(written, page, orders, rules, says_orders),
        "target-directory-stands": Offer(written, page, new, rules, says_new),
        "second-target-written": Offer({**written, **other}, page, orders, rules, says_orders),
        "second": Offer({**TOOL, **other}, page, new, rules, says_new),
        "deep-target-written": Offer(written, deep, orders, rules, says_orders),
        "plain-pattern-target-written": Offer(written, page, orders, plain, says_orders),
        "init-target-written": Offer(written, init, orders, own, says_orders),
        "relative-target-written": Offer(written, page, _uses("..repositories.orders"), rules, _shown("..repositories.orders")),
        "relative-first": Offer(TOOL, page, _uses("..repositories.new"), rules, _shown("..repositories.new")),
        # valid imports of the same new files
        "allowed-written": Offer({**TOOL, f"{base}app/services/s.py": LOAD}, page, _uses("app.services.s"), rules),
        "allowed-first": Offer(TOOL, page, _uses("app.services.next"), rules),
        "own-layer-written-next": Offer(TOOL, page, _uses("app.api.schemas"), rules),
        "in-no-layer-written-next": Offer(TOOL, page, _uses("app.helpers"), rules),
        "installed-and-standard-library": Offer(TOOL, page, "import json\n\nimport requests\n\nX = (json, requests)\n", rules),
        "a-module-named-as-its-library": Offer(TOOL, f"{base}app/redis.py", REDIS, _rules(f"{base}app/**", "**/redis/**")),
        "offered-in-no-layer": Offer(TOOL, f"{base}app/run.py", new, rules),
        "a-test-directory-named-as-a-library": Offer({**TOOL, f"{base}app/redis_store.py": LOAD},
                                                     f"{base}tests/redis/test_client.py", REDIS,
                                                     _rules(f"{base}tests/**", f"{base}app/redis/**")),
        "a-library-that-begins-alike": Offer(TOOL, page, _uses("app_client.repositories.new"), rules),
        "relative-allowed": Offer(TOOL, page, _uses("..services.next"), rules),
    }


_ONE = _rules("app/main.py", "app/repositories/**")
_BELOW = {**TOOL, "backend/app/repositories/orders.py": LOAD}
_BACKEND = {**TOOL, "backend/tool.py": LOAD}
_OWN_NAME = "forbidden_packages: [app]\n"

_INIT, _STANDS = "app/__init__.py", {**TOOL, "app/__init__.py": ""}
_OWN_PACKAGE = _rules(_INIT, "app/**")
_DEFINES, _ANY_NAME = LOAD + "\n\nfrom app import load\n", "def __getattr__(name):\n    return 1\n\n\nfrom app import thing\n"
_STATED = _rules(f"backend/{_INIT}", "backend/app/**", 'import_roots: ["backend"]\n')
_WITH_CORE = _layers(("views", _INIT, ["low"]), ("ok", "app/core.py", []), ("low", "app/**", []))
# The module and the __init__.py that takes its names import each other. That is a true cycle, for which the tools refuse the file
# also where the layers allow the import; the check of cycles is off here, so that the answer is that of the layers
_OF_CORE = _layers(("views", "app/core.py", ["low"]), ("ok", _INIT, []), ("low", "app/**", []),
                   extra="dependency_cycles:\n  enabled: false\n")
_NO_REQUESTS = "forbidden_packages: [requests]\n"
_REQUESTS = "import requests\n\nX = requests\n"


# The text that is offered says which names the file gives: the __init__.py of a package that imports from that package, and a
# module whose names the __init__.py takes with a star. Each forbidden the package's own modules
TEXTS: Dict[str, Offer] = {
    "init-defines": Offer(TOOL, _INIT, _DEFINES, _OWN_PACKAGE),
    "init-defines-relative": Offer(TOOL, _INIT, LOAD + "\n\nfrom . import load\n", _OWN_PACKAGE),
    "init-its-version": Offer(TOOL, _INIT, '__version__ = "1"\n\nfrom app import __version__ as v\n', _OWN_PACKAGE),
    "init-gives-any-name": Offer(TOOL, _INIT, _ANY_NAME, _OWN_PACKAGE),
    "init-binds-its-import": Offer(TOOL, _INIT, "from app import models\n\nmodels = models\n", _OWN_PACKAGE),
    "init-a-star-of-a-library": Offer(TOOL, _INIT, "from requests import *\nfrom app import thing\n", _OWN_PACKAGE),
    "init-a-star-of-its-module": Offer({**TOOL, "app/core.py": "thing = 1\n"}, _INIT,
                                       "from .core import *\nfrom app import thing\n", _WITH_CORE),
    "init-of-an-unwritten-module": Offer(TOOL, _INIT, "from app import models\n\nX = models\n", _rules(_INIT, "app/models*"),
                                         _shown("app", "models")),
    "init-defines-another-name": Offer(TOOL, _INIT, LOAD + "\n\nfrom app import models\n", _OWN_PACKAGE, _shown("app", "models")),
    "init-defines-and-imports-a-module": Offer(TOOL, _INIT, LOAD + "\n\nfrom app.models import other\n", _OWN_PACKAGE,
                                               _shown("app.models", "other")),
    # the file stands with another text: the text that is offered decides, on both sides
    "init-on-the-disk-defines": Offer(_STANDS, _INIT, _DEFINES, _OWN_PACKAGE),
    "init-on-the-disk-defines-relative": Offer(_STANDS, _INIT, LOAD + "\n\nfrom . import load\n", _OWN_PACKAGE),
    "init-on-the-disk-gives-any-name": Offer(_STANDS, _INIT, _ANY_NAME, _OWN_PACKAGE),
    "init-on-the-disk-defined-it": Offer({**TOOL, _INIT: LOAD}, _INIT, "from app import load\n", _OWN_PACKAGE, _shown("app")),
    "init-on-the-disk-gave-any-name": Offer({**TOOL, _INIT: _ANY_NAME}, _INIT, "from app import thing\n", _OWN_PACKAGE,
                                            _shown("app", "thing")),
    "init-on-the-disk-was-no-python": Offer({**TOOL, _INIT: "def load(:\n"}, _INIT, "from app import load\n", _OWN_PACKAGE,
                                            _shown("app")),
    "init-on-the-disk-took-the-names-of-a-library": Offer(
        {**TOOL, _INIT: "from requests import *\n"}, _INIT, "from app import load\n", _OWN_PACKAGE, _shown("app")),
    # and where the rules file states the start: the names are asked for with the statement and without it
    "init-below-a-stated-root": Offer({**TOOL, "backend/tool.py": LOAD}, f"backend/{_INIT}", _DEFINES, _STATED),
    "init-below-a-stated-root-does-not": Offer({**TOOL, "backend/tool.py": LOAD}, f"backend/{_INIT}", "from app import load\n",
                                               _STATED, _shown("app")),
    "star-on-the-disk-defines": Offer({**TOOL, _INIT: "from .core import *\n", "app/core.py": ""}, "app/core.py", _DEFINES, _OF_CORE),
    "star-on-the-disk-defined-it": Offer({**TOOL, _INIT: "from .core import *\n", "app/core.py": LOAD}, "app/core.py",
                                         "from app import load\n", _OF_CORE, _shown("app")),
    "star-first": Offer({**TOOL, _INIT: "from .core import *\n"}, "app/core.py", _DEFINES, _OF_CORE),
    "star-first-of-an-unwritten-module": Offer({**TOOL, _INIT: "from .core import *\n"}, "app/core.py",
                                               LOAD + "\n\nfrom app import models\n", _OF_CORE, _shown("app", "models")),
}

PYTHON: Dict[str, Offer] = {
    **TEXTS,
    # forbidden_packages names a library, and the offered file bears its name: the import may load that file
    "forbidden-library-in-a-package": Offer(TOOL, "app/requests.py", _REQUESTS, _rules("app/**", "zzz/**", _NO_REQUESTS)),
    "forbidden-library-at-the-top": Offer(TOOL, "requests.py", _REQUESTS, _rules("requests.py", "zzz/**", _NO_REQUESTS)),
    "forbidden-library-as-a-directory": Offer(TOOL, "requests/client.py", _REQUESTS,
                                              _rules("requests/**", "zzz/**", _NO_REQUESTS)),
    **{f"flat-{name}": offer for name, offer in _python("").items()},
    **{f"below-{name}": offer for name, offer in _python("backend/").items()},
    "src-first": Offer(TOOL, "src/shop/api/page.py", _uses("shop.repositories.new"),
                       _rules("src/shop/api/**", "src/shop/repositories/**"), _shown("shop.repositories.new")),
    "first-directory-as-a-name": Offer(TOOL, "app/api/v1/users/page.py", _uses("app", "repositories"),
                                       _rules("app/api/**", "**/repositories/**"), _shown("app", "repositories")),
    "a-stated-root-first": Offer(_BACKEND, "backend/app/main.py", _uses("app.repositories.new"),
                                 _rules("backend/app/main.py", "backend/app/repositories/**", 'import_roots: ["backend"]\n'),
                                 _shown("app.repositories.new")),
    "no-source-file": Offer({"README.md": "x\n"}, "app/main.py", _uses("app.repositories.new"), _ONE,
                            _shown("app.repositories.new")),
    "no-source-file-allowed": Offer({"README.md": "x\n"}, "app/main.py", _uses("app.services.new"), _ONE),
    "on-the-disk-with-another-text": Offer({**TOOL, "app/main.py": LOAD}, "app/main.py", _uses("app.repositories.new"), _ONE,
                                           _shown("app.repositories.new")),
    # the offered file is a second match of the import: src/utils.py beside utils.py
    "a-second-match": Offer({"utils.py": LOAD}, "src/utils.py", _uses("utils"), _rules("src/**", "utils.py"), _shown("utils")),
    "a-second-app": Offer({**TOOL, "app/repositories/orders.py": LOAD}, "src/app/api/page.py", _uses("app.repositories.orders"),
                          _rules("src/app/api/**", "app/repositories/**"), _shown("app.repositories.orders")),
    "a-name-that-stands-elsewhere": Offer({**TOOL, "libs/orders/repo.py": LOAD}, "services/orders.py", _uses("orders.repo"),
                                          _rules("services/**", "**/orders/**")),
    "names-in-a-string-and-a-comment": Offer(
        TOOL, "app/main.py", '# from app.repositories.new import load\nX = "from app.repositories.new import load"\n', _ONE),
    # an __init__.py that arrives above the package: backend/ is no start any longer (CONFIG.md)
    "an-init-above-target-written": Offer(_BELOW, "backend/__init__.py", _uses("app.repositories.orders"),
                                          _rules("backend/__init__.py", "backend/app/repositories/**"),
                                          _shown("app.repositories.orders")),
    "an-init-above": Offer(_BELOW, "backend/__init__.py", _uses("app.repositories.new"),
                           _rules("backend/__init__.py", "backend/app/repositories/**")),
    "an-init-by-its-full-name": Offer(_BELOW, "backend/app/__init__.py", _uses("backend.app.repositories.new"),
                                      _rules("backend/app/__init__.py", "backend/app/repositories/**"),
                                      _shown("backend.app.repositories.new")),
    # forbidden_packages names the project's own first name: no external package, at the top
    "own-name-forbidden": Offer(TOOL, "app/main.py", _uses("app.helpers"),
                                _rules("app/main.py", "app/repositories/**", _OWN_NAME)),
    "own-name-forbidden-below": Offer(TOOL, "backend/app/main.py", _uses("app.helpers"),
                                      _rules("backend/app/main.py", "backend/app/repositories/**", _OWN_NAME), "'app'"),
    # a file named as the library it wraps, where the rules forbid the directory of that name
    "a-wrapper-at-the-top": Offer(TOOL, "redis.py", REDIS, _rules("redis.py", "redis/**"), _shown("redis.asyncio", "Redis")),
    "a-wrapper-in-src": Offer(TOOL, "src/redis.py", REDIS, _rules("src/redis.py", "src/redis/**"),
                              _shown("redis.asyncio", "Redis")),
    "a-wrapping-package": Offer(TOOL, "app/redis/__init__.py", REDIS, _rules("app/redis/__init__.py", "app/redis/**"),
                                _shown("redis.asyncio", "Redis")),
    "a-wrapping-package-below": Offer(TOOL, "backend/app/redis/__init__.py", REDIS,
                                      _rules("backend/app/redis/__init__.py", "backend/app/redis/**"),
                                      _shown("redis.asyncio", "Redis")),
    # and the way out of the two packages, as the message says
    "a-wrapping-package-stated": Offer(
        TOOL, "app/redis/__init__.py", REDIS,
        _rules("app/redis/__init__.py", "app/redis/**", 'installed_names: ["redis"]\nimport_roots: ["."]\n')),
    "a-wrapping-package-below-stated": Offer(
        _BACKEND, "backend/app/redis/__init__.py", REDIS,
        _rules("backend/app/redis/__init__.py", "backend/app/redis/**",
               'installed_names: ["redis"]\nimport_roots: ["backend"]\n')),
}


def _config(options: str) -> str:
    return '{"compilerOptions": {%s}}\n' % options


def _script(module: str) -> str:
    return f'import {{ load }} from "{module}";\n\nexport const x = load;\n'


_ONE_SCRIPT = "export const load = 1;\n"
_VIEWS = _rules("src/views/**", "src/repositories/**")
_SRC, _APP = {"tsconfig.json": "{}\n", "src/tool.ts": _ONE_SCRIPT}, {"tsconfig.json": "{}\n", "tool.ts": _ONE_SCRIPT}
_APP_RULES, _SRC_RULES = _rules("app/api/**", "app/repositories/**"), _rules("src/app/api/**", "src/app/repositories/**")
_WEB = {"tsconfig.json": _config('"baseUrl": "web"'), "web/tool.ts": _ONE_SCRIPT}
_WEB_RULES = _rules("web/app/api/**", "web/app/repositories/**")
_NEW_SCRIPT = "app/repositories/new"

SCRIPTS: Dict[str, Offer] = {
    "relative-target-written": Offer({**_SRC, "src/repositories/orders.ts": _ONE_SCRIPT}, "src/views/page.ts",
                                     _script("../repositories/orders"), _VIEWS, "../repositories/orders"),
    "relative": Offer(_SRC, "src/views/page.ts", _script("../repositories/new"), _VIEWS, "../repositories/new"),
    "a-library": Offer(_SRC, "src/views/page.ts", _script("react"), _VIEWS),
    "relative-allowed": Offer(_SRC, "src/views/page.ts", _script("../services/next"), _VIEWS),
    "bare-first": Offer(_APP, "app/api/page.ts", _script(_NEW_SCRIPT), _APP_RULES, _NEW_SCRIPT),
    "bare-second": Offer({**_APP, "app/api/other.ts": _ONE_SCRIPT}, "app/api/page.ts", _script(_NEW_SCRIPT), _APP_RULES,
                         _NEW_SCRIPT),
    "bare-first-below-src": Offer({**_APP, "src/tool.ts": _ONE_SCRIPT}, "src/app/api/page.ts", _script(_NEW_SCRIPT), _SRC_RULES,
                                  _NEW_SCRIPT),
    "base-url-src-first": Offer({"tsconfig.json": _config('"baseUrl": "src"'), "src/tool.ts": _ONE_SCRIPT},
                                "src/app/api/page.ts", _script(_NEW_SCRIPT), _SRC_RULES, _NEW_SCRIPT),
    "base-url-web-first": Offer(_WEB, "web/app/api/page.ts", _script(_NEW_SCRIPT), _WEB_RULES, _NEW_SCRIPT),
    "alias-first": Offer({"tsconfig.json": _config('"paths": {"@/*": ["./src/*"]}'), "src/tool.ts": _ONE_SCRIPT},
                         "src/app/api/page.ts", _script("@/app/repositories/new"), _SRC_RULES, "@/app/repositories/new"),
    "bare-allowed": Offer(_APP, "app/api/page.ts", _script("app/services/new"), _APP_RULES),
    "bare-library-that-begins-alike": Offer(_APP, "app/api/page.ts", _script("app-lib/repositories/new"), _APP_RULES),
    "base-url-web-library": Offer(_WEB, "web/app/api/page.ts", _script("react"), _WEB_RULES),
}


def _others() -> Dict[str, Offer]:
    """The first file of a directory in each language whose imports an index of its own answers: a forbidden import whose target
    is written, and one of a library"""
    java, kotlin = "src/main/java/com/x", "src/main/kotlin/com/x"
    manifest = ('// swift-tools-version:5.5\nimport PackageDescription\nlet package = Package(name: "Shop", targets: '
                '[.target(name: "Repositories"), .target(name: "Api", dependencies: ["Repositories"])])\n')
    go = {"go.mod": "module example.com/shop\n\ngo 1.21\n", "main.go": "package main\n\nfunc main() {}\n"}
    go_file, stored = 'package api\n\nimport "{0}"\n\nvar X = {1}.Load\n', "example.com/shop/app/repositories"
    # language -> (files, path, a forbidden import, a library's import, the two patterns, the words of the finding)
    table = {
        "go": ({**go, "app/repositories/r.go": "package repositories\n\nfunc Load() int { return 1 }\n"}, "app/api/page.go",
               go_file.format(stored, "repositories"), go_file.format("github.com/x/repositories", "repositories"),
               "app/api/**", "app/repositories/**", stored),
        "rust": ({"Cargo.toml": '[package]\nname = "shop"\nversion = "0.1.0"\nedition = "2021"\n',
                  "src/lib.rs": "pub mod api;\npub mod repositories;\n",
                  "src/repositories/mod.rs": "pub fn load() -> i32 { 1 }\n"}, "src/api/mod.rs",
                 "use crate::repositories::load;\n\npub fn x() -> i32 { load() }\n",
                 "use serde::Serialize;\n\npub fn x() -> i32 { 1 }\n", "src/api/**", "src/repositories/**", "repositories"),
        "java": ({"pom.xml": "<project/>\n",
                  f"{java}/repositories/Orders.java": "package com.x.repositories;\n\npublic class Orders {}\n"},
                 f"{java}/api/Page.java",
                 "package com.x.api;\n\nimport com.x.repositories.Orders;\n\npublic class Page { Orders o; }\n",
                 "package com.x.api;\n\nimport org.lib.Orders;\n\npublic class Page { Orders o; }\n",
                 f"{java}/api/**", f"{java}/repositories/**", "com.x.repositories.Orders"),
        "kotlin": ({"build.gradle.kts": "",
                    f"{kotlin}/repositories/Orders.kt": "package com.x.repositories\n\nclass Orders\n"},
                   f"{kotlin}/api/Page.kt",
                   "package com.x.api\n\nimport com.x.repositories.Orders\n\nclass Page(val o: Orders)\n",
                   "package com.x.api\n\nimport org.lib.Orders\n\nclass Page(val o: Orders)\n",
                   f"{kotlin}/api/**", f"{kotlin}/repositories/**", "com.x.repositories.Orders"),
        "php": ({"composer.json": '{"autoload": {"psr-4": {"App\\\\": "app/"}}}\n',
                 "app/Repositories/Orders.php": "<?php\nnamespace App\\Repositories;\n\nclass Orders {}\n"}, "app/Api/Page.php",
                "<?php\nnamespace App\\Api;\n\nuse App\\Repositories\\Orders;\n\nclass Page { public Orders $o; }\n",
                "<?php\nnamespace App\\Api;\n\nuse Vendor\\Orders;\n\nclass Page { public Orders $o; }\n",
                "app/Api/**", "app/Repositories/**", "Orders"),
        "csharp": ({"Shop.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n',
                    "Repositories/Orders.cs": "namespace Shop.Repositories;\n\npublic class Orders {}\n"}, "Api/Page.cs",
                   "using Shop.Repositories;\n\nnamespace Shop.Api;\n\npublic class Page { Orders o; }\n",
                   "using Vendor.Lib;\n\nnamespace Shop.Api;\n\npublic class Page { Thing o; }\n",
                   "Api/**", "Repositories/**", "Shop.Repositories"),
        "cpp": ({"main.cpp": "int main() { return 0; }\n", "repositories/orders.h": "#pragma once\nint load();\n"},
                "api/page.cpp", '#include "../repositories/orders.h"\n\nint x() { return load(); }\n',
                "#include <vector>\n\nint x() { return 1; }\n", "api/**", "repositories/**", "orders.h"),
        "swift": ({"Package.swift": manifest, "Sources/Repositories/Orders.swift": "public struct Orders {}\n"},
                  "Sources/Api/Page.swift", "import Repositories\n\nstruct Page { let o: Orders }\n",
                  "import Foundation\n\nstruct Page { let o: Int }\n", "Sources/Api/**", "Sources/Repositories/**",
                  "Repositories"),
        "r": ({"run.R": "x <- 1\n", "repositories/orders.R": "load_it <- function() 1\n"}, "api/page.R",
              'source("repositories/orders.R")\n\nx <- load_it()\n', "library(dplyr)\n\nx <- 1\n", "api/**", "repositories/**",
              "orders.R"),
    }
    found = {}
    for language, (files, path, forbidden, library, views, low, words) in table.items():
        found[f"{language}-target-written"] = Offer(files, path, forbidden, _rules(views, low), words)
        found[f"{language}-library"] = Offer(files, path, library, _rules(views, low))
    found["go-first"] = Offer(go, "app/api/page.go", table["go"][2], _rules("app/api/**", "app/repositories/**"), stored)
    allowed = go_file.format("example.com/shop/app/services", "services")
    found["go-allowed"] = Offer(go, "app/api/page.go", allowed, _rules("app/api/**", "app/repositories/**"))
    return found


OFFERS: Dict[str, Offer] = {**{f"python-{name}": offer for name, offer in PYTHON.items()},
                            **{f"typescript-{name}": offer for name, offer in SCRIPTS.items()}, **_others()}
