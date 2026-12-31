"""Which imports an unread old Python file may have had (ledger row N-439): those of the files whose module name stands in
its old text as a word (for an __init__.py the name of its directory; the name the file had on the old side), and always
those of the __init__.py of its own directory and of the directories above it, of a file whose name is not ASCII, and of
every file where the old text could not be had whole. At a commit; before a write in test_old_side_unread_write.py."""
import pytest

from cycle_commits import git, git_env  # noqa: F401  (git_env: a fixture)
from old_side_unread import (BASE, STAGED, cycles, fn, is_new, judged, no_word, project, refused, since, words)

pytestmark = pytest.mark.usefixtures("git_env")
both = pytest.mark.parametrize("road", (STAGED, BASE))
B = fn("two", "a")
CAFE = "caf\u00e9"
WIDE = "\uff42"  # a full-width letter b, which Python reads as b
CAP = 400
MANY = "# a line of a long comment\n" * 30


def _value(statement, broken=False):
    return f"{statement}\n\n\ndef one({':' if broken else '):'}\n    return value\n"


# name -> (the old side, the change, the unread file, the files that may have depended on each other)
UNDETERMINED = {
    "the target is renamed in the same commit": (
        {"a.py": fn("one", "b_old", broken=True), "b_old.py": B}, {"b_old.py": None, "b.py": B, "a.py": fn("one", "b")},
        "a.py", ("a.py", "b.py")),
    "a name that is not ASCII, saved in another encoding": (
        {"a.py": fn("one", CAFE).encode("latin-1"), f"{CAFE}.py": B}, {"a.py": fn("one", CAFE)}, "a.py", ("a.py",)),
    "and with that name nowhere in the old text": (
        {"a.py": fn("one", broken=True), f"{CAFE}.py": B}, {"a.py": fn("one", CAFE)}, "a.py", ("a.py",)),
    "a package, by the name of its directory": (
        {"a.py": fn("one", "pkg", broken=True), "pkg/__init__.py": B}, {"a.py": fn("one", "pkg")},
        "a.py", ("a.py", "pkg/__init__.py")),
    "the package of the file itself": (
        {"pkg/__init__.py": "from . import m\n\nvalue = 1\n", "pkg/m.py": _value("from . import value", broken=True)},
        {"pkg/m.py": _value("from . import value")}, "pkg/m.py", ("pkg/__init__.py", "pkg/m.py")),
    "and with no import in the old text": (
        {"pkg/__init__.py": "from . import m\n\nvalue = 1\n", "pkg/m.py": fn("one", broken=True)},
        {"pkg/m.py": _value("from . import value")}, "pkg/m.py", ("pkg/__init__.py", "pkg/m.py")),
    "a package above it": (
        {"pkg/__init__.py": "from .sub import m\n\nvalue = 1\n", "pkg/sub/__init__.py": "",
         "pkg/sub/m.py": _value("from .. import value", broken=True)},
        {"pkg/sub/m.py": _value("from .. import value")}, "pkg/sub/m.py", ("pkg/__init__.py", "pkg/sub/m.py")),
    "and above it with no import in the old text": (
        {"pkg/__init__.py": "from .sub import m\n\nvalue = 1\n", "pkg/sub/__init__.py": "",
         "pkg/sub/m.py": fn("one", broken=True)},
        {"pkg/sub/m.py": _value("from .. import value")}, "pkg/sub/m.py", ("pkg/__init__.py", "pkg/sub/m.py")),
    "a name in full-width letters": (
        {"a.py": f"import {WIDE}\n\n\ndef one(:\n    return 1\n", "b.py": B}, {"a.py": fn("one", "b")},
        "a.py", ("a.py", "b.py")),
    "a text with NULs": (
        {"a.py": fn("one", "b").encode("utf-16-le"), "b.py": B}, {"a.py": fn("one", "b")}, "a.py", ("a.py", "b.py")),
    "a name that stands in the text by the declared encoding alone": (
        {"a.py": f"# coding: cp932\nimport {WIDE}\n\n\ndef one(:\n    return 1\n".encode("cp932"), "b.py": B},
        {"a.py": fn("one", "b")}, "a.py", ("a.py", "b.py")),
    "a name in full-width letters that do not decode, with no encoding declared": (
        {"a.py": f"import {WIDE}\n\n\ndef one():\n    return 1\n".encode("cp932"), "b.py": B}, {"a.py": fn("one", "b")},
        "a.py", ("a.py", "b.py")),
    "a name that stands in the text read as UTF-8 alone": (
        {"a.py": f"# coding: latin-1\nimport {WIDE}\n\n\ndef one(:\n    return 1\n", "b.py": B},
        {"a.py": fn("one", "b")}, "a.py", ("a.py", "b.py")),
}


@both
@pytest.mark.parametrize("case", UNDETERMINED)
def test_an_import_that_the_old_file_may_have_had(tmp_path, monkeypatch, capsys, case, road):
    head, change, unread, files = UNDETERMINED[case]
    refused(judged(monkeypatch, capsys, project(tmp_path, head, change=change), road), unread, *files)


# the same old sides with the old file whole: that the cycle is old, and has no word
WHOLE = {
    "the target is renamed in the same commit": {"a.py": fn("one", "b_old")},
    "a name that is not ASCII, saved in another encoding": {"a.py": fn("one", CAFE)},
    "a package, by the name of its directory": {"a.py": fn("one", "pkg")},
    "the package of the file itself": {"pkg/m.py": _value("from . import value")},
    "a package above it": {"pkg/sub/m.py": _value("from .. import value")},
    "a name in full-width letters": {"a.py": f"import {WIDE}\n\n\ndef one():\n    return 1\n"},
    "a name that stands in the text by the declared encoding alone": {
        "a.py": f"# coding: cp932\nimport {WIDE}\n\n\ndef one():\n    return 1\n".encode("cp932")},
    "a name that stands in the text read as UTF-8 alone": {
        "a.py": f"# coding: latin-1\nimport {WIDE}\n\n\ndef one():\n    return 1\n"},
}


@pytest.mark.parametrize("case", WHOLE)
def test_with_the_old_file_whole_the_cycle_is_old(tmp_path, monkeypatch, capsys, case):
    head, change, *_ = UNDETERMINED[case]
    change = {rel: content + "# a comment\n" if content and rel in WHOLE[case] else content
              for rel, content in change.items()}
    code, out = judged(monkeypatch, capsys, project(tmp_path, {**head, **WHOLE[case]}, change=change), STAGED)
    assert no_word(out) and code == 0, out


@both
def test_a_file_over_the_cap_may_have_imported_any(tmp_path, monkeypatch, capsys, road):
    """Its old content is never fetched, so no name is known to be absent (here none is there)"""
    from headrace import repository_files
    monkeypatch.setitem(repository_files.FILE_KINDS, "source", repository_files.FILE_KINDS["source"]._replace(cap=CAP))
    old = fn("one", more=MANY)
    assert len(old) > CAP and "b" not in words(old)
    repo = project(tmp_path, {"a.py": old, "b.py": B}, change={"a.py": fn("one", "b")})
    refused(judged(monkeypatch, capsys, repo, road), "a.py", "a.py", "b.py")


# ---------- the pins beside them: the old text does not hold the target's name ----------

ABSENT = {
    "the target is renamed in the same commit": (
        {"a.py": fn("one", broken=True), "b_old.py": B}, {"b_old.py": None, "b.py": B, "a.py": fn("one", "b")},
        {"b", "b_old"}, "b.py"),
    "a package that is neither its own nor above it": (
        {"a.py": fn("one", broken=True), "pkg/__init__.py": B}, {"a.py": fn("one", "pkg")}, {"pkg"}, "pkg/__init__.py"),
}


@pytest.mark.parametrize("case", ABSENT)
def test_a_name_that_the_old_text_does_not_hold_was_not_imported(tmp_path, monkeypatch, capsys, case):
    head, change, names, target = ABSENT[case]
    assert not words(head["a.py"]) & names
    code, found = since(monkeypatch, capsys, project(tmp_path, head, change=change))
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "a.py", 1, "a.py", target)


# ---------- limit 1: the name stands there and is no import ----------

NO_IMPORT = {
    "a comment": ("b", fn("one", broken=True, more="# not b\n")),
    "a variable": ("b", fn("one", broken=True, more="b = 1\n")),
    "a common word": ("utils", fn("one", broken=True, more="# the utils of this file\n")),
    "an import for type checking": ("b", "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    import b\n\n\n"
                                         "def one(:\n    return 1\n"),
}


@both
@pytest.mark.parametrize("case", NO_IMPORT)
def test_a_name_that_was_no_import_leaves_it_undetermined(tmp_path, monkeypatch, capsys, case, road):
    """A stated limit: the cycle is new, and that cannot be known"""
    target, old = NO_IMPORT[case]
    repo = project(tmp_path, {"a.py": old, f"{target}.py": B}, change={"a.py": fn("one", target)})
    refused(judged(monkeypatch, capsys, repo, road), "a.py", "a.py", f"{target}.py")


# ---------- JavaScript/TypeScript, Go and C++: every file of the family, whatever the text says ----------

GO_MOD = {"go.mod": "module example.com/m\n\ngo 1.21\n"}
CMAKE = {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\nproject(demo)\n"}


def _js(name, *deps, bad=b""):
    text = "".join(f"import {{ {dep} }} from './{dep}.js';\n" for dep in deps) + f"export const {name}"
    return text.encode() + bad + b" = 1;\n"


def _go(name, *deps, bad=b""):
    block = "import (\n" + "".join(f'\t"example.com/m/{dep}"\n' for dep in deps) + ")\n\n" if deps else ""
    return f"package {name}\n\n{block}var Value".encode() + bad + b" = 1\n"


def _cpp(name, *deps, bad=b""):
    text = "#pragma once\n" + "".join(f'#include "{dep}.hpp"\n' for dep in deps) + f"struct {name.title()}"
    return text.encode() + bad + b" {};\n"


# family -> (language, build files, path, text, the line of a first import)
OTHERS = {"js": ("javascript", {"package.json": '{"name": "demo"}\n'}, "src/{}.js", _js, 1),
          "go": ("go", GO_MOD, "{0}/{0}.go", _go, 4), "cpp": ("cpp", CMAKE, "src/{}.hpp", _cpp, 2)}
UNREAD_BYTE = b"\xff"


def _family(tmp_path, family, head, change):
    """A repository of a family; head and change: {name: (its imports, the undecodable byte or none)}"""
    language, build, place, text, _ = OTHERS[family]

    def files(given):
        return {place.format(name): text(name, *deps, bad=bad) for name, (deps, bad) in given.items()}
    return project(tmp_path, {**build, **files(head)}, change=files(change), language=language)


def _unread_in_head(repo, rel):
    """That the scan of HEAD cannot read the file: a parse_error of its entry"""
    from headrace import Headrace
    entries = {each["path"]: each for each in Headrace(str(repo)).project_map["files"]}
    assert entries[rel].get("parse_error"), entries[rel]


@pytest.mark.parametrize("family", OTHERS)
def test_the_undecodable_byte_makes_the_file_unread(tmp_path, family):
    _unread_in_head(_family(tmp_path, family, {"alpha": ((), UNREAD_BYTE)}, {}), OTHERS[family][2].format("alpha"))


@both
@pytest.mark.parametrize("family", OTHERS)
def test_an_unread_file_of_these_may_have_imported_any_of_its_family(tmp_path, monkeypatch, capsys, family, road):
    repo = _family(tmp_path, family, {"alpha": ((), UNREAD_BYTE), "beta": (("alpha",), b"")}, {"alpha": (("beta",), b"")})
    alpha, beta = (OTHERS[family][2].format(name) for name in ("alpha", "beta"))
    refused(judged(monkeypatch, capsys, repo, road), alpha, alpha, beta)


@pytest.mark.parametrize("family", OTHERS)
def test_a_file_that_was_read_and_reached_no_unread_one_makes_it_new(tmp_path, monkeypatch, capsys, family):
    """The form of case D: the finding stands on the file that was read, and names its import"""
    repo = _family(tmp_path, family, {"alpha": (("beta",), UNREAD_BYTE), "beta": ((), b"")},
                   {"alpha": (("beta",), b""), "beta": (("alpha",), b"")})
    alpha, beta = (OTHERS[family][2].format(name) for name in ("alpha", "beta"))
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], beta, OTHERS[family][4], beta, alpha)


@pytest.mark.parametrize("family", OTHERS)
def test_a_file_that_was_not_there_makes_it_new(tmp_path, monkeypatch, capsys, family):
    """The form of case C"""
    repo = _family(tmp_path, family, {"alpha": ((), UNREAD_BYTE)}, {"alpha": (("beta",), b""), "beta": (("alpha",), b"")})
    alpha, beta = (OTHERS[family][2].format(name) for name in ("alpha", "beta"))
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], alpha, OTHERS[family][4], alpha, beta)


@pytest.mark.parametrize("old, bad", [("unread", UNREAD_BYTE), ("whole", b"")])
def test_of_a_file_read_and_one_not_there_the_new_one_is_named(tmp_path, monkeypatch, capsys, old, bad):
    """src/a.js may have imported ./b.js; it cannot have imported ./c.js, which was not there. As with src/a.js whole"""
    repo = _family(tmp_path, "js", {"a": (("b",), bad), "b": (("a",), b"")},
                   {"a": (("b", "c"), b""), "c": (("a",), b"")})
    code, found = since(monkeypatch, capsys, repo)
    assert len(cycles(found)) == 1 and code == 1
    is_new(cycles(found)[0], "src/a.js", 2, "src/a.js", "src/c.js")
