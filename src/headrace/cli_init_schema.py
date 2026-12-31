"""
CLI init schema - headrace init --schema: the copies of the schemas of the rules files it writes, in .headrace/ beside
them, and the editor's comment naming its copy as the first line of each (the designer's consolidated reply of
2026-11-24, Q7 d)

Opt-in, since the rules file is otherwise written as before: plain init writes no copy and no comment. The copy of a
rules file's schema is the one of the format version this Headrace reads (config_schema.copy_name); init writes no
version key while the rules file has one format.
"""
import os
from typing import Callable, List, Optional, Tuple

# The first line of a rules file written with its schema: the comment the YAML language server of an editor reads, with
# the path of the copy relative to the file
SCHEMA_COMMENT = "# yaml-language-server: $schema={name}\n"


def _document(rel: str) -> Tuple[str, Optional[str]]:
    """(the document of config_schema.DOCUMENTS, the family) of the rules file at rel: the shared file, or a family
    file .headrace/rules.<family>.yaml"""
    from .config_files import family_name
    from .config_schema import DOCUMENTS
    family = family_name(os.path.basename(rel))
    return (DOCUMENTS[1], family) if family is not None else (DOCUMENTS[0], None)


def _copy_path(rel: str) -> str:
    """The path of the copy of the schema of the rules file at rel, in its directory"""
    from .config_schema import copy_name
    return f"{os.path.dirname(rel)}/{copy_name(*_document(rel))}"


def without_copy_of(files: List[Tuple[str, Callable[[], str]]], rel: str) -> List[Tuple[str, Callable[[], str]]]:
    """files without the copy of the schema of the rules file at rel (a copy is written only with its rules file, which
    names it in its first line); files unchanged for any other file"""
    if rel.endswith(".json"):  # enforcement.json, or a copy: no schema copy follows it
        return files
    return [(path, make) for path, make in files if path != _copy_path(rel)]


def with_schemas(files: List[Tuple[str, Callable[[], str]]], schema: bool) -> List[Tuple[str, Callable[[], str]]]:
    """files, the rules files init writes as (path, text maker); with schema, each with the comment as its first line
    and followed by its schema's copy in the same directory; files themselves without"""
    from .config_schema import copy_name, schema_text
    if not schema:
        return files
    written = []
    for rel, make in files:
        document, family = _document(rel)
        name = copy_name(document, family)
        written += [(rel, lambda make=make, name=name: SCHEMA_COMMENT.format(name=name) + make()),
                    (_copy_path(rel), lambda document=document, family=family: schema_text(document, family))]
    return written
