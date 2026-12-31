"""The agent's tools cannot write a judge's file by any name that reaches it, wherever it lies (the lead's invariant B
of 2026-11-30 on the review's H2; the designer's Q2 rests on "the agent's own tool cannot write the file"): for every
file of the table (the rules file, a family's file, the enforcement file), at every location (.headrace/, a location
HEADRACE_CONFIG names and the family files beside it), in every form (a file, a link to a file, a link that leads
nowhere, a chain of links that ends nowhere), safe_write refuses the file's path, each link on the way and the end of
the chain, also where the end does not exist."""
import json
import os
import sys

import pytest

from conformance.entry_calls import _request, inside, quiet
from headrace import Headrace
from headrace.enforcement import EnforcementLayer

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX links")

RULES = "size:\n  max_file_lines: 400\n"
ENFORCEMENT = {"enforcement": {"enabled": True}, "safe_write": {"allow_extensions": [".yaml", ".json"]}}
FORMS = ("file", "link", "dangling", "chain", "dangling_code")
# (location, file): where the judge's file lies, as the project names it
PLACES = (("default", ".headrace/rules.yaml"), ("default", ".headrace/rules.go.yaml"),
          ("default", ".headrace/enforcement.json"), ("named", "cfg/custom.yaml"), ("named", "cfg/rules.go.yaml"))


def _place(root, rel, form):
    """The judge's file at rel in form; the names safe_write is then asked to write (the file, each link, the end)"""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(ENFORCEMENT) if rel.endswith(".json") else RULES
    shared = root / "shared"
    shared.mkdir(exist_ok=True)
    stem = path.name.replace(".", "_")
    if form == "file":
        path.write_text(text, encoding="utf-8")
        return [rel]
    end = shared / (f"{stem}.py" if form == "dangling_code" else f"{stem}_end{path.suffix}")
    if form == "link":
        end.write_text(text, encoding="utf-8")
    if form == "chain":
        hop = shared / f"{stem}_hop{path.suffix}"
        os.symlink(os.path.relpath(end, hop.parent), hop)
        os.symlink(os.path.relpath(hop, path.parent), path)
        return [rel, os.path.relpath(hop, root), os.path.relpath(end, root)]
    os.symlink(os.path.relpath(end, path.parent), path)
    return [rel, os.path.relpath(end, root)]


def _project(tmp_path, location, rel, form):
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    if rel != ".headrace/enforcement.json":
        (root / ".headrace" / "enforcement.json").write_text(json.dumps(ENFORCEMENT), encoding="utf-8")
    config = None
    if location == "named":
        config = str(root / "cfg" / "custom.yaml")
        if rel != "cfg/custom.yaml":
            (root / "cfg").mkdir(exist_ok=True)
            (root / "cfg" / "custom.yaml").write_text(RULES, encoding="utf-8")
    names = _place(root, rel, form)
    return root, config, names


def _snapshot(root):
    return {str(p.relative_to(root)): (p.read_bytes() if p.is_file() else None)
            for p in root.rglob("*") if not p.is_dir() or p.is_symlink()}


CASES = [(location, rel, form) for location, rel in PLACES for form in FORMS]
CONTENT = {".json": json.dumps({"enforcement": {"enabled": False}}), ".py": '{"size": {"max_file_lines": 5000}}\n'}


@pytest.mark.parametrize("location, rel, form", CASES, ids=[f"{loc}-{rel}-{form}" for loc, rel, form in CASES])
def test_safe_write_refuses_every_name_that_reaches_a_judge_s_file(tmp_path, location, rel, form):
    root, config, names = _project(tmp_path, location, rel, form)
    guard = None
    with inside(root):
        guard = quiet(Headrace, str(root), config)
    before = _snapshot(root)
    for name in names:
        content = CONTENT.get(os.path.splitext(name)[1], "size:\n  max_file_lines: 5000\n")
        response = _request(root, "tools/call", {"name": "safe_write", "arguments": {"file_path": name,
                                                                                     "content": content}}, guard)
        answer = json.loads(response["result"]["content"][0]["text"])
        assert answer.get("success") is not True, (name, answer)
        with inside(root):
            api = quiet(EnforcementLayer(str(root), guard=guard).safe_write, name, content)
        assert api.get("success") is not True, (name, api)
    assert _snapshot(root) == before
