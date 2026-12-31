"""The seams between the features of batch 2 of the follow-up round of 2026-11-13 (A8: the MCP server's project root,
progress and unknown arguments; A6: size.overrides; A9: naming.override_bases), tested where they meet after the
integration (branch feat/designer-followups-2)."""
import json
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace, mcp_server
from headrace.cli import main
from headrace.tools import get_all_tools
from _instructions_budget import budgeted_length
from _mcp_client import INITIALIZED, Client, call, close_all, initialize, tool_payload


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


OVERRIDES = "".join(f"    - pattern: 'tests/area_{i}_with_a_rather_long_directory_name/**'\n      max_file_lines: {1000 + i}\n"
                    f"      max_function_lines: {100 + i}\n      warn_file_lines: {800 + i}\n" for i in range(12))
LAYERS = "".join(f"  - name: layer_{i}_with_a_long_name\n    pattern: 'src/layer_{i}_with_a_long_name/**'\n"
                 f"    forbidden_dependencies: [layer_{(i + 1) % 10}_with_a_long_name]\n" for i in range(10))
RULES = f"layers:\n{LAYERS}size:\n  max_file_lines: 400\n  overrides:\n{OVERRIDES}"


# ---------- (a) A8.9's first sentence and A6's overrides line, within the length limit ----------

def test_the_instructions_of_a_workspace_project_name_its_overrides_within_the_limit(tmp_path, monkeypatch):
    root = _write(tmp_path / "start", {".headrace/rules.yaml": RULES, "src/app.py": "x = 1\n"})
    monkeypatch.chdir(root)
    monkeypatch.delenv("HEADRACE_PROJECT", raising=False)
    client = Client()
    client.send(initialize(roots=True))
    instructions = client.recv()["result"]["instructions"]
    assert instructions.startswith("Headrace checks the project in the client workspace root (enforcement_status "
                                   "names the directory in use); the rules below were read in ")
    assert "Size overrides (first match applies): " in instructions
    # the start directory is named whole and counts at 120 characters (the designer's answer 5 B of 2026-12-03)
    assert budgeted_length(instructions, root) <= mcp_server.INSTRUCTIONS_MAX_CHARS, len(instructions)
    client.send(INITIALIZED)
    client.close()


# ---------- (b) every tool accepts each argument its schema names (A8.17); generate_rules returns A9.15's note -----

def _value(schema: dict):
    kind = schema.get("type")
    kind = kind[0] if isinstance(kind, list) else kind
    if "enum" in schema:
        return schema["enum"][0]
    return {"integer": 1, "number": 1, "boolean": False, "array": [], "object": {}}.get(kind, "x")


CASES = [(tool.get_name(), name, _value(spec)) for tool in get_all_tools()
         for name, spec in tool.get_tool_schema()["inputSchema"].get("properties", {}).items()]


def test_every_tool_has_a_closed_schema_and_the_cases_cover_them():
    tools = get_all_tools()
    assert len(tools) == 27
    assert all(tool.get_tool_schema()["inputSchema"].get("additionalProperties") is False for tool in tools)
    assert len({name for name, _, _ in CASES}) >= 20


def test_each_documented_argument_is_accepted_over_mcp(tmp_path, monkeypatch):
    """Each tool is called once per argument its schema names (through the server, where A8.17 checks the
    arguments): none is answered "unknown argument" (another error, such as a missing required argument, may come)"""
    root = _write(tmp_path / "p", {"src/app.py": "def run():\n    return 1\n"})
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    client = Client()
    client.send(initialize(roots=False), INITIALIZED)
    assert client.recv()["id"] == 1
    refused = []
    for id_, (tool, argument, value) in enumerate(CASES, start=2):
        client.send(call(id_, tool, {argument: value}))
        answer = client.recv(timeout=60)
        assert answer["id"] == id_
        if "unknown argument" in json.dumps(answer):
            refused.append((tool, argument))
    client.close()
    assert refused == []


QT = {"pyproject.toml": "[project]\nname = 'app'\n", "app/__init__.py": "",
      "app/window.py": "from PyQt6.QtWidgets import QWidget\n\n\nclass Window(QWidget):\n"
                       "    def paintEvent(self, event):\n        return event\n",
      "tests/test_window.py": "def test_window():\n    value = True\n    assert value\n"}


def test_generate_rules_over_mcp_returns_the_note_of_override_bases(tmp_path, monkeypatch):
    root = _write(tmp_path / "qt", QT)
    monkeypatch.setenv("HEADRACE_PROJECT", str(root))
    client = Client()
    client.send(initialize(roots=False), INITIALIZED, call(2, "generate_rules"))
    assert client.recv()["id"] == 1
    result = tool_payload(client.recv())
    assert result["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert any(note.startswith("naming.override_bases lists Q[A-Z]* because 'app/window.py' imports PyQt6")
               for note in result["notes"]), result["notes"]
    client.close()


# ---------- (c) init on a Qt project with tests: the header, the key and its note, rules check; then an override ----

def _cli(root: Path, monkeypatch, capsys, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().out


def _findings(root: Path, monkeypatch, capsys) -> list:
    """The warnings and errors of headrace rules check (its info lines name the files read)"""
    code, out = _cli(root, monkeypatch, capsys, "rules", "check", "--format", "json")
    found = [item for item in json.loads(out) if item["level"] != "info"]
    assert code == (1 if any(item["level"] == "error" for item in found) else 0)
    return found


def test_init_rules_check_and_an_added_override(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "qt", QT)
    code, _ = _cli(root, monkeypatch, capsys, "init")
    assert code == 0
    rules_path = root / ".headrace" / "rules.yaml"
    text = rules_path.read_text(encoding="utf-8")
    assert "#   overrides      optional: the files a glob matches get their own size limits" in text  # answer 41
    assert "  # naming.override_bases lists Q[A-Z]* because app/window.py imports PyQt6" in text
    assert yaml.safe_load(text)["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert _findings(root, monkeypatch, capsys) == []
    # init writes range_percent alone into the shared size section (design D): the override goes into it
    assert "\nsize:\n  range_percent: 10\n" in text and text.count("\nsize:\n") == 1
    rules_path.write_text(text.replace("\nsize:\n  range_percent: 10\n", "\nsize:\n  range_percent: 10\n  overrides:\n"
                                       "  - pattern: tests/**\n    max_file_lines: 2\n    reason: test cases\n"),
                          encoding="utf-8")
    assert yaml.safe_load(rules_path.read_text(encoding="utf-8"))["size"]["overrides"][0]["pattern"] == "tests/**"
    assert _findings(root, monkeypatch, capsys) == []
    code, out = _cli(root, monkeypatch, capsys, "check", "tests/test_window.py", "--format", "json")
    result = json.loads(out)
    assert result["thresholds"]["max_file_lines"] == 2 and result["thresholds"]["override"] == "tests/**"
    assert any(v["message"] == "file exceeds 2 lines (3 lines); set by size.overrides 'tests/**'"
               for v in result["violations"]), result["violations"]
    code, out = _cli(root, monkeypatch, capsys, "check", "app/window.py", "--format", "json")
    assert not any(v["type"] == "naming" for v in json.loads(out)["violations"])


# ---------- (d) a result for which no check ran keeps the project's thresholds with the overrides ----------

def test_a_not_checked_result_keeps_the_overrides_and_reads_not_checked(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", {".headrace/rules.yaml": "size:\n  overrides:\n    - pattern: 'tests/**'\n"
                                   "      max_file_lines: 900\n", "src/app.py": "x = 1\n", "native/x.c": "int x;\n"})
    result = Headrace(str(root)).check_file("native/x.c")
    assert result.risk_level == "not_checked"
    assert result.thresholds["overrides"] == ["tests/**"] and "override" not in result.thresholds
    code, out = _cli(root, monkeypatch, capsys, "check", "native/x.c", "--format", "json")
    cli = json.loads(out)
    assert code == 0 and cli["risk_level"] == "not_checked" and cli["thresholds"]["overrides"] == ["tests/**"]
