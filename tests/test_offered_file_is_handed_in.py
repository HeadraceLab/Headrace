"""Every function that is asked about the imports of one file hands that file to DependencyChecker._context (register row
N-556): the context counts it as a file of the project, whether or not it is on the disk yet. A function that forgot it would
answer for a new file as if the project did not hold it, and nothing would say so.

A function is one of these where a parameter of it names the importing file (IMPORTER). The functions that ask for the whole
scan (the layers' graph, an index, the uses of a change's edges) have no such parameter, and the files they go through are
those of the scan. Blind to it: an importing file held in a variable or an attribute alone, and a context reached by another
name than _context."""
import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "headrace"
IMPORTER = {"importer", "file_path", "rel", "source"}


def _forgetful(source: str):
    """(asked, the functions that know the importing file and do not hand it in): asked, how many calls hand it in"""
    asked, found = 0, []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        known = IMPORTER & {each.arg for each in (*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs)}
        for call in ast.walk(function):
            if not known or not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                                 and call.func.attr == "_context"):
                continue
            given = [*call.args[1:2], *(each.value for each in call.keywords if each.arg == "importer")]
            names = {each.id for value in given for each in ast.walk(value) if isinstance(each, ast.Name)}
            if names & known:
                asked += 1
            else:
                found.append(f"{function.name}:{call.lineno}")
    return asked, found


def test_every_function_that_knows_the_importing_file_hands_it_in():
    answers = {path.relative_to(PACKAGE).as_posix(): _forgetful(path.read_text(encoding="utf-8"))
               for path in sorted(PACKAGE.rglob("*.py"))}
    assert {name: found for name, (_, found) in answers.items() if found} == {}
    # the places the rule is held at: the check of each language, the questions about one import, the stated entries' lines
    assert {name for name, (asked, _) in answers.items() if asked} == {
        "checkers/dependency.py", "checkers/dependency_languages.py", "checkers/layer_pair.py", "checkers/stated_imports.py"}


@pytest.mark.parametrize("call, held", [
    ("self._context(project_map, importer)", True), ("self._context(project_map, normalize_name(importer))", True),
    ("self._context(project_map, importer=importer)", True), ("self._context(project_map)", False),
    ("self._context(project_map, None)", False), ("self._context(project_map, module)", False)])
def test_the_search_sees_a_call_that_forgets_it(call, held):
    asked, found = _forgetful(f"def layer(self, importer, module, project_map):\n    return {call}\n")
    assert (asked, found) == ((1, []) if held else (0, ["layer:2"]))
    assert _forgetful(f"def edges(self, module, project_map):\n    return {call}\n") == (0, [])
