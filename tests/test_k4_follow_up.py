"""Line K4, the follow-up (2026-12-21): what the independent look at the two K4 lines found, mended as the lead ruled.

1. The strict table: under the tests a fault of the program's own code met while a model is made is raised. The table
   of what a text can cause holds LookupError exactly (what a codec raises for an encoding that does not exist), not its
   subclasses KeyError and IndexError, the commonest faults of a reader or a model."""
import json
import sys

import pytest

from headrace import repository_files
from headrace.repository_files import FILE_KINDS


def _raiser(error):
    def model(_data):
        raise error
    return model


# 1. The strict table

@pytest.mark.parametrize("error", [KeyError("k"), IndexError("i")], ids=lambda error: type(error).__name__)
def test_under_the_tests_a_key_or_index_error_of_a_model_is_raised(tmp_path, error):
    assert repository_files.UNPARSED_RAISES is True  # set by the suite's conftest
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    with pytest.raises(type(error)):
        repository_files.load_repository_file(tmp_path, "data.json", FILE_KINDS["team_data"], _raiser(error),
                                              form="JSON")


def test_the_table_holds_lookup_error_exactly_and_the_subclasses_of_the_others():
    assert repository_files.caused_by_text(LookupError("unknown encoding: x"))
    assert not repository_files.caused_by_text(KeyError("k"))
    assert not repository_files.caused_by_text(IndexError("i"))
    assert repository_files.caused_by_text(UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"))
    assert repository_files.caused_by_text(json.JSONDecodeError("Expecting value", "x", 0))


def test_an_unknown_encoding_is_still_a_text_that_cannot_be_read(tmp_path):
    """pyexpat raises LookupError itself for an encoding that does not exist: a text's cause, refused, not raised"""
    from headrace.msbuild import msbuild_facts
    (tmp_path / "App.csproj").write_text('<?xml version="1.0" encoding="no-such-codec"?><Project/>', encoding="utf-8")
    loaded = repository_files.load_repository_file(tmp_path, "App.csproj", FILE_KINDS["named_input"], msbuild_facts,
                                                   form="an MSBuild project")
    assert loaded.refusal.kind == repository_files.UNPARSED and "LookupError" in loaded.refusal.reason


# 2. A refusal is never dropped

@pytest.fixture
def _said(monkeypatch):
    """The lines the one reader writes to the log, (level, words)"""
    said = []
    monkeypatch.setattr(repository_files, "write_log",
                        lambda message, level="info", **_: said.append((level, message)))
    return said


def _project(tmp_path, files):
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            (root / path).write_bytes(text)
        else:
            (root / path).write_text(text, encoding="utf-8")
    return root


def _warnings(said):
    return [words for level, words in said if level == "warning"]


def test_a_composer_json_beside_artisan_that_cannot_be_read_is_said(tmp_path, _said):
    from headrace.rule_templates_frameworks import _laravel
    root = _project(tmp_path, {"composer.json": "{", "artisan": "#!/usr/bin/env php\n"})
    assert _laravel(str(root), []) is None
    warnings = _warnings(_said)
    assert len(warnings) == 1 and warnings[0].startswith("composer.json: cannot be read as JSON: JSONDecodeError: "), \
        warnings


def test_a_framework_marker_that_is_not_utf8_is_said(tmp_path, _said):
    from headrace.rule_templates_frameworks import _marker_text
    root = _project(tmp_path, {"requirements.txt": b"fastapi\n\xff\n"})
    assert _marker_text(str(root), "requirements.txt") == ""
    warnings = _warnings(_said)
    assert len(warnings) == 1 and warnings[0].startswith(
        "requirements.txt: cannot be read as UTF-8 text: UnicodeDecodeError: "), warnings


def test_a_previous_export_that_cannot_be_read_is_said(tmp_path, _said):
    from headrace.sync import DataSync
    (tmp_path / "graph.json").write_text("{", encoding="utf-8")
    assert DataSync.is_previous_export(tmp_path / "graph.json") is False
    warnings = _warnings(_said)
    assert len(warnings) == 1 and warnings[0].startswith("graph.json: cannot be read as JSON: JSONDecodeError: "), \
        warnings


def test_a_foreign_export_that_is_json_is_no_refusal_and_not_said(tmp_path, _said):
    from headrace.sync import DataSync
    (tmp_path / "graph.json").write_text('{"graph": {"generator": "someone else"}}', encoding="utf-8")
    assert DataSync.is_previous_export(tmp_path / "graph.json") is False
    assert _warnings(_said) == []


def test_no_catch_all_of_its_own_decides_that_a_manifest_cannot_be_read():
    """One place decides "this text cannot be read": the load. msbuild.parse_msbuild is gone (msbuild_facts is the
    model), and php_composer.parse_manifest is the model of a text, which raises for one that is no manifest"""
    from headrace import msbuild, php_composer
    assert not hasattr(msbuild, "parse_msbuild")
    for text in ("{", "[1]", ""):
        with pytest.raises(ValueError):
            php_composer.parse_manifest(text)


# 3. Narrower than built: where main reads an input, it is read as main reads it (the designer's rule 1 of 2026-12-05)

def _graph(root, link):
    graph = {"nodes": [{"id": "a.py", "source_file": "a.py"}, {"id": "b.py", "source_file": "b.py"}],
             "links": [link]}
    (root / "graph.json").write_text(json.dumps(graph), encoding="utf-8")


# What main (cf1dfff9, the installed headrace) gives for each value, run on 2026-12-21: the imports sync import reads
MAIN_READS = [
    ("relation", None, {}), ("relation", 3, {}), ("relation", 1.5, {}), ("relation", True, {}),
    ("source", None, {}), ("source", 3, {}), ("source", 1.5, {}), ("source", True, {}), ("source", ["a"], {}),
    ("source", {"a": 1}, {}),
    ("target", None, {"a.py": ["None"]}), ("target", 3, {"a.py": ["3"]}), ("target", 1.5, {"a.py": ["1.5"]}),
    ("target", True, {"a.py": ["True"]}), ("target", ["b"], {"a.py": ["['b']"]}),
    ("target", {"a": 1}, {"a.py": ["{'a': 1}"]}),
]


@pytest.mark.parametrize("field, value, imports", MAIN_READS,
                         ids=[f"{field}={json.dumps(value)}" for field, value, _ in MAIN_READS])
def test_a_link_main_reads_is_read_as_main_reads_it(tmp_path, field, value, imports):
    from headrace.graph_json import GraphJsonReader
    from headrace.sync import DataSync
    root = _project(tmp_path, {"a.py": "import b\n", "b.py": "X = 1\n"})
    link = {"source": "a.py", "target": "b.py", "relation": "imports"}
    link[field] = value
    _graph(root, link)
    scan, result = DataSync(str(root)).import_graph_json(str(root / "graph.json"))
    assert result.success is True, result.message
    assert scan["imports"] == imports
    reader = GraphJsonReader(str(root))
    assert reader.load(str(root / "graph.json")) is True
    assert len(reader.edges) == 1


def _baseline_document(by_family):
    return {"headrace_baseline": 4, "created": "2026-12-21T00:00:00Z", "tree_sitter": False,
            "thresholds": {"max_file_lines": 500, "by_family": by_family}, "findings": []}


@pytest.mark.parametrize("by_family", [None, False, 0, "", [], {"python": "x"}],
                         ids=["null", "false", "zero", "empty-string", "empty-list", "inner"])
def test_a_baseline_whose_by_family_main_reads_is_used(tmp_path, monkeypatch, capsys, by_family):
    """main reads each of these (rules check exit 0, run on 2026-12-21 with the installed headrace); it crashed only
    for a by_family that is a string, a list or another value that is true and no object"""
    from headrace import cli
    from headrace.baseline_file import BaselineError, read_baseline
    root = _project(tmp_path, {"a.py": "X = 1\n"})
    (root / ".headrace").mkdir()
    (root / ".headrace" / "baseline.json").write_text(json.dumps(_baseline_document(by_family)), encoding="utf-8")
    try:
        baseline = read_baseline(root, ".headrace/baseline.json")
    except BaselineError as refused:  # the test's own verdict: main reads this value
        pytest.fail(f"refused a by_family main reads: {refused}")
    assert baseline.entries == []
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check"])
    code = cli.main()
    out = capsys.readouterr()
    assert code == 0 and "cannot be used" not in out.out + out.err, out


@pytest.mark.parametrize("by_family", [True, 1, "python", ["python"]], ids=["true", "one", "string", "list"])
def test_a_baseline_whose_by_family_main_could_not_read_cannot_be_used(by_family):
    from headrace.baseline_file import BaselineError, parse_baseline
    with pytest.raises(BaselineError, match="by_family"):
        parse_baseline(json.dumps(_baseline_document(by_family)).encode())


# 4. 12-8: update_rule never writes a version the next read refuses

def _rule_at(tmp_path, version):
    from headrace.team import RULES_FILE, TeamCollaboration
    assert TeamCollaboration(str(tmp_path)).create_rule("naming", "naming", {"style": "snake_case"}, author="a")
    path = tmp_path / RULES_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    data["naming"]["current_version"] = data["naming"]["versions"][0]["version"] = version
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_update_rule_at_the_largest_patch_refuses_and_leaves_the_file(tmp_path, monkeypatch):
    from headrace import team
    from headrace.team import TeamCollaboration
    said = []
    monkeypatch.setattr(team, "write_log", lambda message, level="info", **_: said.append((level, message)))
    path = _rule_at(tmp_path, "1.0.999999999")
    before = path.read_bytes()
    collaboration = TeamCollaboration(str(tmp_path))
    assert collaboration.load_error is None
    assert collaboration.update_rule("naming", {"style": "camelCase"}, author="b") is False
    assert path.read_bytes() == before
    assert ("warning", "version number of rule naming cannot be incremented: the next patch after 1.0.999999999 is "
                       "larger than a part of a version number may be (at most 999999999)") in said, said
    assert TeamCollaboration(str(tmp_path)).load_error is None


def test_update_rule_below_the_largest_patch_writes_a_version_the_next_read_takes(tmp_path):
    from headrace.team import TeamCollaboration
    _rule_at(tmp_path, "1.0.999999998")
    assert TeamCollaboration(str(tmp_path)).update_rule("naming", {"style": "camelCase"}, author="b") is True
    again = TeamCollaboration(str(tmp_path))
    assert again.load_error is None and again.get_rule("naming")["current_version"] == "1.0.999999999"


# 5. The tree-sitter timeout warning says what is wrong with the value given

@pytest.mark.parametrize("raw, words", [
    ("abc", "should be a positive number; using the default 2: 'abc'"),
    ("-1", "should be a positive number; using the default 2: '-1'"),
    ("0", "should be a positive number; using the default 2: '0'"),
    ("nan", "should be a positive number; using the default 2: 'nan'"),
    ("1e8", "should be a positive number of at most 99999999; using the default 2: '1e8'"),
    ("inf", "should be a positive number of at most 99999999; using the default 2: 'inf'"),
])
def test_the_timeout_warning_names_the_bound_only_for_a_value_above_it(raw, words, monkeypatch):
    from headrace import ts_worker_io
    said = []
    monkeypatch.setattr(ts_worker_io, "write_log", lambda message, level="info": said.append((level, message)))
    monkeypatch.setattr(ts_worker_io, "_warned", set())
    monkeypatch.setenv("HEADRACE_TREE_SITTER_TIMEOUT", raw)
    assert ts_worker_io.timeout_seconds() == ts_worker_io.DEFAULT_TIMEOUT
    assert said == [("warning", f"HEADRACE_TREE_SITTER_TIMEOUT {words}")]


# 6. The model of a file read for its bytes alone is written once (detection and msbuild each wrote it)

def test_the_model_of_a_file_read_for_its_bytes_is_written_once():
    import ast
    from pathlib import Path
    src = Path(repository_files.__file__).resolve().parent
    defined = sorted(path.relative_to(src).as_posix() for path in src.rglob("*.py")
                     for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                     if isinstance(node, ast.FunctionDef) and node.name.lstrip("_") == "the_bytes")
    assert defined == ["repository_files.py"]
    assert repository_files.the_bytes(b"\x00\xff") == b"\x00\xff"
