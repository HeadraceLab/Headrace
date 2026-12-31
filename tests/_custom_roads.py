"""The roads that carry the notes of a result (test support; the first look at line rd3, F8): one table of the roads, so
that a test of the custom patterns named "on every road" holds every road it names, the three kinds of sentence
alike (a pattern skipped, a pattern past a budget of the test, the general line).

roads(root) checks a.py of the project at root on each road and gives {road: the notes it carries}: the Python API
(Headrace.check_file), the command line on a file (text) and on a directory (the directory's own result, JSON), each
item of a report (JSON), and the MCP tools check_file, pre_flight_check and check_project. rules check is no check of
a file and is asserted beside it where a test means it."""
import json
from pathlib import Path
from typing import Dict, List

ROADS = ("api check_file", "cli check a.py", "cli check . (json)", "report (json)", "mcp check_file",
         "mcp pre_flight_check", "mcp check_project")


def roads(root: Path) -> Dict[str, List[str]]:
    """{road: the lines of its notes} for a.py of the project at root (a report needs a file past the size advice: one
    is written beside a.py)"""
    from headrace import Headrace
    from conformance.entry_calls import cli, tool
    (root / "big.py").write_text("".join(f"x{i} = {i}\n" for i in range(1100)), encoding="utf-8")
    found: Dict[str, List[str]] = {}
    found["api check_file"] = list(Headrace(str(root)).check_file(str(root / "a.py")).skipped_checks)
    found["cli check a.py"] = cli(root, "check", "a.py")[1].splitlines()
    found["cli check . (json)"] = list(json.loads(cli(root, "check", "--format", "json", ".")[1])["skipped_checks"])
    report = json.loads(cli(root, "report", "--format", "json", ".")[1])
    items = [item for key in ("suggestions", "refactoring_suggestions") for item in report.get(key) or []]
    found["report (json)"] = [note for item in items[:1] for note in item.get("skipped_checks", [])]
    for name, arguments in (("check_file", {"file_path": "a.py"}),
                            ("pre_flight_check", {"file_path": "a.py", "code": "x = 1\n"}), ("check_project", {})):
        found[f"mcp {name}"] = list(tool(root, name, arguments).get("skipped_checks", []))
    assert tuple(found) == ROADS
    return found
