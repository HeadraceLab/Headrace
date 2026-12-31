"""The published description of graph.json (rulings F5 and F7 (c) of brief r0-graph): the attribute tables of
docs/GRAPH_JSON.md name exactly the properties of docs/graph-json/graph-v1.schema.json, the format number the
documents and the schema state is GRAPH_JSON_FORMAT, and GUIDE.md's section names the number and points to the
document."""
import json
import re
from pathlib import Path

import pytest

from headrace.graph_json_format import GRAPH_JSON_FORMAT

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "GRAPH_JSON.md"
SCHEMA = ROOT / "docs" / "graph-json" / "graph-v1.schema.json"
DOCUMENTS = ("docs/GUIDE.md", "docs/API.md", "docs/GRAPH_JSON.md")
# heading of a table in docs/GRAPH_JSON.md -> the path of its object in the schema
TABLES = {"Top level": (), "The graph object": ("$defs", "graph"), "Nodes": ("$defs", "node"),
          "Links": ("$defs", "link"), "The cycles mark": ("$defs", "cycles"),
          "The cut of the edges": ("$defs", "edges_cut"), "The records of the cut": ("$defs", "recorded_cut")}
ROW_NAME = re.compile(r"^\| `([^`]+)` \|")


def _text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def table_names(text: str, heading: str) -> list:
    """The names in the first column of the table under the heading (### or ##) of that title"""
    match = re.search(rf"^#+ {re.escape(heading)}\n(.*?)(?=^#)", text + "\n#", re.S | re.M)
    assert match, f"no heading {heading!r} in docs/GRAPH_JSON.md"
    return [m.group(1) for line in match.group(1).splitlines() for m in [ROW_NAME.match(line)] if m]


def schema_names(schema: dict, path: tuple) -> list:
    node = schema
    for key in path:
        node = node[key]
    return list(node["properties"])


@pytest.mark.parametrize("heading", sorted(TABLES))
def test_each_table_names_exactly_the_properties_of_the_schema(heading):
    names = table_names(DOC.read_text(encoding="utf-8"), heading)
    assert len(names) == len(set(names))
    assert sorted(names) == sorted(schema_names(json.loads(SCHEMA.read_text(encoding="utf-8")), TABLES[heading]))


def test_a_missing_or_extra_row_is_found():
    text = "## Nodes\n\n| Attribute | Type |\n|---|---|\n| `id` | string |\n| `later` | string |\n\n## Next\n"
    assert table_names(text, "Nodes") == ["id", "later"]
    assert sorted(table_names(text, "Nodes")) != sorted(schema_names(json.loads(SCHEMA.read_text(encoding="utf-8")),
                                                                     TABLES["Nodes"]))


def format_numbers(text: str) -> list:
    """Every format number a text states: "format": N in JSON, and format N or format number N in prose"""
    return [int(n) for n in re.findall(r'"format": (\d+)|\bformat (?:number )?(\d+)\b', text) for n in n if n]


@pytest.mark.parametrize("doc", DOCUMENTS)
def test_the_documents_state_the_format_number_of_the_program(doc):
    numbers = format_numbers(_text(doc))
    assert numbers and set(numbers) == {GRAPH_JSON_FORMAT}, numbers


def test_the_schema_states_the_format_number_of_the_program():
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    assert schema["$defs"]["graph"]["properties"]["format"]["const"] == GRAPH_JSON_FORMAT
    assert format_numbers(schema["title"]) == [GRAPH_JSON_FORMAT]


def test_a_wrong_number_is_found():
    assert format_numbers('the export carries "format": 2 and is format 3 (format number 4)') == [2, 3, 4]


def test_the_readme_section_names_the_number_and_points_to_the_document():
    section = re.search(r"^## graph\.json interoperability\n(.*?)^## ", _text("docs/GUIDE.md"), re.S | re.M).group(1)
    assert "docs/GRAPH_JSON.md" in section and f"format {GRAPH_JSON_FORMAT}" in section


def test_the_description_states_the_rule_of_the_number():
    text = " ".join(DOC.read_text(encoding="utf-8").split())
    assert ("Within one format number no attribute is removed or renamed and none changes its meaning; attributes may "
            "be added, and a reader ignores the ones it does not know; any other change raises the number.") in text


def test_the_description_sets_the_diagram_json_apart_and_lists_the_rules_of_today():
    """The number describes the export; the diagram JSON of the Python API is a shape of its own without a number;
    rule is a name, with the three Headrace writes today"""
    text = " ".join(DOC.read_text(encoding="utf-8").split())
    assert "`DepGraph.to_json()`) is the diagram's own data, in a shape of its own" in text
    assert "without a format number" in text
    assert "Headrace writes three today: `rust_ancestor`" in text and "other names within format 1" in text


# Which imports that reach no project file keep their string as the target (sync_graph._import_links through
# ImportResolver.keeps_unresolved): every Python, JavaScript/TypeScript and Go import, one of the project's own among
# them, so the document may not say that only an import outside the project keeps it (review of the R0 batch, F-M1)
MISSING_OWN_MODULE = {"pyproject.toml": "", "pkg/__init__.py": "", "pkg/b.py": "def b():\n    return 1\n",
                      "pkg/c.py": "import pkg.gone\nfrom . import b\nfrom .missing import z\n"}
DOC_KEEPS = ("keeps a string as its target, which is no node, in these cases: every Python, JavaScript/TypeScript and "
             "Go import, an import of the project's own among them (a Python `import pkg.gone` or "
             "`from .missing import z`, a Go import under the module path of `go.mod`, a JS/TS import of a workspace "
            "package's name whose entry is build output outside the scan, a JS/TS import through an alias whose targets "
            "name no scanned file, such as Angular's `dist/my-lib`); every C++ include;")
README_KEEPS = ("keeps its string as the target for every Python, JavaScript/TypeScript, and Go import (an import of "
                "the project's own among them) and every C++ include,")


def test_a_python_import_of_a_missing_module_of_the_project_keeps_its_string(tmp_path):
    from headrace import Headrace
    from headrace.sync import SyncManager
    for rel, text in MISSING_OWN_MODULE.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    assert SyncManager(str(tmp_path)).export(Headrace(str(tmp_path), language="python")).success
    graph = json.loads((tmp_path / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    links = {(link["source"], link["target"]) for link in graph["links"] if link["relation"] == "imports"}
    assert links == {("pkg/c.py", "pkg.gone"), ("pkg/c.py", "pkg/b.py"), ("pkg/c.py", ".missing")}
    doc = " ".join(DOC.read_text(encoding="utf-8").split())
    assert DOC_KEEPS in doc and "when it stands for something outside the project, and so does" not in doc
    readme = " ".join(_text("docs/GUIDE.md").split())
    assert README_KEEPS in readme and "where the resolver counts it as external" not in readme
