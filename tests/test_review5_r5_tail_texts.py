"""Review round 5, r5-tail B-1: the descriptions and parameter help of all MCP tools (including the 4
enforcement-layer tools) are fluent English.

Only language quality is checked: no CJK characters or full-width punctuation, no English words run together,
and each description starts with a capital letter; identifiers keep their spelling.
"""
import re

import pytest

from headrace.tools import get_all_tools

CJK = re.compile(r"[\u3000-\u303f\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef]")
# English words run together with a missing space
RESIDUE = ("architectureconvention", "projectdependency", "filePath", "Enforcementlayer", "checknew")
ALL_TOOLS = get_all_tools()
ENFORCEMENT_TOOLS = ("enforcement_check", "safe_write", "enforcement_status", "enforcement_config")


def _texts(schema, path=""):
    """All caller-facing text in the schema: descriptions and string defaults"""
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key in ("description", "default") and isinstance(value, str):
                yield f"{path}.{key}", value
            else:
                yield from _texts(value, f"{path}.{key}")
    elif isinstance(schema, list):
        for index, value in enumerate(schema):
            yield from _texts(value, f"{path}[{index}]")


def test_enforcement_tools_are_listed():
    names = {t.get_name() for t in ALL_TOOLS}
    assert set(ENFORCEMENT_TOOLS) <= names


@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.get_name())
def test_every_tool_text_is_fluent_english(tool):
    schema = tool.get_schema()
    texts = list(_texts(schema))
    assert texts
    for where, text in texts:
        assert not CJK.search(text), f"{tool.get_name()}{where} contains CJK text or full-width punctuation: {text}"
        assert "  " not in text and text == text.strip(), f"{tool.get_name()}{where} has stray spaces: {text!r}"
        for word in RESIDUE:
            assert word not in text, f"{tool.get_name()}{where} contains the run-together word {word!r}: {text}"
        if where.endswith(".description"):
            assert text[0].isupper(), f"{tool.get_name()}{where} should start with a capital letter: {text}"
            assert not text.endswith("."), f"{tool.get_name()}{where} should not end with a period: {text}"


@pytest.mark.parametrize("name", ["enforcement_check", "safe_write"])
def test_write_tools_describe_their_parameters(name):
    """The help for file_path and content must say clearly what they are (not fragments such as "filePath")"""
    tool = next(t for t in ALL_TOOLS if t.get_name() == name)
    props = tool.get_schema()["inputSchema"]["properties"]
    assert "Path" in props["file_path"]["description"] and "project root" in props["file_path"]["description"]
    assert "content" in props["content"]["description"]


def test_enforcement_check_says_it_does_not_write():
    """enforcement_check only checks and never writes: the description must say so, to avoid confusion with safe_write"""
    tool = next(t for t in ALL_TOOLS if t.get_name() == "enforcement_check")
    description = tool.get_schema()["description"]
    assert "does not write" in description, description
