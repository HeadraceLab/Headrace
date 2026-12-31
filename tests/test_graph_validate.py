"""headrace graph validate <file> (the second-opinion design's section 5 with the designer's answers P5, P6 and A4): the
four outcomes in both formats, the samples of docs/graph-json/, the three rules a schema cannot state, the first-50
cut, the size cap, the byte-order mark and the note on a producer's cycles marks.

The plain mode, the paths (outside any project, a directory, a link, an unreadable file) and the usage errors are in
tests/test_cli_graph.py."""
import json
from pathlib import Path

import pytest

from _graph_validate import EXPORTS, READER, run, sample, write
from headrace import graph_validate


@pytest.mark.parametrize("name", ["cpp", "python", "rust"])
def test_every_export_sample_is_valid(name, tmp_path):
    path = EXPORTS / f"{name}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    nodes, links = len(data["nodes"]), len(data["links"])
    assert run("graph", "validate", str(path)) == (
        0, f"✅ {path} is graph.json format 1: {nodes} nodes, {links} links\n")
    code, out = run("graph", "validate", str(path), "--format", "json")
    assert code == 0 and json.loads(out) == {
        "file": str(path), "valid": True, "format": 1, "generator": "headrace", "nodes": nodes, "links": links,
        "problems": [], "problems_total": 0, "notes": []}


# The reader samples (docs/graph-json/samples/reader/): what the readers accept is more than format 1
READER_VALID = {
    "byte-order-mark.json": False, "edges-key.json": False, "index.json": False, "headrace-format-1.json": True,
    "headrace-format-not-a-number.json": False, "headrace-newer-format.json": False, "headrace-no-format.json": False,
    "non-finite-number.json": False, "other-tool-with-marks.json": False, "type-for-relation.json": False,
    "unknown-attributes.json": True,
}  # byte-order-mark.json is a small file of another tool; the mark itself: test_a_byte_order_mark_is_accepted


def test_every_reader_sample_is_named():
    assert sorted(path.name for path in READER.glob("*.json")) == sorted(READER_VALID)


@pytest.mark.parametrize("name", sorted(READER_VALID))
def test_a_reader_sample_is_format_1_or_not(name):
    code, out = run("graph", "validate", str(READER / name), "--format", "json")
    assert (code, json.loads(out)["valid"]) == ((0, True) if READER_VALID[name] else (1, False))


def test_not_valid_names_each_problem_at_its_place(tmp_path):
    data = sample("cpp")
    data["links"][0]["relation"] = "calls"
    del data["nodes"][1]["kind"]
    path = write(tmp_path / "out.json", data)
    assert run("graph", "validate", str(path)) == (1, (
        f"❌ {path} is not graph.json format 1: 2 problems\n"
        "  nodes[1]: required property kind is missing\n"
        "  links[0].relation: is 'calls', not one of contains, imports\n"))
    code, out = run("graph", "validate", str(path), "--format", "json")
    assert code == 1 and json.loads(out) == {
        "file": str(path), "valid": False, "format": 1, "generator": "headrace", "nodes": 5, "links": 7,
        "problems": [{"at": "nodes[1]", "message": "required property kind is missing"},
                     {"at": "links[0].relation", "message": "is 'calls', not one of contains, imports"}],
        "problems_total": 2, "notes": []}


def test_one_problem_is_singular_and_the_top_level_is_named(tmp_path):
    path = write(tmp_path / "a.json", [1])
    assert run("graph", "validate", str(path)) == (
        1, f"❌ {path} is not graph.json format 1: 1 problem\n  top level: is an array, not an object\n")
    code, out = run("graph", "validate", str(path), "--format", "json")
    assert json.loads(out) == {"file": str(path), "valid": False, "format": None, "generator": None, "nodes": None,
                               "links": None, "problems": [{"at": "top level", "message": "is an array, not an object"}],
                               "problems_total": 1, "notes": []}


@pytest.mark.parametrize("content, reason", [
    ("{bad", "Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"),
    ('{"weight": NaN}', "NaN is not JSON"),
    ('{"weight": -Infinity}', "-Infinity is not JSON"),
    (b"\xff\xfe{}", "'utf-8' codec can't decode byte 0xff in position 0: invalid start byte"),
    ("", "Expecting value: line 1 column 1 (char 0)"),
], ids=["syntax", "nan", "infinity", "not-utf-8", "empty"])
def test_no_json_is_the_sentence_of_visualize(content, reason, tmp_path):
    path = tmp_path / "g.json"
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    message = f"graph.json cannot be parsed: {path} ({reason})"
    assert run("graph", "validate", str(path)) == (1, f"❌ {message}\n")
    code, out = run("graph", "validate", str(path), "--format", "json")
    assert code == 1 and json.loads(out) == {
        "file": str(path), "valid": False, "format": None, "generator": None, "nodes": None, "links": None,
        "problems": [{"at": None, "message": message}], "problems_total": 1, "notes": []}


def test_a_missing_file_is_the_sentence_of_visualize(tmp_path):
    path = tmp_path / "none.json"
    assert run("graph", "validate", str(path)) == (1, f"❌ graph.json does not exist: {path}\n")
    code, out = run("graph", "validate", str(path), "--format", "json")
    assert code == 1 and json.loads(out)["problems"] == [
        {"at": None, "message": f"graph.json does not exist: {path}"}]


def test_node_ids_are_unique(tmp_path):
    data = sample("python")
    data["nodes"].append(dict(data["nodes"][0]))
    path = write(tmp_path / "g.json", data)
    first = data["nodes"][0]["id"]
    assert run("graph", "validate", str(path)) == (1, (
        f"❌ {path} is not graph.json format 1: 1 problem\n  nodes[6].id: '{first}' is the id of nodes[0] too\n"))


def test_a_link_to_a_node_whose_kind_the_schema_refuses_is_left_to_the_schema(tmp_path):
    data = sample("python")
    for node in data["nodes"]:
        node["kind"] = "module"
    result = json.loads(run("graph", "validate", str(write(tmp_path / "g.json", data)), "--format", "json")[1])
    assert {problem["at"] for problem in result["problems"]} == {f"nodes[{n}].kind" for n in range(6)}


def test_every_link_starts_at_a_file_node(tmp_path):
    data = sample("python")
    function = next(node["id"] for node in data["nodes"] if node["kind"] == "function")
    data["links"][-1]["source"] = function
    data["links"].append(dict(data["links"][0], source="gone.py"))
    path = write(tmp_path / "g.json", data)
    assert run("graph", "validate", str(path))[1].splitlines()[1:] == [
        f"  links[4].source: '{function}' is not the id of a file node",
        "  links[5].source: 'gone.py' is not the id of a file node"]


def test_a_contains_link_ends_at_a_function_node(tmp_path):
    data = sample("python")
    file_id = next(node["id"] for node in data["nodes"] if node["kind"] == "file")
    contains = next(number for number, link in enumerate(data["links"]) if link["relation"] == "contains")
    data["links"][contains]["target"] = file_id
    imports = next(link for link in data["links"] if link["relation"] == "imports")
    imports["target"] = "json"  # an import string that is no node stays valid
    path = write(tmp_path / "g.json", data)
    assert run("graph", "validate", str(path))[1].splitlines()[1:] == [
        f"  links[{contains}].target: '{file_id}' is not the id of a function node"]


def test_the_first_50_problems_and_the_number_of_the_rest(tmp_path):
    data = sample("rust")
    data["links"] = [dict(data["links"][0], weight=2) for _ in range(60)]
    path = write(tmp_path / "g.json", data)
    code, out = run("graph", "validate", str(path))
    lines = out.splitlines()
    assert code == 1 and lines[0] == f"❌ {path} is not graph.json format 1: 60 problems"
    assert lines[1:51] == [f"  links[{n}].weight: is 2, not 1.0" for n in range(50)] and lines[51:] == ["  and 10 more"]
    result = json.loads(run("graph", "validate", str(path), "--format", "json")[1])
    assert len(result["problems"]) == 50 and result["problems_total"] == 60
    assert result["problems"][-1] == {"at": "links[49].weight", "message": "is 2, not 1.0"}


def test_a_file_above_the_size_cap_is_refused_with_one_line(tmp_path, monkeypatch):
    path = write(tmp_path / "g.json", sample("python"))
    size = path.stat().st_size
    monkeypatch.setattr(graph_validate, "GRAPH_JSON_MAX_BYTES", size - 1)
    message = f"is {size} bytes, above the limit of {size - 1} bytes"
    assert run("graph", "validate", str(path)) == (1, f"❌ {path}: {message}\n")
    assert run("graph", "validate", str(path), "--plain") == (1, f"[FAIL] {path}: {message}\n")
    result = json.loads(run("graph", "validate", str(path), "--format", "json")[1])
    assert result == {"file": str(path), "valid": False, "format": None, "generator": None, "nodes": None,
                      "links": None, "problems": [{"at": str(path), "message": message}], "problems_total": 1,
                      "notes": []}
    monkeypatch.setattr(graph_validate, "GRAPH_JSON_MAX_BYTES", size)  # the cap itself is read
    assert run("graph", "validate", str(path))[0] == 0


def test_a_file_that_grew_past_the_cap_since_it_was_measured(tmp_path, monkeypatch):
    path = write(tmp_path / "g.json", sample("python"))
    monkeypatch.setattr(graph_validate, "GRAPH_JSON_MAX_BYTES", path.stat().st_size - 1)
    monkeypatch.setattr(graph_validate, "_size", lambda _: 0)
    message = f"is above the limit of {path.stat().st_size - 1} bytes"
    assert run("graph", "validate", str(path)) == (1, f"❌ {path}: {message}\n")
    problems = json.loads(run("graph", "validate", str(path), "--format", "json")[1])["problems"]
    assert problems == [{"at": str(path), "message": message}]


def test_the_cap_is_the_one_constant():
    assert graph_validate.GRAPH_JSON_MAX_BYTES == 256 << 20


def test_a_byte_order_mark_is_accepted(tmp_path):
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(sample("python")).encode("utf-8"))
    assert run("graph", "validate", str(path)) == (0, f"✅ {path} is graph.json format 1: 6 nodes, 5 links\n")


@pytest.mark.parametrize("generator, valid", [("p", True), ("p" * 100, True), ("", False), ("p" * 101, False),
                                              ("p\x1bq", False)], ids=["1", "100", "0", "101", "control"])
def test_the_generator_of_a_producer(generator, valid, tmp_path):
    data = sample("python")
    data["graph"]["generator"] = generator
    path = write(tmp_path / "g.json", data)
    result = json.loads(run("graph", "validate", str(path), "--format", "json")[1])
    assert result["valid"] is valid and result["generator"] == (generator if valid else None)
    assert all(problem["at"] == "graph.generator" for problem in result["problems"])


MARK_NOTE = "generator 'a producer': Headrace's readers count every link of this file and ignore its cycles marks"


def test_a_producer_whose_links_carry_cycles_marks_gets_the_note(tmp_path):
    data = sample("rust")
    assert any("cycles" in link for link in data["links"])
    data["graph"]["generator"] = "a producer"
    path = write(tmp_path / "g.json", data)
    assert run("graph", "validate", str(path)) == (
        0, f"✅ {path} is graph.json format 1: 9 nodes, 8 links\nnote: {MARK_NOTE}\n")
    assert json.loads(run("graph", "validate", str(path), "--format", "json")[1])["notes"] == [MARK_NOTE]


def test_no_note_without_marks_or_for_headrace_or_for_a_file_that_is_not_valid(tmp_path):
    data = sample("rust")
    assert run("graph", "validate", str(EXPORTS / "rust.json"))[1].count("\n") == 1  # headrace's own marks
    data["graph"]["generator"] = "a producer"
    unmarked = dict(data, links=[{k: v for k, v in link.items() if k != "cycles"} for link in data["links"]])
    assert run("graph", "validate", str(write(tmp_path / "u.json", unmarked)))[1].count("\n") == 1
    data["directed"] = False
    result = json.loads(run("graph", "validate", str(write(tmp_path / "n.json", data)), "--format", "json")[1])
    assert result["valid"] is False and result["notes"] == []


def test_a_value_from_the_file_is_shown_visible(tmp_path):
    data = sample("python")
    data["nodes"].append(dict(data["nodes"][0], id="a\x1b[31mb"))
    data["nodes"].append(dict(data["nodes"][0], id="a\x1b[31mb"))
    out = run("graph", "validate", str(write(tmp_path / "g.json", data)))[1]
    assert "\x1b" not in out and "  nodes[7].id: 'a\\x1b[31mb' is the id of nodes[6] too" in out


def test_nothing_is_written(tmp_path, monkeypatch):
    path = write(tmp_path / "g.json", sample("python"))
    monkeypatch.chdir(tmp_path)
    before = sorted(Path(tmp_path).rglob("*"))
    run("graph", "validate", "g.json")
    run("graph", "validate", "g.json", "--format", "json")
    assert sorted(Path(tmp_path).rglob("*")) == before and path.exists()


def test_the_example_of_the_design_verbatim(tmp_path):
    """The design's table, row 2: links[14].relation: is 'calls', not one of contains, imports"""
    data = sample("rust")
    imports = next(link for link in data["links"] if link["relation"] == "imports")
    data["links"] += [dict(imports) for _ in range(15 - len(data["links"]))]
    data["links"][14]["relation"] = "calls"
    path = write(tmp_path / "out.json", data)
    assert run("graph", "validate", str(path)) == (1, (
        f"❌ {path} is not graph.json format 1: 1 problem\n  links[14].relation: is 'calls', not one of contains, imports\n"))


@pytest.mark.parametrize("change, line", [
    (lambda d: d["links"][0].update(confidence_score=0.5), "links[0].confidence_score: is 0.5, not one of 1.0, 0.9"),
    (lambda d: d["nodes"][0].update(kind=["file"]), "nodes[0].kind: is an array, not one of file, function"),
    (lambda d: d["links"][0].update(relation="a\u202eb"), "links[0].relation: is 'a\\u202eb', not one of contains, imports"),
    (lambda d: d["links"][0].update(relation="x" * 50), f"links[0].relation: is '{'x' * 40}...', not one of contains, imports"),
    (lambda d: d.update(directed=False), "directed: is false, not true"),
    (lambda d: d["nodes"][0].update(file_type="text"), "nodes[0].file_type: is 'text', not 'code'"),
    (lambda d: d["graph"].update(format="1"), "graph.format: is a string, not an integer"),
    (lambda d: d["graph"].update(version=None), "graph.version: is null, not a string"),
    (lambda d: d.update(links={}), "links: is an object, not an array"),
    (lambda d: d["nodes"][0].pop("label"), "nodes[0]: required property label is missing"),
    (lambda d: d["graph"].update(generator=""), "graph.generator: is '', 0 characters, fewer than 1"),
    (lambda d: d["graph"].update(generator="p" * 101), f"graph.generator: is '{'p' * 40}...', 101 characters, more than 100"),
    (lambda d: d["graph"].update(generator="a\x1bb"), "graph.generator: is 'a\\x1bb', which holds a control character"),
], ids=["enum-number", "enum-array", "enum-format-char", "enum-long", "const-bool", "const-string", "type", "type-null",
        "type-object", "required", "min-length", "max-length", "pattern"])
def test_each_kind_of_breach_reads_as_a_sentence(change, line, tmp_path):
    data = sample("python")
    change(data)
    lines = run("graph", "validate", str(write(tmp_path / "g.json", data)))[1].splitlines()
    assert lines[1:] == [f"  {line}"], lines


# ---------- the review of 2026-11-30 ----------

def test_the_note_shows_the_generator_escaped_and_the_json_keeps_it(tmp_path):
    data = sample("rust")
    data["graph"]["generator"] = "evil‮txt.exe"
    path = write(tmp_path / "g.json", data)
    code, out = run("graph", "validate", str(path))
    assert code == 0 and "‮" not in out
    assert out.splitlines()[1] == ("note: generator 'evil\\u202etxt.exe': Headrace's readers count every link of this "
                                   "file and ignore its cycles marks")
    result = json.loads(run("graph", "validate", str(path), "--format", "json")[1])
    assert result["generator"] == "evil‮txt.exe" and "evil‮txt.exe" in result["notes"][0]


def _strict(text):
    def refuse(name):
        raise ValueError(name)
    return json.loads(text, parse_constant=refuse)


def test_a_format_the_schema_refuses_is_null_and_the_json_stays_json(tmp_path):
    path = tmp_path / "g.json"
    path.write_text(json.dumps(sample("python")).replace('"format": 1', '"format": 1e400'), encoding="utf-8")
    code, out = run("graph", "validate", str(path), "--format", "json")
    result = _strict(out)
    assert code == 1 and result["format"] is None and result["generator"] == "headrace"
    assert result["problems"] == [{"at": "graph.format", "message": "is a number, not an integer"}]
    assert run("graph", "validate", str(path))[0] == 1


def _nested(tmp_path, depth: int):
    """The python sample with its generator an array nested depth levels (the file itself one level more)"""
    data = sample("python")
    data["graph"]["generator"] = "@"
    path = tmp_path / "g.json"
    path.write_text(json.dumps(data).replace('"@"', "[" * depth + "]" * depth), encoding="utf-8")
    return path


def test_a_generator_nested_within_the_limit_is_null_in_the_json_with_the_same_exit_code(tmp_path):
    """The same answer on every Python from 3.10 on: within MAX_NESTING the file is judged (the gate of 58f1452a found
    3.10 and 3.11 refusing a nesting of 1,000 in their JSON reader)"""
    path = _nested(tmp_path, graph_validate.MAX_NESTING - 2)  # the top level and the graph object: 500 in all
    text_code, out = run("graph", "validate", str(path))
    json_code, out_json = run("graph", "validate", str(path), "--format", "json")
    assert text_code == json_code == 1 and "graph.generator: is an array, not a string" in out
    assert _strict(out_json)["generator"] is None


@pytest.mark.parametrize("depth", [499, 1000, 5000])
def test_a_file_nested_beyond_the_limit_is_one_problem_line(depth, tmp_path):
    path = _nested(tmp_path, depth)
    message = "is nested more than 500 levels"
    assert run("graph", "validate", str(path)) == (1, f"❌ {path}: {message}\n")
    assert run("graph", "validate", str(path), "--plain") == (1, f"[FAIL] {path}: {message}\n")
    code, out = run("graph", "validate", str(path), "--format", "json")
    assert code == 1 and _strict(out) == {
        "file": str(path), "valid": False, "format": None, "generator": None, "nodes": None, "links": None,
        "problems": [{"at": str(path), "message": message}], "problems_total": 1, "notes": []}


def test_brackets_inside_strings_do_not_count(tmp_path):
    data = sample("python")
    data["nodes"][0]["label_note"] = "[" * 600 + "{" * 600
    assert run("graph", "validate", str(write(tmp_path / "g.json", data)))[0] == 0


def test_a_recursion_error_of_the_reader_is_the_same_outcome(tmp_path, monkeypatch):
    path = write(tmp_path / "g.json", sample("python"))
    def deep(*args, **kwargs):
        raise RecursionError
    monkeypatch.setattr(graph_validate.json, "loads", deep)
    assert run("graph", "validate", str(path)) == (1, f"❌ {path}: is nested more than 500 levels\n")


def test_the_limit_is_that_of_the_mcp_server():
    from headrace.mcp_input import MAX_NESTING
    assert graph_validate.MAX_NESTING == MAX_NESTING == 500


def test_a_file_named_top_level_holding_an_array_gets_the_header(tmp_path, monkeypatch):
    write(tmp_path / "top level", [])
    monkeypatch.chdir(tmp_path)
    assert run("graph", "validate", "top level") == (
        1, "❌ top level is not graph.json format 1: 1 problem\n  top level: is an array, not an object\n")


def test_the_link_rules_wait_for_well_formed_nodes(tmp_path):
    data = sample("python")
    data["nodes"] = 5
    result = json.loads(run("graph", "validate", str(write(tmp_path / "g.json", data)), "--format", "json")[1])
    assert result["problems"] == [{"at": "nodes", "message": "is a number, not an array"}]


def test_the_keys_of_the_json_output_are_in_the_designs_order(tmp_path):
    for path in (EXPORTS / "python.json", tmp_path / "none.json"):
        keys = list(json.loads(run("graph", "validate", str(path), "--format", "json")[1]))
        assert keys == ["file", "valid", "format", "generator", "nodes", "links", "problems", "problems_total",
                        "notes"]


def test_a_file_above_the_cap_is_never_opened(tmp_path, monkeypatch):
    path = write(tmp_path / "g.json", sample("python"))
    opened = []
    monkeypatch.setattr(graph_validate, "GRAPH_JSON_MAX_BYTES", 10)
    monkeypatch.setattr(graph_validate, "open", lambda *args, **kwargs: opened.append(args) or 1 / 0, raising=False)
    assert run("graph", "validate", str(path))[0] == 1 and opened == []
