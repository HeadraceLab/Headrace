"""The file a Python absolute import loads where the rules file states roots and installed names, written from the words of the
work order of row C07-5, step 2, and of CONFIG.md ("Where Python starts, and which names are installed"), and not from the
code. It imports nothing of Headrace; main's own answer is the second program of step 1 (_python_lookup_of_main).

A statement is (roots, names): a root is a directory of the project ("" for its top), or a part {"files": directory,
"roots": [directory]}."""
import sys
from pathlib import PurePosixPath as Path
from typing import List, NamedTuple, Optional

from _python_lookup_of_main import file_of_import

# The designer's answer P1 (a) of 2026-12-29: main's own answer is kept for a file under no stated root. This one clause holds
# it, here and in `stops`
KEPT_UNDER_NO_ROOT = True


class Answer(NamedTuple):
    file: Optional[str]
    paths: List[str]  # where the module would lie, asked where there is no file


def _module_file(files, directory: Path, parts) -> Optional[str]:
    place = directory.joinpath(*parts)
    package, module = place / "__init__.py", place.parent / f"{place.name}.py"
    return next((str(path) for path in (package, module) if str(path) in files), None)


def _is_above(directory: Path, path: Path) -> bool:
    return directory == Path(".") or directory in path.parents


def _innermost(roots, importer: Path):
    parts = [part for part in roots if isinstance(part, dict) and _is_above(Path(part["files"]), importer)]
    if parts:
        return [Path(root) for root in max(parts, key=lambda part: len(Path(part["files"]).parts))["roots"]]
    return [Path(root) for root in roots if not isinstance(root, dict)]


def _main_s(files, importer: str, module: str, standard_library) -> Answer:
    """main's own answer, and main's unwritten paths: below the top and below src/, in each where the first name stands"""
    name = module.split(".")[0]
    if name in standard_library:
        return Answer(None, [])
    paths = []
    for start in ("", "src/"):
        stands = {path[len(start):].split("/")[0] if "/" in path[len(start):] else Path(path).stem
                  for path in files if path.startswith(start)}
        if name in stands or not files:
            paths += [f"{start}{module.replace('.', '/')}{end}" for end in (".py", "/__init__.py")]
    legal = all(part.isidentifier() for part in module.split("."))
    return Answer(file_of_import(files, importer, module, standard_library) if legal else None, paths)


def answer(files, importer: str, module: str, roots=(), names=(), standard_library=sys.stdlib_module_names) -> Answer:
    main, parts = _main_s(files, importer, module, standard_library), module.split(".")
    if not files or parts[0] in standard_library or not all(part.isidentifier() for part in parts):  # S0
        return main
    spoken = _innermost(roots, Path(importer))
    own = [root for root in spoken if _is_above(root, Path(importer))]
    regular = [root for root in own if _module_file(files, root, parts[:1])]
    anywhere = {Path(path).parent.name if Path(path).name == "__init__.py" else Path(path).stem for path in files}
    if parts[0] in names and not (regular if own or not KEPT_UNDER_NO_ROOT else parts[0] in anywhere):  # S1 and K1
        return Answer(None, [])
    if not own:  # S2
        return main
    for group in (own, [] if regular else [root for root in spoken if root not in own]):  # S3, S4
        for root in group:
            found = _module_file(files, root, parts)
            if found:
                return Answer(found, [])
    directories = {above for path in files for above in Path(path).parents}
    holding = [root for root in own if root.joinpath(parts[0]) in directories
               or root in regular]
    if holding:  # S5
        return Answer(None, [str(place) for root in holding for place in (
            root.joinpath(*parts[:-1], f"{parts[-1]}.py"), root.joinpath(*parts, "__init__.py"))])
    return main  # S6, until step 6
