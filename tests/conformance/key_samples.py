"""Values of the right and of the wrong kind for each kind of the table of keys (src/headrace/config_keys.py), and the
writing of a key into a file, shared by the conformance tests of the rules file (tests/test_config_keys_conformance.py)
and of .headrace/enforcement.json (tests/test_conformance_enforcement_keys.py): both are generated from the table's
rows the same way (brief cfg of 2026-11-23, item 1)."""
import copy
import re

from headrace.config_keys import REQUIRED, children, row

# A value of the right kind and one of the wrong kind, per kind (GOOD_OF gives a path its own)
SAMPLES = {
    "mapping": ({}, 5), "list": ([], 5), "style": ("snake_case", 5), "strings": (["x*"], 5),
    "positive int": (100, -1), "soft limit": (10, "x"), "level": ("error", "loud"), "level or kinds": ("error", "loud"),
    "bool": (True, "yes"), "score": (30, 500), "test patterns": (["test_{stem}.py"], []), "names": (["Command"], 5),
    "range percent": (20, 60),
    "globs": (["src/**"], 7), "glob": ("src/**", 5), "layer pattern": ("src/**", 5), "layer names": (["other"], 7),
    "packages": (["pickle"], {"a": 1}), "text": ("name", ""), "string": ("why", 3), "regex": ("total", 5),
    "pattern languages": (["go"], ["cobol"]), "checks": (["naming"], ["nosuch"]), "language names": (["python"], 12),
    "project path": (".headrace/known.json", 7), "baseline path": (".headrace/known.json", ".git/known.json"), "any": ("x", None), "check type": ("pre-write", 5),
    "threshold": (50, -1), "extensions": ([".md"], 5), "family rules": ({}, 5),
    "globs with exclusions": (["src/**", "!src/generated/**"], ["!"]),
    "optional limit": (4, 0),  # size.max_nesting (the designer's answer 24)
    "argument list": (["tools/second-opinion", "--strict"], "tools/second-opinion --strict"),  # answer 40
    "source name": ("reviewer", "has blank"),
    "import roots": (["."], "."), "first names": (["redis"], "redis"),  # a root that is not there refuses the file
}
GOOD_OF = {"r.top_level": [], "r.side_effects": [], "version": 1}  # version 1: a newer one is a warning
# a forbidden name names a layer of the file, the one entry a sample writes (a name of no layer is a refusal, C03-1)
GOOD_OF["layers[].forbidden_dependencies"] = ["name"]
# protect closes the directory of the command's good sample, so a file of every good sample is accepted (answer Q5)
GOOD_OF["second_opinion.protect"] = ["tools/**"]
# A second wrong value for a style: a name that is no style (the map, B.1)
STYLE_NAME = "NoSuchStyle"
# A value that is none of a key's choices (review of S0, finding 13: a misspelled check_type)
NOT_A_CHOICE = "prewrite"


def good(path: str):
    return copy.deepcopy(GOOD_OF.get(path, SAMPLES[row(path).kind][0]))


def bad(path: str):
    return copy.deepcopy(SAMPLES[row(path).kind][1])


def set_key(doc: dict, path: str, value) -> None:
    """Set path in doc (a list entry's key in the first entry of its list)"""
    node = doc
    parts = path.split(".")
    for part in parts[:-1]:
        if part.endswith("[]"):
            entries = node.setdefault(part[:-2], [])
            if not entries:
                entries.append({})
            node = entries[0]
        else:
            node = node.setdefault(part, {})
    node[parts[-1]] = value


def entry_list(path: str):
    """The list a list entry's key belongs to (layers for layers[].name), or None"""
    return path.rsplit("[].", 1)[0] if "[]." in path else None


def doc_with(path: str, value) -> dict:
    """The smallest file that sets path to value: the required keys of its entry and of every entry it lies in
    (layers[].allowed_dependencies[].from: those of the layer, then those of the allowance), then the key"""
    doc: dict = {}
    listed = entry_list(path)
    levels = []
    while listed is not None:
        levels.insert(0, listed)
        listed = entry_list(listed)
    for level in levels:
        for name in children(f"{level}[]"):
            if row(f"{level}[].{name}").default is REQUIRED:
                set_key(doc, f"{level}[].{name}", good(f"{level}[].{name}"))
    set_key(doc, path, value)
    return doc


def refused(messages, path: str) -> bool:
    """Whether the messages hold the refusal of a wrong value of path (config_not_read.refused: a mistake in it would
    loosen the gate; design K1, line A1), naming the key's place"""
    from headrace.config_not_read import place_words
    shown = place_words(tuple(int(part) - 1 if part.isdigit() else part for part in
                              path.replace("[]", ".1").split(".")))
    return any("a mistake in it would loosen the gate" in message and shown in message for message in messages)


def reported(messages, path: str) -> bool:
    """Whether one of messages names the key of path (its last part) as a word"""
    name = path.rsplit(".", 1)[-1].removesuffix("[]")
    return any(re.search(rf"(^|[\s.'(]){re.escape(name)}\b", message) for message in messages)


def unknown_name(level: str) -> str:
    """The name of an unknown key written at level"""
    return "zz_" + re.sub(r"\W", "_", level or "top")
