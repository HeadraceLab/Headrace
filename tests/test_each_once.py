"""Guard G4 of repair line R-E (design-repair-re-20261212.md, its section on each once with a set, ruling 11): a list
kept "each once" while it grows with the repository is deduplicated through a set (or a dict) beside it, never by
searching the list before each append, which makes N items cost N squared. The guard reads the package's source: a
membership test against a name that the same function appends to, and that it never makes a set or a dict, is a finding,
unless the site is named below with the reason its list stays small; so is a membership test, in a loop, against a
copy made by list(), tuple() or sorted() (a search behind a call, L3 of the look of 2026-12-18). A stale entry fails.
The guard reads syntax only: a search inside another function the loop calls, or a list reached under a second name,
is not seen."""
import ast
from pathlib import Path

import headrace

SRC = Path(headrace.__file__).parent

# function (module:qualified function name) -> why its list stays small whatever the repository holds
SMALL = {
    "cli_baseline.py:_scope": "the paths given with --only on one command line",
    "config_infer.py:_order": "the names of the inferred layer table (a constant table)",
    "config_infer.py:emit": "the names of the inferred layer table (a constant table)",
    "config_override_bases.py:propose_override_bases": "the patterns of OVERRIDE_BASES_TABLE (a constant table)",
    "config_proposal_globs.py:name_globs_of_tests": "the globs of one test-file name form (a few)",
    "config_proposal_marks.py:header_name_forms": "the forms of one header name (a few)",
    "config_proposals.py:_forms": "the language names of one proposal (the known languages)",
    "core_baseline.py:_apply_baseline": "one note at most",
    "core_second_opinion_closed.py:names": "the names of one path through its links (a link chain is bounded)",
    "csharp_syntax.py:_named_head": "the modifiers of one declaration head (the C# modifier words)",
    "enforcement_policy.py:link_chain": "the links of one chain (bounded by the operating system's link limit)",
    "git_config.py:_listed_config": "at most _MAX_CONFIG_FILES (64) git configuration files",
    "js_workspaces.py:_package_bases": "the bases of one package's exports for one import",
    "languages.py:normalize_languages": "the known language names",
    "mcp_r_line.py:_paths": "the paths of one R line of the MCP instructions (fitted to the instructions' budget)",
    "project_map.py:_root_only_families": "the family rows of the project's languages (one a family of the table "
                                          "of languages, at most)",
    "rust_lints.py:_candidate_roots": "at most four target roots of one path",
    "scanning.py:named_languages": "the known language names",
    "swift_index.py:_names_of": "at most two names of one Xcode target",
    "swift_packages.py:_exported_modules": "the modules one target re-exports with @_exported imports",
    "team.py:update_rule": "the authors of one team rule",
    "tools/check_tools.py:_build_gate_decision": "the recommendations of one gate decision (a fixed set of texts)",
    "checkers/dependency_packages.py:_layers": "the layers of the files one package import reaches (the layers of "
                                               "the rules, at most one each)",
    "checkers/naming_r.py:_add_owner": "at most two owners are kept (len(found) < 2)",
    "checkers/regex_probe.py:_character_lines": "the probe's candidate characters (bounded by _PROBE_MAX_CHARACTERS; "
                                                "line R-D moved them here from probe_inputs)",
    "checkers/regex_probe.py:cannot_read": "the kinds of part the test cannot read of one regex (the UNREAD_* words, "
                                           "one of them per kind of regex node)",
    "checkers/regex_probe.py:_chars": "the characters of one custom pattern (at most MAX_CUSTOM_REGEX_CHARS)",
}


def _sites(tree, rel: str):
    """The functions of one module's tree that search a list they append to, without a set or dict of that name"""
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        appended, kept = set(), set()
        for node in ast.walk(func):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                    node.func.attr in ("append", "insert", "extend"):
                appended.add(ast.unparse(node.func.value))
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = node.value
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if isinstance(value, (ast.Set, ast.SetComp, ast.Dict, ast.DictComp)) or (
                        isinstance(value, ast.Call) and ast.unparse(value.func) in
                        ("set", "dict", "frozenset", "defaultdict", "OrderedDict", "Counter")):
                    kept.update(ast.unparse(target) for target in targets)
        for node in ast.walk(func):
            if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                name = ast.unparse(node.comparators[-1])
                if (name in appended and name not in kept) or id(node) in _copied_searches_in_loops(func):
                    yield f"{rel}:{func.name}"
                    break


def _copied_searches_in_loops(func) -> set:
    """The ids of the membership tests, inside a loop of func, against list(...), tuple(...) or sorted(...): a copy made
    and searched once per item"""
    found = set()
    for loop in ast.walk(func):
        if isinstance(loop, (ast.For, ast.AsyncFor, ast.While)):
            parts = loop.body
        elif isinstance(loop, ast.comprehension):
            parts = loop.ifs
        else:
            continue
        for part in parts:
            for node in ast.walk(part):
                if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                    copy = node.comparators[-1]
                    if isinstance(copy, ast.Call) and isinstance(copy.func, ast.Name) and \
                            copy.func.id in ("list", "tuple", "sorted"):
                        found.add(id(node))
    return found


def _findings():
    found = set()
    for path in sorted(SRC.rglob("*.py")):
        found.update(_sites(ast.parse(path.read_text(encoding="utf-8")), str(path.relative_to(SRC))))
    return found


def test_no_list_is_kept_each_once_by_searching_it():
    found = _findings()
    unexplained = sorted(found - set(SMALL))
    assert not unexplained, ("lists kept each once by a list search (keep a set beside the list, or name the site "
                             f"in SMALL with the reason its list stays small): {unexplained}")


def test_every_entry_names_a_site_that_is_still_there():
    stale = sorted(set(SMALL) - _findings())
    assert not stale, f"entries of SMALL whose site no longer searches a list: {stale}"


def test_an_r_namespace_keeps_each_fact_once():
    """L2 of the look of 2026-12-18: parse_namespace keeps each fact once, in file order, through the dict beside each
    list (repair line R-E)"""
    from headrace.r_manifests import parse_namespace
    facts = parse_namespace("export(f)\nexport(g, f)\nexportPattern('^a')\nexportPattern('^a')\n"
                            "S3method(print, x)\nS3method(print, x)\nimport(pkg)\nimportFrom(pkg, h)\n")
    assert facts == {"exports": ["f", "g"], "export_patterns": ["^a"], "s3_methods": [["print", "x"]],
                     "imports": ["pkg"]}


def test_the_extractor_finds_a_planted_list_search_and_passes_a_set():
    """The rule itself, on planted functions (so that an extractor that finds nothing fails)"""
    searched = ("def gather(items):\n    found = []\n    for item in items:\n        if item not in found:\n"
                "            found.append(item)\n    return found\n")
    kept = ("def gather(items):\n    found, seen = [], set()\n    for item in items:\n        if item not in seen:\n"
            "            seen.add(item)\n            found.append(item)\n    return found\n")
    assert list(_sites(ast.parse(searched), "m.py")) == ["m.py:gather"]
    assert list(_sites(ast.parse(kept), "m.py")) == []
    behind_a_call = ("def gather(items):\n    found = {}\n    for item in items:\n        if item not in list(found):\n"
                     "            found.setdefault(item, None)\n    return list(found)\n")
    assert list(_sites(ast.parse(behind_a_call), "m.py")) == ["m.py:gather"]
