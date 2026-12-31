"""No test reads docs/CHANGELOG.md by position (queue row changelog-readers-first-subsection, invariant A): a test that
needs [Unreleased], the span above a release, or a subsection of them reads it through tests/_changelog.py, by version,
heading and first words, so a stream that adds an `### Added` or a `### Fixed` under [Unreleased] moves no reader
(tests/test_changelog_reader.py holds the helper to that with both subsections injected).

The guard reads the source of every module under tests/ (the helper, its test and this file aside) and finds four
forms, each a call in the code (a docstring or a string that is not cut with is not a reading):
1. a cut at "## [Unreleased]" (`index`, `find`, `split`, `partition` and their right-hand forms);
2. a section taken by its place: `split("\\n## [")` (or "## [") subscripted with anything but `[0]`, the text of the
   named section the split started from (`text.split("\\n## [", 2)[1]`, the second section, is the form);
3. a cut at the first `### Added`, `### Changed`, `### Fixed`, `### Deprecated`, `### Removed` or `### Security` (with
   or without a newline before it) of a text that holds more than one section or subsection: the whole file (a name
   `CHANGELOG` or `changelog`, or a `read_text()` of a path that names CHANGELOG.md), `_changelog.text()`,
   `_changelog.section()`, `_changelog.since()` without a heading, or a name of the same function bound to one of
   these or to a slice or a split of form 1;
4. a subsection taken by its place: a split or partition at a bare heading, `"### "` or `"\\n### "` (any heading),
   subscripted with anything but `[0]`, on any text (`_changelog.section("Unreleased").split("\\n### ", 2)[1]`, the
   first subsection, is the form; `part.split("\\n### ", 1)[0]`, the end of a subsection, is not).

What it does not see: a whole-file or section text bound to another name than those (or passed into another
function) and cut there at a named subsection heading; a span cut out with a release heading as its start and its
first named `###` taken (the readers of a RELEASED section by its own version heading stay as they are, the lead's
ruling A of 2026-12-08: frozen text, which no stream moves); an `index` or `find` of a bare heading used as a start
(`text[text.index("\\n### "):]`; as an end it is a reading by name, and the two are not told apart); a position read
without the methods above (a regular expression, as `re.search(r"^## \\[\\d+")` for the first release, a line number,
`splitlines()[n]`, a loop that counts headings)."""
import ast
import re
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ASIDE = {"_changelog.py", "test_changelog_reader.py", "test_changelog_read_by_name.py"}
CUTS = {"index", "rindex", "find", "rfind", "split", "rsplit", "partition", "rpartition"}
KIND = re.compile(r"^\n?### (Added|Changed|Fixed|Deprecated|Removed|Security)\b")
WHOLE_NAMES = {"CHANGELOG", "changelog"}
BARE = {"\n### ", "### ", "\n###", "###"}


def _cut(node):
    """(receiver, first argument) of a call `<receiver>.<cut>("<text>", ...)`, else None"""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in CUTS and node.args
            and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
        return node.func.value, node.args[0].value
    return None


def _helper_call(node, names):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "_changelog" and node.func.attr in names)


def _many_sections(node, bound):
    """Whether an expression is a text that holds more than one section of the CHANGELOG"""
    if isinstance(node, ast.Name):
        return node.id in WHOLE_NAMES or node.id in bound
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "read_text":
        return "CHANGELOG" in ast.unparse(node.func.value)
    if _helper_call(node, {"text", "section"}) or (_helper_call(node, {"since"}) and len(node.args) < 2):
        return True
    return any(_cut(sub) and "## [Unreleased]" in _cut(sub)[1] for sub in ast.walk(node))


def _bound(function):
    """The names a function binds to a text of more than one section"""
    bound = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Assign) and _many_sections(node.value, bound):
            bound.update(target.id for target in node.targets if isinstance(target, ast.Name))
    return bound


def positional_reads(source: str):
    """(line, form, text) of each reading by position in a module's source"""
    tree = ast.parse(source)
    found = []
    scopes = [tree] + [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for node in ast.walk(tree):
        cut = _cut(node)
        if cut and "## [Unreleased]" in cut[1]:
            found.append((node.lineno, 1, ast.unparse(node)))
        if (isinstance(node, ast.Subscript) and _cut(node.value) and _cut(node.value)[1] in ("\n## [", "## [")
                and _cut(node.value)[0] is not None and node.value.func.attr in ("split", "rsplit")
                and not (isinstance(node.slice, ast.Constant) and node.slice.value == 0)):
            found.append((node.lineno, 2, ast.unparse(node)))
        if (isinstance(node, ast.Subscript) and _cut(node.value) and _cut(node.value)[1] in BARE
                and node.value.func.attr in ("split", "rsplit", "partition", "rpartition")
                and not (isinstance(node.slice, ast.Constant) and node.slice.value == 0)):
            found.append((node.lineno, 4, ast.unparse(node)))
    for scope in scopes:
        bound = _bound(scope) if scope is not tree else set()
        for node in ast.walk(scope):
            cut = _cut(node)
            if cut and KIND.match(cut[1]) and _many_sections(cut[0], bound):
                found.append((node.lineno, 3, ast.unparse(node)))
    return sorted(set(found))


def test_the_three_forms_are_found_and_a_reading_by_name_is_not():
    sample = '''
def f(CHANGELOG, text):
    a = CHANGELOG[CHANGELOG.index("## [Unreleased]"):CHANGELOG.index("## [0.1.1]")]
    b = text.split("\\n## [", 2)[1]
    c = CHANGELOG.index("### Changed")
    d = a[a.index("### Fixed"):]
    e = _changelog.since("0.1.2")
    g = e.split("### Added", 1)[1]
    ok1 = text.split("## [0.1.3]", 1)[1].split("\\n## [", 1)[0]
    ok2 = ok1.split("### Added", 1)[1]
    ok3 = _changelog.since("0.1.2", "Added")
    ok4 = "### Changed" in CHANGELOG
'''
    forms = [(line, form) for line, form, _ in positional_reads(sample)]
    assert forms == [(3, 1), (4, 2), (5, 3), (6, 3), (8, 3)], forms


def test_a_split_at_a_bare_heading_partition_and_a_section_s_first_subsection_are_found():
    """Form 4 (a split at a bare "### " taken by place, the look's two mutants at tests/test_mcp_fitting.py), form 1 and
    form 3 made with partition and rpartition, a heading led by a newline, and a cut at the first named heading of
    `_changelog.section()`, which holds several subsections; the end of a subsection (`[0]`) is not found"""
    sample = '''
def f(CHANGELOG, text):
    a = _changelog.section("Unreleased").split("\\n### ", 2)[1]
    whole = _changelog.text()
    b = whole.split("\\n### ", 2)[1]
    c = text.split("### ")[1:]
    d = CHANGELOG.partition("## [Unreleased]")[2]
    e = CHANGELOG.rpartition("\\n### Fixed")[2]
    g = CHANGELOG.index("\\n### Changed")
    h = _changelog.section("Unreleased").index("### Changed")
    ok1 = text.split("\\n### ", 1)[0]
    ok2 = _changelog.subsection("Unreleased", "Changed")
    ok3 = text.partition("\\n### ")[0]
'''
    forms = [(line, form) for line, form, _ in positional_reads(sample)]
    assert forms == [(3, 4), (5, 4), (6, 4), (7, 1), (8, 3), (9, 3), (10, 3)], forms


def test_no_test_reads_the_changelog_by_position():
    found = [f"{path.relative_to(TESTS.parent)}:{line}: form {form}: {text}"
             for path in sorted(TESTS.rglob("*.py")) if path.name not in ASIDE
             for line, form, text in positional_reads(path.read_text(encoding="utf-8"))]
    assert found == [], "read through tests/_changelog.py:\n" + "\n".join(found)
