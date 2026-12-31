"""The switch of the JS/TS import aliases (the designer's answer 38 of 2026-11-27, "A and (ii)"): scan.js_aliases, true
by default, the twin of scan.js_workspaces (one row of the key table, the shared rules file only, a wrong value read
as the default with a warning). With false no alias source is read (the paths and baseUrl of tsconfig.json and
jsconfig.json, with the files they extend and the configurations they reference, and the imports of package.json),
so a bare name resolves as it did before the alias reader: the outputs of a project with the switch off are main's
outputs before the aliases (tests/_js_alias_main_outputs.json, recorded on main edf61710) and the outputs of the same
project with its alias declarations removed. A project without aliases sees no change. The stated exception (an
alias that is also a workspace package's name follows the alias first) is held by its behaviour.
"""
import json
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.config import ConfigManager
from headrace.config_keys import SHARED, row

from _js_alias_cases import DESCRIPTIONS, NEXT, ORDER, VITEONLY, undeclared
from _js_workspace_cases import DESCRIPTIONS as WORKSPACE_DESCRIPTIONS
from _js_workspace_projects import graph_outputs, outputs, tool, write_files, write_project

import _changelog

OFF = "scan:\n  js_aliases: false\n"
WARNING = "scan.js_aliases should be true or false, using the default value (true)"
MAIN_OUTPUTS = json.loads(Path(__file__).with_name("_js_alias_main_outputs.json").read_text(encoding="utf-8"))


def _with_rules(root, text: str):
    rules = root / ".headrace" / "rules.yaml"
    rules.parent.mkdir(parents=True, exist_ok=True)
    rules.write_text((rules.read_text(encoding="utf-8") if rules.exists() else "") + text, encoding="utf-8")
    return root


def _edges(root):
    guard = Headrace(str(root))
    return sorted(guard._checker.file_import_edges(guard.scan_project()))


def test_the_key_is_one_row_of_the_table_shared_only_on_by_default():
    key = row("scan.js_aliases")
    assert (key.kind, key.default, key.scope, key.families) == ("bool", True, SHARED, ("js",))
    assert key.doc == row("scan.js_workspaces").doc


@pytest.mark.parametrize("text, expected, warned", [
    ("", True, False), (OFF, False, False), ("scan:\n  js_aliases: true\n", True, False),
    ("scan:\n  js_aliases: maybe\n", True, True), ("scan:\n  js_aliases: null\n", True, False),
    ("scan:\n  js_workspaces: false\n", True, False)])
def test_the_scan_section_reads_the_switch(tmp_path, caplog, text, expected, warned):
    _with_rules(tmp_path, text)
    scan = ConfigManager(tmp_path).get_scan_config()
    assert scan["js_aliases"] is expected
    assert any(WARNING in record.getMessage() for record in caplog.records) is warned


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_off_gives_main_s_outputs_and_those_of_the_project_without_its_alias_declarations(description, tmp_path):
    off = _with_rules(write_project(description, tmp_path / "off"), OFF)
    found = outputs(off, description)
    assert graph_outputs(found) == MAIN_OUTPUTS[description.name]
    plain = undeclared(description)
    assert found == outputs(write_project(plain, tmp_path / "plain"), plain)


@pytest.mark.parametrize("description", DESCRIPTIONS, ids=[item.name for item in DESCRIPTIONS])
def test_on_differs_from_off_wherever_an_alias_gives_a_file(description, tmp_path):
    on = write_project(description, tmp_path / "on")
    off = _with_rules(write_project(description, tmp_path / "off"), OFF)
    if description is VITEONLY:  # an alias only the bundler declares: nothing is read either way
        assert outputs(on, description) == outputs(off, description)
    else:
        assert outputs(on, description) != outputs(off, description)


def _alias_reads(monkeypatch):
    """The paths the alias reader reads (js_aliases.read_repository_file, the one reader of repository files and its
    one way to read a file)"""
    from headrace import js_aliases
    opened = []
    real = js_aliases.read_repository_file

    def read(root, rel, *args, **kwargs):
        opened.append(Path(rel).name)
        return real(root, rel, *args, **kwargs)
    monkeypatch.setattr(js_aliases, "read_repository_file", read)
    return opened


def test_off_reads_no_alias_source(tmp_path, caplog, monkeypatch):
    """No alias source is opened on the way of a scan or a check, the cache signature's included: neither a
    configuration file, nor the file it extends, nor the one it references, nor package.json for its imports; the scan
    result holds no js_aliases, and no warning names a configuration that cannot be parsed"""
    files = {"tsconfig.json": {"extends": "./base.json", "references": [{"path": "./app"}]},
             "base.json": {"compilerOptions": {"paths": {"@/*": ["./src/*"]}}},
             "app/tsconfig.json": {"compilerOptions": {"baseUrl": "."}},
             "package.json": {"name": "p", "imports": {"#a": "./src/a.ts"}},
             "src/a.ts": 'import b from "@/b";\nimport c from "#a";\n', "src/b.ts": "export {};\n"}
    opened = _alias_reads(monkeypatch)
    on = write_files(tmp_path / "on", files)
    guard = Headrace(str(on))
    guard.scan_project()
    guard.check_file("src/a.ts")
    assert {"tsconfig.json", "base.json", "package.json"} <= set(opened)
    opened.clear()
    off = write_files(tmp_path / "off", dict(files, **{".headrace/rules.yaml": OFF}))
    guard = Headrace(str(off))
    scan = guard.scan_project()
    guard.check_file("src/a.ts")
    (off / "src" / "b.ts").write_text("export const b = 1;\n", encoding="utf-8")
    guard.scan_project()
    assert opened == [] and "js_aliases" not in scan
    root = _with_rules(write_project(NEXT, tmp_path / "next"), OFF)
    (root / "tsconfig.json").write_text("{ not json", encoding="utf-8")
    assert "js_aliases" not in Headrace(str(root)).scan_project()
    assert not [record for record in caplog.records if "tsconfig.json" in record.getMessage()]
    baseurl = write_files(tmp_path / "baseurl", {"jsconfig.json": {"compilerOptions": {"baseUrl": "src"}},
                                                 "src/a.js": 'import b from "b";\n', "src/b.js": "export {};\n",
                                                 ".headrace/rules.yaml": OFF})
    assert "js_aliases" not in Headrace(str(baseurl)).scan_project() and _edges(baseurl) == []


def test_an_alias_that_is_a_workspace_name_comes_first_and_off_gives_the_workspace_package(tmp_path):
    """The one stated exception to "the workspace package is chosen wherever else the name exists" (CONFIG.md section
    2), held by its behaviour: the paths key shared wins over the workspace package shared; off, the package"""
    on = _edges(write_project(ORDER, tmp_path / "on"))
    assert ("app/main.ts", "aliased/index.ts") in on and ("app/main.ts", "aliased/x.ts") in on
    off = _edges(_with_rules(write_project(ORDER, tmp_path / "off"), OFF))
    assert ("app/main.ts", "packages/shared/index.ts") in off and ("app/main.ts", "packages/shared/x.ts") in off
    assert not [edge for edge in off if edge[1].startswith("aliased/")]
    config = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    workspace_item = next(line for line in config.splitlines()
                          if line.startswith("   - JS/TS imports of a workspace package's name resolve"))
    assert "the workspace package is chosen wherever else the name exists" in workspace_item
    assert "with one exception, the project's own aliases (the previous item), which come first" in workspace_item


def test_off_without_scan_results_resolves_no_alias(tmp_path):
    """The fallback resolution of a checker without scan results reads the switch as the scan does"""
    on = Headrace(str(write_project(NEXT, tmp_path / "on")))
    assert on.dep_checker.layer_of_import("src/lib/db.ts", "@/components/Button", None) == "components"
    off = Headrace(str(_with_rules(write_project(NEXT, tmp_path / "off"), OFF)))
    assert off.dep_checker.layer_of_import("src/lib/db.ts", "@/components/Button", None) == "unknown"
    assert tool(off, "check_dependency", source="src/lib/db.ts",
                target="@/components/Button")["target_layer"] == "unknown"


def test_a_change_of_the_value_parses_the_project_again(tmp_path):
    """A guard reads the rules when it starts: the next guard on the same project, with the caches of the first on
    disk, follows the new value in both directions"""
    root = write_project(NEXT, tmp_path)
    on = _edges(root)
    assert on
    rules = root / ".headrace" / "rules.yaml"
    text = rules.read_text(encoding="utf-8")
    rules.write_text(text + OFF, encoding="utf-8")
    assert _edges(root) == []
    rules.write_text(text + "scan:\n  js_aliases: true\n", encoding="utf-8")
    assert _edges(root) == on


@pytest.mark.parametrize("description", WORKSPACE_DESCRIPTIONS, ids=[item.name for item in WORKSPACE_DESCRIPTIONS])
def test_a_project_without_aliases_sees_no_change(description, tmp_path):
    on = write_project(description, tmp_path / "on")
    off = _with_rules(write_project(description, tmp_path / "off"), OFF)
    assert outputs(on, description) == outputs(off, description)


def test_rules_check_accepts_the_key_and_reports_a_wrong_value_as_for_the_twin(tmp_path):
    from headrace.cli_rules import lint_rules
    root = write_project(NEXT, tmp_path / "off")
    _with_rules(root, OFF)
    assert not [item for item in lint_rules(root) if "js_aliases" in item["message"]]
    wrong = _with_rules(write_project(NEXT, tmp_path / "wrong"), "scan:\n  js_aliases: maybe\n")
    # as for scan.js_workspaces, the loader's message is one of the rules file's problems
    twin = WARNING.replace("js_aliases", "js_workspaces")
    _with_rules(wrong, "  js_workspaces: maybe\n")
    found = lint_rules(wrong)
    assert [item["level"] for item in found if WARNING in item["message"]] == \
        [item["level"] for item in found if twin in item["message"]] == ["error"]


def test_the_rules_schema_holds_the_key():
    from headrace.config_schema import rules_schema
    scan = rules_schema()["properties"]["scan"]["properties"]
    assert scan["js_aliases"]["type"] == "boolean" and scan["js_aliases"]["default"] is True
    assert scan["js_aliases"]["description"] == scan["js_workspaces"]["description"]


def test_check_follows_the_switch(tmp_path, monkeypatch, capsys):
    root = _with_rules(write_project(NEXT, tmp_path), OFF)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--no-baseline"])
    cli.main()
    assert "Layer violations by pair" not in capsys.readouterr().out


def test_the_switch_is_documented_as_built():
    root = Path(__file__).resolve().parent.parent
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    section = config.split("## 13. Scan settings (`scan`)", 1)[1].split("\n## ", 1)[0]
    assert "| `js_aliases` | Boolean | `true` | Whether the import aliases a JS/TS project declares resolve" in section
    assert WARNING in section and "  js_aliases: true   # the JS/TS import aliases resolve" in section
    assert section.count("`headrace init --force` writes a new rules file and reads no key of the one it replaces, so "
                         "the switch does not reach it, and the new file has the switch at its default (on)") == 2
    step = next(line for line in config.splitlines()
                if line.startswith("   - JS/TS imports through the aliases the project declares resolve"))
    assert "`scan: {js_aliases: false}` turns the aliases off (section 13)" in step
    assert "`scan: {js_aliases: false}` in the rules file turns the aliases off" in (root / "docs/GUIDE.md").read_text(
        encoding="utf-8")
    assert "the key is present only when `scan.js_aliases` is on (the default; CONFIG.md section 13)" in (
        root / "docs" / "API.md").read_text(encoding="utf-8")
    # an entry of every Added subsection above [0.1.2], read by name (tests/_changelog.py)
    added = _changelog.entries(_changelog.since("internal 0.1.2", "Added"))
    assert any(entry.startswith("- `scan.js_aliases` (the shared rules file only, true by default) switches")
               for entry in added)


def test_a_scanner_of_another_root_takes_the_switch(tmp_path):
    """The base side of the commit-time cycle check scans an extraction of a revision under the project's rules"""
    from headrace.scan_cache import infos_at
    from headrace.scanning import ProjectScanning
    project, other = write_project(NEXT, tmp_path / "project"), write_project(NEXT, tmp_path / "other")
    for switch, held in ((False, False), (True, True)):
        scanning = ProjectScanning(project, "typescript", gitignore=None, js_aliases=switch)
        scanner = scanning.scanner_at(other)
        assert ("js_aliases" in scanning.map_of_infos(infos_at(scanner, {}), scanner)) is held


def test_the_project_scanner_s_own_scan_takes_the_switch(tmp_path):
    from headrace.scanner import ProjectScanner
    scanner = ProjectScanner(write_project(NEXT, tmp_path), languages=("typescript",), gitignore=None)
    assert "js_aliases" in scanner.scan()
    scanner.js_aliases = False
    assert "js_aliases" not in scanner.scan()
