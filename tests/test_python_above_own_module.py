"""An import whose first name is the importing file's own (register row C07-5, step 3): app/redis.py says `from redis.asyncio
import Redis`. Were app/ the directory where Python starts, `redis` would be this very file, which holds no module below it;
so app/ is no start for this import, unless a directory app/redis/ that holds files of the project stands beside the file.
Every other reason for which the first name stands above stays, and so does main's own answer. Both sides: a true defect that
must not pass in silence, and a valid import of an installed library that must not be refused."""
import json
from typing import Dict, NamedTuple, Tuple

import pytest

from _python_layouts import LOAD, RULES, _layers, _uses
from cycle_commits import git, git_env, run  # noqa: F401  (git_env: the fixture)
from cycle_projects import write
from headrace import Headrace

pytestmark = pytest.mark.usefixtures("git_env")
COMMANDS = (("check", ".", "--plain"), ("pre-commit", "--staged", "--plain"))
CLIENT = _uses("redis.asyncio", "Redis")
NEW = _uses("app.repositories.new")
EDGE = _layers(("edge", "app/*.py", ["inner"]), ("inner", "app/*/**", []))
SHAPE = {"app/redis.py": CLIENT, "app/x.py": LOAD, RULES: EDGE}  # the shape: nothing but the importing file is named redis
BESIDE = "looks for app/redis/asyncio.py"
MAIN_S = "is forbidden (from redis.asyncio import Redis)"  # the end of a finding that is main's own: no tail


class Cell(NamedTuple):
    files: Dict[str, str]
    found: Tuple[Tuple[str, int, str], ...]  # every finding of a layer: (file, line, words of its message); none: it passes


def _rules(files: Dict[str, str], text: str) -> Dict[str, str]:
    return {**files, RULES: files[RULES] + text}


def _module(text: str, *found) -> Cell:
    return Cell({**SHAPE, "app/redis.py": text}, found)


_FIRST_FILE = {"backend/app/main.py": NEW, RULES: _layers(("views", "backend/app/main.py", ["repositories"]),
                                                       ("repositories", "backend/app/repositories/**", []))}
_NEW = "looks for backend/app/repositories/new.py"
_INIT = {"backend/app/__init__.py": NEW, RULES: _layers(("pkg", "backend/app/__init__.py", ["repositories"]),
                                                     ("repositories", "backend/app/repositories/**", []))}
_WRAPPER = {"app/redis/__init__.py": CLIENT, "app/redis/client.py": LOAD,
            RULES: _layers(("edge", "app/redis/__init__.py", ["inner"]), ("inner", "app/redis/**", []))}
_LOW = {"backend/app/redis.py": CLIENT, "backend/redis/cache.py": LOAD,
        RULES: _layers(("edge", "backend/app/*.py", ["low"]), ("low", "backend/redis/**", []))}
_LOW_AND_INNER = _layers(("edge", "backend/app/*.py", ["low", "inner"]), ("low", "backend/redis/**", []),
                         ("inner", "backend/app/*/**", []))
_ELSEWHERE = {"libs/redis/asyncio.py": LOAD}  # in no start
_AT_LOW = (("backend/app/redis.py", 1, "looks for backend/redis/asyncio.py"),)
_AT_REDIS = (("app/redis.py", 1, BESIDE),)

CELLS: Dict[str, Cell] = {
    # the first name stands by the directory that the importing file lies in: the module is only not written yet
    "the-first-file-of-a-package": Cell(_FIRST_FILE, (("backend/app/main.py", 1, _NEW),)),
    "a-second-file-beside-it": Cell({**_FIRST_FILE, "backend/app/other.py": LOAD}, (("backend/app/main.py", 1, _NEW),)),
    "the-init-of-the-package": Cell({**_INIT, "backend/app/repositories/old.py": LOAD}, (("backend/app/__init__.py", 1, _NEW),)),
    "the-init-alone": Cell(_INIT, (("backend/app/__init__.py", 1, _NEW),)),
    "an-init-that-wraps-a-library": Cell(_WRAPPER, (("app/redis/__init__.py", 1, BESIDE),)),
    # another file of the directory is judged by the module redis, which is not that file
    "two-files-of-one-directory": Cell({**SHAPE, "app/cache.py": CLIENT}, (("app/cache.py", 1, BESIDE),)),
    # the start is left out before the starts in which the name is a package or a module are chosen
    "a-directory-above-and-a-copy-elsewhere": Cell({**_LOW, **_ELSEWHERE}, _AT_LOW),
    "both-layers-forbidden": Cell({**_LOW, **_ELSEWHERE, RULES: _LOW_AND_INNER}, _AT_LOW),
    "a-directory-above": Cell(_LOW, _AT_LOW),
    # a directory of the name beside the file
    "a-directory-beside": Cell({**SHAPE, "app/redis/cache.py": LOAD}, _AT_REDIS),
    "a-package-beside": Cell({**SHAPE, "app/redis/__init__.py": ""}, _AT_REDIS),
    "a-directory-of-another-language-beside": Cell({**SHAPE, "app/redis/x.js": "var a = 1\n"}, _AT_REDIS),
    "a-directory-with-a-file-deeper-down": Cell({**SHAPE, "app/redis/sub/deep.py": LOAD}, _AT_REDIS),
    # what the rules file states goes before, in main's words
    "a-stated-root-decides": Cell(_rules(SHAPE, 'import_roots: ["app"]\n'), (("app/redis.py", 1, MAIN_S),)),
    "a-stated-root-decides-the-first-file": Cell(
        _rules(_FIRST_FILE, 'import_roots: ["backend"]\n'),
        (("backend/app/main.py", 1, "is forbidden (from app.repositories.new import load)"),)),
    "the-name-stated-alone": Cell(_rules(SHAPE, 'installed_names: ["redis"]\n'), ()),
    "the-top-stated-alone": Cell(_rules(SHAPE, 'import_roots: ["."]\n'), ()),
    "the-name-and-the-top-stated": Cell(_rules(SHAPE, 'installed_names: ["redis"]\nimport_roots: ["."]\n'), ()),
    # the shape, in every form of the import
    "from-import": Cell(SHAPE, ()),
    "import": _module("import redis.asyncio\n\nX = redis.asyncio\n"),
    "import-as": _module("import redis.asyncio as r\n\nX = r\n"),
    "import-star": _module("from redis.asyncio import *\n"),
    "in-try": _module("try:\n    from redis.asyncio import Redis\nexcept ImportError:\n    Redis = None\n"),
    "in-a-function": _module("def client():\n    from redis.asyncio import Redis\n    return Redis\n"),
    "type-checking": _module("from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from redis.asyncio import Redis\n"),
    "the-directory-as-a-name": _module("from redis import asyncio\n\nX = asyncio\n"),
    "the-first-name-alone": _module("import redis\n\nX = redis\n"),
    # each start by itself: another file of the name in a further directory above counts, one in no start does not
    "a-module-in-a-further-directory-above": Cell(
        {"app/views/redis.py": CLIENT, "app/redis.py": LOAD,
         RULES: _layers(("views", "app/views/**", ["low"]), ("low", "app/redis/**", []))},
        (("app/views/redis.py", 1, BESIDE),)),
    "a-module-in-no-start": Cell({**SHAPE, "lib/redis.py": LOAD}, ()),
    # main's own answer at the top and in src/, in main's words
    "at-the-top": Cell({"redis.py": CLIENT, RULES: _layers(("edge", "redis.py", ["inner"]), ("inner", "redis/**", []))},
                       (("redis.py", 1, MAIN_S),)),
    "in-src": Cell({"src/redis.py": CLIENT, RULES: _layers(("edge", "src/redis.py", ["inner"]), ("inner", "src/redis/**", []))},
                   (("src/redis.py", 1, MAIN_S),)),
    # a stub is another file than the module it describes
    "a-stub-beside": Cell({**SHAPE, "app/redis.pyi": "class Redis: ...\n"}, ()),
    "a-stub-that-imports": Cell(
        {**SHAPE, "app/redis.pyi": "from redis.asyncio import Redis as Redis\n",
         RULES: _layers(("edge", "app/redis.py*", ["inner"]), ("inner", "app/*/**", []))}, (("app/redis.pyi", 1, BESIDE),)),
    "a-relative-import-beside-it": Cell(
        {**SHAPE, "app/redis.py": CLIENT + _uses(".inner.new"), "app/inner/old.py": LOAD},
        (("app/redis.py", 4, "is forbidden (from .inner.new import load)"),)),
    # the first name is the directory's, and the path runs through the importing file
    "its-own-full-path": Cell(
        {"backend/app/redis.py": _uses("app.redis.asyncio", "Redis"), "backend/app/x.py": LOAD,
         RULES: _layers(("edge", "backend/app/*.py", ["inner"]), ("inner", "backend/app/*/**", []))},
        (("backend/app/redis.py", 1, "looks for backend/app/redis/asyncio.py"),)),
    "nothing-forbidden": Cell({**SHAPE, RULES: EDGE.replace("[inner]", "[]")}, ()),
}


def _staged(root, files: Dict[str, str]):
    repo = write(root, files)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    return repo


@pytest.mark.parametrize("name", CELLS)
def test_the_status_and_every_finding(name, tmp_path, monkeypatch, capsys):
    cell = CELLS[name]
    repo = _staged(tmp_path / "project", cell.files)
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in COMMANDS] == [int(bool(cell.found))] * 2
    guard = Headrace(str(repo))
    found = [(path, violation.line, violation.message) for path in sorted(cell.files) if path != RULES
             for violation in guard.check_file(path).violations if violation.type == "dependency"]
    assert [each[:2] for each in found] == [each[:2] for each in cell.found]
    for (_, _, message), (_, _, words) in zip(found, cell.found):
        assert message.endswith(words) if words.startswith("is forbidden") else words in message


def test_the_way_out_of_a_package_that_wraps_a_library(tmp_path, monkeypatch, capsys):
    """app/redis/__init__.py cannot be told from the file of a package that imports a module of its own; stating the name and
    the root, as the message says, leads to a pass"""
    cell = CELLS["an-init-that-wraps-a-library"]
    repo = _staged(tmp_path / "project", _rules(cell.files, 'installed_names: ["redis"]\nimport_roots: ["."]\n'))
    assert [run(monkeypatch, capsys, repo, *command)[0] for command in COMMANDS] == [0, 0]


@pytest.mark.parametrize("beside, target, forbidden", [
    ({}, "redis.asyncio.Redis", False), ({}, "redis.asyncio", False),
    ({"app/redis/cache.py": LOAD}, "redis.asyncio.Redis", True),
    # read as `from redis import asyncio`, which main follows to app/redis.py itself (the cell the-directory-as-a-name)
    ({"app/redis/cache.py": LOAD}, "redis.asyncio", False),
], ids=["the-module-alone", "the-module-alone-two-parts", "a-directory-beside", "a-directory-beside-two-parts"])
def test_check_dependency_answers_likewise(beside, target, forbidden, tmp_path):
    from conformance.entry_calls import tool
    root = write(tmp_path / "project", {**SHAPE, **beside})
    assert tool(root, "check_dependency", {"source": "app/redis.py", "target": target})["is_forbidden"] is forbidden


@pytest.mark.parametrize("tool", ["check_new_code", "pre_flight_check", "safe_write"])
@pytest.mark.parametrize("beside, passed", [({}, True), ({"app/redis/cache.py": LOAD}, False)],
                         ids=["the-module-alone", "a-directory-beside"])
def test_the_roads_of_one_file_answer_likewise(tool, beside, passed, tmp_path):
    """The file stands on the disk already, as in the check of the project"""
    from old_side_unread import offer, passes
    root = write(tmp_path / "project", {**SHAPE, **beside, "app/redis.py": LOAD})
    found = offer(root, tool, "app/redis.py", CLIENT)
    assert passes(tool, found) is passed and (BESIDE in json.dumps(found)) is not passed
