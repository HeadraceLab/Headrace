"""The frozen MCP instructions of three real projects whose instructions fill the budget, each in a plain and a roots
session (the designer's answer of 2026-12-10, lines 92-96: "a change in which pieces fit shows in a reference
output"; re-frozen by his answer 1 of 2026-12-12, which quotes every value). The data is in instructions_frozen/
beside this file; its README.md says what each file is and which texts are superseded.

A project is made again from what is ours to keep: the rules file and enforcement.json that `headrace init` wrote for
the reference copy (projects.json names the copy and its commit), and the empty files whose names the instructions
depend on (the languages they name); no file of the project's own source is kept. The text is the one the server
sends at its settings (mcp_server.server_instructions), the project directory written as PLACE.

    python tests/conformance/instructions_frozen_texts.py <directory>

writes the current texts into <directory> (<project>.<session>.txt), with the program found on the path.
"""
import json
import sys
from pathlib import Path

DIR = Path(__file__).parent / "instructions_frozen"
SESSIONS = ("plain", "roots")
# The project directory in a text: it differs from run to run, and the budget counts it at a fixed width
PLACE = "<project directory>"


def projects() -> dict:
    return json.loads((DIR / "projects.json").read_text(encoding="utf-8"))


def build(name: str, root: Path) -> Path:
    """The project name made again at root"""
    (root / ".headrace").mkdir(parents=True)
    for kept in ("rules.yaml", "enforcement.json"):
        (root / ".headrace" / kept).write_bytes((DIR / f"{name}.{kept}").read_bytes())
    for rel in projects()[name]["empty_files"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(b"")
    return root


def text(root: Path, session: str) -> str:
    """The instructions the server sends for the project at root, in a plain or a roots session"""
    from headrace import Headrace, mcp_sections, mcp_server
    sent = mcp_server.server_instructions(Headrace(str(root)), session == "roots")
    return sent.replace(mcp_sections.at_width(mcp_sections.path_shown(str(root))), PLACE)


def file_name(name: str, session: str) -> str:
    return f"{name}.{session}.txt"


if __name__ == "__main__":
    import tempfile
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        for name in projects():
            root = build(name, Path(scratch) / name)
            for session in SESSIONS:
                (out / file_name(name, session)).write_text(text(root, session), encoding="utf-8")
