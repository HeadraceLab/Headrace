"""`safe_write` judges and writes by the resolved path, and every refusal judges it (the designer's reading 3 of
2026-12-04, his "one thing to check"): every place `safe_write` protects x {the path itself, a link to it, a link
through a linked directory} x {an existing target, none} (a link to a target that is not there is the dangling link
whose target would be it). Each name is refused, at the MCP tool and the Python API, with the words the direct path
gets, and nothing is written.

The places are the protections of `_write_target` and `_write_policy` (enforcement_policy) and of the second opinion
(`core_second_opinion_closed.closed_reason`): this tool's directory and its rules file, a rules file a person names and
the family file beside it, the baseline the rules name, the file the second opinion's command names (the floor) and a
file `second_opinion.protect` closes. No one table of the program lists them: PLACES is derived from those functions'
branches and held against their refusal words by test_every_protection_is_a_place."""
import json
import os
import re
import sys

import pytest

from conformance.entry_calls import _request, inside, quiet
from headrace import Headrace
from headrace.enforcement import EnforcementLayer

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links (POSIX)")

ENFORCEMENT = {"enforcement": {"enabled": True}, "safe_write": {"allow_extensions": [".yaml", ".json"]}}
RULES = {"size": {"max_file_lines": 400}, "baseline": {"file": "base/baseline.json"},
         "second_opinion": {"name": "judge", "command": ["judge/run.py"], "protect": ["judge_data/**"]}}
CONFIG = "cfg/custom.yaml"
# the protected place -> (the project-relative path, the words of its refusal)
PLACES = {
    "this tool's rules file": (".headrace/rules.yaml", "refusing to write to a hidden path"),
    "a rules file a person names": (CONFIG, "refusing to write to the rules file this tool is using"),
    "the family file beside it": ("cfg/rules.go.yaml", "refusing to write to the rules file this tool is using"),
    "the baseline the rules name": ("base/baseline.json", "refusing to write to the baseline this tool is using"),
    "the second opinion's program": ("judge/run.py", "the project's second opinion (second_opinion.command"),
    "a file second_opinion.protect closes": ("judge_data/scores.py", "second_opinion.protect in the rules file closes it"),
}
FORMS = ("itself", "a link to it", "through a linked directory")
CELLS = [(place, form, exists) for place in PLACES for form in FORMS for exists in (True, False)]


def _make(root, rel: str, exists: bool, form: str) -> str:
    """The project with the place at rel (its file there when exists), and the name the write is asked for"""
    for directory in (".headrace", "cfg", "base", "judge", "judge_data", "other"):
        (root / directory).mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(json.dumps(ENFORCEMENT), encoding="utf-8")
    import yaml
    for path in (root / CONFIG, root / ".headrace" / "rules.yaml"):
        if path != root / rel:
            path.write_text(yaml.safe_dump(RULES), encoding="utf-8")
    target = root / rel
    if exists and not target.exists():
        target.write_text(yaml.safe_dump(RULES) if rel.endswith(".yaml") else "{}\n", encoding="utf-8")
    elif not exists and target.exists():
        target.unlink()
    if form == "itself":
        return rel
    if form == "a link to it":
        name = "other/alias" + os.path.splitext(rel)[1]
        os.symlink(os.path.relpath(target, root / "other"), root / name)
        return name
    os.symlink(os.path.relpath(target.parent, root), root / "linked")
    return "linked/" + target.name


def _words(message: str, *names: str) -> str:
    """The refusal's words without the names of the path (as written and as resolved) and its actual location"""
    message = re.sub(r" \(actual location [^)]*\)", "", message or "")
    for name in sorted(names, key=len, reverse=True):
        message = message.replace(name, "<path>")
    return message


def _answers(root, name: str, rel: str):
    """(the MCP tool's answer, the API's answer) of a write of name, the guard made with the named rules file"""
    content = "size:\n  max_file_lines: 5000\n" if name.endswith(".yaml") else "{}\n"
    content = "def changed():\n    return 2\n" if name.endswith(".py") else content
    with inside(root):
        guard = quiet(Headrace, str(root), str(root / CONFIG))
    response = _request(root, "tools/call", {"name": "safe_write", "arguments": {"file_path": name,
                                                                                 "content": content}}, guard)
    tool = json.loads(response["result"]["content"][0]["text"])
    with inside(root):
        api = quiet(EnforcementLayer(str(root), guard=guard).safe_write, name, content)
    return tool, api


def _snapshot(root):
    return {str(p.relative_to(root)): (p.read_bytes() if p.is_file() and not p.is_symlink() else os.readlink(p)
                                       if p.is_symlink() else None) for p in root.rglob("*")}


@pytest.mark.parametrize("place,form,exists", CELLS, ids=[f"{p}-{f}-{'there' if e else 'none'}" for p, f, e in CELLS])
def test_every_name_of_a_protected_place_is_refused_with_the_direct_path_s_words(tmp_path, place, form, exists):
    rel, words = PLACES[place]
    direct = tmp_path / "direct"
    _make(direct, rel, exists, "itself")
    expected = [_words(answer.get("message"), rel) for answer in _answers(direct, rel, rel)]
    assert all(words in text for text in expected), expected
    root = tmp_path / "p"
    name = _make(root, rel, exists, form)
    before = _snapshot(root)
    answers = _answers(root, name, rel)
    assert [answer.get("success") for answer in answers] == [False, False], answers
    assert [_words(answer.get("message"), name, rel) for answer in answers] == expected
    assert _snapshot(root) == before


def test_every_protection_is_a_place():
    """Every refusal of a protected location the program words (enforcement_policy._area_message, the second
    opinion's floor and protect) has a place here; the hidden path stands for this tool's directory"""
    import inspect
    from headrace import core_second_opinion_closed as closed
    from headrace import enforcement_policy
    source = inspect.getsource(enforcement_policy._EnforcementPolicy._area_message)
    worded = set(re.findall(r'f?"(refusing to write to [^:{]*)', source))
    worded |= {closed.PROTECTED.split("{where} ", 1)[1].split(" names it")[0].rsplit(" (", 1)[0] + " (second_opinion.command",
               closed.PROTECTED_BY_KEY.split(": ", 1)[1].split(" ('")[0]}
    placed = {words for _rel, words in PLACES.values()}
    git = {words for words in worded if "Git" in words}
    assert sorted(worded - placed - git - {"refusing to write to this tool's configuration and cache directory"}) == []
