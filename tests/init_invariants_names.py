"""The invariant of headrace init's names proposal over generated mixed projects (systemic-guards plan, guard 4; stream
init-names, the review's H1 and the second look's L3), beside tests/init_invariants.py: names_grid() mixes a family a
shared list is written for with the files of a family the list also reaches (stems shared across the families, both
ways, and a candidate's stem), and foreign_changes() is its invariant: a file's test-file finding changes only
through a pattern of its own family's names (tests/test_init_names_invariants.py). Not a test module."""
import itertools
from typing import Dict, List

# ---------- the names proposal (stream init-names, round 2: the review's H1) ----------

# Per family a shared list can be written for: (marker files, a file with its default test, a file whose only test a
# candidate names, the foreign family's file whose stem the default test carries, the foreign family's file whose stem
# the candidate test carries, a file of the family whose stem a foreign default test carries)
_PHP_CLASS = "<?php\n\nclass {name}\n{{\n}}\n"
NAMES_PARTS: Dict[str, Dict[str, Dict[str, str]]] = {
    "python": {"markers": {"pyproject.toml": "[project]\nname = 'shop'\n"},
               "own": {"shop/core.py": "X = 1\n", "tests/test_core.py": "X = 1\n"},
               "gain": {"shop/orders.py": "X = 1\n", "tests/test_orders_create.py": "X = 1\n"},
               "foreign_default": {"web/core.js": "export const c = 1;\n"},
               "foreign_candidate": {"web/orders.js": "export const o = 1;\n"},
               "foreign_test": {"shop/menu.py": "X = 1\n", "tests/menu.test.js": "test('m', () => {});\n"}},
    "js": {"markers": {"package.json": '{"name": "shop"}\n'},
           "own": {"src/core.js": "export const c = 1;\n", "test/core.test.js": "test('c', () => {});\n"},
           "gain": {"src/orders.ts": "export const o = 1;\n", "test/orders-test.ts": "test('o', () => {});\n"},
           "foreign_default": {"tools/core.py": "X = 1\n"},
           # a JS/TS candidate fills {ext} from the source: for orders.py it names orders-test.py (the second look's L3)
           "foreign_candidate": {"tools/orders.py": "X = 1\n", "test/orders-test.py": "X = 1\n"},
           "foreign_test": {"src/menu.js": "export const m = 1;\n", "tests/test_menu.py": "X = 1\n"}},
    "php": {"markers": {"composer.json": '{"name": "shop/shop"}\n'},
            "own": {"src/Core.php": _PHP_CLASS.format(name="Core"), "tests/CoreTest.php": _PHP_CLASS.format(name="T")},
            "gain": {"src/Auth/Gate.php": _PHP_CLASS.format(name="Gate"),
                     "tests/Auth/AuthGateTest.php": _PHP_CLASS.format(name="T")},
            # a JS/TS file and a Python file beside a PHP-reach shared list (the second look's L3)
            "foreign_default": {"web/Core.js": "export const c = 1;\n", "tools/Core.py": "X = 1\n"},
            "foreign_candidate": {"web/Gate.js": "export const g = 1;\n"},
            "foreign_test": {"src/Menu.php": _PHP_CLASS.format(name="Menu"),
                             "tests/Menu.test.js": "test('m', () => {});\n"}},
}
_NAMES_FLAGS = ("gain", "foreign_default", "foreign_candidate", "foreign_test")


def names_grid() -> List[str]:
    """The mixed projects of the names proposal: names/<family>-<flags>, every subset of _NAMES_FLAGS per family"""
    return [f"names/{family}-" + "".join("1" if flag in chosen else "0" for flag in _NAMES_FLAGS)
            for family in NAMES_PARTS for count in range(len(_NAMES_FLAGS) + 1)
            for chosen in itertools.combinations(_NAMES_FLAGS, count)]


def names_files(name: str) -> Dict[str, str]:
    family, flags = name.split("/", 1)[1].split("-")
    parts = NAMES_PARTS[family]
    found = {**parts["markers"], **parts["own"]}
    for flag, on in zip(_NAMES_FLAGS, flags):
        if on == "1":
            found.update(parts[flag])
    return found


def names_of_own_family(rules_patterns, rel: str) -> List[str]:
    """The patterns of rules_patterns that are names of the family of the source file rel (its default names and
    candidates in the family row)"""
    from headrace.language_table import FAMILY_ROW
    from headrace.languages import EXTENSION_MAP, language_family
    suffix = "." + rel.rsplit(".", 1)[-1]
    family = next(language_family(name) for name, suffixes in EXTENSION_MAP.items() if suffix in suffixes)
    row = FAMILY_ROW[family]
    return [pattern for pattern in rules_patterns if pattern in row.test_names_list + row.test_name_candidates]


def foreign_changes(project_files, before: Dict[str, bool], after: Dict[str, bool], patterns) -> Dict[str, str]:
    """The invariant of the names proposal: a file's test-file finding changes only through a pattern of its own
    family's names. before, after: path -> whether the file has a test_presence finding under main's file (no list)
    and the head's; patterns: the list the head wrote. {} when it holds; else path -> what went wrong"""
    from headrace.checkers.coverage_rules import _fill
    from headrace.checkers.path_globs import name_matches
    names = [rel.rsplit("/", 1)[-1] for rel in project_files]
    wrong = {}
    for rel in sorted(set(before) | set(after)):
        if after.get(rel) and not before.get(rel):
            wrong[rel] = "gained a test-file finding"
        elif before.get(rel) and not after.get(rel):
            own = names_of_own_family(patterns, rel)
            name = rel.rsplit("/", 1)[-1]
            if not any(name_matches(_fill(pattern, name), other) for pattern in own for other in names if other != name):
                wrong[rel] = "lost its finding through no name of its own family"
    return wrong
