"""The MCP tool check_new_code answers on the road a client takes (MCPTool.execute, which the server's tools/call
calls), with the notes of its result: finding k6c2-1 of the look at line K6 C2 (a name not bound in _format_result made
every call raise NameError)."""


def test_check_new_code_answers_through_the_road_of_tools_call(tmp_path):
    from headrace import Headrace
    from headrace.tools import get_all_tools
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text("unknown_key: 1\n", encoding="utf-8")
    (root / "a.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    tool = next(item for item in get_all_tools() if item.get_name() == "check_new_code")
    answer = tool.execute(Headrace(str(root), language="python"), {"file_path": "c.py", "code": "x = 1\n"})
    assert isinstance(answer, dict) and answer["go_ahead"] is True, answer
    assert any("unknown_key" in note for note in answer["skipped_checks"])
    assert answer["skipped_checks_count"] == len(answer["skipped_checks"])
