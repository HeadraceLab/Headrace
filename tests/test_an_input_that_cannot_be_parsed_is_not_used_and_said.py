"""Line K4 (2026-12-21), builder A, the loads: an exception raised while one input of the repository is made into its
model never ends the whole run. Everything between the bytes and the model of an input is ONE step of the one reader,
repository_files.load_repository_file: what the caller's model raises (any Exception, never a BaseException) is the
refusal UNPARSED, said on the road the reader already uses and, for a kind named in the result, the record of a cut of
cause "error" (work order K4, section 2, and the lead's ruling of 2026-12-19 21:27). Under the test suite a type a text
cannot cause is raised, not refused (repository_files.UNPARSED_RAISES, set by the suite's conftest).

Depths past the recursion limit are never fed to a native parser here: where a row is a RecursionError of json, the
parse of a marked text is made to raise it (_deep_json), so that the site's own handling is what is tested."""
import json
import sys

import pytest

from headrace import cli, repository_files
from headrace.repository_files import FILE_KINDS, recorded_refusals

# The text the parse of json is made to answer with RecursionError (a nesting too deep, without building one)
DEEP = "[[[[[[[[[[[[[[[[]]]]]]]]]]]]]]]]"


@pytest.fixture
def _deep_json(monkeypatch):
    """json.loads raises RecursionError for DEEP, as it does for a text nested past the limit, and reads any other
    text as it does"""
    original = json.loads

    def loads(text, *args, **kwargs):
        if isinstance(text, (bytes, bytearray)):
            text = bytes(text).decode("utf-8-sig")
        if text.lstrip("\ufeff").startswith(DEEP[:8]):
            raise RecursionError("maximum recursion depth exceeded while decoding a JSON array from a unicode string")
        return original(text, *args, **kwargs)

    monkeypatch.setattr(json, "loads", loads)


def _project(tmp_path, files):
    root = tmp_path / "p"
    (root / ".git").mkdir(parents=True)
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    return root


def _check_json(monkeypatch, capsys, root, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", ".", "--format", "json", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    assert code != 2, f"the run ended as an internal error: {captured.err[-500:]}"
    return code, json.loads(captured.out)


def _no_escape(work, answers=()):
    """What work() answers; the test fails (an assertion, not the error) when an exception escapes it that is not one
    of answers (the exceptions that are work's own answer)"""
    try:
        return work()
    except answers:
        raise
    except Exception as escaped:  # noqa: BLE001 - what the row is about
        pytest.fail(f"{type(escaped).__name__} escaped: {escaped}")


# 1. The rule

def _load(*args, **kwargs):
    return repository_files.load_repository_file(*args, **kwargs)  # looked up at the call (red before it exists)


def _raiser(error):
    def model(_data):
        raise error
    return model


@pytest.mark.parametrize("error", [LookupError("unknown encoding: x"), RecursionError("maximum recursion depth"),
                                   TypeError("unhashable type: 'list'"), MemoryError()],
                         ids=lambda error: type(error).__name__)
def test_load_repository_file_turns_every_exception_of_the_model_into_an_unparsed_refusal(tmp_path, monkeypatch, error):
    # the product: every Exception is a refusal (raising=False: the flag is new in this line)
    monkeypatch.setattr(repository_files, "UNPARSED_RAISES", False, raising=False)
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    with recorded_refusals() as found:
        loaded = _no_escape(lambda: _load(tmp_path, "data.json", FILE_KINDS["team_data"], _raiser(error),
                                          form="JSON"))
    assert loaded.value is None and loaded.refusal is not None
    assert loaded.refusal.kind == repository_files.UNPARSED and loaded.refusal.rel == "data.json"
    assert loaded.refusal.reason.startswith(f"cannot be read as JSON: {type(error).__name__}")
    assert loaded.refusal.error is error
    assert found == [loaded.refusal]
    assert str(tmp_path) not in loaded.refusal.reason


def test_a_model_that_answers_is_the_value_of_the_load(tmp_path):
    (tmp_path / "data.json").write_text('{"a": 1}', encoding="utf-8")
    loaded = _load(tmp_path, "data.json", FILE_KINDS["team_data"], lambda data: json.loads(data),
                                  form="JSON")
    assert loaded == (({"a": 1}), None)


def test_a_refusal_of_the_read_is_the_refusal_of_the_load_and_the_model_is_not_called(tmp_path):
    called = []
    loaded = _load(tmp_path, "none.json", FILE_KINDS["team_data"], called.append, form="JSON")
    assert loaded.value is None and loaded.refusal.kind == repository_files.ABSENT and loaded.absent
    assert called == []


@pytest.mark.parametrize("error", [repository_files.Uncollected("x"), KeyboardInterrupt()],
                         ids=lambda error: type(error).__name__)
def test_a_base_exception_of_the_model_passes_through_the_load(tmp_path, monkeypatch, error):
    monkeypatch.setattr(repository_files, "UNPARSED_RAISES", False, raising=False)
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    with pytest.raises(type(error)):
        _load(tmp_path, "data.json", FILE_KINDS["team_data"], _raiser(error), form="JSON")


def test_under_the_tests_a_type_no_text_causes_is_raised_and_one_a_text_causes_is_refused(tmp_path, monkeypatch):
    assert repository_files.UNPARSED_RAISES is True  # set by the suite's conftest
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    with pytest.raises(TypeError):
        _load(tmp_path, "data.json", FILE_KINDS["team_data"], _raiser(TypeError("ours")), form="JSON")
    for error in (ValueError("v"), LookupError("l"), RecursionError("r"), MemoryError(), OverflowError("o")):
        loaded = _load(tmp_path, "data.json", FILE_KINDS["team_data"], _raiser(error), form="JSON")
        assert loaded.refusal.kind == repository_files.UNPARSED, error


def test_the_refusal_of_a_named_kind_is_a_cut_of_cause_error_in_the_readers_words(tmp_path):
    from headrace.result_notes import check_in_hand
    (tmp_path / "composer.json").write_text("{", encoding="utf-8")
    with check_in_hand() as collector:
        loaded = _load(tmp_path, "composer.json", FILE_KINDS["composer"], json.loads, form="JSON")
    cuts = collector.cuts()
    assert [cut.cause for cut in cuts] == ["error"]
    assert cuts[0].source == "composer.json" and cuts[0].rule == "composer"
    assert cuts[0].note() == loaded.refusal.warning(FILE_KINDS["composer"].what)
    assert cuts[0].note().startswith("composer.json: cannot be read as JSON: JSONDecodeError: ")


# 2. 16-3: a .csproj of an unknown encoding

CSPROJ = '<?xml version="1.0" encoding="no-such-codec"?>\n<Project Sdk="Microsoft.NET.Sdk"></Project>\n'


def test_a_csproj_of_an_unknown_encoding_is_not_used_and_said(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, {"App.csproj": CSPROJ, "A.cs": "namespace App { class A {} }\n"})
    code, result = _check_json(monkeypatch, capsys, root)
    assert code in (0, 1)
    said = [note for note in result["skipped_checks"] if note.startswith("App.csproj: cannot be read as an MSBuild")]
    assert len(said) == 1 and "LookupError" in said[0], result["skipped_checks"]


def test_a_csproj_that_is_not_xml_is_named_in_the_result(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, {"App.csproj": "<Project", "A.cs": "namespace App { class A {} }\n"})
    code, result = _check_json(monkeypatch, capsys, root)
    assert code in (0, 1)
    assert any(note.startswith("App.csproj: cannot be read as an MSBuild project: ExpatError")
               for note in result["skipped_checks"]), result["skipped_checks"]


# 3. C13-4 and C06-12: a root composer.json nested too deeply

PHP = {"src/A.php": "<?php\nnamespace App;\nclass A {}\n"}


def test_a_deeply_nested_root_composer_json_is_not_a_php_marker_and_is_said(tmp_path, monkeypatch, capsys, _deep_json):
    root = _project(tmp_path, {"composer.json": DEEP, **PHP})
    code, result = _check_json(monkeypatch, capsys, root)
    assert code in (0, 1)
    said = [note for note in result["skipped_checks"] if note.startswith("composer.json: cannot be read as JSON")]
    assert said and all("RecursionError" in note for note in said), result["skipped_checks"]


def test_a_root_composer_json_that_is_not_json_is_named_in_the_result(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, {"composer.json": "{", **PHP})
    code, result = _check_json(monkeypatch, capsys, root)
    assert code in (0, 1)
    assert any(note.startswith("composer.json: cannot be read as JSON: JSONDecodeError")
               for note in result["skipped_checks"]), result["skipped_checks"]


def test_a_deeply_nested_composer_json_beside_artisan_is_no_laravel_marker(tmp_path, monkeypatch, _deep_json):
    from headrace.rule_templates_frameworks import _laravel
    said = []
    monkeypatch.setattr(repository_files, "write_log", lambda message, level="info", **_: said.append((level, message)))
    root = _project(tmp_path, {"composer.json": DEEP, "artisan": "#!/usr/bin/env php\n"})
    assert _no_escape(lambda: _laravel(str(root), [])) is None
    assert [words for level, words in said if level == "warning"] == [
        "composer.json: cannot be read as JSON: RecursionError: maximum recursion depth exceeded while decoding a JSON "
        "array from a unicode string; it is not used to tell the project's framework"]
    (root / "composer.json").write_text('{"require": {"laravel/framework": "^11"}}', encoding="utf-8")
    assert _laravel(str(root), []) == "artisan and composer.json requiring laravel/framework"


# 4. 12-8 (nesting): team rules nested too deeply

def test_team_rules_of_deep_nesting_are_read_only_not_a_crash(tmp_path, _deep_json):
    from headrace.team import TeamCollaboration
    root = _project(tmp_path, {".headrace/team_rules.json": DEEP})
    team = _no_escape(lambda: TeamCollaboration(str(root)))
    assert team.load_error is not None and ".headrace/team_rules.json" in team.load_error
    assert "RecursionError" in team.load_error


# 5. C05b-6 and C05b-10: a baseline of the wrong shape cannot be used

def _baseline(root, entry=None, thresholds=None):
    document = {"headrace_baseline": 4, "created": "2026-12-21T00:00:00Z", "tree_sitter": False,
                "thresholds": thresholds if thresholds is not None else {}}
    head = json.dumps(document)
    findings = [entry] if entry is not None else []
    text = head[:-1] + ', "findings": [' + ",".join(json.dumps(item) for item in findings) + "]}\n"
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "baseline.json").write_text(text, encoding="utf-8")


def _rules_check(monkeypatch, capsys, root):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check"])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out + captured.err


@pytest.mark.parametrize("severity", [[], {}], ids=["list", "object"])
def test_a_baseline_entry_with_a_list_severity_cannot_be_used(tmp_path, monkeypatch, capsys, severity):
    from headrace.baseline_file import BaselineError, read_baseline
    root = _project(tmp_path, {"a.py": "X = 1\n"})
    _baseline(root, {"file": "a.py", "type": "naming", "subject": "x", "severity": severity})
    with pytest.raises(BaselineError, match="severity should be info, warning or error"):
        _no_escape(lambda: read_baseline(root, ".headrace/baseline.json"), BaselineError)
    code, out = _rules_check(monkeypatch, capsys, root)
    assert code == 1 and "cannot be used" in out, out
    code, result = _check_json(monkeypatch, capsys, root)
    assert code in (0, 1)
    said = ("baseline (.headrace/baseline.json cannot be used: entry 1 is malformed (severity should be info, warning "
            "or error); every finding is counted)")
    assert said in result["skipped_checks"], result["skipped_checks"]


# main reads a by_family that is false or an object whatever its values (tests/test_k4_follow_up.py): only what it
# crashed on is refused (the designer's rule 1 of 2026-12-05)
@pytest.mark.parametrize("by_family", ["python", ["python"]], ids=["string", "list"])
def test_a_baseline_whose_by_family_is_a_string_cannot_be_used(tmp_path, monkeypatch, capsys, by_family):
    from headrace.baseline_file import BaselineError, read_baseline
    root = _project(tmp_path, {"a.py": "X = 1\n"})
    _baseline(root, thresholds={"max_file_lines": 500, "by_family": by_family})
    with pytest.raises(BaselineError, match="by_family"):
        read_baseline(root, ".headrace/baseline.json")
    code, out = _rules_check(monkeypatch, capsys, root)
    assert code == 1 and "cannot be used" in out, out


# 6. C10-8: a graph link of the wrong shape

# C10-8 (the lead's reading (b) after the follow-up ran main value by value): a relation that is a list or an object
# made sync import raise TypeError on main; it is now no import relation (the one reader of "is this an import
# relation", sync_graph.is_import_relation), the file's other links still read, and the graph tools read it as main
@pytest.mark.parametrize("value", [["imports"], {"imports": 1}], ids=["list", "object"])
def test_a_graph_link_whose_relation_is_a_list_is_no_import_and_the_file_is_read(tmp_path, value):
    from headrace.graph_json import GraphJsonReader
    from headrace.sync import DataSync
    root = _project(tmp_path, {"a.py": "import b\nimport c\n", "b.py": "X = 1\n", "c.py": "Y = 2\n"})
    links = [{"source": "a.py", "target": "b.py", "relation": value},
             {"source": "a.py", "target": "c.py", "relation": "imports"}]
    graph = {"nodes": [{"id": name, "source_file": name} for name in ("a.py", "b.py", "c.py")], "links": links}
    (root / "graph.json").write_text(json.dumps(graph), encoding="utf-8")
    scan, result = _no_escape(lambda: DataSync(str(root)).import_graph_json(str(root / "graph.json")))
    assert result.success is True, result.message
    assert scan["imports"] == {"a.py": ["c.py"]}
    reader = GraphJsonReader(str(root))
    assert reader.load(str(root / "graph.json")) is True
    assert sorted(edge.edge_type for edge in reader.edges) == sorted([str(value), "imports"])


# 7. C03-11: a rules file too deep to copy

def test_a_rules_file_too_deep_to_copy_cannot_be_loaded(tmp_path, monkeypatch, capsys):
    """No honest depth a YAML composer takes is known to overflow the copy (the work order could not tell by reading):
    the copy is made to raise as it would, for the rules file's mapping alone"""
    import copy
    original = copy.deepcopy

    def deepcopy(value, *args, **kwargs):
        if isinstance(value, dict) and "too_deep_to_copy" in value:
            raise RecursionError("maximum recursion depth exceeded")
        return original(value, *args, **kwargs)

    monkeypatch.setattr(copy, "deepcopy", deepcopy)
    root = _project(tmp_path, {"a.py": "X = 1\n", ".headrace/rules.yaml": "too_deep_to_copy: 1\n"})
    code, result = _check_json(monkeypatch, capsys, root)
    assert code == 1 and result["risk_score"] == 100, result
    assert "RecursionError" in json.dumps(result)


# 8. C10-12: an error of a recognizer is the file's parse_error on both paths

def test_a_recognizer_error_is_the_files_parse_error_on_both_paths(tmp_path, monkeypatch):
    from headrace.parallel import ParallelScanner
    from headrace.scanner import ProjectScanner
    root = _project(tmp_path, {"a.py": "X = 1\n", "boom.py": "Y = 2\n"})
    original = ProjectScanner._extract_symbols

    def extract(self, info, content):
        if info.path.endswith("boom.py"):
            raise KeyError("a recognizer's own fault")
        return original(self, info, content)

    monkeypatch.setattr(ProjectScanner, "_extract_symbols", extract)
    # under the tests' guard a KeyError is a fault of the program's own code, no text's cause: raised, not a
    # parse_error (the table holds LookupError exactly, not its subclasses; the K4 follow-up)
    with pytest.raises(KeyError):
        ProjectScanner(root, "python", gitignore=None).scan_files()
    # the product's answer, not the tests' guard
    monkeypatch.setattr(repository_files, "UNPARSED_RAISES", False, raising=False)
    scan = ProjectScanner(root, "python", gitignore=None).scan_files
    serial = {info.path: info for info in _no_escape(scan)}
    scanner = ProjectScanner(root, "python", gitignore=None)
    parallel = ParallelScanner(root, max_workers=2).scan_files(
        ["a.py", "boom.py"], lambda path: scanner.parse_path(path).to_entry(), {".py"})
    assert serial["boom.py"].parse_error == "KeyError: \"a recognizer's own fault\""
    assert parallel["boom.py"]["parse_error"] == serial["boom.py"].parse_error
    assert serial["a.py"].parse_error is None and parallel["a.py"].get("parse_error") is None


@pytest.mark.parametrize("fault", [AttributeError, KeyError, IndexError], ids=lambda fault: fault.__name__)
def test_under_the_tests_a_recognizer_error_of_a_type_no_text_causes_is_raised(tmp_path, monkeypatch, fault):
    from headrace.scanner import ProjectScanner
    root = _project(tmp_path, {"boom.py": "Y = 2\n"})

    def extract(self, info, content):
        raise fault("a recognizer's own fault")

    monkeypatch.setattr(ProjectScanner, "_extract_symbols", extract)
    with pytest.raises(fault):
        ProjectScanner(root, "python", gitignore=None).scan_files()


# The guard's sibling sites converted in this line (the work order's section 2, "about 15 more parse sites")

def test_a_previous_export_nested_too_deeply_is_no_export_of_this_tool(tmp_path, _deep_json):
    """sync.is_previous_export caught ValueError only (work order K4, section 1: the same fault, not in the ledger)"""
    from headrace.sync import DataSync
    (tmp_path / "graph.json").write_text(DEEP, encoding="utf-8")
    assert _no_escape(lambda: DataSync.is_previous_export(tmp_path / "graph.json")) is False


def test_team_rules_to_import_nested_too_deeply_are_refused(tmp_path, _deep_json):
    """team.import_rules caught OSError and ValueError only (work order K4, section 1)"""
    from headrace.team import TeamCollaboration
    root = _project(tmp_path, {"a.py": "X = 1\n"})
    (tmp_path / "rules.json").write_text(DEEP, encoding="utf-8")
    team = TeamCollaboration(str(root))
    assert _no_escape(lambda: team.import_rules(str(tmp_path / "rules.json"), "someone")) is False


def test_a_php_composer_json_that_is_no_json_object_is_named_in_the_result(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path, {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}',
                               "lib/composer.json": "[1, 2]", "lib/B.php": "<?php\nnamespace Lib;\nclass B {}\n",
                               **PHP})
    code, result = _check_json(monkeypatch, capsys, root)
    assert code in (0, 1)
    assert any(note.startswith("lib/composer.json: cannot be read as JSON: ValueError: its top level is not a JSON")
               for note in result["skipped_checks"]), result["skipped_checks"]
