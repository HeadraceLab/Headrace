"""docs/CONTRIBUTING.md says how each of the program's tables is added to (stage S6 of the structure plan), and its
sections are held to the program here.

The tables are not listed in this file: they are the modules of the package that the conformance suite's lists
(tests/conformance) import and that define, at module level, a tuple of rows (NamedTuple instances). CONTRIBUTING has
one "## Adding ..." section for each such module, whose "**The table**" paragraph names the module and one of its
tuples of rows, and no other "## Adding ..." section.

Every module, function, table and test file a section names in backquotes exists under that name, so that a rename
fails here: a path ending in .py is a file of the package, of the repository or of tests/ (a placeholder such as
<family> or * matches at least one); a dotted name is imported attribute by attribute (a class is found in the module
that defines it); any other name with a capital letter, an underscore or a call's parentheses is a name the package
binds, a value the program's tables hold (a kind, a key, a template, a language, an argument, a field), or a name a
test module binds. Words without such a mark (a column such as `way`, a value such as `js`) are read as words.
"""
import ast
import builtins
import importlib
import re
from functools import lru_cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "headrace"
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
ADDING = "## Adding "
INTRO = "## Adding to the program"
_TOKEN = re.compile(r"`([^`\n]+)`")
_NAME = re.compile(r"^[A-Za-z_<][\w<>]*(\.[A-Za-z_<][\w<>]*)*(\(\))?$")
_PLACEHOLDER = re.compile(r"<[a-z]+>")
_CALL = re.compile(r"\(\.\.\.\)$")


def _sections():
    """The "## Adding ..." sections of CONTRIBUTING (the introduction to them aside): heading -> text, each up to the
    next heading of level 2"""
    parts = re.split(r"^(?=## )", CONTRIBUTING, flags=re.M)
    return {part.splitlines()[0]: part for part in parts if part.startswith(ADDING) and not part.startswith(INTRO)}


SECTIONS = _sections()


def _module_name(path: Path) -> str:
    return ".".join(("headrace", *path.relative_to(PACKAGE).with_suffix("").parts))


def _assigned(tree: ast.Module):
    """The names a module assigns at its top level"""
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(
            node, ast.AnnAssign) else []
        for target in targets:
            if isinstance(target, ast.Name):
                yield target.id


def _conformance_imports():
    """The modules of the package the conformance suite's lists import"""
    found = set()
    for path in sorted((ROOT / "tests" / "conformance").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("headrace"):
                found.add(node.module)
    return found


def _is_rows(value) -> bool:
    return isinstance(value, tuple) and len(value) >= 3 and all(
        isinstance(item, tuple) and hasattr(type(item), "_fields") for item in value)


@lru_cache(maxsize=None)
def table_modules():
    """module path relative to src/headrace -> the names of the tuples of rows it defines (not those it imports)"""
    tables = {}
    for name in sorted(_conformance_imports()):
        module = importlib.import_module(name)
        path = Path(module.__file__)
        if path.name == "__init__.py":
            continue
        own = set(_assigned(ast.parse(path.read_text(encoding="utf-8"))))
        rows = tuple(key for key, value in vars(module).items() if key in own and not key.startswith("_")
                     and _is_rows(value))
        if rows:
            tables[path.relative_to(PACKAGE).as_posix()] = rows
    return tables


def test_the_tables_are_the_five_of_the_structure_plan_and_the_sixth():
    """What the derivation finds: if a table is added or moved, CONTRIBUTING needs a section for it (next test); the
    sixth, the outputs a person reads, since step 7 of the result design"""
    assert set(table_modules()) == {"core_findings.py", "core_result_fields.py", "tools/argument_rows.py",
                                    "config_keys.py", "language_table.py", "core_person_outputs.py"}


def _table_paragraph(text: str) -> str:
    start = text.index("**The table**")
    return text[start:text.index("\n\n", start)]


def test_contributing_has_one_adding_section_for_each_table():
    tables = table_modules()
    owners = {module: [heading for heading, text in SECTIONS.items()
                       if f"`{module}`" in _table_paragraph(text)] for module in tables}
    assert {module: len(found) for module, found in owners.items()} == {module: 1 for module in tables}
    assert len(SECTIONS) == len(tables)
    for module, (heading,) in owners.items():
        paragraph = _table_paragraph(SECTIONS[heading])
        assert any(f"`{rows}`" in paragraph for rows in tables[module]), (heading, tables[module])


def test_each_section_has_the_parts_of_the_form():
    """Where the table is, what a row holds, the steps (the row first, then the tests to run), what is new by nature,
    and what must not be done"""
    for heading, text in SECTIONS.items():
        for part in ("**The table**", "holds**", "\n1. ", "Run `pytest tests/", "**New by nature**", "**Do not**"):
            assert part in text, (heading, part)


# What the key section names because a rehearsal of a key that may be set in family rules (2026-11-25) met it only in
# the full suite or in the tests' code: name -> what the section says of it. Like every other name of a section, each is
# held to the program by the tests below (a file that exists, a test bound in the file the sentence gives it)
KEY_SECTION_NAMES = {
    "tests/test_rules_per_language_names.py": "pins family_keys() of a section, for a key that family rules may hold",
    "tests/test_self_compliance_docs.py": "pins the default size limits (DEFAULT_SIZE) to the three of the CHANGELOG",
    "test_no_key_that_enters_the_cache_is_allowed_in_family_rules": "the cache column takes shared-only keys",
    "test_the_column_names_the_keys_that_enter_the_cache": "the set of keys that enter the cache is pinned",
    "test_a_family_key_changes_its_family_s_files_and_no_other": "a family key changes a file of each listed family",
    "test_a_shared_value_reaches_the_families_of_its_reach_and_no_other": "its shared value too, by its reach",
    "NAMED": "where a sample cannot show the effect, the reason stated",
    "_FLOAT": "a whole-number row brings strict expected failures of its own (100.0), one per file it may be in",
    "test_the_cells_of_each_reason_from_the_rows": "the test those expected failures belong to",
    "scripts/write_example_rules.py": "writes the example rules files from the program, as a step of its own",
}
KEY_SECTION = "## Adding a configuration key"


def test_the_key_section_names_what_a_key_that_family_rules_may_hold_meets():
    text = SECTIONS[KEY_SECTION]
    named = {word for token in _TOKEN.findall(text) for word in (token, *token.split())}  # a command word by word
    assert [name for name in KEY_SECTION_NAMES if name not in named] == []
    steps = re.findall(r"^\d+\. .*$", text, re.M)
    writer = [step for step in steps if "`python3 scripts/write_example_rules.py`" in step]
    assert len(writer) == 1 and steps.index(writer[0]) < len(steps) - 1, "a step of its own, before the full suite"
    assert re.match(r"\d+\. Write the example rules files ", writer[0]), "a step of its own, not joined to another"


# ---------- The names a section gives exist ----------

def _files():
    yield from (path for path in PACKAGE.rglob("*.py"))
    yield from (path for path in (ROOT / "tests").rglob("*.py"))


@lru_cache(maxsize=None)
def bound_names():
    """Every name the package, the tests and the scripts bind: at a module's top level (imports included), in a class (fields,
    attributes, methods), and every function and class anywhere"""
    names = set()
    for path in _files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
            elif isinstance(node, ast.Assign):
                names.update(target.id for target in node.targets if isinstance(target, ast.Name))
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                names.add(node.target.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and path.is_relative_to(PACKAGE):
                names.add(node.value)  # a word the package writes: a file name it looks for, a protocol key
    for script in (ROOT / "scripts").glob("*.sh"):  # the variables of the matrix script (TS_DEPS)
        names.update(re.findall(r"^\s*([A-Z_]+)=", script.read_text(encoding="utf-8"), re.M))
    return names | set(dir(builtins))


@lru_cache(maxsize=None)
def table_values():
    """The values the program's tables hold that a section may name: kinds, keys and their parts, templates, languages
    and families, tools and arguments, fields and their parts"""
    from headrace.config_keys import KEY_PATHS
    from headrace.core_findings import NAMES
    from headrace.core_result_fields import BY_PATH
    from headrace.languages import FAMILY_NAMES, LANGUAGE_NAMES
    from headrace.rule_ui import RuleUI
    from headrace.tools.argument_rows import ROWS, TOOLS
    values = set(NAMES) | set(LANGUAGE_NAMES) | set(FAMILY_NAMES)
    values |= {template.name for template in RuleUI.TEMPLATES}
    values |= {row.name for row in ROWS} | {tool.name for tool in TOOLS}
    for path in (*KEY_PATHS, *BY_PATH):
        values.add(path)
        values.update(part.removesuffix("[]") for part in path.split("."))
    return values


@lru_cache(maxsize=None)
def _homes():
    """The name of each class, function and table the package defines at a module's top level -> that module's name"""
    homes = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                homes.setdefault(node.name, _module_name(path))
        for name in _assigned(tree):
            homes.setdefault(name, _module_name(path))
    return homes


def _class_home(name: str):
    """The module that defines a class, function or table of the package named name, imported"""
    home = _homes().get(name)
    return None if home is None else importlib.import_module(home)


def _module(parts):
    """The longest prefix of parts that is a module of the package, imported, and the rest"""
    for end in range(len(parts), 0, -1):
        candidate = PACKAGE.joinpath(*parts[:end])
        if candidate.with_suffix(".py").is_file() or (candidate / "__init__.py").is_file():
            return importlib.import_module(".".join(("headrace", *parts[:end]))), parts[end:]
    home = _class_home(parts[0])
    return (home, parts) if home is not None else (None, parts)


def _resolves(dotted: str) -> bool:
    module, rest = _module(dotted.split("."))
    target = module
    for part in rest:
        if target is None:
            return False
        fields = getattr(target, "__dataclass_fields__", None) or {}
        if part in fields:  # a field of a dataclass without a default is no class attribute
            return True
        if not hasattr(target, part):
            return False
        target = getattr(target, part)
    return target is not None


def _expansions(token: str):
    """A name with a placeholder (<family>, <language>, <name>) stands for the names of the families or languages"""
    if not _PLACEHOLDER.search(token):
        return [token]
    return [_PLACEHOLDER.sub(name, token) for name in sorted(table_values())]


def _path_exists(token: str) -> bool:
    pattern = _PLACEHOLDER.sub("*", token)
    bases = (ROOT, PACKAGE) if not token.startswith(("tests/", "scripts/", "src/")) else (ROOT,)
    return any(any(base.glob(pattern)) for base in bases)


def _marked(name: str) -> bool:
    """Whether a name has a mark of a program's name: a capital letter, an underscore, a call or a dot"""
    return bool(re.search(r"[A-Z_.(]", name))


def _is_program_path(dotted: str) -> bool:
    """Whether a dotted name begins with a module of the package or a class or function it defines (a file name of a
    user's project, such as Cargo.toml, does not)"""
    module, _ = _module(dotted.split("."))
    return module is not None


def _missing(token: str):
    """None when the token names something that exists (or is a plain word), else what is missing; a command is read
    word by word"""
    if " " in token:
        found = [what for word in token.split() if (what := _missing(word.split("=")[-1])) is not None]
        return found[0] if found else None
    if token.endswith(".py") or re.match(r"^(tests|scripts|src|docs|schemas|examples)/", token):
        return None if _path_exists(token) else "file"
    token = _CALL.sub("()", token)  # names_where(...) is read as names_where()
    if not _NAME.match(token) or not _marked(token):
        return None
    name = token.removesuffix("()")
    if name in bound_names():  # a name, or a file name the package looks for (_targets.R)
        return None
    candidates = _expansions(name)
    if "." in name and not any(value in table_values() for value in candidates):
        if not any(_is_program_path(candidate) for candidate in candidates):
            return None
        return None if any(_resolves(candidate) for candidate in candidates) else "dotted name"
    if (PACKAGE / f"{name}.py").is_file() or (PACKAGE / name / "__init__.py").is_file():
        return None
    if any(candidate in bound_names() or candidate in table_values() for candidate in candidates):
        return None
    return "name"


@lru_cache(maxsize=None)
def _bound_in(path: Path) -> frozenset:
    """The names a file binds: a module anywhere in it, the variables of a shell script"""
    text = path.read_text(encoding="utf-8")
    if path.suffix != ".py":
        return frozenset(re.findall(r"^\s*([A-Z_]+)=", text, re.M))
    names = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return frozenset(names)


def _files_named(token: str):
    """The files of the repository a token names: a path, a module written as a name or a dotted name, the module
    of the class, function or table a dotted name begins with"""
    parts = token.split(".")
    paths = [token] if token.endswith((".py", ".sh")) else []
    paths += [path for end in range(len(parts), 0, -1)
              for path in ("/".join(parts[:end]) + ".py", "/".join(parts[:end]) + "/__init__.py")]
    found = [base / path for path in paths for base in (PACKAGE, ROOT) if (base / path).is_file()]
    home = _homes().get(parts[0]) if len(parts) > 1 else None  # Class.attr: the module of the class
    return found + ([PACKAGE.joinpath(*home.split(".")[1:]).with_suffix(".py")] if home else [])


def _section_files(text: str) -> set:
    words = (word for token in _TOKEN.findall(text) for word in token.split())
    return {path for word in words for path in _files_named(_CALL.sub("", word).removesuffix("()"))}


def _strings_of_the_package() -> set:
    return {node.value for path in PACKAGE.rglob("*.py") for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)}


def _unbound(text: str) -> list:
    """The bare names of a section (no dot) that no file the section names binds: a name moved to or renamed into
    one that exists elsewhere is caught here (review of S6, finding 12); a table value, a builtin, a module, and a word
    the package writes (a file name it looks for) are no names of a file"""
    files, strings = _section_files(text), _strings_of_the_package()
    unbound = []
    for token in dict.fromkeys(_TOKEN.findall(text)):
        name = _CALL.sub("", token).removesuffix("()")
        if not re.fullmatch(r"[A-Za-z_]\w*", name) or not _marked(name) or name in table_values():
            continue
        if name in dir(builtins) or name in strings or _files_named(name):
            continue
        if not any(name in _bound_in(path) for path in files):
            unbound.append(name)
    return unbound


# "`NAME` of `file.py`", "`NAME` in `file.py`": the sentence gives the name its file
_OF_FILE = re.compile(r"`([A-Za-z_]\w*)(?:\(\.\.\.\)|\(\))?` (?:of|in) `([\w/<>.*-]+\.(?:py|sh))`")


def _misplaced(text: str) -> list:
    """The names a sentence gives a file ("`X` of `f.py`", "`X` in `f.py`") that the file does not bind (second read of
    S6, point 3: a name swapped for one another named file binds). A name whose file the sentence does not say is held
    only by test_every_bare_name_is_bound_in_a_file_its_section_names, to the files of its section: that is this test's
    known limit"""
    misplaced = []
    for name, token in _OF_FILE.findall(text):
        files = _files_named(token)
        if files and name not in table_values() and not any(name in _bound_in(path) for path in files):
            misplaced.append(f"{name} of {token}")
    return misplaced


@pytest.mark.parametrize("heading", sorted(SECTIONS))
def test_every_name_a_sentence_gives_a_file_is_bound_there(heading):
    assert _misplaced(SECTIONS[heading]) == []


@pytest.mark.parametrize("heading", sorted(SECTIONS))
def test_every_bare_name_is_bound_in_a_file_its_section_names(heading):
    assert _unbound(SECTIONS[heading]) == []


@pytest.mark.parametrize("heading", sorted(SECTIONS))
def test_every_name_a_section_gives_exists(heading):
    tokens = dict.fromkeys(_TOKEN.findall(SECTIONS[heading]))
    missing = {token: what for token in tokens if (what := _missing(token)) is not None}
    assert missing == {}


def test_the_names_test_fails_on_a_renamed_name():
    """The check itself: a module, a table, a function, a dotted name and a test file that do not exist are missing"""
    assert _missing("core_findingz.py") == "file"
    assert _missing("KINDZ") == "name"
    assert _missing("names_wherever()") == "name"
    assert _missing("CoreChecker._run_checkerz") == "dotted name"
    assert _missing("tests/test_conformance_findingz.py") == "file"
    assert _missing("tests/test_<language>_docz.py") == "file"
    assert _missing("CoreChecker._run_checkers") is None and _missing("tests/test_<language>_docs.py") is None
    assert _missing("names_wherez(...)") == "name" and _missing("names_where(...)") is None
    assert _missing("docs/APIZ.md") == "file" and _missing("docs/API.md") is None
    # a table renamed into a name that exists elsewhere (language_table.ROW) in a section that names config_keys.py
    assert _unbound("The table: `config_keys.py`, `ROW`.") == ["ROW"]
    assert _unbound("The table: `config_keys.py`, `ROWS`.") == []
    assert _misplaced("a reason (`SAMPLES` of `tests/test_config_schema_probes.py`)") == [
        "SAMPLES of tests/test_config_schema_probes.py"]
    assert _misplaced("a reason (`NULL_DISAGREE` of `tests/test_config_schema_probes.py`)") == []


def _workflow() -> str:
    """The "## Workflow" section of CONTRIBUTING, up to its first subsection"""
    return CONTRIBUTING.split("\n## Workflow\n", 1)[1].split("\n### ", 1)[0]


def test_the_workflow_states_the_review_before_a_merge():
    """The review before a merge (the lead's brief of 2026-11-27; not G-06's boundary review of a feature before its
    design, which stays open), written into the workflow as the team practises it: an independent review against the
    change's impact list with a reproduction for each finding, a refuter for each finding of high or medium severity,
    rework and a second check; on the join, the identity run (outputs of every command and tool, times aside) on
    Headrace itself and the reference repositories, and the ten-environment matrix"""
    paragraphs = [block for block in _workflow().split("\n\n") if block.startswith("**Review before a merge**")]
    assert len(paragraphs) == 1
    text = " ".join(paragraphs[0].split())
    for words in ("who did not write the change", "against its impact list", "with a reproduction",
                  "high or medium severity", "tries to refute it", "reworked and checked again", "identity run",
                  "outputs of every command and tool", "times aside", "reference repositories", "ten environments",
                  "with the main branch"):
        assert words in text, words
    command = "scripts/test-matrix.sh --tree-sitter --linux"
    assert f"`{command}`" in text
    # how many environments run at the same time is the gate's launcher's choice (--jobs), not the workflow's: the
    # sentence names no number of jobs, so that it stays true whichever the launcher runs
    assert "--jobs=" not in text and "the `--jobs` option" in text
    testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
    assert any(line.startswith(command) and "ten environments" in line for line in testing.split("\n"))
    assert (ROOT / "docs" / "PERFORMANCE.md").read_text(encoding="utf-8").count(
        "the reference repositories of Headrace's identity checks") == 1


_NUMBER_WORDS = {"eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def test_testing_runs_the_environments_of_both_options_all_at_the_same_time():
    """The line of docs/TESTING.md that the workflow's sentence points to, `scripts/test-matrix.sh --tree-sitter --linux
    --jobs=N  # the same <n> environments, all at the same time` (the second look at gate-statement, L1): "all at the
    same time" is true only when N is the number of environments the two options give, and the word names that number.
    That number is read in scripts/test-matrix.sh: its VERSIONS, one lane each, and the lanes it adds under a condition
    on the options, all of which hold with both (ts3.12, the two Linux containers, the container with the extra)"""
    command = "scripts/test-matrix.sh --tree-sitter --linux --jobs="
    lines = [line for line in (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8").split("\n")
             if line.startswith(command)]
    assert len(lines) == 1, lines
    found = re.match(re.escape(command) + r"(\d+)\s+# the same (\w+) environments, all at the same time$", lines[0])
    assert found, lines[0]
    script = (ROOT / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")
    versions = re.search(r"^VERSIONS=\(([^)]*)\)", script, re.M)
    added = re.findall(r"^if \[\[ [^\]]*\]\]; then run_lanes\+=\(([^)]*)\); fi", script, re.M)
    assert versions and added, "the lanes of scripts/test-matrix.sh are no longer read here"
    environments = len(versions.group(1).split()) + sum(len(items.split()) for items in added)
    assert int(found.group(1)) == environments, (found.group(1), environments)
    assert _NUMBER_WORDS.get(found.group(2)) == environments, (found.group(2), environments)
