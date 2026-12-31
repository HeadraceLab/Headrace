"""A name the file system takes is written, up to the limit (queue row AZL-44).

The atomic write puts a temporary file beside the target and replaces the target with it. The temporary file's name is
the shorter of two forms: the target's name with a suffix (`.<name>.<8 hex>.tmp`, as before) and a fixed form
(`.headrace-tmp.<16 hex>.tmp`). So every name written before is written again (also in a directory whose path is near
the system's path limit), a target whose name is exactly as long as the file system takes (255 characters or bytes) is
written like any other, the write stays atomic, and a failed write leaves the original as it was."""
import json
import os
import re
import stat
from pathlib import Path

import pytest

from conformance.tool_calls import call
from headrace import Headrace, safe_io
from headrace.enforcement import get_enforcement
from headrace.utils import safe_write_text, write_text_in_dir

CODE = "VALUE = 1\n"
AT_LIMIT = "x" * 252 + ".py"   # 255 characters, 255 bytes
OVER_LIMIT = "x" * 253 + ".py"
# Names at and around the limit in characters and in bytes: whichever of them the file system takes must be written
NAMES = {"ascii_255": AT_LIMIT, "ascii_254": "y" * 251 + ".py", "ascii_242": "z" * 239 + ".py",
         "kanji_84_is_255_bytes": "\u65e5" * 84 + ".py", "kanji_85_is_258_bytes": "\u65e5" * 85 + ".py",
         "accent_126_is_255_bytes": "\u00e9" * 126 + ".py", "kanji_252_is_255_characters": "\u65e5" * 252 + ".py"}


def taken(directory: Path, name: str) -> bool:
    """Whether the file system of directory takes name for a new file (asked by creating it and removing it again)"""
    try:
        os.close(os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    except OSError:
        return False
    os.unlink(directory / name)
    return True


def leftovers(directory: Path):
    return sorted(entry.name for entry in directory.iterdir() if entry.name.endswith(".tmp"))


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'app'\n", encoding="utf-8")
    (root / "src" / "app.py").write_text(CODE, encoding="utf-8")
    return root


def test_the_limit_of_this_file_system_is_the_one_the_tests_assume(project):
    assert taken(project / "src", AT_LIMIT) and not taken(project / "src", OVER_LIMIT)


@pytest.mark.parametrize("label", sorted(NAMES))
def test_a_name_the_file_system_takes_is_written(project, label):
    name = NAMES[label]
    if not taken(project / "src", name):
        with pytest.raises(OSError):
            safe_write_text(project, f"src/{name}", CODE)
        assert name not in os.listdir(project / "src") and leftovers(project / "src") == []
        return
    written = safe_write_text(project, f"src/{name}", CODE)
    assert written.name == name and written.read_text(encoding="utf-8") == CODE
    assert leftovers(project / "src") == []
    # ... and replaced, with its permission bits kept
    os.chmod(written, 0o640)
    safe_write_text(project, f"src/{name}", "VALUE = 2\n")
    assert written.read_text(encoding="utf-8") == "VALUE = 2\n" and leftovers(project / "src") == []
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(written).st_mode) == 0o640
    assert write_text_in_dir(project / "src", name, CODE).read_text(encoding="utf-8") == CODE


# Which form each target gets: the target's own form while it has at most as many characters as the fixed form (34,
# reached by a name of 20 characters), the fixed form beyond. The fixed form is ASCII, so where it is chosen it is not
# longer in bytes or in UTF-16 units either
FORMS = {"q.py": "own", "t" * 17 + ".py": "own", "u" * 18 + ".py": "fixed", "\u65e5" * 7 + ".py": "own",
         AT_LIMIT: "fixed", NAMES["kanji_84_is_255_bytes"]: "fixed"}


def test_the_temporary_name_is_the_shorter_of_two_forms(project, monkeypatch):
    seen = []
    real = os.replace
    monkeypatch.setattr(safe_io.os, "replace", lambda tmp, target: seen.append((Path(tmp), Path(target)))
                        or real(tmp, target))
    for name in FORMS:
        safe_write_text(project, f"src/{name}", CODE)
    assert [target.name for _, target in seen] == list(FORMS)
    for tmp, target in seen:
        own = re.fullmatch(r"\." + re.escape(target.name) + r"\.[0-9a-f]{8}\.tmp", tmp.name)
        fixed = re.fullmatch(r"\.headrace-tmp\.[0-9a-f]{16}\.tmp", tmp.name)
        assert (own if FORMS[target.name] == "own" else fixed), (target.name, tmp.name)
        assert len(tmp.name) <= min(len(target.name) + 14, 34)
        # Beside the target (the replacement stays within one directory, so it is atomic), hidden, ending in .tmp
        assert tmp.parent == target.parent and tmp.name.startswith(".") and tmp.name.endswith(".tmp")


def deep_directory(base: Path, length: int) -> Path:
    """A directory under base whose absolute path has exactly length characters"""
    path = base
    while len(str(path)) < length:
        room = length - len(str(path)) - 1
        step = min(200, room)
        if room - step == 1:
            step -= 1
        path = path / ("d" * step)
        os.mkdir(path)
    assert len(str(path)) == length
    return path


@pytest.mark.skipif(not hasattr(os, "pathconf"), reason="the path limit is read with os.pathconf")
def test_a_short_name_near_the_path_limit_is_written(project):
    """A directory whose absolute path leaves room for a short target and for its temporary name in the target's own
    form (the name + 14), and not for one of 34 characters: the target is written, as it was before"""
    name = "q.py"
    base = Path(os.path.realpath(project / "src"))
    limit = os.pathconf(str(base), "PC_PATH_MAX")
    directory = deep_directory(base, limit - 24)
    assert taken(directory, name) and taken(directory, "t" * (len(name) + 14)) and not taken(directory, "t" * 34)
    relative = directory.relative_to(Path(os.path.realpath(project))).as_posix()
    written = safe_write_text(project, f"{relative}/{name}", CODE)
    assert written.read_text(encoding="utf-8") == CODE and leftovers(directory) == []
    os.chmod(written, 0o640)
    safe_write_text(project, f"{relative}/{name}", "VALUE = 2\n")
    assert written.read_text(encoding="utf-8") == "VALUE = 2\n" and stat.S_IMODE(os.stat(written).st_mode) == 0o640
    assert write_text_in_dir(directory, name, CODE).read_text(encoding="utf-8") == CODE
    layer = get_enforcement(str(project), guard=Headrace(str(project)))
    assert layer.check_before_write(f"{relative}/r.py", CODE).passed
    answer = layer.safe_write(f"{relative}/r.py", CODE)
    assert answer["success"] is True and answer["action"] == "written", answer
    assert (directory / "r.py").read_text(encoding="utf-8") == CODE and leftovers(directory) == []


# Names whose own form (the name + 14) is longer than the fixed form: 21 characters (own form 35), 22 (36) and 34 (48,
# the fixed form as long as the target's own name)
LONGER_THAN_THE_FIXED_FORM = ("a" * 18 + ".py", "b" * 19 + ".py", "c" * 31 + ".py")


@pytest.mark.skipif(not hasattr(os, "pathconf"), reason="the path limit is read with os.pathconf")
def test_a_name_of_21_characters_or_more_is_written_where_34_characters_fit_and_35_do_not(project):
    """The designer's answer 11 of 2026-12-10: the fixed form keeps 34 characters under the new name (the prefix
    `.headrace-tmp.`, 14 characters), so a write that was taken before the rename is taken after it. A directory whose
    absolute path leaves room for a name of 34 characters and not of 35: a target of 21, 22 or 34 characters is written
    (with a fixed form of 35 or more characters, or the own form, its temporary name does not fit and it is refused)"""
    base = Path(os.path.realpath(project / "src"))
    limit = os.pathconf(str(base), "PC_PATH_MAX")
    directory = deep_directory(base, limit - 36)
    assert taken(directory, "t" * 34) and not taken(directory, "t" * 35)
    relative = directory.relative_to(Path(os.path.realpath(project))).as_posix()
    for name in LONGER_THAN_THE_FIXED_FORM:
        try:
            written = safe_write_text(project, f"{relative}/{name}", CODE)
        except OSError as error:
            pytest.fail(f"a target of {len(name)} characters is refused: {error}")
        assert written.read_text(encoding="utf-8") == CODE and leftovers(directory) == [], name
        assert write_text_in_dir(directory, name, "VALUE = 2\n").read_text(encoding="utf-8") == "VALUE = 2\n"
    layer = get_enforcement(str(project), guard=Headrace(str(project)))
    name = LONGER_THAN_THE_FIXED_FORM[0].replace("a", "r")
    answer = layer.safe_write(f"{relative}/{name}", CODE)
    assert answer["success"] is True and answer["action"] == "written", answer
    assert (directory / name).read_text(encoding="utf-8") == CODE and leftovers(directory) == []


def test_a_failed_replacement_leaves_the_original_and_no_temporary_file(project, monkeypatch):
    target = safe_write_text(project, f"src/{AT_LIMIT}", CODE)

    def fail(tmp, target):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(safe_io.os, "replace", fail)
    with pytest.raises(OSError):
        safe_write_text(project, f"src/{AT_LIMIT}", "VALUE = 2\n")
    assert target.read_text(encoding="utf-8") == CODE and leftovers(project / "src") == []
    layer = get_enforcement(str(project), guard=Headrace(str(project)))
    answer = layer.safe_write(f"src/{AT_LIMIT}", "VALUE = 2\n")
    assert answer["success"] is False and answer["message"].startswith("write failed, original file unchanged: ")
    assert target.read_text(encoding="utf-8") == CODE and leftovers(project / "src") == []


def test_the_check_and_the_write_agree_at_the_limit(project):
    """check_before_write passes a name of exactly 255 characters, and safe_write then writes it (API and MCP tool);
    one character more is refused by both"""
    guard = Headrace(str(project))
    layer = get_enforcement(str(project), guard=guard)
    path = f"src/{AT_LIMIT}"
    assert layer.check_before_write(path, CODE).passed
    answer = layer.safe_write(path, CODE)
    assert answer["success"] is True and answer["action"] == "written", answer
    assert (project / path).read_text(encoding="utf-8") == CODE
    response, escaped = call(guard, "safe_write", {"file_path": f"src/{'w' * 252}.py", "content": CODE})
    assert escaped is None and not response["result"]["isError"], response
    assert json.loads(response["result"]["content"][0]["text"])["action"] == "written"
    assert (project / "src" / ("w" * 252 + ".py")).read_text(encoding="utf-8") == CODE
    over = f"src/{OVER_LIMIT}"
    assert not layer.check_before_write(over, CODE).passed
    assert layer.safe_write(over, CODE)["success"] is False and OVER_LIMIT not in os.listdir(project / "src")
    assert leftovers(project / "src") == []
