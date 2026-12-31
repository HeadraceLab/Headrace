"""The guard of line K4 (2026-12-21): a module that reads a file of the repository and parses it does both through the
one load, repository_files.load_repository_file, whose model is the parse and whose refusal UNPARSED is every
exception the parse raises (work order K4, section 2: "everything between the bytes and the model of an input is ONE
step of the one reader"). A search of the source (AST) finds every module that calls the one reader directly
(read_repository_file, read_repository_text) and also calls a parser (json.loads, json.load, yaml_reading.load_yaml,
expat's ParserCreate, cargo_toml.parse_manifest): there the parse has an except of its own, a list of exceptions that
is one short of what a text can cause (the cause of the rows 16-3, C13-4, C06-12, 12-8 and C05b-6).

The modules found on 2026-12-21 that this line has not converted stand on ALLOWED, each with its reason; the list
may only shrink (the lead's ruling of 2026-12-19 21:27: "accepted as a way across, with a date in its docstring; the
list may only shrink"): a module found and not listed fails, a module listed and no longer found fails (take it off),
and the list never grows past the size it had on that date.

What it does NOT see (read, not guarded): a module that reads through a helper of another module and parses what it
is handed (the helper's module is seen only if it parses too), and a parse that is not one of the calls named."""
import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
OWN = ("repository_files",)  # the one reader and the load
READERS = {"read_repository_file", "read_repository_text"}
PARSERS = {("json", "loads"), ("json", "load"), (None, "load_yaml"), (None, "ParserCreate"), (None, "parse_manifest")}

TO_CONVERT = "read, then parsed with an except of its own: to be made a load (line K4's shrinking list, 2026-12-21)"
ALLOWED = {
    "checkers.naming": TO_CONVERT,
    "config_fallback": TO_CONVERT,
    "cpp_projects": TO_CONVERT,
    "graph_validate": TO_CONVERT,
    "incremental": TO_CONVERT,
    "js_aliases": TO_CONVERT,
    "js_workspaces": TO_CONVERT,
    "parallel": TO_CONVERT,
    "r_manifests": TO_CONVERT,
    "rule_ui": TO_CONVERT,
    "trend": TO_CONVERT,
}
# The size of the list on 2026-12-21; it may only go down
LARGEST = 11


def _called(call: ast.Call):
    func = call.func
    if isinstance(func, ast.Name):
        return None, func.id
    if isinstance(func, ast.Attribute):
        return (func.value.id if isinstance(func.value, ast.Name) else ""), func.attr
    return "", ""


def _reads_and_parses(src: Path = SRC):
    found = set()
    for path in sorted(src.rglob("*.py")):
        module = ".".join(path.relative_to(src).with_suffix("").parts)
        if module in OWN:
            continue
        reads = parses = False
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            owner, name = _called(node)
            reads = reads or name in READERS
            parses = parses or (owner, name) in PARSERS or (owner != "json" and (None, name) in PARSERS)
        if reads and parses:
            found.add(module)
    return found


def test_every_module_that_reads_a_repository_file_and_parses_it_does_it_through_the_load():
    found = _reads_and_parses()
    assert not found - set(ALLOWED), f"parse through repository_files.load_repository_file: {sorted(found - set(ALLOWED))}"
    assert not set(ALLOWED) - found, f"no longer found, take off ALLOWED: {sorted(set(ALLOWED) - found)}"


def test_the_list_of_modules_not_yet_converted_only_shrinks_and_gives_each_its_reason():
    assert len(ALLOWED) <= LARGEST
    assert all(reason.strip() for reason in ALLOWED.values())


def test_the_guard_finds_a_read_and_a_parse_in_one_module(tmp_path):
    """The search itself: a module that reads with the one reader and parses with json is found"""
    package = tmp_path / "headrace"
    package.mkdir()
    (package / "odd.py").write_text("import json\nfrom .repository_files import read_repository_file\n"
                                    "def f(root):\n    return json.loads(read_repository_file(root, 'a', K).data)\n",
                                    encoding="utf-8")
    (package / "fine.py").write_text("import json\nfrom .repository_files import load_repository_file\n"
                                     "def f(root):\n    return load_repository_file(root, 'a', K, json.loads, form='JSON')\n",
                                     encoding="utf-8")
    assert _reads_and_parses(package) == {"odd"}
