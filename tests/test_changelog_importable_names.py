"""The CHANGELOG's names "still importable from the module named in parentheses" are importable from it (class I: a
document says what the program does; the review of size-headroom, M1, 2026-12-03: `build_file_walk_suffix` was said
importable from headrace.source_walk after it moved to headrace.build_file_patterns).

Every entry of docs/CHANGELOG.md that says so is read: each group of names in backticks followed by its module in
parentheses (`a`, `b`, and `c` (`headrace.m`)), with the renames the parentheses state (", where `x` is `y`", ", where
... are named without the `p_` prefix") and "the module `m` itself"; each name must be an attribute of its module."""
import importlib
import re
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "docs" / "CHANGELOG.md"
CLAIM = "still importable from the module named in parentheses"
GROUP = re.compile(r"((?:`\w+`(?:, and |, | and )?)+|the module `\w+` itself) \(`(headrace[\w.]*)`([^)]*)\)")


def claimed_names(text: str):
    """(name, module, the attribute it is there) for every name the CHANGELOG calls importable from a module"""
    for line in text.splitlines():
        if CLAIM not in line:
            continue
        for group in GROUP.finditer(line):
            names, module, where = re.findall(r"`(\w+)`", group.group(1)), group.group(2), group.group(3)
            renamed = dict(re.findall(r"`(\w+)` is `(\w+)`", where))
            prefix = re.search(r"named without the `(\w+)` prefix", where)
            for name in names:
                attribute = renamed.get(name, name)
                if prefix and name.startswith(prefix.group(1)) and f"`{name}`" in where:
                    attribute = name[len(prefix.group(1)):]
                yield name, module, attribute


def test_the_changelog_names_some_importable_names():
    assert len(list(claimed_names(CHANGELOG.read_text(encoding="utf-8")))) > 100


def test_every_name_the_changelog_calls_importable_is_there():
    missing = [(name, module) for name, module, attribute in claimed_names(CHANGELOG.read_text(encoding="utf-8"))
               if not (hasattr(importlib.import_module(module), attribute) or module.endswith("." + attribute))]
    assert not missing, f"the CHANGELOG calls these importable from the module named, but they are not: {missing}"
