"""
Config lint layers - rules check's lint of the layers section (moved out of cli_rules; config_lint calls it): each layer's
pattern, and each allowance of allowed_dependencies (the designer's answer 39 of 2026-11-27; design-rules-forms
section 1): an allowance in effect is an info line, one that allows nothing a warning saying why, and a key of an
entry the entry does not read a warning (the loader has already skipped, as an error, an entry it cannot use)
"""

from typing import List, Optional

from headrace.checkers.base import glob_match, split_patterns
from headrace.config_keys import children
from headrace.config_lint_globs import glob_names_nothing  # a pattern that names nothing: config_lint_globs says it
from headrace.config_own_keys import unknown_key

# The rules check finding for a scope list item, an exemption pattern, an item of a layer pattern list or of
# enforcement.ignore_patterns that holds a comma
COMMA_IN_LIST_ITEM = "pattern contains a comma; list items are not split"


# The hint an exemption that matches no scanned file gets when it matches a file the .gitignore files left out
GITIGNORE_EXEMPTION_HINT = " (the files may be ignored by .gitignore)"


# The rules check error for a layer named as the checker names a file in no layer (rework A7R-1 of 2026-11-13)
RESERVED_LAYER_NAME = "layer name '{name}' is reserved: it stands for a file in no layer"


def _lint_layers(layers: list, files: List[str], outside: List[str], languages, add, root=None) -> None:
    """Each layer's pattern should match a scanned file (files: those in scope), and some of those files should belong
    to that layer, and no layer may carry a name the checker reserves (an error); a layer that matches only files outside scope (outside) is an info, since its pattern still
    classifies the files that imports reach. An item of a pattern list is one glob and is not split on commas, so one
    that contains a comma and matches no file (in scope or not) is named too."""
    from headrace.checkers.dependency import DependencyChecker
    # The project checker: the primary language, every file labelled by the project's languages
    checker = DependencyChecker(layers, languages[0], languages=languages)
    from headrace.checkers.dependency import RESERVED_LAYER_NAMES
    for layer in layers:
        name, patterns = layer["name"], split_patterns(layer["pattern"])
        if name in RESERVED_LAYER_NAMES:
            add("error", RESERVED_LAYER_NAME.format(name=name))
        # Only an item of a pattern list can hold a comma: a single string has been split on its commas
        for item in patterns:
            if "," in item and not any(glob_match(item, path) for path in (*files, *outside)):
                add("warning", f"layer '{name}': pattern item '{item}': {COMMA_IN_LIST_ITEM}")
        matched = [path for path in files if any(glob_match(pattern, path) for pattern in patterns)]
        if not matched and any(glob_match(pattern, path) for path in outside for pattern in patterns):
            add("info", f"layer '{name}' lies outside scope; imports of its files still count for layer dependencies")
        elif not matched:  # a pattern that names nothing: config_lint_globs says it
            if not all(glob_names_nothing(pattern, root, "layers[].pattern") for pattern in patterns):
                add("warning", f"layer '{name}': pattern '{', '.join(patterns)}' matches no scanned file")
        elif not any(checker.layer_of(path) == name for path in matched):
            add("warning", f"layer '{name}': every file its pattern matches belongs to an earlier layer")

# The keys an entry of allowed_dependencies reads (the table of keys)
ALLOWANCE_KEYS = children("layers[].allowed_dependencies[]")
# What rules check adds to an allowance whose from holds a wildcard and names no scanned file (ruling D1)
ONE_FILE_TAIL = "; from names one file, by its project-relative path"


def allowance_keys(layer: dict, allowance: dict, shown: str, add) -> None:
    """A key of an allowance the loader kept that the allowance does not read"""
    words = f"layer '{layer['name']}': allowed dependency {allowance['from']} on '{allowance['to']}'"
    for key in allowance:
        if unknown_key(key, ALLOWANCE_KEYS):
            add("warning", f"unknown key '{key}' in {words} of {shown} has no effect")


def lint_allowances(layers: list, files: List[str], dropped: Optional[List[str]], languages, add, shown: str) -> None:
    """Each allowance the loader kept: a key the entry does not read; then, when it allows nothing, why (its to is no
    layer the layer forbids; its from names no scanned file in scope; from names a file of another layer or of none),
    each a warning; otherwise one
    info line with its reason (config_layers.allowance_words). dropped: the files the .gitignore files left out
    (GITIGNORE_EXEMPTION_HINT)."""
    from headrace.checkers.dependency import DependencyChecker
    from headrace.config_layers import allowance_words
    checker = DependencyChecker(layers, languages[0], languages=languages)
    scanned = set(files)
    for layer in layers:  # each name once: the loader refuses a second entry of a name (C04-3)
        for allowance in layer.get("allowed_dependencies") or ():
            source, target = allowance["from"], allowance["to"]
            words = f"layer '{layer['name']}': allowed dependency {source} on '{target}'"
            allowance_keys(layer, allowance, shown, add)
            owner = checker.layer_of(source)
            if target not in layer["forbidden_dependencies"]:
                add("warning", f"{words} is not forbidden for layer '{layer['name']}', no effect")
            elif source not in scanned:
                hint = GITIGNORE_EXEMPTION_HINT if source in (dropped or ()) else ""
                tail = ONE_FILE_TAIL if any(mark in source for mark in "*?[") else ""
                add("warning", f"{words} names no scanned file{hint}{tail}")
            elif owner != layer["name"]:
                held = "no layer" if owner == "unknown" else f"layer '{owner}'"
                add("warning", f"{words} has no effect: the file belongs to {held}")
            else:
                add("info", allowance_words(layer["name"], allowance))
