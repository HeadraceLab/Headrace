"""
Config schema kinds - the one table from a kind of value of the table of keys (config_keys.KINDS) to the JSON Schema
(draft 2020-12) of a value of that kind, as the loader accepts it (brief schema of 2026-11-24, item 1)

KIND_SCHEMAS gives, for each kind, a function of the row, of the schema of the keys below it (the object of a
mapping's keys, or of a list entry's keys; None when the table holds none) and of the generator's object of a family
file by family (family_of, which the kind family rules uses; the generator passes it to every kind) that returns the
value's schema. The
values a kind may take come from the program's own tables (the levels, the style names, the size kinds, the language
names, the pattern languages, the checks an exemption names, the longest custom regex); no key is named here.
NULL_NOT_WRITTEN holds the kinds whose null the loaders read as not written. config_schema builds the documents.
"""

from typing import Callable, Dict, Optional

from .config_keys import LEVELS, Key
from .config_own_keys import OWN_KEY_PREFIXES

# A blank as the loaders read it, the members of a class: a character str.strip removes (the set Python's \s matches),
# written out, since a JSON Schema pattern is read as ECMA-262, whose \s is another set (it holds U+FEFF and lacks
# U+001C to U+001F and U+0085). No pattern uses \s, \S, \w, \d, \b, the dot or $, whose meanings differ between the
# two dialects (the lead's ruling F7 on the review of AZL-40); _ANY is any character and _END the end of the value in
# both
BLANK = r"\t-\r\x1c-\x20\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000"
_BLANKS, _NOT_BLANK = f"[{BLANK}]", f"[^{BLANK}]"
_ANY, _END = r"(?:[^\n]|\n)", r"(?![^\n]|\n)"
# The schema of a string that holds more than blanks, and of a glob: more than commas and blanks (the loaders'
# _holds_a_glob, split_patterns)
_TEXT = {"type": "string", "pattern": _NOT_BLANK}
_GLOB = {"type": "string", "pattern": f"[^,{BLANK}]"}
_STRING = {"type": "string"}
# A scope item (config_scope.normalize_scope): one glob, or ! and a glob; a scope string: comma-separated items, one of
# them at least a glob or an exclusion and none a bare ! (blank items are dropped; (?!\n|[^\n]) is the end, as $ is not)
_SCOPE_ITEM = {"type": "string", "pattern": f"^[{BLANK}]*(?:![,{BLANK}]*[^,{BLANK}]|,[,{BLANK}]*[^,{BLANK}]|[^!,{BLANK}])"}
_SCOPE_STRING = {"type": "string", "pattern": f"^(?!(?:[^,]*,)*[{BLANK}]*![{BLANK}]*(?:,|(?!\\n|[^\\n])))"
                                              f"(?:[^,]*,)*[{BLANK}]*(?:[^!,{BLANK}]|![{BLANK}]*[^,{BLANK}])"}
# An item of a list of names or patterns: more than blanks (the loaders strip each item and drop or refuse an empty one)
_ITEM = _TEXT
_REGEX_SPECIALS = set("\\.^$|?*+()[]{}")


def _literal(text: str) -> str:
    """text as a regular expression that matches it (the same in Python and in ECMA-262)"""
    return "".join("\\" + char if char in _REGEX_SPECIALS else char for char in text)


def _one_of_names(names) -> str:
    return "(?:" + "|".join(_literal(name) for name in names) + ")"


# The project's own keys (config_own_keys), as every object of the schemas that refuses the keys it does not name
# admits them: one pattern, made of the predicate's own prefixes (never written a second time)
OWN_KEY_PATTERN = f"^{_one_of_names(OWN_KEY_PREFIXES)}"
OWN_KEYS = {OWN_KEY_PATTERN: {}}


def closed(schema: Dict) -> Dict:
    """schema, an object, refusing the keys it does not name and admitting the project's own (OWN_KEYS)"""
    return {**{name: value for name, value in schema.items() if name != "additionalProperties"},
            "patternProperties": OWN_KEYS, "additionalProperties": schema.get("additionalProperties", False)}


def _any_case(names) -> str:
    """names as one regular expression that matches each in any case"""
    return "(?:" + "|".join("".join(f"[{char.lower()}{char.upper()}]" if char.isalpha() else _literal(char)
                                    for char in name) for name in names) + ")"


def _name_with_blanks(names, pattern: str) -> Dict:
    """One of names, or a string that is one of them with blanks around it (pattern: the names as a regex)"""
    return {"anyOf": [{"enum": list(names)}, {"type": "string", "pattern": f"^{_BLANKS}*{pattern}{_BLANKS}*{_END}"}]}


def _string_or_list(item: Dict) -> Dict:
    """One value, or a list of values (a string is one entry)"""
    return {"anyOf": [item, {"type": "array", "items": item}]}


def _mapping(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """A mapping: its keys when the table holds them, otherwise any mapping"""
    return inner or {"type": "object"}


def _list(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """A list: of entries with their keys when the table holds them, otherwise of any items"""
    return {"type": "array", "items": inner} if inner else {"type": "array"}


def _style(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """A naming style: a style name, or names joined by STYLE_SEPARATOR of which one at least is known (an unknown
    one beside a known one constrains nothing and is a warning of rules check)"""
    from .checkers.naming import STYLE_CHECKS
    from .checkers.naming_languages import STYLE_SEPARATOR
    separator = _literal(STYLE_SEPARATOR)
    return {"anyOf": [{"enum": list(STYLE_CHECKS)},
                      {"type": "string", "pattern": f"(?:^|{separator}){_BLANKS}*{_one_of_names(STYLE_CHECKS)}"
                                                    f"{_BLANKS}*(?:{separator}|{_END})"}]}


def _level_or_kinds(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """A level for every kind of size violation, or a mapping of some kinds to a level each"""
    from .checkers.size import SIZE_KINDS
    return {"anyOf": [{"enum": list(LEVELS)},
                      closed({"type": "object",  # the project's own keys besides the kinds (config_own_keys)
                              "propertyNames": {"anyOf": [{"enum": list(SIZE_KINDS)}, {"pattern": OWN_KEY_PATTERN}]},
                              "additionalProperties": {"enum": list(LEVELS)}})]}


def _language_names(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """The project's languages: a name, names joined by commas, or a list of names"""
    from .languages import LANGUAGE_NAMES
    name = _any_case(LANGUAGE_NAMES)  # each name stripped and lower-cased; an empty one is left out
    return {"anyOf": [{"enum": list(LANGUAGE_NAMES)},
                      {"type": "string",
                       "pattern": f"^{_BLANKS}*(?:{name}{_BLANKS}*)?(?:,{_BLANKS}*(?:{name}{_BLANKS}*)?)*{_END}"},
                      {"type": "array", "items": _name_with_blanks(LANGUAGE_NAMES, f"{name}?")}]}


def _pattern_languages(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    from .checkers.patterns import PATTERN_LANGUAGES
    return {"anyOf": [{"enum": list(PATTERN_LANGUAGES)},
                      {"type": "array", "minItems": 1, "items": {"enum": list(PATTERN_LANGUAGES)}}]}


def _checks(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    from .config_keys import RENAMED
    from .core_findings import EXEMPTIBLE  # each name stripped; and an old name, read for one tag (answer 32)
    names = (*EXEMPTIBLE, *RENAMED)
    return {"type": "array", "minItems": 1, "items": _name_with_blanks(names, _one_of_names(names))}


# The placeholder of a test pattern that needs a path pattern, one with a / (checkers.coverage_rules.patterns_problem)
_PATH_PLACEHOLDER = "dir"


def _test_patterns(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """Templates with more than blanks, each placeholder one of PATTERN_PLACEHOLDERS, a literal brace doubled, and
    the path placeholder only in a template with a / (checkers.coverage_rules.patterns_problem)"""
    from .checkers.coverage_rules import PATTERN_PLACEHOLDERS
    literal = r"[^{}]|\{\{|\}\}"
    every = f"(?:{literal}|\\{{{_one_of_names(PATTERN_PLACEHOLDERS)}\\}})"
    others = [name for name in PATTERN_PLACEHOLDERS if name != _PATH_PLACEHOLDER]
    without = f"(?:{literal}|\\{{{_one_of_names(others)}\\}})"
    template = f"^(?={_BLANKS}*{_NOT_BLANK})(?:(?=[^/]*/){every}*|{without}*){_END}"
    return {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": template}}


# The first and each later character of a name whose letters above ASCII are told by no list, but that none is a blank (a PHP
# name beside a blank, the first name of a Python import)
_FIRST_NO_BLANK, _LATER_NO_BLANK = f"(?:[A-Za-z_]|[^\\x00-\\x7f{BLANK}])", f"(?:[A-Za-z0-9_]|[^\\x00-\\x7f{BLANK}])"


def _packages(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """Package names, a list or one comma-separated string, each stripped and one leading backslash dropped
    (config_enforcement._valid_package_name): a Rust path (std::process), a PHP namespace path (Illuminate\\Support),
    or a Python module path or JS/TS package name: no blank, comma, colon, wildcard or backslash, its dots and slashes
    between names, never two dots or two slashes in a row. A blank is what the loader strips from the ends of an item
    (str.strip: a no-break space and a line separator too), so a PHP path neither begins nor ends with one, though a
    PHP name takes every character above ASCII between its ends"""
    word = r"[A-Za-z_][A-Za-z0-9_]*"
    first, later = r"(?:[A-Za-z_]|[^\x00-\x7f])", r"(?:[A-Za-z0-9_]|[^\x00-\x7f])"
    php = f"{first}{later}*"
    # its last name ends with no blank; without the leading backslash its first name begins with none
    closing = f"(?:{first}{later}*{_LATER_NO_BLANK}|{_FIRST_NO_BLANK})"
    php_path = f"(?:\\\\(?:{php}\\\\)+|{_FIRST_NO_BLANK}{later}*\\\\(?:{php}\\\\)*){closing}"
    part = f"[^:,*?\\[{BLANK}\\\\./]+"
    separator = r"(?:\.(?:/\.)*/?|/(?:\./)*\.?)"
    name = f"(?:{php_path}|\\\\?(?:{word}(?:::{word})+|{part}(?:{separator}{part})*))"
    item = f"{_BLANKS}*{name}{_BLANKS}*"
    return {"anyOf": [{"type": "string", "pattern": f"^(?:{item}|{_BLANKS}*)(?:,(?:{item}|{_BLANKS}*))*{_END}"},
                      {"type": "array", "items": {"type": "string", "pattern": f"^{item}{_END}"}}]}


def _project_path(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """A path inside the project, as baseline.inside_project reads it (a backslash is a slash, and a ./ at the start
    counts for nothing): more than blanks, not absolute, not the project itself, not beginning with .. and not with a
    drive letter. Whether a .. after a named part leaves the project needs counting, which a pattern cannot do (so a
    drive letter is refused where no .. follows it). The end of the value is _END, which is the end in Python and in
    ECMA-262 ($ is not, before a last line break in Python)"""
    slash = r"[/\\]"
    parent = f"\\.\\.(?:{slash}|{_END})"
    outside = f"(?:\\.{slash}+)*(?:\\.?{_END}|{parent}|[A-Za-z]:(?!{_ANY}*{slash}{parent}))"
    return {"type": "string", "pattern": f"^(?!{slash})(?!{outside}){_BLANKS}*{_NOT_BLANK}"}


# What only the loader refuses of a kind, in words (design K1, line A2, row N-45): the schema is an aid, which may take
# more than the loader and never less; the loader is the judge (baseline.baseline_path, baseline.inside_project). Each
# kind's sentences end the description of each of its keys (KIND_SENTENCES), so a reader of the schema is told what a
# pattern cannot say; tests/test_config_schema_probes.py holds the values of each and the direction
LEAVES_BY_PARENT = ("Only the loader refuses a path whose .. after a named part leaves the project (a/../../x.json): "
                    "a pattern cannot count.")
OWN_BY_PARENT = ("Only the loader refuses a path that reaches Headrace's own enforcement file through a .. after a "
                 "named part (a/../.headrace/enforcement.json).")
NOT_A_PATH_WORDS = "Only the loader refuses a value holding a NUL character (U+0000): it is no path."
FORMAT_IN_A_NAME = ("Only the loader refuses a path that names the Git directory or Headrace's own enforcement file "
                    "once a format character (Unicode Cf, such as U+200B) is left out of its parts: such a character "
                    "is no part of a name (.g\u200bit/x.json).")
NOT_THERE = ("Only the loader refuses a directory that is not there, one whose .. after a named part leaves the project, and "
             "a directory that two parts name.")
NOT_A_LETTER = "Only the loader refuses a name with a character above ASCII that no identifier holds."
LOADER_ONLY = {"project path": (LEAVES_BY_PARENT,), "import roots": (NOT_THERE,), "first names": (NOT_A_LETTER,),
               "baseline path": (LEAVES_BY_PARENT, OWN_BY_PARENT, NOT_A_PATH_WORDS, FORMAT_IN_A_NAME)}


def loader_only_words(kind: str) -> str:
    """The sentences of LOADER_ONLY for kind, joined; "" for a kind the schema says whole"""
    return " ".join(LOADER_ONLY.get(kind, ()))


def _baseline_path(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """The place of the baseline file, as baseline.baseline_path decides it (line R-B, 2026-12-12): the pattern of
    _project_path, and no component that is the Git directory (.git or git~1 in any case, with trailing dots and
    spaces), and a name that ends in .json in any case (behind separators and ./ parts, which the loader drops). What
    a pattern cannot do it leaves to the loader, which then refuses what the pattern takes, and says it in words
    (LOADER_ONLY): count .. after a named part, refuse a NUL, and leave a format character out of a name. Not
    one of Headrace's own settings files a baseline's path could name (baseline.own_files, from the table of the files
    Headrace loads, read when the schema is built), its parts in any case, with trailing dots and spaces on each
    directory (the lead's ruling on the look's M1, 2026-12-17, and ruling 1 of w71)"""
    from .baseline import own_files
    slash = r"[/\\]"
    git = f"(?:\\.[Gg][Ii][Tt]|[Gg][Ii][Tt]~1)[. ]*(?:{slash}|{_END})"
    tail = f"(?:{slash}\\.?(?={slash}|{_END}))*{_END}"  # separators and ./ parts after the name, which the loader drops
    json_end = f"\\.[Jj][Ss][Oo][Nn]{tail}"
    between = f"[. ]*{slash}+(?:\\.{slash}+)*"  # after a directory: its trailing dots and spaces, separators, ./ parts
    own = "|".join(f"(?:\\.{slash}+)*" + "".join(_any_case((directory,)) + between for directory in directories)
                   + f"{_any_case((name,))}{tail}"
                   for *directories, name in (row.path.split("/") for row in own_files()))
    inside = _project_path(key, inner, family_of)["pattern"]
    return {"type": "string",
            "pattern": f"^(?!(?:{_ANY}*{slash})?{git}){f'(?!{own})' if own else ''}(?={_ANY}*{json_end})" + inside[1:]}


def _import_roots(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """A list of directories of the project, or of parts, each {files, roots} (config_python_start): a directory is a text
    that is not empty, not absolute, holds no backslash and does not begin with .. (the schema's _END ends the value)"""
    from .config_python_start import FILES, PART_ROOTS
    directory = {"type": "string", "pattern": f"^(?!/|[A-Za-z]:|(?:\\./+)*\\.\\.(?:/|{_END}))[^\\\\]+{_END}"}
    # the two keys of a part are no rows of the table: told by their names, beside the project's own keys, as the kinds of
    # size.severity are
    part = {"type": "object", "required": [FILES, PART_ROOTS], "additionalProperties": False, "propertyNames": {
        "anyOf": [{"pattern": f"^{_one_of_names((FILES, PART_ROOTS))}{_END}"}, {"pattern": OWN_KEY_PATTERN}]}, "patternProperties": {
        **OWN_KEYS, f"^{FILES}{_END}": directory,
        f"^{PART_ROOTS}{_END}": {"type": "array", "minItems": 1, "items": directory}}}
    return {"type": "array", "items": {"anyOf": [directory, part]}}


def _first_names(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """The first names of imports: identifiers, every character above ASCII admitted but the blanks and those that write
    nothing (str.isidentifier decides)"""
    pattern = f"^(?!{_ANY}*[\\x80-\\x9f\\ufeff]){_FIRST_NO_BLANK}{_LATER_NO_BLANK}*{_END}"
    return {"type": "array", "items": {"type": "string", "pattern": pattern}}


def _regex(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    from .checkers.patterns import MAX_CUSTOM_REGEX_CHARS
    return {"type": "string", "minLength": 1, "maxLength": MAX_CUSTOM_REGEX_CHARS, "format": "regex"}


def _extensions(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """Extensions, with or without the leading dot: no dot, slash, backslash or colon inside
    (config_enforcement_keys.extension_key): the blanks around the item are stripped, and the name behind a leading
    dot does not begin with a space (str.strip(". ") takes the ASCII space alone, so a no-break space may begin it)"""
    body, last = r"[^./\\:]", f"[^./\\\\:{BLANK}]"
    name = f"(?:\\.(?:{last}|[^./\\\\: ]{body}*{last})|{last}(?:{body}*{last})?)"
    return {"type": "array", "items": {"type": "string", "pattern": f"^{_BLANKS}*{name}{_BLANKS}*{_END}"}}


def _family_rules(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """Each family's rules (the languages section): a mapping of the table's families to what the family file of each
    may hold (family_of(family), the generator's object of a family file, config_schema.family_object); an entry of null
    counts as not written"""
    from .config_keys import FAMILIES
    from .languages import family_label
    return closed({"type": "object",
            "properties": {family: {**family_of(family), "type": ["object", "null"],
                                    "description": f"The rules of the family {family_label(family)}: the keys its "
                                                   "family file may hold, laid over the shared rules"}
                           for family in FAMILIES}})


def _source_name(key: Key, inner: Optional[Dict], family_of=None) -> Dict:
    """The name of a second opinion (config_second_opinion.is_name): its characters and its length, and in no case the
    reserved name"""
    from .config_second_opinion import MAX_NAME, RESERVED_NAME
    return {"type": "string", "pattern": f"^(?!{_any_case((RESERVED_NAME,))}{_END})[A-Za-z0-9._-]{{1,{MAX_NAME}}}{_END}"}


def _fixed(schema: Dict) -> Callable[..., Dict]:
    return lambda key, inner, family_of=None: dict(schema)


# The one table: kind -> the schema of a value of the kind (config_keys.KINDS, every kind once)
KIND_SCHEMAS: Dict[str, Callable[..., Dict]] = {
    "mapping": _mapping,
    "list": _list,
    "style": _style,
    "strings": _fixed(_string_or_list(_STRING)),
    "positive int": _fixed({"type": "integer", "minimum": 1}),  # config_enforcement._is_positive_int
    "soft limit": _fixed({"type": "integer", "minimum": 1}),  # and below its limit (config_keys.SIZE_SOFT_KEYS)
    "optional limit": _fixed({"type": "integer", "minimum": 1}),  # not set: no check (config_keys.SIZE_OPTIONAL_KEYS)
    "level": _fixed({"enum": list(LEVELS)}),
    "level or kinds": _level_or_kinds,
    "bool": _fixed({"type": "boolean"}),
    "score": _fixed({"type": "integer", "minimum": 0, "maximum": 100}),  # config_enforcement._is_score
    "range percent": _fixed({"type": "integer", "minimum": 0, "maximum": 50}),  # checkers.size.is_range_percent
    "test patterns": _test_patterns,
    "names": _fixed({"type": "array", "items": _ITEM}),
    "globs": _fixed({"anyOf": [_GLOB, {"type": "array", "minItems": 1, "items": _GLOB}]}),
    "glob": _fixed(_GLOB),
    "globs with exclusions": _fixed({"anyOf": [_SCOPE_STRING, {"type": "array", "minItems": 1, "items": _SCOPE_ITEM}]}),
    "layer pattern": _fixed({"anyOf": [_GLOB, {"type": "array", "contains": _TEXT}]}),
    "layer names": _fixed({"anyOf": [_STRING, {"type": "array", "items": _ITEM}]}),
    "packages": _packages,
    "text": _fixed(_TEXT),
    "string": _fixed(_STRING),
    "regex": _regex,
    "pattern languages": _pattern_languages,
    "checks": _checks,
    "language names": _language_names,
    "project path": _project_path,
    "baseline path": _baseline_path,
    "import roots": _import_roots,
    "first names": _first_names,
    "any": _fixed({}),
    "check type": lambda key, inner, family_of=None: {"enum": list(key.choices)},
    "threshold": _fixed({"type": "number", "minimum": 0}),  # config_enforcement_keys.threshold_ok
    "extensions": _extensions,
    "family rules": _family_rules,
    # a program and its arguments (config_second_opinion.is_command): 1 to 32 non-empty strings
    "source name": _source_name,
    "argument list": _fixed({"type": "array", "minItems": 1, "maxItems": 32,
                             "items": {"type": "string", "minLength": 1}}),
}

def _own_files_sentence() -> str:
    from .baseline import own_files
    return ("A path inside the project, outside the Git directory (.git), whose name ends in .json, other than "
            f"Headrace's own {', '.join(row.path for row in own_files())}.")


# The rule a kind's values keep, said in the description of every key of the kind (config_schema._description), and
# after it what only the loader refuses of the kind (LOADER_ONLY)
KIND_SENTENCES = {
    "baseline path": _own_files_sentence() + " " + loader_only_words("baseline path"),  # own files as NOT_OWN names them
    "project path": loader_only_words("project path"), "import roots": loader_only_words("import roots"),
    "first names": loader_only_words("first names"),
}

# The kinds whose null the loaders read as not written (a section, a list, a style, the r section's values); a null
# of any other kind is a wrong value
NULL_NOT_WRITTEN = frozenset(("mapping", "list", "style", "strings", "test patterns", "names", "globs", "globs with exclusions",
                              "layer names", "packages", "language names", "any", "extensions", "family rules",
                              "argument list", "import roots", "first names"))
