"""The identities of the result design (section 11) that steps 2 and 3 reach, on every project of the conformance suite
(conformance.result_projects) and every file each entry point is called for:

1. the result part of enforcement_check (its answer less passed, message and action_taken) equals check_new_code's
   answer for the same call (key order aside: enforcement_check keeps its keys of before, the rest appended);
2. check of a write's answer, less its three verdict keys, equals check_file of the file after the write, and, key order
   aside, enforcement_check's whole answer for the content for a blocked write or one that fails after a pre-write
   check, after the entry point's stated filter (the MCP tool lists the counted findings, the API every finding with
   its mark)."""
import sys

import pytest

from conformance.entry_calls import inside, quiet, tool
from conformance.result_projects import CHECKED, FAILED, NOT_CHECKED, VARIANTS, DIRECTORY_ONLY, build, run_all

POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")

VERDICT_KEYS = ("passed", "message", "action_taken")
FILES = [(variant, rel) for variant in VARIANTS if variant not in DIRECTORY_ONLY for rel in CHECKED + NOT_CHECKED]


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    return run_all(tmp_path_factory)


@pytest.mark.parametrize("variant,rel", FILES)
def test_enforcement_check_less_its_verdict_is_check_new_code_s_answer(variant, rel, runs):
    found = runs[variant]["file"]
    enforcement, check = found[("mcp.enforcement_check", rel)], found[("mcp.check_new_code", rel)]
    assert {key: value for key, value in enforcement.items() if key not in VERDICT_KEYS} == check


# The files a write is given in each project: every checked file and every file no check runs for that safe_write
# writes (not the Rust file, no code file of a Python project), and the file of a directory that cannot be written
WRITTEN = tuple(rel for rel in CHECKED + NOT_CHECKED if rel != "src/tool.rs") + FAILED
WRITE_CASES = [(variant, entry) for variant in VARIANTS if variant not in DIRECTORY_ONLY
               for entry in ("mcp.safe_write", "api.safe_write")]


def _write(entry, root, rel, content):
    if entry == "mcp.safe_write":
        return tool(root, "safe_write", {"file_path": rel, "content": content})
    from headrace import Headrace
    from headrace.enforcement import get_enforcement
    with inside(root):
        return quiet(get_enforcement(str(root), guard=quiet(Headrace, str(root))).safe_write, rel, content)


def _counted(check):
    return {**check, "violations": [item for item in check["violations"] if item.get("baseline") != "known"]}


@POSIX_MODES
@pytest.mark.parametrize("variant,entry", WRITE_CASES)
def test_a_write_s_check_less_its_verdict_is_the_check_of_what_it_checked(tmp_path, variant, entry):
    root = build(tmp_path, variant, writes=True)
    try:
        for rel in WRITTEN:
            content = (root / rel).read_text(encoding="utf-8")
            answer = _write(entry, root, rel, content)
            check = _counted(answer["check"])  # the MCP tool's stated filter (the API lists every finding)
            if answer["action"] == "written":
                assert {key: value for key, value in check.items() if key not in VERDICT_KEYS} == tool(
                    root, "check_file", {"file_path": rel}), rel
            else:
                assert answer["action"] in ("blocked", "failed"), rel
                assert check == tool(root, "enforcement_check", {"file_path": rel, "content": content}), rel
    finally:
        (root / "ro").chmod(0o755)
