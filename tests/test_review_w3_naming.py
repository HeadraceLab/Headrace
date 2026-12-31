"""Review round 2, W3-9: false positives and dead rules in the naming check (constants, file names, JS/TS)."""
import pytest

from headrace import Headrace
from headrace.checkers.naming import NamingChecker
from headrace.config import ConfigManager


def names(violations):
    return sorted(v.message for v in violations)


def py(code, path="src/app/mod.py", config=None):
    return NamingChecker(config or {}, "python").check(code, path)


def js(code, path="src/app.js", config=None, language="javascript"):
    return NamingChecker(config or {}, language).check(code, path)


# ---------- Python: false positives ----------

FRAMEWORK_CODE = '''
import ast, unittest, http.server
from django.test import TestCase
_CACHE = {}
_MAX_RETRIES = 3
class _Helper:
    pass
class Visitor(ast.NodeVisitor):
    def visit_FunctionDef(self, node):
        pass
    def depart_section(self, node):
        pass
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        pass
    def do_POST(self):
        pass
class T(TestCase):
    @classmethod
    def setUpTestData(cls):
        pass
    def setUp(self):
        pass
    @classmethod
    def tearDownClass(cls):
        pass
class A(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        pass
    async def asyncTearDown(self):
        pass
def größe():
    pass
class Größe:
    pass
def __getattr__(name):
    pass
def _private_helper():
    pass
'''


def test_framework_hooks_private_and_unicode_names_pass():
    assert py(FRAMEWORK_CODE) == []


@pytest.mark.parametrize("code, fragment", [
    ("def BadName():\n    pass\n", "BadName"),
    ("def _badName():\n    pass\n", "_badName"),
    ("class my_class:\n    pass\n", "my_class"),
    ("class _my_class:\n    pass\n", "_my_class"),
    ("def do_get():\n    pass\n", None),
    ("def doGet():\n    pass\n", "doGet"),
])
def test_real_violations_still_reported(code, fragment):
    result = py(code)
    if fragment is None:
        assert result == []
    else:
        assert len(result) == 1 and fragment in result[0].message and result[0].line == 1


def test_naming_ignore_patterns():
    config = {"ignore": ["legacy*", "Old_*"]}
    code = "def legacyThing():\n    pass\nclass Old_Model:\n    pass\ndef NewBad():\n    pass\n"
    result = py(code, config=config)
    assert len(result) == 1 and "NewBad" in result[0].message


# ---------- Python: constant rules ----------

CONSTANTS = '''
import logging
from typing import Final
import typing
MAX_RETRIES = 3
PAIR = (1, 2)
max_retries = 3
pair = (1, "a")
names = frozenset({"a", "b"})
neg = -1
ratio: float = 0.5
timeout: Final = 5
name: typing.Final[str] = make()
logger = logging.getLogger(__name__)
_cache = {}
nothing = None
__version__ = "1.0"
counter = 0
twice = 1
twice = 2
def inc():
    global counter
    counter += 1
    local_value = 5
class Config:
    attr = 1
'''


def test_module_level_literal_constants_must_be_upper_snake():
    result = py(CONSTANTS)
    flagged = {v.message.split("'")[1]: (v.severity, v.line) for v in result}
    assert set(flagged) == {"max_retries", "pair", "names", "neg", "ratio", "timeout", "name"}
    assert all(severity == "info" for severity, _ in flagged.values())
    assert flagged["max_retries"][1] == 7


# ---------- File-name rules ----------

@pytest.mark.parametrize("path, bad", [
    ("src/MyBadFile.py", True),
    ("src/my-script.py", True),
    ("src/my_file.py", False),
    ("pkg/__init__.py", False),
    ("pkg/__main__.py", False),
    ("conftest.py", False),
    ("setup.py", False),
    ("app/migrations/0001_initial.py", False),
    ("src/_private.py", False),
])
def test_python_file_names(path, bad):
    result = [v for v in py("x = 1\n".replace("x", "X"), path) if "file name" in v.message]
    assert bool(result) is bad
    if bad:
        assert result[0].severity == "info" and result[0].file == path


def test_javascript_has_no_file_rule_unless_configured():
    assert [v for v in js("const X = 1;\n", "src/App.jsx") if "file name" in v.message] == []
    configured = js("const X = 1;\n", "src/user_profile.js", config={"files": "camelCase"})
    assert [v for v in configured if "file name" in v.message]
    assert not [v for v in js("const X = 1;\n", "src/userProfile.test.js", config={"files": "camelCase"})
                if "file name" in v.message]


# ---------- JS / TS ----------

def test_react_components_and_prose_do_not_trigger():
    code = ("// This class handles the user session\n"
            "/* class should not be read from here either */\n"
            "function App() { return null; }\n"
            "const Button = () => null;\n"
            "const fetchUser = async (id) => id;\n"
            "const message = \"function Bad_Name() {} class bad_class {}\";\n"
            "const tpl = `class also_not_a_class`;\n"
            "export default App;\n")
    assert js(code, "src/App.jsx") == []


def test_js_violations_have_lines():
    code = "const ok = 1;\n\nfunction bad_name() {}\nclass bad_class {}\nconst total_sum = (a + b) * 2;\n"
    result = js(code)
    assert [(v.message.split("'")[1], v.line) for v in result] == [("bad_name", 3), ("bad_class", 4)]


def test_typescript_uses_same_rules():
    assert js("export function useThing() {}\nexport class Store {}\n", "src/store.ts", language="typescript") == []


def test_js_project_defaults_to_camel_case_functions(tmp_path):
    (tmp_path / "package.json").write_text("{}", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "app.js").write_text("function doThing() { return 1; }\nconst Button = () => null;\n",
                                             encoding="utf-8")
    guard = Headrace(str(tmp_path))
    assert [v for v in guard.check_file("src/app.js").violations if v.type == "naming"] == []
    assert guard.generate_rules()["naming"]["functions"] == "camelCase"
    assert "files" not in guard.generate_rules()["naming"]


def test_python_default_naming_unchanged():
    assert ConfigManager.DEFAULT_CONFIG["naming"]["functions"] == "snake_case"
    from pathlib import Path
    assert ConfigManager(Path(".")).get_naming_config()["files"] == "snake_case"


def test_check_naming_tool_uses_file_extension(tmp_path):
    from headrace.tools.check_tools import CheckNamingTool
    guard = Headrace(str(tmp_path))
    result = CheckNamingTool().execute_tool(guard, {"code": "function App() {}\n", "file_path": "web/App.jsx"})
    assert result["violations_count"] == 0
    result = CheckNamingTool().execute_tool(guard, {"code": "def (:\n"})
    assert [v["type"] for v in result["violations"]] == ["parse_error"]
