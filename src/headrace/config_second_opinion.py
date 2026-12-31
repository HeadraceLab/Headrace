"""The section second_opinion of the shared rules file (the designer's answer 40 of 2026-11-27; the design of
2026-11-28, section 1.2): how it is read.

A second opinion is a check the project configures: after the built-in checks of a file, Headrace starts the program
the rules name, once for that file, and takes the findings it prints into the file's result (core_second_opinion).
The section names the program and nothing of the host: whether a program may run at all is the host's to say, outside
every file Headrace reads as rules (core_second_opinion_host).

The value as the rules hold it once read (normalize_second_opinion), present only when the rules name an opinion:

    {"command": [..] or None, "required": bool, "name": str, "files": [..] (when written), "protect": [..] (when
     written), "protect_wrong": True (protect written and wrong), "unusable": True (when command is written and is
     no argument list, or required stands without a command)}

- command: a list of 1 to MAX_ARGUMENTS non-empty strings, the program and its arguments, never a shell line; nothing
  is substituted and nothing appended. A wrong value is reported and the opinion is then named and unusable, so that
  required still blocks.
- required: a blocking switch (the table's column): a wrong value is read as true and reported, as
  enforcement.enabled is. A mistake in a gate setting never loosens the gate.
- name: the origin the opinion's findings carry (source), 1 to MAX_NAME characters of letters, digits, ".", "_" and
  "-", and not "headrace"; not written, the file name of the command's first element (default_name).
- files: globs with ! exclusions, as scope has, and a wrong item is what one of scope is: it refuses the rules file, but
  for an exclusion with a note, which is dropped with a warning (config_scope._refused_item; the designer's letter 7 (a)
  of 2026-12-22 and his Ruled 4 of 2026-12-23), in a section that names no opinion too.
- protect: globs, with ! exclusions as files has, of what safe_write refuses beside what the argument list names
  (the designer's answer Q5 of 2026-11-30); read as scope is; a wrong value closes every file (protect_wrong, the
  lead's invariant 2), and a wrong item is what one of files is; an exclusion with a note refuses too where it alone
  closed the project, since protect would then close no file. In a section that names no opinion protect has no effect
  (rules check says so).

A section that names neither a command nor required true is no second opinion: the rules then hold no value.
"""
import re
import shlex
import unicodedata
from typing import Any, Dict, List, Optional

from .config_scope import normalize_scope

SECTION = "second_opinion"
MAX_ARGUMENTS = 32
MAX_NAME = 40
# The name of an opinion whose command gives none (it is unusable, or its first element's file name is no name)
FALLBACK_NAME = "second_opinion"
RESERVED_NAME = "headrace"
_NAME = re.compile(r"[A-Za-z0-9._-]{1,%d}" % MAX_NAME)

BAD_COMMAND = (f"second_opinion.command should be a list of 1 to {MAX_ARGUMENTS} non-empty strings, the program and "
               "its arguments (write it as a list, such as [\"tools/second-opinion\", \"--strict\"]: a command is "
               "never read as a shell line); the second opinion cannot be asked")
BAD_REQUIRED = ("second_opinion.required should be true or false, treated as true (a file whose second opinion was "
                "not given does not pass)")
PROTECT_ALONE = ("second_opinion.protect is set and no command is named, so it closes nothing: a section with no "
                 "command and without required: true names no second opinion")
# The end of the loader's line on a wrong protect beside an opinion (the lead's ruling after 1559e2ae, invariant 2)
PROTECT_REFUSED = ", and safe_write refuses every write in the project until a person repairs it"
BAD_NAME = (f"second_opinion.name should be 1 to {MAX_NAME} letters, digits, '.', '_' or '-' and not "
            f"'{RESERVED_NAME}', using '{{name}}'")


def is_name(value: Any) -> bool:
    """Whether value can be the name of an opinion"""
    return isinstance(value, str) and _NAME.fullmatch(value) is not None and value.lower() != RESERVED_NAME


def is_command(value: Any) -> bool:
    """Whether value is an argument list: 1 to MAX_ARGUMENTS non-empty strings"""
    return (isinstance(value, list) and 1 <= len(value) <= MAX_ARGUMENTS
            and all(isinstance(item, str) and item for item in value))


def default_name(command: Optional[List[str]]) -> str:
    """The file name of the command's first element when it can be a name, else FALLBACK_NAME (reading R3)"""
    name = re.split(r"[/\\]", command[0])[-1] if command else ""
    return name if is_name(name) else FALLBACK_NAME


def shown_command(command: List[str]) -> str:
    """An argument list as a person reads it: its items separated by blanks, an item that holds a blank or a
    character a shell would read quoted, so that each argument is seen as one; raw, as JSON holds it: an output for a
    person shows it by opinion_text (the lead's ruling on the third look, T-4: escaped once)"""
    return shlex.join(command)


# What a second opinion or its rules put before a person is shown as text (the lead's ruling on the second look,
# 2026-11-30): every character of these categories as an escape, and a backslash doubled, so that no text reads like
# an escaped character; combining marks, variation selectors and the letters of any script stay as they are
_ESCAPED = frozenset(("Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp"))
_NAMED = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def opinion_text(text: str) -> str:
    """text with each character of _ESCAPED as its escape (\\xNN, \\uNNNN, \\UNNNNNNNN) and each backslash doubled"""
    shown = []
    for char in str(text):
        code = ord(char)
        if char == "\\":
            shown.append("\\\\")
        elif unicodedata.category(char) in _ESCAPED:
            shown.append(_NAMED.get(char) or (f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}"
                                              if code <= 0xFFFF else f"\\U{code:08x}"))
        else:
            shown.append(char)
    return "".join(shown)


def for_person(head: str, violation, attribute: str, show, tail: str = "") -> str:
    """head, the violation's text (its attribute) and tail as show (visible, a Markdown cell, an HTML escape) writes
    them for a person; a second opinion's text by opinion_text, apart from the rest"""
    text = getattr(violation, attribute, "") or ""
    if getattr(violation, "type", None) != SECTION:
        return show(head + text + tail)
    return show(head) + show(opinion_text(text)) + (show(tail) if tail else "")


def normalize_second_opinion(section: Dict, warn, project_path=".") -> Optional[Dict]:
    """The section as the rules hold it (the module's docstring); None for a section that names no opinion. Every key
    written is judged, also in a section that names none; a null counts as not written for command and files (the
    lists) and is a wrong value for required and name, as the nulls of the other sections are read. project_path: the
    project the globs of protect are judged in"""
    command = section.get("command")
    written = command is not None
    if written and not is_command(command):
        warn(BAD_COMMAND)
    usable = command if written and is_command(command) else None
    required = section.get("required", False)
    if not isinstance(required, bool):
        warn(BAD_REQUIRED)
        required = True
    name = default_name(usable)
    if "name" in section:
        if is_name(section["name"]):
            name = section["name"]
        else:
            warn(BAD_NAME.format(name=name))
    files = protect = None
    if section.get("files") is not None:
        files = normalize_scope(section["files"], warn, "second_opinion.files", leaves_out=written or required)
    wrong_protect = False
    if section.get("protect") == []:
        protect = []  # valid: what an absent protect means (the designer's reply 12)
    elif section.get("protect") is not None:
        # a wrong protect beside an opinion closes every file, and its line says so (invariant 2)
        # (the words of an item's refusal are handed as they are: config_keys.wrong's data stays with them)
        said = warn if not (written or required) else (
            lambda message: warn(message + PROTECT_REFUSED if message.endswith(", ignored") else message))
        from .core_second_opinion_closed import closed_by_exclusion_alone
        protect = normalize_scope(
            section["protect"], said, "second_opinion.protect", leaves_out=written or required,
            more_than_widens=(lambda kept, lost: closed_by_exclusion_alone(kept, lost, project_path))
            if written or required else None)  # beside no opinion protect closes nothing, written right or not
        wrong_protect = protect is None  # it closes everything until a person repairs it (the lead's invariant 2)
    if not written and not required:
        return None  # protect alone protects nothing: rules check says so (config_lint_second_opinion)
    result: Dict[str, Any] = {"command": list(usable) if usable else None, "required": required, "name": name}
    if files is not None:
        result["files"] = files
    if protect is not None:
        result["protect"] = protect
    if wrong_protect:
        result["protect_wrong"] = True
    if usable is None:
        result["unusable"] = True
    return result


def normalize_section(config: Dict, warn, default_section, project_path=".") -> None:
    """config's second_opinion replaced by its normalized value, or dropped when it names no opinion (part of
    ConfigManager._normalize)"""
    if SECTION not in config:
        return
    section = config.pop(SECTION)
    if not isinstance(section, dict):
        default_section(SECTION, "mapping")
        return
    normalized = normalize_second_opinion(section, warn, project_path)
    if normalized is not None:
        config[SECTION] = normalized
