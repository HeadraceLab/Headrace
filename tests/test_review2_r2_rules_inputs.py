"""Round-2 residual fixes R2R-2 / R2R-4 / R2R-8: Python source files are decoded per PEP 263; invalid input such as NUL in a path
returns an error violation instead of raising; check_dependency outputs normalized project-relative paths."""
import sys

import pytest

from headrace import Headrace
from headrace.tools.check_tools import CheckDependencyTool, CheckFileTool, PreFlightCheckTool

LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""


def _types(result):
    return [v.type for v in result.violations]


def _compiles(data: bytes) -> bool:
    try:
        compile(data, "probe.py", "exec")
    except (SyntaxError, ValueError):
        return False
    return True


# ---------- R2R-2 Python source files are decoded per PEP 263 ----------

SAMPLES = {
    "plain.py": b"def ok():\n    return 1\n",
    "latin1_no_cookie.py": b"def ok():\n    return '\xe9'\n",
    "latin1_first_line.py": b"x = '\xe9'\n",
    "latin1_cookie.py": b"# -*- coding: latin-1 -*-\ndef ok():\n    return '\xe9'\n",
    "cookie_after_shebang.py": b"#!/usr/bin/env python\n# coding: cp1252\nx = '\x80'\n",
    "cookie_on_line_three.py": b"\n\n# coding: latin-1\nx = '\xe9'\n",
    "bogus_cookie.py": b"# -*- coding: bogus -*-\ndef ok():\n    return 1\n",
    "bom_utf8.py": b"\xef\xbb\xbfdef ok():\n    return 1\n",
    "bom_latin1_cookie.py": b"\xef\xbb\xbf# coding: latin-1\nx = 1\n",
    "vim_modeline.py": b"# vim: set fileencoding=utf-8 :\nx = '\xc3\xa9'\n",
    "utf16.py": "x = 1\n".encode("utf-16"),
    "ascii_cookie_non_ascii.py": b"# coding: ascii\nx = '\xc3\xa9'\n",
}


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_check_file_agrees_with_the_interpreter(tmp_path, name):
    data = SAMPLES[name]
    (tmp_path / name).write_bytes(data)
    result = Headrace(str(tmp_path)).check_file(name)
    if _compiles(data):
        assert "parse_error" not in _types(result), result.violations
    else:
        assert "parse_error" in _types(result), result.violations
        assert result.go_ahead is False and result.risk_level == "high"


@pytest.mark.parametrize("name", ["latin1_no_cookie.py", "bogus_cookie.py", "bom_latin1_cookie.py"])
def test_undecodable_python_files_are_blocked(tmp_path, name):
    (tmp_path / name).write_bytes(SAMPLES[name])
    result = Headrace(str(tmp_path)).check_file(name)
    parse_error = next(v for v in result.violations if v.type == "parse_error")
    assert parse_error.severity == "error" and parse_error.file == name
    assert result.go_ahead is False


def test_declared_encoding_is_used_for_the_checks(tmp_path):
    (tmp_path / "legacy.py").write_bytes(b"# -*- coding: latin-1 -*-\ndef gr\xf6\xdfe():\n    pass\n\n"
                                         b"def BadName():\n    return '\xe9'\n")
    result = Headrace(str(tmp_path)).check_file("legacy.py")
    messages = [v.message for v in result.violations if v.type == "naming"]
    assert len(messages) == 1 and "BadName" in messages[0]
    assert "parse_error" not in _types(result)


def test_other_languages_keep_lenient_decoding(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "app.js").write_bytes(b"function ok() { return '\xe9'; }\n")
    result = Headrace(str(tmp_path)).check_file("app.js")
    assert "parse_error" not in _types(result)
    assert result.go_ahead is True


def test_cli_check_blocks_a_latin1_python_file(tmp_path, monkeypatch, capsys):
    from headrace import cli
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "legacy.py").write_bytes(SAMPLES["latin1_no_cookie.py"])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "legacy.py"])
    assert cli.main() == 1
    assert "parse_error" in capsys.readouterr().out


@pytest.mark.parametrize("code", ["# -*- coding: bogus -*-\nx = 1\n", "\ufeff# coding: latin-1\nx = 1\n",
                                  "#!/usr/bin/env python\n# vim: fileencoding=no-such-codec\nx = 1\n"])
def test_new_code_with_an_unusable_coding_cookie_is_blocked(tmp_path, code):
    # When the declared encoding does not exist or conflicts with the BOM, the interpreter cannot read the file, whatever encoding the code was written in
    assert not _compiles(code.encode("utf-8"))
    guard = Headrace(str(tmp_path))
    result = PreFlightCheckTool().execute_tool(guard, {"file_path": "pkg/m.py", "code": code})
    assert result["go_ahead"] is False
    assert "parse_error" in [v["type"] for v in result["violations"]]


@pytest.mark.parametrize("code", ["# -*- coding: latin-1 -*-\nx = 'é'\n", "# coding: utf-8\nx = 'é'\n",
                                  "x = 'é'\n", "\ufeffx = 1\n", "coding = 'bogus'\n", "x = 1\n\n# coding: bogus\n"])
def test_new_code_with_a_usable_coding_cookie_passes(tmp_path, code):
    result = Headrace(str(tmp_path)).check_new_code("pkg/m.py", code)
    assert "parse_error" not in _types(result)


# ---------- R2R-4 invalid paths do not raise ----------

@pytest.mark.parametrize("bad_path", ["a\x00b.py", "src/\x00/x.py"])
def test_nul_in_path_is_an_error_violation(tmp_path, bad_path):
    guard = Headrace(str(tmp_path))
    for result in (guard.check_new_code(bad_path, "x = 1\n"), guard.check_file(bad_path)):
        assert result.go_ahead is False and result.risk_level == "high"
        assert [v.severity for v in result.violations] == ["error"]
        assert result.violations[0].type == "path"
    # check_naming's path is a language name, never refused (Q6 ruling 2): no path violation, its names are checked
    naming = guard.check_naming("x = 1\n", bad_path)
    assert naming and "path" not in [v.type for v in naming]


def test_overlong_file_name_is_an_error_violation(tmp_path):
    result = Headrace(str(tmp_path)).check_file("x" * 300 + ".py")
    assert result.go_ahead is False
    assert [v.severity for v in result.violations] == ["error"]


def test_tools_report_nul_paths_as_errors(tmp_path):
    guard = Headrace(str(tmp_path))
    # check_file, a verdict tool, answers in its result (Q6 row a): an error-level path violation
    checked = CheckFileTool().execute_tool(guard, {"file_path": "a\x00.py"})
    assert checked["go_ahead"] is False and [(v["type"], v["severity"]) for v in checked["violations"]] == [
        ("path", "error")]
    assert "error" in CheckDependencyTool().execute_tool(guard, {"source": "a\x00.py", "target": "os"})
    assert "error" in CheckDependencyTool().execute_tool(guard, {"source": "src/views/a.py", "target": "src/\x00/b.py"})


# ---------- R2R-8 check_dependency outputs normalized paths ----------

@pytest.fixture
def layered(tmp_path):
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (tmp_path / "src" / "views").mkdir(parents=True)
    (tmp_path / "src" / "repositories").mkdir(parents=True)
    (tmp_path / "src" / "repositories" / "repo.js").write_text("export const r = 1;\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("source, target", [
    ("{root}/src/views/user.py", "{root}/src/repositories/user.py"),
    ("src\\views\\user.py", "src\\repositories\\user.py"),
    ("./src//views/./user.py", "src/repositories/../repositories/user.py"),
])
def test_check_dependency_returns_project_relative_posix_paths(layered, source, target):
    root = layered.as_posix()
    result = CheckDependencyTool().execute_tool(Headrace(str(layered)),
                                                {"source": source.format(root=root), "target": target.format(root=root)})
    assert result["source"] == "src/views/user.py"
    assert result["target"] == "src/repositories/user.py"
    assert (result["source_layer"], result["target_layer"], result["is_forbidden"]) == ("views", "repositories", True)


def test_check_dependency_keeps_module_names_and_normalises_relative_imports(layered):
    guard = Headrace(str(layered))
    module = CheckDependencyTool().execute_tool(guard, {"source": "src\\views\\user.py", "target": "src.repositories.user"})
    assert module["source"] == "src/views/user.py" and module["target"] == "src.repositories.user"
    assert module["is_forbidden"] is True
    relative = CheckDependencyTool().execute_tool(guard, {"source": "src\\views\\page.js",
                                                          "target": "..\\repositories\\repo.js"})
    assert relative["source"] == "src/views/page.js" and relative["target"] == "../repositories/repo.js"
    assert (relative["target_layer"], relative["is_forbidden"]) == ("repositories", True)
