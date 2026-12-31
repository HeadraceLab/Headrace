"""A byte that is not UTF-8 on the coding declaration line itself (ruling E1 of 2026-11-22): every interpreter from
3.10 to 3.15 compiles and runs such a file, so Headrace reads it on every version. The declaration is found, the whole
content is decoded with the declared codec, and a codec that cannot decode the content gives parse_error. A byte that
is not UTF-8 on a line read only to look for the declaration (line 1 when the declaration is on line 2) stays a
parse_error (ruling E2). Every expectation is a fixed text, the same on every version."""
import json
import subprocess
import sys

import pytest

from headrace import Headrace, cli
from headrace.checkers.base import decode_python_source, declared_encoding
from headrace.layer_graph_infer import propose_layers
from headrace.tools.check_tools import CheckFileTool

PREFIX = "cannot parse Python code (current interpreter Python %d.%d): " % sys.version_info[:2]
GOOD = "def good_name():\n    return 'café'\n"
# A latin-1 file whose declaration line holds a name with an umlaut, and its text
E1_FILE = b"# -*- coding: latin-1 -*- J\xf6rg\n" + GOOD.encode("latin-1")
E1_TEXT = "# -*- coding: latin-1 -*- Jörg\n" + GOOD


def _parse_errors(result):
    return [(v.line, v.message) for v in result.violations if v.type == "parse_error"]


@pytest.mark.parametrize("data, encoding", [
    (b"# coding: latin-1 \xe9\n", "iso-8859-1"),
    (b"# \xe9 coding: latin-1\n", "iso-8859-1"),                          # the byte before the declaration
    (b"# -*- coding: cp1252 -*- \xe4\xf6\nx = '\xe4'\n", "cp1252"),
    (b"#!/usr/bin/env python\n# coding: latin-1 \xe9\n", "iso-8859-1"),   # on line 2, line 1 is UTF-8
    (b"\n# coding: latin-1 \xe9\n", "iso-8859-1"),
    (b"# coding: utf-8 \xe9\n", "utf-8"),                                 # found; the content then fails to decode
    (b"# coding: ascii \xe9\n", "ascii"),
])
def test_a_declaration_line_with_a_byte_that_is_not_utf8_is_read(data, encoding):
    assert declared_encoding(data) == encoding


@pytest.mark.parametrize("data, message", [
    (b"# \xe9\n# coding: latin-1\n", "invalid or missing encoding declaration"),      # E2: line 1 holds the byte
    (b"#!/usr/bin/env python \xe9\n# coding: latin-1\n", "invalid or missing encoding declaration"),
    (b"x = 1  # coding: latin-1 \xe9\n", "invalid or missing encoding declaration"),   # a code line declares nothing
    (b"# \xe9 no declaration\nx = 1\n", "invalid or missing encoding declaration"),
    (b"# coding: nosuchcodec \xe9\n", "unknown encoding: nosuchcodec"),
    (b"\xef\xbb\xbf# coding: latin-1 \xe9\n", "encoding problem: utf-8"),
])
def test_a_line_with_such_a_byte_and_no_usable_declaration_is_still_refused(data, message):
    with pytest.raises(SyntaxError) as raised:
        declared_encoding(data)
    assert raised.value.msg == message


def test_the_whole_content_is_decoded_with_the_declared_codec():
    assert decode_python_source(E1_FILE, "m.py") == (E1_TEXT, None)


@pytest.mark.parametrize("data, line, reason", [
    (b"# coding: utf-8 \xe9\nx = 1\n", 1, "content is not valid utf-8 (invalid continuation byte)"),
    (b"# coding: ascii \xe9\nx = 1\n", 1, "content is not valid ascii (ordinal not in range(128))"),
    (b"# coding: euc-jp \xff\nx = 1\n", 1, "content is not valid euc_jp (illegal multibyte sequence)"),
    (b"# coding: latin-1 \xe9\n# \x00\n", 0, "source code string cannot contain null bytes"),
])
def test_a_codec_that_cannot_decode_the_content_gives_parse_error(tmp_path, data, line, reason):
    (tmp_path / "m.py").write_bytes(data)
    result = Headrace(str(tmp_path)).check_file("m.py")
    if "null bytes" in reason:
        assert _parse_errors(result) == [(line, PREFIX + reason)]
    else:
        assert _parse_errors(result) == [(line, PREFIX + "invalid source file encoding: " + reason)]
    assert result.go_ahead is False


# ---------- Every entry point reads the file ----------

@pytest.fixture
def project(tmp_path):
    root = tmp_path / "p"
    (root / "app").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "app" / "m.py").write_bytes(E1_FILE)
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


def test_the_python_api_reads_the_file(project):
    result = Headrace(str(project)).check_file("app/m.py")
    assert _parse_errors(result) == [] and result.go_ahead is True


def test_the_mcp_tool_check_file_reads_the_file(project):
    answer = CheckFileTool().execute(Headrace(str(project)), {"file_path": "app/m.py"})
    assert "error" not in answer and answer["go_ahead"] is True
    assert not [v for v in answer["violations"] if v["type"] == "parse_error"]


@pytest.mark.parametrize("target", ["app/m.py", "."])
def test_check_reads_the_file(project, monkeypatch, capsys, target):
    code, out = run(["check", target, "--no-baseline"], monkeypatch, capsys, project)
    assert "parse_error" not in out and "cannot parse" not in out, out
    assert code == 0, out


@pytest.fixture
def repo(project, tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    subprocess.run(["git", "-C", str(project), "init", "-q"], check=True, capture_output=True)
    return project


def test_pre_commit_reads_the_file_in_the_working_tree(repo, monkeypatch, capsys):
    (repo / "app" / "m.py").write_text(GOOD, encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
    (repo / "app" / "m.py").write_bytes(E1_FILE)                # the working tree differs from what is staged
    code, out = run(["pre-commit"], monkeypatch, capsys, repo)
    assert "cannot parse" not in out and "check passed" in out and "was checked" not in out, out
    assert code == 0, out


def test_pre_commit_staged_reads_the_staged_bytes(repo, monkeypatch, capsys):
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True, capture_output=True)
    (repo / "app" / "m.py").write_bytes(b"def BadName(:\n")     # the working tree differs from what is staged
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert "cannot parse" not in out and "check passed" in out and "was checked" not in out, out
    assert code == 0, out


def test_baseline_records_the_findings_of_the_file_with_their_owners(project, monkeypatch, capsys):
    """cli_baseline reads the file for the owners of a long method"""
    body = "".join("        x%d = %d\n" % (i, i) for i in range(80))
    source = "class Holder:\n    def long_method(self):\n" + body + "        return 1\n"
    (project / "app" / "m.py").write_bytes(b"# coding: latin-1 J\xf6rg\n" + source.encode("ascii"))
    code, out = run(["baseline"], monkeypatch, capsys, project)
    assert code == 0 and "left out" not in out, out
    findings = json.loads((project / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["findings"]
    assert {"file": "app/m.py", "type": "size", "subject": "function 'Holder.long_method'", "measure": 82,
            "severity": "warning"} in findings


def test_the_layers_proposed_from_the_graph_count_the_imports_of_the_file(tmp_path):
    """layer_graph_infer reads each file as check_file does: the one edge a -> b comes from such a file"""
    root = tmp_path / "g"
    files = {"pyproject.toml": b"", "app/__init__.py": b"", "app/a/__init__.py": b"", "app/b/__init__.py": b""}
    files.update({f"app/{unit}/m{i}.py": b"x = 1\n" for unit in "ab" for i in range(10)})
    files["app/a/m0.py"] = b"# coding: latin-1 J\xf6rg\nfrom app.b import m1\n"
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    proposal = propose_layers(Headrace(str(root)))
    assert proposal.declined is None
    assert {layer["name"]: layer["forbidden_dependencies"] for layer in proposal.layers}["b"] == ["a"]


LAYERS = """layers:
  - name: low
    pattern: [app/lowpkg/__init__.py, app/low_*.py]
    forbidden_dependencies: [rest]
  - name: rest
    pattern: app/**
"""


def test_the_names_of_a_package_are_read_from_such_an_init_file(tmp_path):
    """dependency_classify reads app/lowpkg/__init__.py for the names it binds: it binds no f, so f is a module not
    written yet and keeps its derived layer (a file that could not be read would give any name)"""
    root = tmp_path / "d"
    files = {".headrace/rules.yaml": LAYERS.encode("ascii"), "app/__init__.py": b"",
             "app/lowpkg/__init__.py": b"# coding: latin-1 J\xf6rg\ng = 1\n",
             "app/lowpkg/impl.py": b"def f():\n    return 1\n", "app/low_b.py": b"from .lowpkg import f\n"}
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    violations = [(v.line, v.message) for v in Headrace(str(root)).check_file("app/low_b.py").violations
                  if v.type == "dependency"]
    assert violations == [
        (1, "dependency from the 'low' layer on the 'rest' layer is forbidden (from .lowpkg import f)")]


@pytest.mark.parametrize("code", ["# coding: latin-1 \udce9\nx = 1\n", "#!/usr/bin/env python\n# coding: latin-1 \udce9\n"])
def test_new_code_keeps_its_answer_for_a_lone_surrogate_on_the_declaration_line(tmp_path, code):
    """Text handed in as new code is written as UTF-8, so its declaration line is UTF-8; only a lone surrogate, which
    cannot be written at all, gives bytes that are not UTF-8 there, and it keeps the answer it had"""
    result = Headrace(str(tmp_path)).check_new_code("m.py", code)
    assert _parse_errors(result) == [
        (0, PREFIX + "invalid coding declaration: invalid or missing encoding declaration")]

