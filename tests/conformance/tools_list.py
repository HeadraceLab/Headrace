"""The committed copy of the server's answer to tools/list (tools_list.json beside this file), which
tests/test_conformance_tool_defaults.py holds to the program byte for byte. After a deliberate change of a schema or a
tool description, regenerate it from the repository root with:

    PYTHONPATH=src python tests/conformance/tools_list.py
"""
import io
import sys
from pathlib import Path

FILE = Path(__file__).with_name("tools_list.json")
REGENERATE = "PYTHONPATH=src python tests/conformance/tools_list.py"


def answer() -> str:
    """The exact line the server writes for tools/list (request id 1)"""
    from headrace import mcp_server
    from headrace.tools import get_all_tools
    saved, sys.stdout = sys.stdout, io.StringIO()
    try:
        mcp_server._dispatch_method(1, "tools/list", {}, None, {tool.get_name(): tool for tool in get_all_tools()})
        return sys.stdout.getvalue()
    finally:
        sys.stdout = saved


if __name__ == "__main__":
    FILE.write_text(answer(), encoding="utf-8")
    print(f"wrote {FILE}")
