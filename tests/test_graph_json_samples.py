"""The sample exports and the schema of graph.json format 1 (rulings F6 and F7 (a) of brief r0-graph).

docs/graph-json/samples/export/ holds real exports of the small projects of PROJECTS, each stored with the tool's
version replaced by SAMPLE_VERSION. Each project is rebuilt and exported here and compared with its sample apart from
the version, so a sample cannot drift from the program; every sample and every fresh export is valid against
docs/graph-json/graph-v1.schema.json (checked with headrace.json_schema_subset), which uses only the keywords of that
subset. To refresh the samples after a deliberate change of the export, run
    PYTHONPATH=src python tests/test_graph_json_samples.py
"""
import json
import re
import sys
import tempfile
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.sync import SyncManager
from headrace.visible import CONTROL_CLASS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from headrace.json_schema_subset import KEYWORDS, errors  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GRAPH_JSON_DOCS = ROOT / "docs" / "graph-json"
SCHEMA = GRAPH_JSON_DOCS / "graph-v1.schema.json"
SAMPLES = GRAPH_JSON_DOCS / "samples" / "export"
SAMPLE_VERSION = "<version>"
REFRESH = "PYTHONPATH=src python tests/test_graph_json_samples.py"

PROJECTS = {
    # Functions, an import of a project file and an import of the standard library (kept as its string)
    "python": ("python", {
        "pkg/__init__.py": "",
        "pkg/models.py": "class User:\n    pass\n\n\ndef make_user():\n    return User()\n",
        "pkg/service.py": ("import json\n\nfrom pkg.models import make_user\n\n\ndef run():\n"
                           "    return json.dumps(make_user())\n\n\ndef stop():\n    return None\n"),
    }),
    # Two marks of kind edge: an edge to the file of an ancestor module, and an edge only test code makes
    "rust": ("rust", {
        "Cargo.toml": '[package]\nname = "demo"\nversion = "0.1.0"\nedition = "2021"\n',
        "src/lib.rs": "pub mod drift;\nmod a;\nmod b;\n",
        "src/drift.rs": "mod cochange;\npub use cochange::finish;\npub fn slope() {}\n",
        "src/drift/cochange.rs": "use super::slope;\npub fn finish() {}\n",
        "src/a.rs": "use crate::b::x;\npub fn y() { x() }\n",
        "src/b.rs": "pub fn x() {}\n#[cfg(test)]\nmod tests {\n    use crate::a::y;\n}\n",
    }),
    # A pair of marks of kind with_reverse (headers that include each other only under exclusive #if conditions),
    # a real cycle through one link of the pair, and a standard header kept as its string
    "cpp": ("cpp", {
        "CMakeLists.txt": "project(app CXX)\n",
        ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
        "src/main.cpp": "#include <vector>\n#include <app/logger.h>\n\nint main() { return 0; }\n",
        "include/app/logger.h": '#pragma once\n#ifdef APP_HEADER_ONLY\n#include "logger-inl.h"\n#endif\n',
        "include/app/logger-inl.h": ('#pragma once\n#ifndef APP_HEADER_ONLY\n#include <app/logger.h>\n#endif\n'
                                     '#include "sink.h"\n'),
        "include/app/sink.h": '#pragma once\n#include "logger.h"\n',
    }),
}


def export_of(name: str, root: Path) -> dict:
    """The export of project name, built under root, with the version replaced by SAMPLE_VERSION"""
    language, files = PROJECTS[name]
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    assert SyncManager(str(root)).export(Headrace(str(root), language=language)).success
    data = json.loads((root / ".headrace" / "graph.json").read_text(encoding="utf-8"))
    data["graph"]["version"] = SAMPLE_VERSION
    return data


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _keywords(node, found: set) -> set:
    """The keywords of every schema node of the schema (property names and $defs names are no keywords)"""
    if isinstance(node, dict):
        found.update(node)
        for key, value in node.items():
            children = value.values() if key in ("properties", "$defs") and isinstance(value, dict) else [value]
            for child in children:
                if isinstance(child, dict) and key not in ("const", "enum"):
                    _keywords(child, found)
    return found


def test_the_schema_uses_only_the_keywords_of_the_subset():
    assert _keywords(_load(SCHEMA), set()) <= KEYWORDS
    assert errors({}, {"properties": {}}) == []


def test_the_keyword_walk_finds_a_keyword_outside_the_subset():
    schema = {"$defs": {"node": {"properties": {"id": {"oneOf": [{"type": "string"}]}}}}}
    assert _keywords(schema, set()) - KEYWORDS == {"oneOf"}


def test_every_sample_has_its_project():
    assert sorted(path.stem for path in SAMPLES.glob("*.json")) == sorted(PROJECTS)


@pytest.mark.parametrize("name", sorted(PROJECTS))
def test_the_sample_is_the_export_of_its_project(tmp_path, name):
    fresh = export_of(name, tmp_path)
    assert fresh == _load(SAMPLES / f"{name}.json"), (
        f"docs/graph-json/samples/export/{name}.json differs from the export of its project; if the export changed on "
        f"purpose, refresh the samples with: {REFRESH}")


@pytest.mark.parametrize("name", sorted(PROJECTS))
def test_the_sample_and_the_fresh_export_are_valid_against_the_schema(tmp_path, name):
    schema = _load(SCHEMA)
    assert errors(_load(SAMPLES / f"{name}.json"), schema) == []
    assert errors(export_of(name, tmp_path), schema) == []


def test_the_samples_hold_every_kind_of_node_relation_and_mark():
    samples = [_load(path) for path in sorted(SAMPLES.glob("*.json"))]
    assert {node["kind"] for data in samples for node in data["nodes"]} == {"file", "function"}
    assert {link["relation"] for data in samples for link in data["links"]} == {"contains", "imports"}
    assert {(link["cycles"]["skip"], link["cycles"]["rule"]) for data in samples for link in data["links"]
            if "cycles" in link} == {("edge", "rust_ancestor"), ("edge", "rust_test_only"),
                                     ("with_reverse", "cpp_exclusive_if")}


@pytest.mark.parametrize("change, place", [
    (lambda d: d["graph"].update(format=2), "/graph/format"),
    (lambda d: d["nodes"][0].update(kind="class"), "/nodes/0/kind"),
    (lambda d: d["links"][0].pop("relation"), "/links/0"),
    (lambda d: d["links"][-1].update(cycles={"skip": "pair", "rule": "cpp_exclusive_if"}), "/links/"),
    (lambda d: d.update(directed=False), "/directed"),
])
def test_the_schema_refuses_an_export_that_is_not_format_1(change, place):
    data = _load(SAMPLES / "cpp.json")
    change(data)
    found = errors(data, _load(SCHEMA))
    assert found and all(error.startswith(place) for error in found), found


def test_the_schema_allows_attributes_it_does_not_name():
    data = _load(SAMPLES / "rust.json")
    data["graph"]["later"] = 1
    for item in data["nodes"] + data["links"]:
        item["later"] = [True]
    data["later"] = {}
    assert errors(data, _load(SCHEMA)) == []


def test_a_mark_may_name_a_rule_of_a_later_version_but_not_a_new_kind():
    """skip is an enumeration (a new kind is a new format); rule names the reason, and a new name may appear within
    format 1, since a reader goes by the kind alone"""
    data = _load(SAMPLES / "rust.json")
    marked = [link for link in data["links"] if "cycles" in link]
    marked[0]["cycles"]["rule"] = "a_later_rule"
    assert errors(data, _load(SCHEMA)) == []
    marked[0]["cycles"]["rule"] = 1
    assert errors(data, _load(SCHEMA)) != []


@pytest.mark.parametrize("generator, valid", [
    ("x", True), ("p" * 100, True), ("a producer 2.0 (äöü)", True), ("headrace", True),
    ("", False), ("p" * 101, False), ("a\tb", False), ("line\n", False), ("\x7f", False), ("a\u2028b", False), ("a\ud800", False),
    (None, False), (1, False),
], ids=["one", "hundred", "non-ascii", "headrace", "empty", "101", "tab", "final-line-break", "delete", "line-separator",
        "surrogate", "null", "number"])
def test_the_generator_is_a_string_of_1_to_100_characters_without_a_control_character(generator, valid):
    """The designer's answer P5 of 2026-11-29: a producer writes its own name; the cell was the constant headrace.
    Mutant: the constant again, or no pattern"""
    data = _load(SAMPLES / "python.json")
    data["graph"]["generator"] = generator
    found = errors(data, _load(SCHEMA))
    assert (found == []) is valid, found
    assert all(error.startswith("/graph/generator: ") for error in found)


def test_the_generator_refuses_exactly_the_control_characters_of_the_program():
    """The class of the generator's pattern is the program's one character rule (visible.CONTROL_CLASS), compared over
    every code point"""
    pattern = _load(SCHEMA)["$defs"]["graph"]["properties"]["generator"]["pattern"]
    assert pattern.startswith("^[^") and pattern.endswith("]*$")
    every = "".join(map(chr, range(0x110000)))
    assert re.findall("[" + pattern[3:-3] + "]", every) == re.findall(CONTROL_CLASS, every)


def refresh_samples() -> None:
    """Rewrite every sample from a fresh export of its project (the module run as a script)"""
    SAMPLES.mkdir(parents=True, exist_ok=True)
    for name in sorted(PROJECTS):
        with tempfile.TemporaryDirectory() as directory:
            data = export_of(name, Path(directory))
        (SAMPLES / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    refresh_samples()
