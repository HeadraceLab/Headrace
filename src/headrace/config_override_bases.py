"""
Config override bases - naming.override_bases, the base classes whose subclasses override methods named by the base
(design A9 of 2026-11-13): the normalization of the key, and the key headrace init and generate_rules propose when
the project's Python files import a framework of OVERRIDE_BASES_TABLE (ruling A9.15)
"""

import ast
import os
from typing import Dict, List, Tuple

from .repository_files import FILE_KINDS, as_text_mode, read_repository_file
from .visible import bounded_names


def normalize_override_bases(naming: Dict, warn) -> Dict:
    """naming.override_bases (in place, and returned): a string or a list of strings, normalized as naming.ignore is;
    null counts as not written, non-string items of a list are dropped, and a value of any other type drops the key"""
    if "override_bases" not in naming:
        return naming
    value = naming["override_bases"]
    if value is None:
        del naming["override_bases"]
    elif isinstance(value, list):
        kept = [item for item in value if isinstance(item, str)]
        if len(kept) != len(value):
            warn("non-string items in naming.override_bases ignored")
        naming["override_bases"] = kept
    elif not isinstance(value, str):
        warn("naming.override_bases should be a string or a list of strings, ignored")
        del naming["override_bases"]
    return naming


# The frameworks whose subclasses override methods under names the framework fixes: the top-level module a Python
# file imports, and the pattern of naming.override_bases that init and generate_rules propose for it (ruling A9.15;
# CONFIG.md, section 3)
OVERRIDE_BASES_TABLE = (("PyQt5", "Q[A-Z]*"), ("PyQt6", "Q[A-Z]*"), ("PySide2", "Q[A-Z]*"), ("PySide6", "Q[A-Z]*"),
                        ("qtpy", "Q[A-Z]*"), ("twisted", "twisted.*"))
# The note of generate_rules for each proposed pattern (init writes it as a comment above the key). The pattern and the
# module are rows of OVERRIDE_BASES_TABLE, Headrace's words, so they stand bare; the file is the repository's, through
# the caller's shown (generate_rules' tool answer quotes it: design K12, line Q)
OVERRIDE_BASES_NOTE = ("naming.override_bases lists {pattern} because {path} imports {module}: the methods of a class "
                       "with a base that matches it are not name-checked, since the API of the base fixes their names "
                       "(CONFIG.md, section 3)")


def _table_imports(code: str, rel: str) -> List[str]:
    """The modules of OVERRIDE_BASES_TABLE an absolute import of the file names as its top-level module, in source
    order (a file that names none of them in its text is not parsed)"""
    if not any(module in code for module, _ in OVERRIDE_BASES_TABLE):
        return []
    from .checkers.base import parse_python
    tree, error = parse_python(code, rel)
    if error is not None:
        return []
    table = {module for module, _ in OVERRIDE_BASES_TABLE}
    found = []
    for node in sorted((node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))),
                       key=lambda node: (node.lineno, node.col_offset)):
        names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else (
            [node.module] if node.level == 0 and node.module else [])
        found.extend(name.split(".")[0] for name in names if name.split(".")[0] in table)
    return found


# The table modules each Python file the proposal read imports: absolute path -> (size, mtime_ns, the modules of
# _table_imports), read from disk again only when the file's size or modification time changes (ruling T5 of
# 2026-11-15); cleared when it holds _IMPORTS_LIMIT files, as the other per-file memos (rust_lints._FILE_LINTS)
_IMPORTS: Dict[str, Tuple[int, int, Tuple[str, ...]]] = {}
_IMPORTS_LIMIT = 4096


def _file_table_imports(root, rel: str) -> Tuple[str, ...]:
    """_table_imports of the file rel of the project at root, from _IMPORTS while its stamp is unchanged; () when it
    cannot be read (a file the project does not hold is not read, and said: repository_files)"""
    full = os.path.abspath(os.path.join(os.fspath(root), rel))
    try:
        status = os.stat(full)
    except (OSError, ValueError):
        return ()
    cached = _IMPORTS.get(full)
    if cached is not None and cached[:2] == (status.st_size, status.st_mtime_ns):
        return cached[2]
    try:
        text = as_text_mode(read_repository_file(root, rel, FILE_KINDS["source"]).raise_for_refusal(), "utf-8-sig",
                            "replace")
        modules = tuple(_table_imports(text, rel))
    except (OSError, ValueError):
        return ()
    if len(_IMPORTS) >= _IMPORTS_LIMIT:
        _IMPORTS.clear()
    _IMPORTS[full] = (status.st_size, status.st_mtime_ns, modules)
    return modules


def propose_override_bases(manager, naming: Dict, shown=str) -> List[str]:
    """For init and generate_rules (ruling A9.15): when naming (the rules to generate) does not hold override_bases and
    the project's Python files in scope (in a project of any language) import a module of OVERRIDE_BASES_TABLE, write the table's patterns into it
    (in table order) and return one note per pattern, naming the first file in path order that imports one of its
    modules (through shown); nothing otherwise"""
    from .checkers.base import path_in_scope
    from .languages import PYTHON_SUFFIXES
    from .source_walk import walk_source_files
    # The Python files of every project are scanned and read the key (ruling A9.4), whatever the project's languages
    # (rework R2-2 of 2026-11-13)
    if "override_bases" in naming:
        return []
    scope = manager.get_scope()
    first: Dict[str, Tuple[str, str]] = {}
    for rel in sorted(walk_source_files(manager.project_path, set(PYTHON_SUFFIXES), gitignore=manager.gitignore)):
        if not path_in_scope(scope, rel):
            continue
        for module in _file_table_imports(manager.project_path, rel):
            first.setdefault(dict(OVERRIDE_BASES_TABLE)[module], (module, rel))
    patterns: List[str] = []
    for _, pattern in OVERRIDE_BASES_TABLE:
        if pattern in first and pattern not in patterns:
            patterns.append(pattern)
    if patterns:
        naming["override_bases"] = patterns
    return [OVERRIDE_BASES_NOTE.format(pattern=pattern, module=first[pattern][0], path=bounded_names([first[pattern][1]], shown))
            for pattern in patterns]
