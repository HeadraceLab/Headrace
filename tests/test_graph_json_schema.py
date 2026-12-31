"""The schema headrace graph validate checks against is the published one: graph_json_schema.TEXT is the text of
docs/graph-json/graph-v1.schema.json, and Headrace's own export is valid against it (the samples' test rebuilds them)."""
import json

from _graph_validate import EXPORTS, ROOT
from headrace.graph_json_schema import SCHEMA, TEXT
from headrace.json_schema_subset import errors

PUBLISHED = ROOT / "docs" / "graph-json" / "graph-v1.schema.json"


def test_the_program_carries_the_published_schema():
    assert TEXT == PUBLISHED.read_text(encoding="utf-8")


def test_the_generator_cell_is_that_of_the_designers_answer_p5():
    cell = SCHEMA["$defs"]["graph"]["properties"]["generator"]
    assert (cell["type"], cell["minLength"], cell["maxLength"], "const" in cell) == ("string", 1, 100, False)


def test_every_export_sample_is_valid_against_the_program_schema():
    for path in sorted(EXPORTS.glob("*.json")):
        assert errors(json.loads(path.read_text(encoding="utf-8")), SCHEMA) == [], path
