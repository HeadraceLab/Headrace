"""
Config size block - the size limits headrace init writes into the project's rules, by language family (design D of the
defragmentation, 2026-12-14: the designer's principle of 2026-12-13, a default value written into the user's project
when it is initialised, which the user may change and which then takes effect)

The one builder of the block, which every writer of rules content uses: headrace init in both layouts, generate_rules
(Python API and MCP tool), and the presets of the rule UI. For each language family whose files the project holds (the
primary always among them; D1) the block holds the family's built-in limits under languages.<family>.size (D2): lines
per file and per function always, methods per class where the family's check runs by default (D3); the shared size
section holds range_percent alone. A preset writes its limits into each family's block in place (the designer's
ruling 6 (a) of 2026-12-14). The values are read from the one table of them (config_keys); nothing
here writes a number.
"""

import copy
from typing import Dict, Iterable, List, Optional, Tuple

from .config_keys import DEFAULT_RANGE_PERCENT, children, row, size_default
from .languages import FAMILY_NAMES, language_family

# The limits the block writes per family, in the order of the table of keys
LIMIT_KEYS = ("max_file_lines", "max_function_lines", "max_class_methods")
_CLASS = "max_class_methods"

# The fallback, in one wording (the designer's ruling 1 and the FINAL answer of 2026-12-14): the one comment line
# above the written blocks, the header of the rules file, the note init prints and a note of generate_rules
FALLBACK = ("a language with nothing written here and no rules file of its own takes the limits the shared size "
            "section writes, else the built-in defaults")  # true under a preset too (the lead's ruling 1, second look)
# The true ways to write a family's limits afterwards (ruling 1: a second init leaves the rules file unchanged), each
# true for the families it is said of (the lead's ruling 3 after the independent look): by hand for any family;
# init --force only for the families init writes rules for, whose files it replaces
WAYS = ("to write a family's limits, add its block by hand (headrace rules check --families shows the values in effect "
        "and their source); headrace init --force writes again the blocks of the families init writes rules for, "
        "replacing the rules file and those families' files")
FALLBACK_NOTE = f"{FALLBACK} (CONFIG.md, section 4); {WAYS}"
# What init says where it found no family to write (the empty repository of the designer's version 2.0): nothing
# guessed, no error, no value in the shared size
NO_LANGUAGE_NOTE = ("no source file of a project language was found, so no language's size limits were written and "
                    f"every family is held to the built-in defaults (CONFIG.md, section 4); {WAYS}")
# The one comment line above the languages section that holds the blocks (the FINAL's "What init writes")
BLOCK_COMMENT = f"# {FALLBACK[0].upper()}{FALLBACK[1:]}.\n"
# Where init writes no family (the empty repository of the designer's version 2.0): an empty languages part under two
# comment lines, the fallback and the true ways (no "run init again": a second init leaves the file unchanged)
EMPTY_BLOCK = BLOCK_COMMENT + f"# {WAYS[0].upper()}{WAYS[1:]}.\nlanguages: {{}}\n"
# The comment above the size of a family whose methods-per-class check is off until a value is written (D3)
CLASS_CHECK_OFF_COMMENT = "# methods per class: the check is off for {family} until max_class_methods is written here\n"


def class_check_off(family: str) -> bool:
    """Whether the family has a methods-per-class check that is off by default (no built-in value)"""
    return family in row(f"size.{_CLASS}").families and size_default(_CLASS, family) is None


def class_check_off_comment(family: str) -> str:
    """The comment line above the size of family in the block (CLASS_CHECK_OFF_COMMENT)"""
    return CLASS_CHECK_OFF_COMMENT.format(family=family)


def family_sizes(family: str, stated: Iterable[str] = ()) -> Dict[str, int]:
    """The built-in limits of family the block writes (D3), without the keys stated (those the shared size section
    writes, which reach every family)"""
    return {key: size_default(key, family) for key in LIMIT_KEYS if key not in stated
            and family in row(f"size.{key}").families and size_default(key, family) is not None}


def shared_size() -> Dict[str, int]:
    """The shared size section of the block: range_percent alone, which is no property of a language (D3)"""
    return {"range_percent": DEFAULT_RANGE_PERCENT}


def preset_in_place(languages: Dict, preset: Dict, families: Iterable[str]) -> Tuple[Dict, List[Tuple]]:
    """(languages with the preset's limits (preset: its size section) written in place into the size of each of
    families, the changes): the designer's ruling 6 (a) of 2026-12-14: per family, every other key kept, none deleted;
    a key without effect for the family (methods per class for go, rust, r) is not written, and a value written for it
    is left as it is (it is not read; the designer's closing question). The changes are (family, key, the value before
    (the written one, else the built-in one, None where none), the new value, None where not written), in the order of
    families and of the preset's keys"""
    languages, changes = copy.deepcopy(dict(languages or {})), []
    for family in (family for family in families if family in FAMILY_NAMES):  # an entry named by no family: left (L6)
        size = dict((languages.get(family) or {}).get("size") or {})
        for key, new in preset.items():
            if family not in row(f"size.{key}").families:  # no such check: a written key is left (not read)
                changes.append((family, key, size.get(key), None))
                continue
            changes.append((family, key, size.get(key, size_default(key, family)), new))
            size[key] = new
        languages[family] = _in_table_order({**(languages.get(family) or {}), "size": size})
    return languages, changes


_REPLACED = "the value written for this family replaced"


# What the summary adds where a preset replaced a value written for a family (the designer's answer of the evening, section 2:
# a preset is the one place where an existing project can become stricter; keep it apart from the loosening of the
# judge, and say how a project keeps its own value)
PRESET_REPLACES = ("a preset replaces the values written for a family, which can make a project stricter as well as "
                   "looser; to keep a value, write it again after the preset")


# What the summary says of a value written for a family, or in the shared size section, that is not valid: the check
# does not use it (the level below holds), so the summary names it as written and gives the value in effect as "before"
# (the fifth look's L1)
NOT_VALID = "the value written for this family, {value}, was not valid, so not in use, and is replaced"
SHARED_NOT_VALID = "{value} (not valid, so not in use)"
# A value that is not valid refuses the file that holds it, which is in force nowhere (design K1, line A1; the
# designer's letter 11 (b) of 2026-12-22): where a family's methods-per-class check is off by default it stays off, so
# no wrong value switches it on (the words of S5 and of the lead's ruling L3 on the look at defrag/f are gone)
# What the summary says where an entry of the per-path level writes a limit of the preset: the files it matches keep
# the entry's value (the preset writes the family blocks and the shared size, never an entry; the fifth look's L2)
ENTRIES_KEEP = "the files an overrides entry matches keep that entry's value, which the preset does not change: {entries}"


def _written_value(value) -> str:
    """A value as a rules file shows it: null, true, false, a string in quotes as written (the look at defrag/f, L2),
    or the value"""
    if isinstance(value, str):
        return f"'{value}'"
    return "null" if value is None else str(value).lower() if isinstance(value, bool) else str(value)


def _clause(family: str, key: str, new, before: Optional[int], origin: str, not_valid: tuple = ()) -> str:
    """The words of key for family from the value in effect before the preset and where it came from
    (config_path_rules.limit_in_effect: own, shared or built-in; not_valid: (the value written for the family,) where
    it is not valid, so not in use) and the preset's value new, which is the value in effect after it (the lead's
    ruling after the fourth look: the clause follows from before and after, never from the block alone)"""
    built_in = size_default(key, family)
    written = NOT_VALID.format(value=_written_value(not_valid[0])) if not_valid else ""
    if before is None:
        return f"{key} not set -> {new} ({written + '; ' if written else ''}off by default; the check was off and is " \
               "switched on)"
    if before == new:
        return f"{key} already {new}" + (f" ({written})" if written else "")
    tail = (f"off by default, the check was on at {before} and stays on" if built_in is None
            else f"built-in {built_in}")
    head = {"own": f"{_REPLACED}; ", "shared": "from the shared size section; "}.get(origin, "")
    return f"{key} {before} -> {new} ({head}{written + '; ' if written else ''}{tail})"


def preset_summary(preset: str, changes: List[Tuple], files: Iterable[str] = (), shared: Iterable[Tuple] = (),
                   effect: Optional[Dict[Tuple[str, str], Tuple]] = None,
                   entries: Iterable[Tuple[str, Tuple[str, ...]]] = ()) -> str:
    """What a preset did, per family, old and new and the family's built-in value (the designer's ruling 6 (a) and
    version 2.0): "the preset strict wrote its limits into each family's block: python: max_file_lines 1000 -> 300
    (built-in 1000), ...; go: ..., max_class_methods not written (go has no methods-per-class check)", the shared size
    section's (shared: (key, the value before or None, the new value[, whether the key is written: a null written is
    not "not set"]); a value that is not valid named so) and every family without its own block, which takes the
    preset from it, the entries of the per-path level whose files keep their own value (entries: config_path_rules.
    size_entries), and the files rewritten, whose comments the YAML writer does not keep. effect: per (family, key),
    the value in effect before the preset, where it came from and a written value that is not valid
    (config_path_rules.limit_in_effect), from which each family's clause follows (_clause); without it, the block's
    own values taken as the family's own (init and generate_rules print no summary)"""
    from .config_enforcement import _is_positive_int
    families: Dict[str, List[str]] = {}
    for family, key, old, new in changes:
        families.setdefault(family, []).append(
            (f"{key} not written ({family} has no methods-per-class check)" if old is None else
             f"{key} {old} left as written ({family} has no methods-per-class check: the key is not read; rules check "
             "reports it as having no effect)")  # (the designer's last thought: the pointer, true in both places)
            if new is None else _clause(family, key, new, *(effect or {}).get((family, key), (old, "own"))))
    text = f"the preset {preset} wrote its limits into each family's block: " + "; ".join(
        f"{family}: {', '.join(parts)}" for family, parts in families.items())
    shared = list(shared)
    if shared:  # the shared size keeps the preset as main writes it (the lead's ruling 1 after the independent look)
        others = [family for family in FAMILY_NAMES if family not in families]
        text += "; the shared size section: " + ", ".join(
            f"{key} {_shared_before(key, old, written[0] if written else old is not None, _is_positive_int)} -> {new}"
            for key, old, new, *written in shared)
        text += (f"; every family without its own block takes the preset from the shared size section: "
                 f"{', '.join(others)}" if others else "")
    entries = list(entries)
    if entries:
        text += "; " + ENTRIES_KEEP.format(entries=", ".join(f"{name} ({', '.join(keys)})" for name, keys in entries))
    before = {(family, key): (effect or {}).get((family, key), (old, "own")) for family, key, old, new in changes}
    if any(new is not None and before[(family, key)][1] == "own" and before[(family, key)][0] not in (None, new)
           for family, key, old, new in changes):
        text += f"; {PRESET_REPLACES}"
    files = list(files)
    return text + (f"; rewritten through the YAML writer, so without their comments: {', '.join(files)}" if files else "")


def _shared_before(key: str, old, written: bool, valid) -> str:
    """The shared size section's value of key before a preset, as the summary says it: not set, the value, or the value
    written named as not valid (SHARED_NOT_VALID; valid: the loader's test of a limit)"""
    if not written:
        return "not set"
    return str(old) if valid(old) else SHARED_NOT_VALID.format(value=_written_value(old))


def writes_a_limit(rules: Dict) -> bool:
    """Whether rules (a rules mapping as read, or generate_rules' answer) write a size limit anywhere one can stand:
    the shared size, a family's (languages.<family>.size; a family file's is read into it), an entry of size.overrides
    or of the top-level overrides. The one answer for every sentence that says whether limits are written (the lead's
    ruling after the fourth look): rules check's lines of which case a project is, and generate_rules' note"""
    def holds(mapping) -> bool:
        return isinstance(mapping, dict) and any(key in mapping for key in LIMIT_KEYS)
    shared = rules.get("size") if isinstance(rules.get("size"), dict) else {}
    families = rules.get("languages") if isinstance(rules.get("languages"), dict) else {}
    entries = [*(shared.get("overrides") or []), *(rules.get("overrides") or [])] if isinstance(
        shared.get("overrides") or [], list) and isinstance(rules.get("overrides") or [], list) else []
    return holds(shared) or any(holds((entry or {}).get("size")) for entry in families.values()
                                if isinstance(entry, dict)) or any(holds(entry) for entry in entries)


def block_families(scanned) -> Tuple[str, ...]:
    """The families the block writes (the designer's ruling 1 of 2026-12-14): those init writes per family for,
    config_infer_families.scanned_languages' (scanned), in its order, the primary first: the project languages the scan
    confirms, without the primary's family when the tree holds no file of it (Q12), and Python or JS/TS only for a
    template of theirs (Q11). A family read but not among them keeps its built-in values (no new detector)"""
    return tuple(dict.fromkeys(language_family(language) for language in scanned.languages))


def _written_size(config: Dict, family: str) -> Dict:
    entry = (config.get("languages") or {}).get(family)
    size = entry.get("size") if isinstance(entry, dict) else None
    return dict(size) if isinstance(size, dict) else {}


def placed_block(rules: Dict, config: Dict, families: Tuple[str, ...], preset: Optional[Dict] = None,
                 beside_files: Iterable[str] = ()) -> Tuple[Dict, List[Tuple]]:
    """(rules, generate_rules' result, with the block; a preset's changes, preset_in_place's): the shared size section
    with range_percent, and the size of each family under languages (families, block_families', then any other family
    whose rules in config, the rules in effect, write a size), each the built-in values without those the shared
    section states, the family's written values over them. A preset (its size section) is not left in the shared
    section only: its limits are written into each family's block in place (ruling 6 (a)) and stay in the shared
    section as main writes them, so that a family read without a block and a project where init found no family get
    the preset as on main (the lead's ruling 1 after the independent look); range_percent is written only beside a
    block (no value in the shared section where none is written, ruling 2). A family of beside_files (those
    whose family file is a source of their rules, ConfigManager.family_files_replacing) gets no size here: a
    languages entry beside such a file is not read"""
    shared, written, beside = dict(rules.get("size") or {}), config, set(beside_files)
    stated = {key: value for key, value in shared.items() if key not in (preset or {})}
    families += tuple(family for family in FAMILY_NAMES if family not in families and _written_size(written, family))
    families = tuple(family for family in families if family not in beside)
    languages = dict(rules.get("languages") or {})
    for family in families:
        size = {**family_sizes(family, stated=stated), **_written_size(written, family)}
        if size:
            languages[family] = _in_table_order({**languages.get(family, {}), "size": size})
    changes: List[Tuple] = []
    if preset:
        languages, changes = preset_in_place(languages, preset, families)
    ordered = {family: languages[family] for family in families if family in languages}
    languages = {**ordered, **languages}
    if languages:  # range_percent beside the blocks; where no block is written, no value in the shared size (ruling 2)
        shared = {**shared, "range_percent": shared.get("range_percent", shared_size()["range_percent"])}
    placed = _with_size(rules, shared) if shared else {key: value for key, value in rules.items() if key != "size"}
    placed.pop("languages", None)
    if languages:
        placed["languages"] = languages
    return placed, changes


def _with_size(rules: Dict, size: Dict) -> Dict:
    """rules with size as its shared size section: at its place, or after naming (the order of the table of keys)"""
    if "size" in rules or "naming" not in rules:
        return {**rules, "size": size}
    placed: Dict = {}
    for key, value in rules.items():
        placed[key] = value
        if key == "naming":
            placed["size"] = size
    return placed


def _in_table_order(mapping: Dict) -> Dict:
    """mapping (a family's rules) with its keys in the order of the table of keys, a key the table does not hold after
    them in its order"""
    order = {name: index for index, name in enumerate(children(""))}
    keys = list(mapping)
    ranked = sorted(keys, key=lambda key: (order.get(key, len(order)), keys.index(key)))
    return {key: mapping[key] for key in ranked}


def family_text(family: str, rules: Dict, body: str) -> str:
    """The YAML text of a family's rules (body: rules as dump_rules_yaml writes them, from the top level) with the
    comment of a family whose methods-per-class check is off as the last line of its size, when the size writes no
    such value; the row of the key table decides (class_check_off), never a list of families"""
    size = rules.get("size")
    if not isinstance(size, dict) or _CLASS in size or not class_check_off(family):
        return body
    lines = body.splitlines(keepends=True)
    start = lines.index("size:\n")
    end = start + 1
    while end < len(lines) and lines[end].startswith("  "):
        end += 1
    return "".join(lines[:end] + ["  " + class_check_off_comment(family)] + lines[end:])
