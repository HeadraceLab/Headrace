"""The calls of the D4 state test (tests/test_no_state_persists_between_calls.py), derived from the table of tool
arguments (tools.argument_rows) and from the signatures of the Headrace methods.

An entry point carries state into a session when one of its arguments is a template, a configuration or a language:
- MCP: an argument whose choices are the program's own list of rule choices (choices_from: generate_rules.template and
  generate_rules.layers_from), and a path argument whose extension selects the language: the path kinds PROJECT_FILE
  (the file a tool checks or writes) and LANGUAGE_NAME (check_naming.file_path), the two kinds whose cases include
  NO_LANGUAGE (argument_kinds.cases). No tool argument is a configuration path: the rules file and the languages of
  an MCP session are HEADRACE_CONFIG and HEADRACE_LANGUAGE, read when the session starts (session_settings).
- Python API: every public Headrace method with a parameter named in API_STATE_PARAMETERS; the configuration path and the
  languages are the constructor's config_path and language (session_settings).

The argument forms the derivation takes, and only these (is_rule_choice, selects_language, API_STATE_PARAMETERS): a row
of kind CHOICE with choices_from; a row of path kind PROJECT_FILE or LANGUAGE_NAME; a Headrace parameter named
template, layers_from, language, file_path or path. It does not take a CHOICE without choices_from (a language given as
a plain choice), a row of path kind PROJECT_DIRECTORY or DATA_FILE, an MCP argument that is a configuration path
(none exists today), or an API parameter named otherwise (config_path, languages). A new argument of one of these
forms needs an edit here (a predicate or the parameter list), and test_the_lists_are_derived_from_the_table_and_the_
signatures states the derived MCP tools and API methods exactly, so that a new one shows there until the set is edited.

The later calls are the calls a leak could reach: every call of those language arguments for each code file of the
trial project (a file of another language than the first call's among them), generate_rules without a template,
enforcement_status, enforcement_config and check_naming without a file path (the project language).

Run as a script (python _no_state_leak.py <form> <project> <directory>, form mcp or api), it writes the trial project
at directory and prints, as JSON, the answer of each later call made in its own fresh session (MCP) or on its own fresh
Headrace object (API): one process per form, so that no state of one form is in the other's reference. The reference
makes the later calls in the reverse order of the session under test, so that state the process keeps (a module
global, a class attribute, a cache) from one later call to the next is not in the reference as well."""
import dataclasses
import enum
import inspect
import json
import os
import re
import sys
from pathlib import Path

from headrace.guard import Headrace
from headrace.tools import argument_kinds as kinds
from headrace.tools.argument_rows import BY_TOOL, ROWS

TS = ("export function make_thing(a: number): number { return a; }\n"
      "export function makeOther(a: number): number { return a; }\n")
PY = "def getUserData(userId):\n    return userId\n\n\nclass my_thing:\n    pass\n\n\nMaxSize = 3\n"
OTHER_RULES = "conf/other.yaml"
_OTHER_RULES_TEXT = "naming:\n  functions: camelCase\n  classes: snake_case\nsize:\n  max_file_lines: 3\n"
# The trial projects: the files of each (its manifest, its code files, a second rules file for config_path)
PROJECTS = {
    # Python first, with JavaScript and TypeScript: every naming key decided by the project's names
    "python with javascript": {
        "pyproject.toml": "[project]\nname = 'x'\n",
        "app/core.py": "def getUserData(userId):\n    return userId\n\n\ndef add_two(a, b):\n    return a + b\n",
        "web/main.js": "export function make_thing(a) { return a; }\nexport function makeOther(a) { return a; }\n",
        "web/util.ts": TS, OTHER_RULES: _OTHER_RULES_TEXT},
    # Python with few names, so that a template decides keys the project leaves open (AZL-25's case)
    "python with few names": {
        "pyproject.toml": "[project]\nname = 'x'\n",
        "app/core.py": "def add_two(a, b):\n    return a + b\n",
        "lib/helper.ts": TS, "lib/view.js": "export function make_thing(a) { return a; }\n",
        OTHER_RULES: _OTHER_RULES_TEXT},
    # JavaScript, with a TypeScript and a Python file, whose checkers are built at their first check
    "javascript with typescript and python": {
        "package.json": '{"name": "x"}\n', "src/main.js": "export function fooBar() { return 1; }\n",
        "src/util/helper.ts": TS, "tools/window.py": PY, OTHER_RULES: _OTHER_RULES_TEXT},
}
CODE_SUFFIXES = (".py", ".js", ".ts")
LANGUAGES = ("python", "javascript", "typescript")


def code_files(project: str) -> dict:
    return {name: text for name, text in PROJECTS[project].items() if name.endswith(CODE_SUFFIXES)}


# The language a session setting names: one that is not the project's own (a Python project: JavaScript, with the
# configuration TypeScript; the JavaScript project: Python), so that the setting changes the session's answers
_OTHER_LANGUAGE = {"python with javascript": ("javascript", "typescript"),
                   "python with few names": ("javascript", "typescript"),
                   "javascript with typescript and python": ("python", "python")}


def session_settings(project: str, root: Path):
    """The settings of a whole session: (name, MCP environment, Headrace constructor arguments); the rules file is an
    absolute path in the trial project (a relative one is read against the working directory, not the project)"""
    rules, (alone, with_rules) = str(root / OTHER_RULES), _OTHER_LANGUAGE[project]
    return (("a configuration path", {"HEADRACE_CONFIG": rules}, {"config_path": rules}),
            ("a language", {"HEADRACE_LANGUAGE": alone}, {"language": alone}),
            ("a configuration path and a language", {"HEADRACE_CONFIG": rules, "HEADRACE_LANGUAGE": with_rules},
             {"config_path": rules, "language": with_rules}))


SETTING_NAMES = ("a configuration path", "a language", "a configuration path and a language")
API_STATE_PARAMETERS = ("template", "layers_from", "language", "file_path", "path")
# Fields that record a moment, not an answer: replaced by a fixed value before the comparison
MOMENT_FIELDS = ("timestamp",)
ROOT_MARK = "<root>"


def write_project(root: Path, project: str) -> Path:
    for name, text in PROJECTS[project].items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


# -- MCP ------------------------------------------------------------------------------------------------------------

def is_rule_choice(row) -> bool:
    return row.kind == kinds.CHOICE and bool(row.choices_from)


def selects_language(row) -> bool:
    return row.path_kind in (kinds.PROJECT_FILE, kinds.LANGUAGE_NAME)


def _required(row, files, path):
    """The value of a required argument of a tool besides the one under test, by its kind"""
    if row.kind == kinds.CONTENT:
        return files[path] if path else ""
    if row.kind == kinds.NAME_OR_PATH:
        return "os"
    if row.kind == kinds.CHOICE:
        return row.default
    raise AssertionError(f"no value for the required argument {row.key} ({row.kind}): add one to _required")


def mcp_arguments(row, value, files, path=None):
    """The arguments of row's tool with row set to value and every other required argument filled"""
    arguments = {other.name: _required(other, files, path) for other in BY_TOOL[row.tool] if other.required and other is not row}
    arguments[row.name] = value
    return arguments


def mcp_first_calls(project):
    """(id, tool, arguments): every non-default choice of a rule-choice argument, every file for a language argument"""
    calls, files = [], code_files(project)
    for row in ROWS:
        if is_rule_choice(row):
            calls += [(f"{row.key}={choice}", row.tool, mcp_arguments(row, choice, files))
                      for choice in row.choices if choice != row.default]
        elif selects_language(row):
            calls += [(f"{row.key}={path}", row.tool, mcp_arguments(row, path, files, path)) for path in files]
    return calls


def mcp_later_calls(project):
    """(name, tool, arguments): each language argument for each file, then the calls of the session's rules"""
    files = code_files(project)
    calls = [(f"{row.key}={path}", row.tool, mcp_arguments(row, path, files, path))
             for row in ROWS if selects_language(row) for path in files]
    rule_choices = {row.tool for row in ROWS if is_rule_choice(row)}
    calls += [(f"{tool}()", tool, {}) for tool in sorted(rule_choices)]
    calls += [("enforcement_status()", "enforcement_status", {}),
              ("enforcement_config(get)", "enforcement_config", {"action": "get"}),
              ("check_naming(no file_path)", "check_naming", {"code": PY})]
    return calls


def mcp_later_answers(project, ask) -> dict:
    """ask(tool, arguments) -> the answer's text and isError"""
    return {name: ask(tool, arguments) for name, tool, arguments in mcp_later_calls(project)}


# -- Python API ----------------------------------------------------------------------------------------------------

def _api_value(name, files, path):
    values = {"code": files.get(path, ""), "data": files.get(path, "").encode("utf-8"), "violations": [], "title": "t"}
    if name not in values:
        raise AssertionError(f"no value for the parameter {name}: add one to _api_value")
    return values[name]


def api_entry_points():
    """(method name, the parameters among API_STATE_PARAMETERS) of every public Headrace method that takes one"""
    found = []
    for name, method in inspect.getmembers(Headrace, inspect.isfunction):
        if name.startswith("_"):
            continue
        state = [p for p in inspect.signature(method).parameters if p in API_STATE_PARAMETERS]
        if state:
            found.append((name, state))
    return found


def _api_call(name, parameter, value, files, path=None):
    """(name, args, kwargs) with parameter set to value and every other required parameter filled"""
    kwargs = {}
    for p in list(inspect.signature(getattr(Headrace, name)).parameters.values())[1:]:
        if p.name == parameter:
            kwargs[p.name] = value
        elif p.default is inspect.Parameter.empty:
            kwargs[p.name] = path if p.name in ("file_path", "path") else _api_value(p.name, files, path)
    return name, kwargs


def api_first_calls(project):
    calls, files = [], code_files(project)
    template_choices = {row.name: row for row in ROWS if is_rule_choice(row)}
    for name, parameters in api_entry_points():
        for parameter in parameters:
            if parameter in template_choices:
                row = template_choices[parameter]
                values = [(choice, None) for choice in row.choices if choice != row.default]
            elif parameter == "language":
                values = [(language, None) for language in LANGUAGES]
            else:
                values = [(path, path) for path in files]
            calls += [(f"{name}({parameter}={value})", *_api_call(name, parameter, value, files, path))
                      for value, path in values]
    return calls


ENFORCEMENT_STATUS = "<the enforcement layer's get_status>"


def api_later_calls(project):
    calls, files = [], code_files(project)
    for path, code in files.items():
        calls += [(f"check_new_code({path})", "check_new_code", {"file_path": path, "code": code}),
                  (f"check_file({path})", "check_file", {"file_path": path}),
                  (f"check_naming({path})", "check_naming", {"code": code, "file_path": path}),
                  (f"naming_skips({path})", "naming_skips", {"code": code, "file_path": path}),
                  (f"skipped_checks({path})", "skipped_checks", {"file_path": path, "code": code}),
                  (f"rules_for({path})", "rules_for", {"path": path})]
    calls += [(f"rules_for_language({language})", "rules_for_language", {"language": language}) for language in LANGUAGES]
    calls += [("generate_rules()", "generate_rules", {}),
              ("check_naming(no file_path)", "check_naming", {"code": PY}),
              ("enforcement status", ENFORCEMENT_STATUS, {})]
    return calls


def plain(value):
    """A value of the API as JSON data, in its own order (a set, which has none, sorted)"""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, enum.Enum):
        return plain(value.value)
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(plain(v) for v in value)
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "__dict__"):
        return {k: plain(v) for k, v in vars(value).items() if not k.startswith("_")}
    return repr(value)


def api_call(guard, name, kwargs):
    from headrace.enforcement import get_enforcement
    try:
        if name == ENFORCEMENT_STATUS:
            return json.dumps(plain(get_enforcement(str(guard.project_path), guard).get_status()), default=str)
        return json.dumps(plain(getattr(guard, name)(**kwargs)), default=str)
    except Exception as e:  # an error is an answer too
        return f"{type(e).__name__}: {e}"


def api_later_answers(project, guard) -> dict:
    return {name: api_call(guard, method, kwargs) for name, method, kwargs in api_later_calls(project)}


# -- Comparison ----------------------------------------------------------------------------------------------------

def normalised(answers: dict, root) -> dict:
    """The answers with the project root and the fields that record a moment replaced by fixed values"""
    roots = sorted({str(root), os.path.realpath(str(root))}, key=len, reverse=True)
    fields = "|".join(MOMENT_FIELDS)
    out = {}
    for name, answer in answers.items():
        text = json.dumps(answer) if not isinstance(answer, str) else answer
        for r in roots:
            text = text.replace(json.dumps(r)[1:-1], ROOT_MARK).replace(r, ROOT_MARK)
        out[name] = re.sub(rf'(\\?"(?:{fields})\\?": )-?[0-9.e+-]+', r'\1<moment>', text)
    return out


def differences(got: dict, expected: dict) -> list:
    """The names of the answers that differ"""
    return [name for name in expected if got.get(name) != expected[name]] + [n for n in got if n not in expected]


class McpAsker:
    """One MCP session on the in-process server of _mcp_client (tools/call, as the MCP tests drive it)"""

    def __init__(self, client):
        from _mcp_client import INITIALIZED, initialize
        self.client, self._ids = client, iter(range(100, 100_000))
        client.send(initialize(roots=False), INITIALIZED)
        assert client.recv()["id"] == 1

    def ask(self, tool, arguments):
        from _mcp_client import call
        self.client.send(call(next(self._ids), tool, arguments))
        result = self.client.recv(timeout=120)["result"]
        return {"text": result["content"][0]["text"], "isError": result["isError"]}

    def close(self):
        self.client.close()


# -- A fresh process -----------------------------------------------------------------------------------------------

def fresh_mcp_answers(project, root) -> dict:
    """Each later call in a session of its own, which makes no other call (reverse order: see the module docstring)"""
    from _mcp_client import Client
    os.environ["HEADRACE_PROJECT"] = str(root)
    answers = {}
    for name, tool, arguments in reversed(mcp_later_calls(project)):
        asker = McpAsker(Client())
        try:
            answers[name] = asker.ask(tool, arguments)
        finally:
            asker.close()
    return answers


def fresh_api_answers(project, root) -> dict:
    """Each later call on a Headrace object of its own, which makes no other call"""
    return {name: api_call(Headrace(str(root)), method, kwargs)
            for name, method, kwargs in reversed(api_later_calls(project))}


def main(form, project, directory):
    root = write_project(Path(directory), project)
    answers = fresh_mcp_answers(project, root) if form == "mcp" else fresh_api_answers(project, root)
    sys.stdout.write(json.dumps(normalised(answers, root)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
