"""The record of a cut has one name in an answer, skips (finding k3road-3, ruled): an entry of the MCP tool
scan_project does not carry the scan cache's own form of it, cuts, which the tool leaves out of its entries as it
leaves out content_hashes; the answer's skips gives the records."""
_TREE = "::".join(f"segment_{i:03d}" for i in range(18)) + "::{" + ", ".join(f"leaf{i}" for i in range(150)) + "}"


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def test_scan_project_full_gives_the_record_under_skips_only(tmp_path):
    from headrace import Headrace
    root = tmp_path / "p"
    (root / "src").mkdir(parents=True)
    (root / "Cargo.toml").write_text('[package]\nname = "a"\nversion = "0.1.0"\n', encoding="utf-8")
    (root / "src" / "lib.rs").write_text(f"pub fn f() {{}}\n\nuse {_TREE};\n", encoding="utf-8")
    guard = Headrace(str(root), language="rust")
    answer = _tool("scan_project").execute_tool(guard, {"detail": "full"})
    entries = {entry["path"]: entry for entry in answer["files"]}
    assert "cuts" not in entries["src/lib.rs"], sorted(entries["src/lib.rs"])
    assert [(record["cause"], record["rule"], record["at"]) for record in answer["skips"]] == [
        ("budget", "rust use trees", 3)]
    # the Python API's scan results keep the scan cache's form, as they keep content_hashes
    assert [entry for entry in guard.scan_project()["files"] if entry["path"] == "src/lib.rs"][0].get("cuts")


def test_the_tool_leaves_cuts_out_with_the_other_fields_of_the_cache():
    from headrace.tools.scan_tools import ScanProjectTool
    assert "cuts" in ScanProjectTool.OMITTED_ENTRY_FIELDS
