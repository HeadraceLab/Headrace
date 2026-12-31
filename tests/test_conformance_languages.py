"""The conformance tests of the list of languages (stage S0, brief b), generated from tests/conformance/languages.py.

Demands (the plan's conformance suite, "for each language"): every check either runs for a file of the language or says in the result why
not, in the environment at hand (the list states the outcome with and without the tree-sitter extra); every place that
enumerates the languages by name holds what its rule says; detection, --language, HEADRACE_LANGUAGE, the language key
and init's templates accept exactly the registry's languages. The documents' tables are held to the list by
tests/test_conformance_language_docs.py. Where today's program does not do what a demand says, the case is a named
exception (EXCEPTIONS), a strict xfail with the fact; nothing is repaired in S0."""
import argparse
import ast
from pathlib import Path

import pytest

from conformance import languages as listed
from conformance.function_shapes import MEASURED, SHAPE_LIMIT, SHAPES
from conformance.language_samples import RULES, SAMPLES, unclosed_sample
from headrace import Headrace, tree_sitter_parser
from headrace.core_findings import KINDS
from headrace.language_checks import UNMEASURED_SHAPES
from headrace.language_table import TEMPLATE_GAPS
from headrace.languages import LANGUAGE_NAMES, FAMILY_NAMES, language_family

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"
HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()

# ---------- The named exceptions: what the list found ----------

# The gaps are cells of the program's table (language_checks): a check that does not run for a language and whose
# result says nothing of it carries the fact, and is a strict xfail here (none since ruling Q10: the result of a file
# names the checks not made for its language)
# EXCEPTIONS derives its strict expected failures from the cells of src/headrace/language_checks.py (CELLS) that run no
# check for a language and do not say so; an entry is added only by the lead, with a reason, seen by an independent look
# (L2), and is written there. The table's second source, language_table.TEMPLATE_GAPS, is added to EXCEPTIONS further
# down.
EXCEPTIONS = {("runs", language, check): cell.fact for (language, check), cell in listed.CELLS.items()
              if cell.engine is None and not cell.not_made}

def _case(key, *values, id=None):
    marks = [pytest.mark.xfail(strict=True, reason=EXCEPTIONS[key])] if key in EXCEPTIONS else []
    return pytest.param(*values, id=id or "-".join(map(str, values)), marks=marks)


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


# ---------- Every check runs, or says in the result why not ----------

@pytest.fixture(scope="module")
def sample_results(tmp_path_factory):
    """The check result of each sample's subject file (Headrace.check_file), one project per language"""
    results = {}
    for language, sample in SAMPLES.items():
        root = _write(tmp_path_factory.mktemp(language), sample["files"])
        rules = RULES.format(language=language, views=sample["views"], repositories=sample["repositories"])
        _write(root, {".headrace/rules.yaml": rules})
        results[language] = Headrace(str(root)).check_file(sample["subject"])
    return results


@pytest.fixture(scope="module")
def nesting_results(tmp_path_factory):
    """The check result of a function nested two levels deep under size.max_nesting: 1, one project per language: the
    samples hold no nested function and set no nesting limit (the nesting depth is checked only where one is set)"""
    from _nesting_shapes import IF, LANGUAGES as SHAPED, build
    results = {}
    for language in LANGUAGE_NAMES:
        if language in SHAPED:
            name, code = SHAPED[language][0], build(language, (IF, IF, "call"))
        else:
            name, code = {"python": ("a.py", "def f(a):\n    if a:\n        if a:\n            g()\n"),
                          "r": ("a.R", "f <- function(a) {\n  if (a) {\n    if (a) {\n      g()\n    }\n  }\n}\n")}[language]
        root = _write(tmp_path_factory.mktemp(f"nesting-{language}"), {
            name: code, ".headrace/rules.yaml": f"language: {language}\nlayers: []\nsize:\n  max_nesting: 1\n"})
        results[language] = Headrace(str(root)).check_file(name)
    return results


def _outcome(result, check: listed.Check) -> str:
    if any(check.found(violation) for violation in result.violations):
        return "finding"
    if any(any(words in str(note) for words in check.note_words) for note in result.skipped_checks):
        return "note"
    return "nothing"


@pytest.mark.parametrize("language,check", [_case(("runs", language, check), language, check)
                                            for language in LANGUAGE_NAMES for check in listed.CHECK_NAMES])
def test_every_check_runs_or_says_in_the_result_why_not(language, check, sample_results, nesting_results):
    """A finding, or a skipped_checks note that names the check; and the one of the two the list states for this
    environment (tree-sitter installed or not). The nesting depth is read from its own sample (nesting_results)"""
    results = nesting_results if check == "nesting depth" else sample_results
    outcome = _outcome(results[language], listed.CHECKS[listed.CHECK_NAMES.index(check)])
    assert outcome in ("finding", "note")
    assert outcome == listed.expected(language, check, HAS_TREE_SITTER)


@pytest.fixture(scope="module")
def unclosed_results(tmp_path_factory):
    """The check result of each sample's subject with a line whose brackets do not close (language_samples.
    unclosed_sample), every language but Python"""
    results = {}
    for language, sample in SAMPLES.items():
        if language == "python":
            continue
        root = _write(tmp_path_factory.mktemp(f"unclosed-{language}"), unclosed_sample(language))
        rules = RULES.format(language=language, views=sample["views"], repositories=sample["repositories"])
        _write(root, {".headrace/rules.yaml": rules})
        results[language] = Headrace(str(root)).check_file(sample["subject"])
    return results


@pytest.mark.parametrize("language", [name for name in LANGUAGE_NAMES if name != "python"])
def test_a_check_that_reads_code_whose_quoting_does_not_close_says_so(language, sample_results, unclosed_results):
    """Queue row AZL-31: a check whose findings drop when a comment (an R string) never closes names itself in a
    skipped_checks note, and the result says that the quoting does not close"""
    clean, broken = sample_results[language], unclosed_results[language]
    for check in listed.CHECKS:
        if sum(map(check.found, broken.violations)) < sum(map(check.found, clean.violations)):
            assert any(any(words in str(note) for words in check.note_words) for note in broken.skipped_checks), \
                (check.name, broken.skipped_checks)
    assert any("quoting does not close" in str(note) for note in broken.skipped_checks)


def test_every_finding_of_the_samples_belongs_to_a_check_of_the_list(sample_results):
    """Completeness of the checks, by running: each violation of the twelve results is told apart by one check of the
    list (an R manifest finding of type dependency aside), and each name an exemption can hold is a check's or an r
    section check's"""
    from headrace.config_exemptions import EXEMPTIBLE_CHECKS
    for language, result in sample_results.items():
        for violation in result.violations:
            owners = [check.name for check in listed.CHECKS if check.found(violation)]
            manifest = language == "r" and violation.type == "dependency"
            assert len(owners) == 1 or manifest or violation.type in listed.OTHER_FINDINGS, (language, violation)
    # and the kinds whose row says a step of the engine makes them for code about to be written (Kind.write_time:
    # dependency_cycle), which no check of the table of languages makes, and the second opinion, a program the rules
    # name for every language (the designer's answer 40); no other kind without a check passes
    from headrace.core_second_opinion import KIND as OPINION
    outside = {kind.name for kind in KINDS if kind.write_time and not kind.runs_as} | {OPINION}
    assert set(EXEMPTIBLE_CHECKS) == ({check.exemption for check in listed.CHECKS} | set(listed.R_SECTION_CHECKS)
                                      | outside)


# ---------- The rows are the registry's languages, by every other table of the program ----------

def _language_choices():
    """The names --language accepts, per command that has the option (argparse, cli.create_parser)"""
    from headrace.cli import create_parser
    found = {}
    for action in create_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            for command, parser in action.choices.items():
                for option in parser._actions:
                    if "--language" in option.option_strings:
                        found[command] = option
    return found


def test_the_rows_are_every_language_the_program_knows():
    from headrace.checkers.base import language_for_path
    from headrace.detection import DETECTION_ORDER
    names = set(LANGUAGE_NAMES)
    assert {row.name for row in listed.ROWS} == names
    assert set(listed.EXTENSION_MAP) == set(listed.LANGUAGE_TITLES) == names
    assert {name for name, _ in DETECTION_ORDER} | {"typescript"} == names
    for command, option in _language_choices().items():
        assert set(option.choices) == names, command
    # every extension is read as a language of the list, in a project of all of them
    reached = {language_for_path(f"src/a{suffix}", LANGUAGE_NAMES) for row in listed.ROWS for suffix in row.extensions}
    assert reached - {None} == names


# ---------- The places that enumerate the languages ----------

def place_scan(root: Path = SRC) -> dict:
    """(module, name) -> the names of each literal of src/headrace that names at least PLACE_SCAN_THRESHOLD languages or
    families: a tuple, list or set (or its pairs' first items) or a dict's keys; name is the target the literal is
    bound to, or the function it is in (the innermost of the two). It reads the source text alone"""
    words = set(LANGUAGE_NAMES) | set(FAMILY_NAMES) | {"c_sharp", "tsx"}
    return _scan(root, (ast.Assign, ast.AnnAssign, ast.FunctionDef), lambda node: _literal_names(node, words),
                 listed.PLACE_SCAN_THRESHOLD)


def _scan(root: Path, owners: tuple, held, threshold: int, key=id) -> dict:
    """(module, name) -> what held(node) gives for each literal of the .py files below root where it gives at least
    threshold items, name the innermost owner of the literal (ast.walk is breadth first, so the innermost owner is
    met last). The innermost owner is found by the node's id within one file, while that file's tree is alive: a
    node's id is unique only among living objects, and the tree of a file already scanned is freed, so a literal of
    a later file can get the id of an earlier file's literal (the place lost in the py3.14 lane on 18106446). key
    stands in for id in the test of that"""
    found = {}
    for path in sorted(root.rglob("*.py")):
        module = path.relative_to(root).with_suffix("").as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        in_file = {}
        for owner in ast.walk(tree):
            if isinstance(owner, owners):
                name = owner.name if isinstance(owner, (ast.FunctionDef, ast.ClassDef)) else _target(owner)
                for node in ast.walk(owner):
                    items = held(node)
                    if len(items) >= threshold:
                        in_file[key(node)] = (name, items)
        found.update({(module, name): items for name, items in in_file.values()})
    return found


def _target(node) -> str:
    target = node.targets[0] if isinstance(node, ast.Assign) else node.target
    return target.id if isinstance(target, ast.Name) else ast.unparse(target)


def _literal_names(node, words) -> set:
    if isinstance(node, ast.Dict):
        items = [key for key in node.keys if key is not None]
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        items = [item.elts[0] if isinstance(item, ast.Tuple) and item.elts else item for item in node.elts]
    else:
        return set()
    return {item.value for item in items if isinstance(item, ast.Constant) and item.value in words}


@pytest.fixture(scope="module")
def scanned_places():
    return place_scan()


def test_the_list_holds_every_place_that_names_the_languages(scanned_places):
    """Completeness of the places, by the ast walk over the program's source"""
    assert set(scanned_places) == {(place.module, place.name) for place in listed.PLACES}


@pytest.mark.parametrize("place", [_case(("place", p.module, p.name), p, id=f"{p.module}.{p.name}")
                                   for p in listed.PLACES if listed.expected_names(p) is not None])
def test_each_place_holds_what_its_rule_says(place, scanned_places):
    held = listed.held_names(place, scanned_places[(place.module, place.name)])
    assert held == listed.expected_names(place)


@pytest.mark.parametrize("place", [pytest.param(p, id=f"{p.module}.{p.name}") for p in listed.PLACES
                                   if p.kind == listed.GRAMMAR_FACT])
def test_a_grammar_fact_names_grammars_of_the_table(place, scanned_places):
    """A fact of the tree-sitter reader names grammars the table's rows have, and only those"""
    from headrace.language_table import GRAMMARS
    assert scanned_places[(place.module, place.name)] <= set(GRAMMARS)


def test_no_list_of_the_languages_is_written_outside_the_table_but_the_keyed_places(scanned_places):
    """Every list a subset of the table equals reads the table: what the scan finds is the table's own (TABLE, in its
    modules only), a table keyed by language whose content is new by nature (KEYED), a grammar fact, a per-language
    rule, words that are no names of languages, or a list left in another stream's module (LEFT)"""
    kinds = {listed.TABLE, listed.KEYED, listed.GRAMMAR_FACT, listed.RULE, listed.NOT_NAMES, listed.LEFT}
    assert {place.kind for place in listed.PLACES} <= kinds
    for place in listed.PLACES:
        assert (place.kind == listed.TABLE) == place.module.startswith("language"), place


def extension_scan(root: Path = SRC) -> dict:
    """(module, name) -> the extensions of each literal of src/headrace outside language_suffixes that holds at least
    EXTENSION_SCAN_THRESHOLD extensions of the table (any case), named as place_scan names a place (classes too). It
    reads the source text alone (and the table's extensions)"""
    from headrace.languages import EXTENSION_MAP
    extensions = {suffix.lower() for suffixes in EXTENSION_MAP.values() for suffix in suffixes}

    def held(node) -> set:
        items = node.keys if isinstance(node, ast.Dict) else \
            node.elts if isinstance(node, (ast.Tuple, ast.List, ast.Set)) else []
        return {item.value for item in items if isinstance(item, ast.Constant)
                and isinstance(item.value, str) and item.value.lower() in extensions}
    found = _scan(root, (ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.ClassDef), held,
                  listed.EXTENSION_SCAN_THRESHOLD)
    return {key: value for key, value in found.items() if key[0] != "language_suffixes"}


def test_the_scans_keep_a_literal_of_every_file_whatever_ids_the_freed_trees_had(tmp_path):
    """A literal of each of two files is found though the first file's tree is freed before the second is parsed, so
    its nodes' ids may be given to the second file's nodes (CPython reuses them). The reuse is staged: key gives the
    literals at the same place of the two files the same value, as a reused id would"""
    (tmp_path / "a.py").write_text('X = (".py", ".pyw")\nP = ("go", "rust")\n', encoding="utf-8")
    (tmp_path / "b.py").write_text('Y = (".go", ".rs")\nQ = ("php", "swift")\n', encoding="utf-8")
    reused = lambda node: (node.lineno, node.col_offset)  # noqa: E731
    words = set(LANGUAGE_NAMES)
    extensions = lambda node: {item.value for item in getattr(node, "elts", []) if isinstance(item, ast.Constant)  # noqa: E731
                               and str(item.value).startswith(".")}
    assert set(_scan(tmp_path, (ast.Assign,), extensions, 2, key=reused)) == {("a", "X"), ("b", "Y")}
    assert set(_scan(tmp_path, (ast.Assign,), lambda node: _literal_names(node, words), 2, key=reused)) == {
        ("a", "P"), ("b", "Q")}
    assert set(extension_scan(tmp_path)) == {("a", "X"), ("b", "Y")} and set(place_scan(tmp_path)) == {("a", "P"),
                                                                                                    ("b", "Q")}


def test_no_list_of_extensions_is_written_outside_the_table_but_the_listed_places():
    """A list of extensions a suffix constant of the table equals reads the constant; the others are listed with
    their reason (EXTENSION_PLACES), so that a new one fails here"""
    assert set(extension_scan()) == {(place.module, place.name) for place in listed.EXTENSION_PLACES}


# ---------- Detection, --language, HEADRACE_LANGUAGE, the language key and the templates ----------

@pytest.mark.parametrize("language,marker", [_case(("detect", language, marker), language, marker)
                                             for language in LANGUAGE_NAMES for marker in listed.MARKERS[language]])
def test_each_marker_is_detected_as_its_language(language, marker, tmp_path):
    root = _write(tmp_path / "project", listed.MARKERS[language][marker])
    assert Headrace(str(root)).language == language


def _flagged_functions(guard, files):
    return {rel: [v.message.split("'")[1] for v in guard.check_file(rel).violations if v.type == "naming"]
            for rel in files}


def test_the_fallback_to_python_is_the_recorded_fact(tmp_path):
    """The detection's fallback (listed.FALLBACK): python without a marker, and the shared naming does not reach the
    JS files; with the marker the primary is javascript and the shared naming reaches them"""
    fact = listed.FALLBACK
    root = _write(tmp_path / "bare", {**fact["files"], ".headrace/rules.yaml": fact["rules"]})
    guard = Headrace(str(root))
    assert guard.language == fact["primary"] and _flagged_functions(guard, fact["files"]) == fact["flagged"]
    marked = _write(tmp_path / "marked", {**fact["files"], **fact["marker"], ".headrace/rules.yaml": fact["rules"]})
    guard = Headrace(str(marked))
    assert guard.language == fact["marked"] and _flagged_functions(guard, fact["files"]) == dict.fromkeys(
        fact["files"], [])


def test_the_fallback_s_twin_with_detection_by_files(tmp_path):
    """listed.FALLBACK_BY_FILES: with scan.detect_by_files true the primary comes from the files and the shared naming
    reaches the JS files"""
    fact = listed.FALLBACK_BY_FILES
    guard = Headrace(str(_write(tmp_path / "bare", {**fact["files"], ".headrace/rules.yaml": fact["rules"]})))
    assert guard.language == fact["primary"] and _flagged_functions(guard, fact["files"]) == fact["flagged"]


@pytest.mark.parametrize("command", sorted(_language_choices()))
def test_language_accepts_every_registry_name_and_no_other(command):
    from headrace.cli import create_parser
    parser = create_parser()
    for language in LANGUAGE_NAMES:
        assert parser.parse_args([command, "--language", language]).language == language
    with pytest.raises(SystemExit):
        parser.parse_args([command, "--language", "cobol"])


@pytest.fixture(scope="module")
def plain_project(tmp_path_factory):
    return _write(tmp_path_factory.mktemp("plain"), {"app.py": "x = 1\n"})


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_headrace_language_and_the_language_key_accept_every_registry_name(language, plain_project, monkeypatch,
                                                                          tmp_path):
    from headrace import mcp_server
    monkeypatch.setenv("HEADRACE_PROJECT", str(plain_project))
    monkeypatch.setenv("HEADRACE_LANGUAGE", language)
    assert mcp_server.create_guard_from_env().language == language
    root = _write(tmp_path / "keyed", {"app.py": "x = 1\n", ".headrace/rules.yaml": f"language: {language}\n"})
    assert Headrace(str(root)).language == language


def test_headrace_language_and_the_language_key_take_no_other_name(plain_project, monkeypatch, tmp_path):
    from headrace import mcp_server
    monkeypatch.setenv("HEADRACE_PROJECT", str(plain_project))
    monkeypatch.setenv("HEADRACE_LANGUAGE", "cobol")
    assert mcp_server.create_guard_from_env().language == "python"  # ignored, the language is detected
    root = _write(tmp_path / "keyed", {"app.py": "x = 1\n", ".headrace/rules.yaml": "language: cobol\n"})
    assert Headrace(str(root)).language == "python"


def test_the_standard_templates_are_one_per_family():
    from headrace.rule_ui import RuleUI, template_family
    families = [template_family(t.name) for t in RuleUI.TEMPLATES if t.category == "language"]
    assert sorted(families) == sorted(FAMILY_NAMES)
    assert {row.family for row in listed.ROWS} == set(FAMILY_NAMES)
    assert all(language_family(row.name) == template_family(row.template) for row in listed.ROWS)


def _init(monkeypatch, *args) -> int:
    """headrace init through the command line's entry point; its exit status"""
    import sys
    from headrace import cli
    monkeypatch.setattr(sys, "argv", ["headrace", "init", *args])
    try:
        return cli.main() or 0
    except SystemExit as exit:
        return exit.code or 0


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_the_standard_template_is_taken_for_its_language_and_writes_its_family_s_naming(language, tmp_path,
                                                                                       monkeypatch):
    """The template of a language: the template of category language whose family is the language's family. It is
    one of RuleUI.TEMPLATES, generate_rules(template=) and init --template take it for a project of the language,
    and the naming styles both write are the language's defaults of the registry (values compared)"""
    import yaml
    from headrace.checkers.naming import NamingChecker
    from headrace.rule_ui import RuleUI
    template = listed.BY_NAME[language].template
    assert template in [item.name for item in RuleUI.TEMPLATES]
    root = _write(tmp_path / "project", next(iter(listed.MARKERS[language].values())))
    defaults = NamingChecker.default_naming(language)
    assert Headrace(str(root)).generate_rules(template=template)["naming"] == defaults
    assert _init(monkeypatch, str(root), "--template", template) == 0
    written = yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert written["naming"] == defaults


def _second_family_project(root: Path, family: str) -> Path:
    """A project of two families whose scan records both, family the non-primary one: a Go project with a Python
    file for python, otherwise a Python project with a sub-project of the family (its first marker, below sub/)"""
    if family == "python":
        return _write(root, {"go.mod": "module x\n", "main.go": "package main\n", "tool/app.py": "x = 1\n"})
    language = next(name for name in LANGUAGE_NAMES if language_family(name) == family)
    marker = next(iter(listed.MARKERS[language].values()))
    return _write(root, {"pyproject.toml": "[project]\nname = 'app'\n", "app.py": "x = 1\n",
                         **{f"sub/{rel}": text for rel, text in marker.items()}})


def _family_template(family: str) -> str:
    return next(row.template for row in listed.ROWS if row.family == family)


# Where the template's own configuration and the registry's defaults differ (review finding 11, recheck): a cell of the
# table (language_table.TEMPLATE_GAPS)
EXCEPTIONS.update({("template-registry", family): fact for family, fact in TEMPLATE_GAPS.items()})


@pytest.mark.parametrize("family", FAMILY_NAMES)
def test_a_family_s_template_writes_its_own_naming_where_it_decides(family, tmp_path, monkeypatch):
    """In a project of two families, the standard template of the non-primary family writes that family's rules in
    full (config_infer_families.checked_template, family_rules_to_write): under languages in generate_rules(template=)
    and into the family file with init --template. Every style of the template's own configuration
    (RuleUI.get_template_config) is among those written there; the registry adds the styles the template does not
    name (S0 B-19: python_standard names no files style)"""
    import yaml
    from headrace.rule_ui import RuleUI
    template = _family_template(family)
    own = RuleUI().get_template_config(template)["naming"]
    root = _second_family_project(tmp_path / "project", family)
    assert own.items() <= Headrace(str(root)).generate_rules(template=template)["languages"][family]["naming"].items()
    assert _init(monkeypatch, str(root), "--template", template) == 0
    written = yaml.safe_load((root / ".headrace" / f"rules.{family}.yaml").read_text(encoding="utf-8"))
    assert own.items() <= written["naming"].items()


@pytest.mark.parametrize("family", [_case(("template-registry", family), family) for family in FAMILY_NAMES])
def test_a_family_s_template_writes_the_registry_s_defaults_where_it_decides(family, tmp_path):
    """The naming the template writes for its non-primary family (generate_rules under languages) is the family's
    defaults of the registry (NamingChecker.default_naming, values compared)"""
    from headrace.checkers.naming import NamingChecker
    language = next(name for name in LANGUAGE_NAMES if language_family(name) == family)
    root = _second_family_project(tmp_path / "project", family)
    written = Headrace(str(root)).generate_rules(template=_family_template(family))["languages"][family]["naming"]
    assert written == NamingChecker.default_naming(language)


def test_a_template_of_no_language_is_refused(tmp_path, monkeypatch):
    root = _write(tmp_path / "project", {"app.py": "x = 1\n"})
    with pytest.raises(ValueError):
        Headrace(str(root)).generate_rules(template="cobol_standard")
    assert _init(monkeypatch, str(root), "--template", "cobol_standard") != 0
    assert not (root / ".headrace" / "rules.yaml").exists()


# ---------- Every shape of function is measured, or the result says why not ----------

# The shapes the function length check does not measure are cells of the table (language_checks.UNMEASURED_SHAPES):
# the result of a file that holds one says so (ruling Q10 (b))
UNMEASURED = {(language, shape) for language, shapes in UNMEASURED_SHAPES.items() for shape in shapes}


@pytest.fixture(scope="module")
def shape_results(tmp_path_factory):
    """(language, shape) -> the check result of the shape's file, one project per language"""
    results = {}
    for language, shapes in SHAPES.items():
        files = dict(next(iter(listed.MARKERS[language].values())))
        files.update({shape.path: shape.text for shape in shapes.values()})
        files[".headrace/rules.yaml"] = (f"language: {language}\nsize:\n  max_function_lines: {SHAPE_LIMIT}\n"
                                       "test_presence:\n  enabled: false\n")
        guard = Headrace(str(_write(tmp_path_factory.mktemp(f"shapes_{language}"), files)))
        results.update({(language, name): guard.check_file(shape.path) for name, shape in shapes.items()})
    return results


@pytest.mark.parametrize("language,shape", [_case(("shape", language, shape), language, shape)
                                            for language in LANGUAGE_NAMES for shape in SHAPES[language]])
def test_every_shape_of_function_is_measured_or_the_result_says_why_not(language, shape, shape_results):
    item = SHAPES[language][shape]
    result = shape_results[(language, shape)]
    found = any(v.type == "size" and f"'{item.name}'" in v.message and "exceeds" in v.message
                for v in result.violations)
    noted = any("function length" in str(note) for note in result.skipped_checks)
    assert found or noted
    if (language, shape) in UNMEASURED:  # the note names the shape (ruling Q10 (b))
        assert any(UNMEASURED_SHAPES[language][shape] in str(note) for note in result.skipped_checks)
    if item.documents == MEASURED:
        assert ("finding" if found else "note") == listed.expected(language, "function length", HAS_TREE_SITTER)


def test_every_language_has_its_shapes():
    assert set(SHAPES) == set(LANGUAGE_NAMES)
