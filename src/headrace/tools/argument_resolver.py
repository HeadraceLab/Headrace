"""The one resolver of tool arguments (stage S3 of the structure plan), and the input schemas derived from the table
(tools.argument_rows).

Every tool's execute_tool takes its arguments through takes_arguments: the server's validation against the tool's
input schema (in a direct call too, A-6d of 2026-11-24: the same sentence, in the tool's failure form), then an
Arguments mapping that resolves each value when the tool reads it: the default of an absent argument (an empty string
or blanks where the row takes a falsy value as absent), a path read one way (a backslash a separator) and confined to
the project when the tool is a data tool (Q6: the one place in the tools that calls the path resolution of utils; a
verdict tool hands its path to its check), a number as an int. An unusable value is answered here, in the tool's
failure form, with the sentence built here (path_sentence, argument_error)."""
import functools
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, NamedTuple, Optional, Tuple

from ..baseline import DEFAULT_BASELINE_FILE, baseline_setting
from ..checkers.path_globs import non_directory_parent
from ..core_result_json import answer, merged
from ..core_result_schema import tools_with_a_result
from ..graph_json import DEFAULT_GRAPH_JSON, untold_refusal
from ..safe_io import path_is_dir
from ..sync import HEADRACE_DIR
from ..unsearchable import CannotTell, stays_within, untold_within
from ..utils import MissingPath, PathOutsideProject, UncoveredPath, covered_project_relpath, error_reason, \
    refused_name, resolve_in_project, to_project_relpath
from .argument_kinds import (
    A_DIRECTORY, DATA, DATA_FILE, EXPORT_BASELINE, EXPORT_CACHE, EXPORT_ENFORCEMENT, EXPORT_EXTERNAL, EXPORT_JSON,
    EXPORT_UNDER, EXPORT_LOCATION, FALSY_ABSENT, INVALID_ARGUMENTS, INVALID_PATH, NAME_OR_PATH, NO_DEFAULT, NONE_ABSENT, NOT_ALLOWED,
    NUL, NUMBER, PATH_KINDS, PROJECT_DIRECTORY, PROJECT_FILE, REFUSED_NAME, RESOLVER, SAFE_WRITE_PATH_REJECTED,
    SAFE_WRITE_REJECTED, SYNC_FAILURE, SYNC_FAILURE_NO_DATA, UNDER_A_FILE, Argument,
)
from .argument_rows import BY_TOOL, TOOL_BY_NAME, TOOLS


# ---------- The tools that check ----------

def checking_tools() -> Tuple[str, ...]:
    """The tools that check, by the property: those a structured row of the result table answers (mcp.<tool>,
    mcp.<tool>.<form>), in the order of the tool table"""
    answered = set(tools_with_a_result())
    return tuple(tool.name for tool in TOOLS if tool.name in answered)


# ---------- The input schemas ----------

def input_schema(tool: str) -> Dict:
    """The input schema of a tool, derived from its rows: an object of the declared properties, no others, and the
    required ones (written as [] too when the Tool row says so). The rows' schemas are read once per tool; each call
    gets dictionaries and lists of its own"""
    if tool not in _PROPERTIES:
        rows = BY_TOOL[tool]
        required = [r.name for r in rows if r.required]
        _PROPERTIES[tool] = ([(r.name, r.schema, tuple(k for k, v in r.schema.items() if isinstance(v, (list, dict))))
                              for r in rows], required if required or TOOL_BY_NAME[tool].lists_required else None)
    properties, required = _PROPERTIES[tool]
    schema = {"type": "object", "additionalProperties": False,
              "properties": {name: _fresh(template, mutable) for name, template, mutable in properties}}
    if required is not None:
        schema["required"] = list(required)
    return schema


# Per tool: (each property's name, schema and keys holding a list or a dictionary; the required names, or None when
# "required" is not written)
_PROPERTIES: Dict[str, Tuple] = {}


def _fresh(template: Dict, mutable: Tuple[str, ...]) -> Dict:
    """A property's schema of its own: a copy, with new lists and dictionaries (enum, items) where it holds them"""
    found = dict(template)
    for key in mutable:
        found[key] = type(found[key])(found[key])
    return found


# ---------- The sentences and the failure forms ----------

def argument_error(problem: str) -> Dict:
    """The argument error, for the server and for a tool that validates itself"""
    return {"error": INVALID_ARGUMENTS.format(problems=problem)}


class NotAFile(ValueError):
    """A data tool's project file that names a directory or lies under a file (Q6 row f): its message is the sentence"""


def path_sentence(error: BaseException) -> str:
    """The sentence of a path that cannot be used: the path error's own message (outside the project, empty, not
    resolvable, names nothing, not covered by the scan, no file, a state that cannot be told: Untold or a reader's
    CannotTell, IT-3), else "invalid path: <reason>" without absolute paths"""
    if isinstance(error, (PathOutsideProject, MissingPath, UncoveredPath, NotAFile, Untold, CannotTell)):
        return str(error)
    return INVALID_PATH.format(reason=error_reason(error))


def failed(message: str, **extra) -> Dict:
    """The sync tools' failure result: carries error, which the MCP server uses to flag the result as an error"""
    result = {"success": False, "error": message, "message": message, "nodes_synced": 0, "edges_synced": 0}
    result.update(extra)
    return result


def refusal(tool: str, sentence: str, shape: Optional[str] = None) -> Dict:
    """A tool error in the failure form of the tool (or the cell's own shape)"""
    form = shape or TOOL_BY_NAME[tool].failure
    if form == SYNC_FAILURE:
        return failed(sentence)
    if form == SYNC_FAILURE_NO_DATA:
        return failed(sentence, has_data=False)
    if form == SAFE_WRITE_REJECTED:
        return answer("mcp.safe_write:invalid", None, own={"success": False, "error": sentence, "action": "rejected"})
    if form == NOT_ALLOWED:
        return {"success": False, "error": sentence}
    if form == SAFE_WRITE_PATH_REJECTED:
        from types import SimpleNamespace
        found = answer("api.safe_write:rejected", None,
                       own={"success": False, "error": sentence, "message": sentence, "action": "rejected"})
        return merged(found, answer("mcp.safe_write", SimpleNamespace(skipped_checks=[])))
    return {"error": sentence}


class Unusable(Exception):
    """An unusable argument value: answer is what the tool returns"""

    def __init__(self, answer: Dict):
        super().__init__(answer.get("error"))
        self.answer = answer


# ---------- Paths ----------

class ProjectFile(NamedTuple):
    """A data file confined: the absolute path and the path relative to the project root"""
    absolute: Path
    relative: str


def relative_path(guard, text: str) -> Tuple[Optional[str], Optional[str]]:
    """(the project-relative POSIX path, None) or (None, the sentence) of a path written with / or \\ as separators,
    as CoreChecker.normalize_path reads it; never raises"""
    try:
        return _confined(guard, _SEPARATED_ROW, text), None
    except (ValueError, OSError) as e:
        return None, path_sentence(e)


def _confined(guard, row: Argument, value: Any):
    """The value of a path row confined to the project (the one place in the tools that resolves a path in the
    project), read one way for every row (Q6 row c: a backslash is a separator), then by its path kind: a project
    directory covered by the scan, a data file as a ProjectFile, a project file (a name or a path read as a path too)
    as its relative path, a data tool's project file named no directory and under no file (row f); or the error the
    resolution raises. A path inside the project whose name the file system refuses raises the file system's OSError
    (AZL-34: confinement first)"""
    text = _separated(value)
    if row.path_kind != DATA_FILE:
        _untold_project_path(guard, text)
    if row.path_kind == PROJECT_DIRECTORY:
        if text != ".":
            _refused(guard, to_project_relpath(guard.project_path, text))
        return _covered(guard, row, text)
    if row.path_kind == DATA_FILE:
        root = Path(guard.project_path).resolve()
        sentence = _untold_export(root, text) if row.rule == EXPORT_LOCATION else _untold_inside(root, text)
        if sentence:  # the state's sentence handed on, never the path: no reader opens what was not confined (M7)
            said, shown = refusal(row.tool, sentence), Path(os.path.relpath(root / text, root)).as_posix()
            raise Unusable({**said, "path": shown} if set(said) == {"error"} else said)  # a graph tool's: its path
        target = resolve_in_project(root, text)
        return ProjectFile(target, _refused(guard, target.relative_to(root).as_posix()))
    rel = _refused(guard, to_project_relpath(guard.project_path, text))
    return _a_file(guard, rel) if row.path_kind == PROJECT_FILE else rel


def _untold_inside(root: Path, text: str) -> Optional[str]:
    """The sentence of a data file whose presence cannot be told (graph_json.untold_refusal: one answer at mode 0, as
    a link that leads nowhere and as a link loop, IT-1), only where the path stays inside the project
    (unsearchable.stays_within); None otherwise, so that a path that leads outside is refused as outside and no
    state of a place outside is told (L7)"""
    return untold_refusal(root, text) if stays_within(root, text) else None


def _untold_export(root: Path, text: str) -> Optional[str]:
    """"export failed: <path> (<the state>)" for an export location inside the project whose directory cannot be told:
    Headrace's own writers do not write through it (the lead's ruling on IT-2; as the API's export refuses it)"""
    from ..unsearchable import refused_write
    reason = refused_write(root / text, root) if stays_within(root, text) else None
    return None if reason is None else f"export failed: {Path(os.path.relpath(root / text, root)).as_posix()} ({reason})"


class Untold(ValueError):
    """A project path whose contents cannot be told (unsearchable.untold_within): its message is the sentence"""


def _untold_project_path(guard, text: str) -> None:
    """Untold("<path> cannot be read: <the state>") for a project path or directory that stays inside the project and
    whose contents cannot be told (IT-2: one answer for the three ways at every tool that takes a path)"""
    root = Path(guard.project_path).resolve()
    reason = None if text in ("", ".") else untold_within(root, text)
    if reason is not None:
        raise Untold(f"{Path(os.path.relpath(os.path.abspath(root / text), root)).as_posix()} cannot be read: {reason}")


def _a_file(guard, rel: str) -> str:
    """rel, unless it names a directory or lies under a file (the core's path_is_dir and non_directory_parent): then
    NotAFile with the sentence of the case"""
    if rel in ("", ".") or path_is_dir(Path(guard.project_path) / rel):
        raise NotAFile(A_DIRECTORY.format(path=rel or "."))
    parent = non_directory_parent(guard.project_path, rel)
    if parent is not None:
        raise NotAFile(UNDER_A_FILE.format(parent=parent))
    return rel


def _separated(value: Any) -> str:
    """A path written with / or \\ as separators, as CoreChecker.normalize_path reads it"""
    return ("" if value is None else str(value)).replace("\\", "/")


def _refused(guard, rel: str) -> str:
    """rel, a project-relative path, unless the file system refuses the name it gives (utils.refused_name): then its
    OSError, which the resolver answers with "invalid path: <reason>" (AZL-34)"""
    error = refused_name(guard.project_path, rel)
    if error is not None:
        raise error
    return rel


def scanned_files(guard) -> set:
    """The project-relative paths of the scanned files"""
    from ..checkers.base import normalize_rel_path
    return {normalize_rel_path(entry.get("path", "")) for entry in guard.project_map.get("files", [])
            if isinstance(entry, dict)}


def _covered(guard, row: Argument, text: str) -> str:
    """A project path: inside the project, existing and covered by the scan; one the scan does not cover is taken when
    the row accepts unread source files and it holds some (ruling S1a)"""
    if text == ".":
        return text
    try:
        return covered_project_relpath(guard.project_path, text, scanned_files(guard))
    except UncoveredPath as e:
        if row.accepts_unread and guard.unread_files(e.relpath):
            return e.relpath
        raise


def export_problem(rel_path: str, baseline: Optional[str] = None) -> Optional[str]:
    """The reason an export location given by an MCP caller is not acceptable, a sentence of the export location rule
    (argument_kinds): it must be a .json file under .headrace/, must not be enforcement.json or a baseline file
    (.headrace/baseline.json, or the file the rules key baseline names), must not be in the cache directory, and must
    not be the place the external graph.json is read from (graph_json.DEFAULT_GRAPH_JSON: Headrace's own export would
    be read back as another program's graph)"""
    parts = rel_path.split("/")
    keys = [part.casefold() for part in parts]
    if rel_path.casefold() in {DEFAULT_BASELINE_FILE, (baseline or DEFAULT_BASELINE_FILE).casefold()}:
        sentence = EXPORT_BASELINE
    elif len(parts) < 2 or keys[0] != HEADRACE_DIR:
        sentence = EXPORT_UNDER
    elif not keys[-1].endswith(".json"):
        sentence = EXPORT_JSON
    elif keys[-1] == "enforcement.json":
        sentence = EXPORT_ENFORCEMENT
    elif keys[1] == "cache":
        sentence = EXPORT_CACHE
    elif rel_path.casefold() == DEFAULT_GRAPH_JSON.as_posix().casefold():
        sentence = EXPORT_EXTERNAL
    else:
        return None
    return sentence.format(path=rel_path)


def _external_target(guard, found) -> Optional[str]:
    """The export location rule's sentence when found (a ProjectFile, resolved) is where the external default resolves
    to: a link planted at .headrace/external-graph.json makes its target the place the external graph.json is read
    from (both sides compared after links are resolved; review note N1); None otherwise"""
    try:
        external = resolve_in_project(Path(guard.project_path).resolve(), DEFAULT_GRAPH_JSON.as_posix())
    except (PathOutsideProject, OSError, ValueError):
        return None
    if str(external).casefold() != str(found.absolute).casefold():
        return None
    return EXPORT_EXTERNAL.format(path=found.relative)


# ---------- The arguments a tool reads ----------

_ABSENT = object()
# The reading of a path as CoreChecker.normalize_path reads it, for relative_path
_SEPARATED_ROW = Argument("", "", NAME_OR_PATH, "")
_CONFINED_KINDS = (PROJECT_FILE, PROJECT_DIRECTORY, DATA_FILE)


def _resolver_confines(row: Argument) -> bool:
    """Whether the resolver confines the row's path: a project file, a project directory or a data file of a data tool
    (Q6 row a); a verdict tool hands its path on to the check that answers it, a language name is never confined"""
    return row.path_kind in _CONFINED_KINDS and TOOL_BY_NAME[row.tool].kind == DATA


def _absent(row: Argument, value: Any) -> bool:
    """Whether a present value is taken as absent: None where the row says so, and any falsy value and a string of
    blanks where it takes falsy values (Q6 row b)"""
    if value is None:
        return row.absent in (NONE_ABSENT, FALSY_ABSENT)
    return row.absent == FALSY_ABSENT and (not value.strip() if isinstance(value, str) else not value)


class Arguments(Mapping):
    """The arguments of one call, each resolved by its row when the tool reads it (in the order the tool reads them,
    as the tools read their arguments before). An absent argument without a default is absent (KeyError); an
    unusable value raises Unusable"""

    def __init__(self, tool: str, guard, raw: Dict[str, Any]):
        self.tool, self.guard, self._raw, self._rows = tool, guard, raw, {r.name: r for r in BY_TOOL[tool]}
        self._resolved: Dict[str, Any] = {}

    def __getitem__(self, name: str) -> Any:
        if name not in self._resolved:
            self._resolved[name] = self._resolve(self._rows[name])
        return self._resolved[name]

    def __iter__(self) -> Iterator[str]:
        return iter(name for name in self._rows if name in self)

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def __contains__(self, name: object) -> bool:
        row = self._rows.get(name)  # type: ignore[arg-type]
        return row is not None and (self._raw[row.name] is not _ABSENT or row.default is not NO_DEFAULT)

    def _resolve(self, row: Argument) -> Any:
        value = self._raw[row.name]
        if value is _ABSENT or _absent(row, value):
            if row.default is NO_DEFAULT:
                raise KeyError(row.name)
            value = row.default
            if value is None or not _resolver_confines(row) or row.kind == NAME_OR_PATH:
                return value
        if row.kind == NAME_OR_PATH:
            return self._text(row, value)
        if _resolver_confines(row):
            return self._path(row, value)
        if row.kind in PATH_KINDS and row.answers[REFUSED_NAME].made_by == RESOLVER:
            return self._unrefused(row, value)  # a path handed on (safe_write's): a name the file system refuses
        if row.kind == NUMBER:
            return int(value)  # within its bounds by the validation (A-6e: refused everywhere outside them)
        return value

    def _text(self, row: Argument, value: Any) -> str:
        """A name or a path: the text; a NUL character is answered by the row's cell"""
        text = str(value or "")
        if "\x00" in text:
            cell = row.answers[NUL]
            raise Unusable(refusal(self.tool, cell.sentence))
        return text

    def _unrefused(self, row: Argument, value: Any) -> Any:
        """value, a path handed on unconfined, unless it lies inside the project and the file system refuses its name:
        then the refusal of the row's cell (a path the resolution refuses is the code's the tool hands it to)"""
        try:
            rel = to_project_relpath(self.guard.project_path, _separated(value))
        except (ValueError, OSError):
            return value
        try:
            _refused(self.guard, rel)
        except OSError as e:
            raise Unusable(refusal(self.tool, path_sentence(e), row.answers[REFUSED_NAME].shape)) from None
        return value

    def _path(self, row: Argument, value: Any) -> Any:
        try:
            found = _confined(self.guard, row, value)
        except (ValueError, OSError) as e:
            raise Unusable(refusal(self.tool, path_sentence(e))) from None
        if row.rule == EXPORT_LOCATION:
            problem = export_problem(found.relative, baseline_setting(self.guard.config.get("baseline"))[0]) \
                or _external_target(self.guard, found)
            if problem:
                raise Unusable(refusal(self.tool, problem))
        return found

    def given(self, name: str) -> bool:
        """Whether a value was given for name: an absent one, or one its row takes as absent, takes the default"""
        value = self._raw[name]
        return value is not _ABSENT and not _absent(self._rows[name], value)

    def path_as(self, name: str, text: str) -> Any:
        """text resolved as a value given for the path row name: a default the tool chooses by the project (the
        external graph.json, graph_json.default_graph_json), confined and answered as the row's values are"""
        return self._path(self._rows[name], text)

    def separated(self, name: str) -> str:
        """The value of a path the tool hands to its check, a backslash read as a separator (Q6 row c, check_file)"""
        return _separated(self[name])

    def confined(self, name: str, text: str) -> str:
        """text, a value of the name-or-path row name that the tool reads as a path, confined to the project"""
        rel, sentence = relative_path(self.guard, text)
        if sentence is not None:
            raise Unusable(refusal(self.tool, sentence))
        return rel


def resolve(tool: str, guard, args: Dict) -> Arguments:
    """The arguments of a call of tool: the server's validation against its input schema, with the server's sentence
    in the tool's failure form (A-6d; through the server they are valid by then), then the Arguments that resolve each
    value as the tool reads it. Arguments that are no dict are refused, as the server refuses them, where the Tool row
    says so (a mapping that is no dict included); elsewhere a mapping is validated by its content, and the tools raise
    what their first read of anything else raises, as before"""
    from .base import validate_arguments
    if TOOL_BY_NAME[tool].refuses_no_mapping and not isinstance(args, dict):
        problem = validate_arguments(input_schema(tool), args, tool)
    elif isinstance(args, Mapping):
        # validated as a dictionary of its own (the reads of the validation are not the tool's)
        problem = validate_arguments(input_schema(tool), dict(args), tool)
    else:
        problem = None
    if problem:
        raise Unusable(refusal(tool, INVALID_ARGUMENTS.format(problems=problem)))
    return Arguments(tool, guard, {r.name: _read(args, r) for r in BY_TOOL[tool]})


def _read(args: Any, row: Argument) -> Any:
    """The value given for a row, as the tools read it: a required argument without a default by subscription (so a
    call whose arguments are no mapping raises the TypeError it raised before), the others with get"""
    if row.required and row.default is NO_DEFAULT:
        try:
            return args[row.name]
        except KeyError:
            return _ABSENT
    return args.get(row.name, _ABSENT)


def takes_arguments(execute: Callable) -> Callable:
    """The decorator of a tool's execute_tool(self, guard, args): the tool gets the resolved Arguments; an unusable
    value is answered with its refusal"""
    @functools.wraps(execute)
    def execute_tool(self, guard, args: Dict) -> Any:
        try:
            return execute(self, guard, resolve(self.get_tool_name(), guard, args))
        except Unusable as unusable:
            return unusable.answer
    return execute_tool
