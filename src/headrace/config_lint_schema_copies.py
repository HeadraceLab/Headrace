"""
Config lint schema copies - rules check's info on a copy of a schema in the project's .headrace/ (headrace init --schema
writes them) that differs from the schema of the running Headrace (the designer's consolidated reply of 2026-11-24, Q7 d)

The copies looked for are those of the rules file and of each family file for the format version this Headrace reads,
by their names (config_schema.copy_name); a copy that is absent, or no regular file, is not named, and the exit code
does not change. A copy is read as UTF-8, or by its byte order mark (UTF-16, as Windows PowerShell 5.1 writes it),
its line ends aside.
"""

import codecs
import os

from .config_keys import FAMILIES
from .config_schema import DOCUMENTS, copy_name, schema_text
from .repository_files import read_rules_file


def _same_copy(path: str, document: str, family, files=None) -> bool:
    """Whether the file at path holds the schema of this Headrace (line ends aside); not when it cannot be read (files:
    the rules files of the configuration of rules check, which the one reader asks)"""
    try:
        data = read_rules_file(path, files)
        text = data.decode("utf-16" if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else "utf-8-sig")
    except (OSError, ValueError):
        return False
    return text.replace("\r\n", "\n") == schema_text(document, family)


def lint_schema_copies(root, add, files=None) -> None:
    """rules check's info for each copy in root's .headrace/ that differs from the schema of this Headrace (the module
    docstring)"""
    for document, family in [(DOCUMENTS[0], None)] + [(DOCUMENTS[1], family) for family in FAMILIES]:
        name = copy_name(document, family)
        path = os.path.join(root, ".headrace", name)
        if os.path.isfile(path) and not _same_copy(path, document, family, files):
            option = f" --family {family}" if family else ""
            add("info", f".headrace/{name} differs from the schema of this Headrace; headrace rules schema{option} > "
                        f".headrace/{name} writes it again")
