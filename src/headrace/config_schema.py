"""
Config schema - a JSON Schema (draft 2020-12) of the rules file, of each family file and of .headrace/enforcement.json,
generated from the rows of the table of keys alone (config_keys; brief schema of 2026-11-24, items 1 and 3)

A document holds the keys of the rows whose files column names its file, at every depth: the keys of a mapping as
its properties, the keys of a list entry (written with []) as the properties of each item. A family file holds the
keys the table marks per language (the scope column). Each key's schema is its kind's (config_schema_kinds, the one
table from kind to schema), with its default as `default` when it is a value, and in `description` the section of
CONFIG.md that documents it (the doc column) and the default when it is a mark. A key the table does not hold is not
allowed below a key the table holds keys for: rules check names every such key, and the loader reports a shared-only
key in family rules. A key of the project's own (one that begins with x- or ., config_own_keys) is allowed in every
object that refuses the keys it does not name, by one patternProperties entry made of the predicate's prefixes
(config_schema_kinds.OWN_KEYS), as rules check and a result never report it; under size.severity besides the kinds.
In a family file, a list of the append mode takes {append: [...]} as well, and a list that merges by id takes entries
of only id and enabled (config_lists). Nothing names a key, a section or a family: a new
row is in the schema without an edit here.
"""

import json
from typing import Dict, List, NamedTuple, Optional, Tuple

from .config_files import FAMILY_FILE
from .config_keys import (ENFORCEMENT_FILE, FAMILIES, FORMAT_VERSION, LANGUAGE, MERGE_BY_ID, RENAMED,
                          REQUIRED, RULE_POSITION, RULES_FILE, Follows, Key, children, row)
from .config_form import FORM_WRITTEN, form_schema
from .config_lists import SWITCH_KEYS, appends
from .config_schema_kinds import KIND_SCHEMAS, KIND_SENTENCES, NULL_NOT_WRITTEN, closed

DIALECT = "https://json-schema.org/draft/2020-12/schema"
# The documents the command prints (headrace rules schema --file), and the directory of the committed copies
DOCUMENTS = ("rules", "family", "enforcement")
COPIES_DIR = "schemas"
# The name of every copy of a schema: the stem of the file it describes and its format version
_VERSIONED_COPY = "{}.schema.v{}.json"
# The kinds whose value holds keys: a mapping, the entries of a list
_OPEN_KINDS = ("mapping", "list")


class _Document(NamedTuple):
    """What a document holds: the file whose keys it names (RULES_FILE or ENFORCEMENT_FILE), and for a family file
    the family (whose keys are the table's per-language ones)"""
    file: str
    family: Optional[str] = None

    def holds(self, key: Key) -> bool:
        return self.file in key.files and (self.family is None or key.scope == LANGUAGE)


def _is_value(default) -> bool:
    """Whether a default is a value (a mark or Follows names what applies instead)"""
    return isinstance(default, (type(None), bool, int, float, str, list, dict))


def _description(key: Key, document: _Document) -> str:
    """The section of CONFIG.md that documents the key; its default when it is no value, and in a family file where a
    key absent from the file takes its value; that the loader checks the keys inside a value the table holds no rows
    for; and in a family file that the key has no effect for the family's files (rules check warns, and reads nothing
    below it)"""
    from .languages import family_label
    text = f'CONFIG.md, section "{key.doc}".'
    if isinstance(key.default, Follows):
        text += f" Default: the value of {key.default.path}."
    elif not _is_value(key.default):
        text += f" Default: {key.default!r}."
    elif document.family is not None:
        default = key.default_for(document.family)
        built_in = f"the built-in default {json.dumps(default)}" if _is_value(default) else \
            "not set: the check is off until a level writes it"
        text += (f" Default: the value of the level below this family's rules (the shared rules where they set it and "
                 f"it reaches the family, else {built_in}; headrace rules check --families shows it).")
    if key.family_defaults and document.family is None:  # each family's built-in value (design A); none: off (NS12)
        given = ", ".join(f"{family_label(family)} {value}" for family, value in key.family_defaults
                          if _is_value(value))
        off = [family_label(family) for family, value in key.family_defaults if not _is_value(value)]
        text += (f" Default: each language family's built-in value ({given})"
                 + (f"; not set for {', '.join(off)}: the check is off for their files until a level writes it"
                    if off else "") + ".")
    if key.kind in _OPEN_KINDS and not children(key.path) and not children(f"{key.path}[]"):
        text += (" The keys inside it have no rows in the table of keys: the loader checks them, and rules check "
                 "reports a wrong one as an error.")
    if key.kind in KIND_SENTENCES:
        text += " " + KIND_SENTENCES[key.kind]
    if document.family is not None and document.family not in key.families:
        text += (f" No effect for the files of the family {family_label(document.family)}: rules check warns and "
                 "reads nothing in it.")
    return text


def _or_null(schema: Dict) -> Dict:
    """schema, or null (a null the loader reads as not written)"""
    if not schema:
        return schema
    if set(schema) == {"anyOf"}:
        return {"anyOf": [*schema["anyOf"], {"type": "null"}]}
    if set(schema) == {"enum"}:
        return {"enum": [*schema["enum"], None]}
    if "type" in schema and "enum" not in schema:  # the other keywords apply to their own type only
        return {**schema, "type": [schema["type"], "null"]}
    return {"anyOf": [schema, {"type": "null"}]}


def _path(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _object(parent: str, document: _Document) -> Optional[Dict]:
    """The mapping of the keys directly under parent ("" the top level, "layers[]" a layers entry) that the document
    holds, each required when the entry needs it; None when it holds none"""
    names = [name for name in children(parent, document.file) if document.holds(row(_path(parent, name)))]
    if not names:
        return None
    schema = closed({"type": "object",
                     "properties": {name: _value(row(_path(parent, name)), document) for name in names}})
    for old, new in (RENAMED.items() if not parent else ()):  # a renamed section's old name, deprecated (answer 32)
        if new in schema["properties"]:
            schema["properties"][old] = _renamed_copy(schema["properties"][new], old)
    # A rule's name falls back to its position, and its absence is still an error of rules check: required
    required = [name for name in names if row(_path(parent, name)).default in (REQUIRED, RULE_POSITION)]
    if required:
        schema["required"] = required
    return schema


def _value(key: Key, document: _Document) -> Dict:
    """The schema of a key: its kind's, with the keys below it, the forms of family rules, null, and its annotations"""
    if document.family is not None and document.family not in key.families:
        return {"description": _description(key, document)}  # any value: rules check only warns (no effect)
    inner = _object(f"{key.path}[]", document) or _object(key.path, document)
    schema = KIND_SCHEMAS[key.kind](key, inner, family_object)
    if document.family is not None and key.list_mode == MERGE_BY_ID and inner:
        schema = {**schema, "items": {"anyOf": [inner, _switch_entry(inner)]}}
    if key.list_mode is not None and appends(key.path, shared=document.family is None):  # the key table (config_lists)
        alternatives = schema["anyOf"] if set(schema) == {"anyOf"} else [schema]
        appended = {**schema, "description": f"The entries added to what the level below gives, which keeps its own "
                                             f"entries (the form {FORM_WRITTEN}); {_description(key, document)}"}
        schema = {"anyOf": [*alternatives, closed(form_schema(appended))]}  # the project's own keys too
    from .config_overrides import NULL_NOT_WRITTEN_KEYS
    if key.kind in NULL_NOT_WRITTEN:
        schema = _or_null(schema)
    elif key.path in NULL_NOT_WRITTEN_KEYS:  # a key of an entry of overrides (answer 41); a choice list stays the row's
        schema = {"anyOf": [schema, {"type": "null"}]} if set(schema) == {"enum"} else _or_null(schema)
    schema = {**schema, "description": _description(key, document) + _renamed_names(key)}
    schema.update(_deprecated(key, schema["description"]))
    if _is_value(key.default) and document.family is None and not key.family_defaults:
        schema["default"] = key.default  # in a family file an absent key takes the level below; a size limit, its family
    return schema


def _deprecated(key: Key, description: str) -> Dict:
    """The deprecated mark of a key the table's deprecation entries name (config_deprecated), its replacement added to
    its description"""
    from .config_deprecated import deprecated_entry
    entry = deprecated_entry(key.path)
    if entry is None:
        return {}
    instead = f"replaced by {entry.new}" if entry.new else "no replacement"
    return {"deprecated": True, "description": f"{description} Deprecated: read until the next tag; {instead}."}


def _renamed_copy(schema: Dict, old: str) -> Dict:
    """The schema of a renamed section's old name: the new one's, with the deprecated mark on the section and on
    each key in it (config_deprecated names the old path of each), and not on the keys of a value's own object"""
    copy = {**schema}
    copy.update(_deprecated(row(old), schema["description"]))
    inner = next((node for node in (copy, *copy.get("anyOf", ())) if "properties" in node), None)
    if inner is not None and row(old).kind == "mapping":  # a section's keys, not the append form of a list
        properties = {name: _renamed_copy(value, f"{old}.{name}") for name, value in inner["properties"].items()}
        if inner is copy:
            copy["properties"] = properties
        else:
            copy["anyOf"] = [{**node, "properties": properties} if node is inner else node for node in copy["anyOf"]]
    return copy


def _renamed_names(key: Key) -> str:
    """The sentence on an old check name a value of the kind checks still takes (answer 32)"""
    if key.kind != "checks":
        return ""
    return "".join(f" The check name {old} is read as {new} until the next tag (deprecated)." for old, new in
                   RENAMED.items())


def _switch_entry(entry: Dict) -> Dict:
    """An entry of a list that merges by id that only switches an entry of the shared list (config_lists.switches)"""
    names = [name for name in entry["properties"] if name in SWITCH_KEYS]
    return closed({"type": "object", "properties": {name: entry["properties"][name] for name in names},
                   "required": names})


def _document(document: _Document, title: str) -> Dict:
    """A document: its keys, at the top level a mapping; null (an empty rules file, or one of comments only) where the
    loader reads it as no keys (the rules file and the family files, ConfigManager._load_yaml), not in enforcement.json"""
    schema = {"$schema": DIALECT, "title": title,
              "description": "Generated from the table of keys of Headrace (headrace rules schema); CONFIG.md describes "
                             "every key."}
    schema.update(_object("", document) or closed({"type": "object"}))
    if document.file == RULES_FILE:
        schema["type"] = [schema["type"], "null"]
    return schema


def family_object(family: str) -> Dict:
    """What the family file of family may hold, the object of its keys: the schema of a family file, and of the
    family's entry of a value of the kind family rules (config_schema_kinds), so the two are one"""
    return _object("", _Document(RULES_FILE, family))


def rules_schema() -> Dict:
    """The schema of the rules file (.headrace/rules.yaml, or the file --config names)"""
    return _document(_Document(RULES_FILE), f"Headrace rules file (.headrace/{RULES_FILE})")


def family_schema(family: str) -> Dict:
    """The schema of the family file of family (.headrace/rules.<family>.yaml): the keys family rules may hold
    (ValueError for a name that is no family's)"""
    from .languages import family_label
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}; use {', '.join(FAMILIES)}")
    return _document(_Document(RULES_FILE, family),
                     f"Headrace rules of the family {family_label(family)} (.headrace/{FAMILY_FILE.format(family)})")


def enforcement_schema() -> Dict:
    """The schema of the enforcement layer configuration (.headrace/enforcement.json)"""
    return _document(_Document(ENFORCEMENT_FILE),
                     f"Headrace enforcement layer configuration (.headrace/{ENFORCEMENT_FILE})")


def schema_of(document: str, family: Optional[str] = None) -> Dict:
    """The schema of a document of DOCUMENTS (family: the family of a family file)"""
    if document == DOCUMENTS[1]:
        return family_schema(family)
    return {DOCUMENTS[0]: rules_schema, DOCUMENTS[2]: enforcement_schema}[document]()


def schema_text(document: str, family: Optional[str] = None) -> str:
    """The schema as the command prints it and the committed copy holds it: JSON indented by two, ASCII only, in the
    generator's order of keys, with a trailing newline"""
    from .utils import json_output
    return json_output(schema_of(document, family)) + "\n"


def copy_name(document: str, family: Optional[str] = None) -> str:
    """The name of a copy of the schema of a document of DOCUMENTS, one rule for every kind: the stem of the file it
    describes and the format version, <stem>.schema.v<format>.json (rules.schema.v1.json, rules.go.schema.v1.json,
    enforcement.schema.v1.json; the designer's reply of 2026-11-24, Q7 b, and triage st-13); enforcement.json, which
    has no version key, is of format 1"""
    if document == DOCUMENTS[2]:
        return _VERSIONED_COPY.format(ENFORCEMENT_FILE.rsplit('.', 1)[0], 1)
    file = FAMILY_FILE.format(family) if document == DOCUMENTS[1] else RULES_FILE
    return _VERSIONED_COPY.format(file.rsplit('.', 1)[0], FORMAT_VERSION)


def copies() -> List[Tuple[str, str, Optional[str]]]:
    """(the file name under COPIES_DIR, the document, the family) of every committed copy: the rules file, the family
    file of each family, enforcement.json (copy_name)"""
    return ([(copy_name(DOCUMENTS[0]), DOCUMENTS[0], None)]
            + [(copy_name(DOCUMENTS[1], family), DOCUMENTS[1], family) for family in FAMILIES]
            + [(copy_name(DOCUMENTS[2]), DOCUMENTS[2], None)])


def regenerate_command(name: str, document: str, family: Optional[str] = None) -> str:
    """The command that writes the committed copy name again, run in the repository"""
    family_option = f" --family {family}" if family else ""
    return f"PYTHONPATH=src python3 -m headrace.cli rules schema --file {document}{family_option} > {COPIES_DIR}/{name}"
