"""The instructions are built from ranked parts (the lead's invariant D of 2026-11-30 on the review's M1; the designer's
R24): over the budget, a part (a line) is cut whole, lowest rank first, never in the middle of a sentence; the pass
rule, the required second opinion's line and the state of the files that cannot be loaded are never cut; the state
costs a bounded number of characters (several files that cannot be loaded are said in one sentence). A generator walks
path lengths from 20 to 133, 0 to 5 broken family files, a broken shared and enforcement file, required on and off."""
import json
import sys

import pytest

from headrace import Headrace, mcp_sections
from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS, server_instructions
from _instructions_budget import budgeted_length

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX paths")

LANGUAGES = "python,go,rust,php,csharp,swift"
FAMILIES = ("go", "rust", "php", "csharp", "swift")
LONG_LIST = ", ".join(f"pkg{index}" for index in range(30))
RULES = ("forbidden_packages: [%s]\nexemptions:\n  - pattern: build/**\n    reason: generated\n" % LONG_LIST)
REQUIRED = "second_opinion:\n  command: [tools/second-opinion]\n  required: true\n"


def _project(root, shared_broken, enforcement_broken, families, required):
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    rules = "- a\n" if shared_broken else RULES + (REQUIRED if required else "")
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    enforcement = "[1]" if enforcement_broken else json.dumps({"enforcement": {"enabled": True}})
    (root / ".headrace" / "enforcement.json").write_text(enforcement, encoding="utf-8")
    for family in FAMILIES[:families]:
        (root / ".headrace" / f"rules.{family}.yaml").write_text("- a\n", encoding="utf-8")
    return root


CASES = [(length, shared, enforcement, families, required)
         for length in (20, 66, 100, 133) for shared in (False, True) for enforcement in (False, True)
         for families in range(6) for required in ((False, True) if not shared else (False,))]


@pytest.mark.parametrize("length, shared, enforcement, families, required", CASES,
                         ids=[f"{length}-{'S' if s else 's'}{'E' if e else 'e'}{f}{'R' if r else ''}"
                              for length, s, e, f, r in CASES])
def test_the_never_cut_parts_are_there_whole_and_no_part_is_cut_in_a_sentence(tmp_path, monkeypatch, length, shared,
                                                                               enforcement, families, required):
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path, text="/" + "d" * (length - 1): text)
    root = _project(tmp_path / "p", shared, enforcement, families, required)
    text = server_instructions(Headrace(str(root), language=LANGUAGES))
    lines = text.splitlines()
    # the path counts at the width, shown as its trailing part where longer (tests/_instructions_budget.py)
    assert budgeted_length(text, root) <= INSTRUCTIONS_MAX_CHARS, len(text)
    assert not [line for line in lines if line.endswith("...")], text  # no part cut in the middle
    gate = [line for line in lines if line.startswith("A check passes")]
    assert len(gate) == 1, text
    broken = families + shared + enforcement
    if broken:
        assert gate[0].endswith("again at each check.") or "again at each check." in gate[0], gate[0]
    if broken > 1:
        assert "ask enforcement_status for the others" in gate[0] and gate[0].count("cannot be loaded") == 1, gate[0]
    if required:
        assert [line for line in lines if line.startswith("second_opinion") and line.endswith(".")], text
    assert lines[-1].startswith("Workflow:"), text
