"""The switch of the JS/TS workspaces (the designer's ruling of 2026-11-25, design section 8): scan.js_workspaces, true
by default, one row of the key table, in the shared rules file only. Off restores main's behaviour (review F7, ruled
2026-11-25): a project with the switch on differs from the same project with it off, and with it off it gives main's
outputs, recorded in tests/_js_workspace_main_outputs.json with main's source by the stream's kit
(record_main_outputs.py, kept by the lead outside the repository; recorded on main df75e7a1),
and the outputs of the same project without its workspace declarations on the default path. The scan result names
how many workspace packages it resolves (js_workspace_packages), so that the cause of a new finding can be found.
"""
import json
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.config import ConfigManager
from headrace.config_keys import SHARED, row

from _js_workspace_cases import DESCRIPTIONS, LIST_FORM
from _js_workspace_projects import Description, graph_outputs, outputs, tool, write_files, write_project

OFF = "scan:\n  js_workspaces: false\n"
MAIN_OUTPUTS = json.loads(Path(__file__).with_name("_js_workspace_main_outputs.json").read_text(encoding="utf-8"))


def _undeclared(description: Description) -> Description:
    """The description without its workspace declarations: no workspaces key, no pnpm-workspace.yaml or lerna.json"""
    manifests = {}
    for rel, value in description.manifests.items():
        if rel.rsplit("/", 1)[-1] in ("pnpm-workspace.yaml", "lerna.json"):
            continue
        manifests[rel] = {k: v for k, v in value.items() if k != "workspaces"} if isinstance(value, dict) else value
    return description._replace(manifests=manifests)


def _with_rules(root, text: str):
    rules = root / ".headrace" / "rules.yaml"
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text((rules.read_text(encoding="utf-8") if rules.exists() else "") + text, encoding="utf-8")
    return root


def test_the_key_is_one_row_of_the_table_shared_only_on_by_default():
    key = row("scan.js_workspaces")
    assert (key.kind, key.default, key.scope, key.families) == ("bool", True, SHARED, ("js",))


@pytest.mark.parametrize("text, expected, warned", [
    ("", True, False), (OFF, False, False), ("scan:\n  js_workspaces: true\n", True, False),
    ("scan:\n  js_workspaces: maybe\n", True, True), ("scan:\n  gitignore: false\n", True, False)])
def test_the_scan_section_reads_the_switch(tmp_path, caplog, text, expected, warned):
    _with_rules(tmp_path, text)
    assert ConfigManager(tmp_path).get_scan_config()["js_workspaces"] is expected
    message = "scan.js_workspaces should be true or false, using the default value (true)"
    assert any(message in record.getMessage() for record in caplog.records) is warned


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_on_differs_from_off_and_off_gives_main_s_outputs(description, tmp_path):
    on = write_project(description, tmp_path / "on")
    off = _with_rules(write_project(description, tmp_path / "off"), OFF)
    found_off = outputs(off, description)
    assert outputs(on, description) != found_off  # every description has an import the rule resolves
    assert graph_outputs(found_off) == MAIN_OUTPUTS[description.name]
    assert sorted(MAIN_OUTPUTS) == sorted(item.name for item in DESCRIPTIONS)


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_off_gives_the_outputs_of_the_project_without_its_declarations(description, tmp_path):
    """The project without its declarations on the default path, the switch not written (it equals main's outputs:
    the comparison with main of the stream's report)"""
    off = _with_rules(write_project(description, tmp_path / "off"), OFF)
    plain = write_project(_undeclared(description), tmp_path / "plain")
    assert outputs(off, description) == outputs(plain, description)
    scans = [Headrace(str(root)).scan_project() for root in (off, plain)]
    assert "js_workspaces" not in scans[0] and "js_workspace_packages" not in scans[0]
    assert scans[0]["subprojects"] == scans[1]["subprojects"]


def test_off_resolves_nothing_by_a_workspace_name_on_any_path(tmp_path, caplog):
    root = _with_rules(write_project(LIST_FORM, tmp_path), OFF)
    (root / "packages" / "utils" / "package.json").write_text('{"name": ', encoding="utf-8")
    guard = Headrace(str(root))
    assert guard.dep_checker.layer_of_import("apps/web/src/main.ts", "@acme/ui", None) == "unknown"
    assert tool(guard, "check_dependency", source="apps/web/src/main.ts", target="@acme/ui")["target_layer"] == "unknown"
    assert tool(guard, "dependency_report", detail="summary")["summary"]["total_cycles"] == 0
    assert not [record for record in caplog.records if "cannot parse" in record.getMessage()]
    scoped = _with_rules(write_project(LIST_FORM, tmp_path / "scoped"), OFF + 'scope: ["apps/**"]\n')
    assert Headrace(str(scoped)).dep_checker.layer_of_import("apps/web/src/main.ts", "@acme/ui",
                                                           Headrace(str(scoped)).project_map) == "unknown"


def test_the_scan_result_names_how_many_workspace_packages_it_resolves(tmp_path):
    guard = Headrace(str(write_project(LIST_FORM, tmp_path / "on")))
    scan = guard.scan_project()
    assert scan["js_workspace_packages"] == len(scan["js_workspaces"]["packages"]) == 5
    # scan_project's summary carries it right after subprojects (the lead's ruling of 2026-11-25), and so does full
    summary = tool(guard, "scan_project")
    assert summary["js_workspace_packages"] == 5 and "js_workspace_packages" not in summary["omitted"]
    assert list(summary).index("js_workspace_packages") == list(summary).index("subprojects") + 1
    assert tool(guard, "scan_project", detail="full")["js_workspace_packages"] == 5
    assert tool(guard, "scan_project", path="apps")["js_workspace_packages"] == 5
    plain = write_files(tmp_path / "plain", {"package.json": {"name": "p"}, "a.js": "export {};\n"})
    assert "js_workspace_packages" not in Headrace(str(plain)).scan_project()
    assert "js_workspace_packages" not in tool(Headrace(str(plain)), "scan_project")


def test_the_rules_schema_holds_the_key(tmp_path):
    from headrace.config_schema import rules_schema
    scan = rules_schema()["properties"]["scan"]["properties"]
    assert scan["js_workspaces"]["type"] == "boolean"
    assert json.dumps(scan["js_workspaces"]).count("default") <= 1
