"""
R structure - the R-specific checks of design section 9, read from the normalized r section of the rules
(config_r.r_settings; without a section nothing is checked and nothing is noted)

Per R file (RStructureChecker.check, run by the core checker): (a) the top-level statements outside function
definitions (r.top_level), the _targets.R rule (r.targets_file) and the numbered file names (r.numbered_files); (b)
implicit globals (r.implicit_globals, see checkers/r_globals); (c) side effects by directory (r.side_effects,
r.file_targets, r.read_only). Per project: the artifacts outside the allowed directories (artifact_findings, and
artifact_violation at write time) and the requirements of r.require and r.entry_points (project_findings).
Literal paths are read relative to the project root, as RStudio projects and here() do.
"""
import posixpath
import re
from typing import Dict, List, Optional, Tuple

from ..masking_r import is_r_document
from ..project_paths import absolute_as_written, drive_on_this_host, join_written
from .base import Violation, glob_match, is_test_path, ruled

# (a) The statement kinds that are definitions in every R file, and those that are definitions in a package's R/
# too (code evaluated at build time, M3)
DEFINITION_KINDS = frozenset({"function", "literal_constant", "definition_call", "roxygen_null"})
PACKAGE_DEFINITION_KINDS = DEFINITION_KINDS | {"alias", "assignment", "registration", "reexport"}
# The _targets.R rule (r.targets_file) is checkers/r_targets
TARGETS_FILE = "_targets.R"
NUMBERED_MESSAGE = ("file name '{name}' carries an execution-order prefix; let an entry point or a pipeline order the "
                    "steps")


# (c) The parameter that holds the written path of each write call (by name, or by position from 0); a call not
# listed takes its first positional argument. cat() writes a file only with file =, writeLines() only with a con,
# neither when it names the console ("", stdout(), stderr())
WRITE_PATHS = {"write.csv": ("file", 1), "write.table": ("file", 1), "write_csv": ("file", 1),
               "write_tsv": ("file", 1), "write_rds": ("file", 1), "saveRDS": ("file", 1), "fwrite": ("file", 1),
               "write_feather": ("sink", 1), "write_parquet": ("sink", 1), "save": ("file", None),
               "save.image": ("file", 0), "ggsave": ("filename", 0), "pdf": ("file", 0), "png": ("filename", 0),
               "jpeg": ("filename", 0), "svg": ("filename", 0), "writeLines": ("con", 1), "cat": ("file", None),
               "sink": ("file", 0), "file.rename": ("to", 1)}
PATH_NAMES = ("file", "path", "filename", "con", "sink", "to")
SESSION_CALLS = frozenset({"setwd", "options", "Sys.setenv", "set.seed"})
_STRING = r"\s*(?:\"((?:[^\"\\\n]|\\.)*)\"|'((?:[^'\\\n]|\\.)*)')\s*"
# The console as cat()'s file or writeLines()'s con: "" or the standard output and error connections
_CONSOLE = re.compile(r"\s*(?:\"\"|''|(?:base::)?std(?:out|err)\s*\(\s*\))\s*")
_WRAPPED = re.compile(r"(?:invisible|return)\s*\((.*)\)", re.S)
_JOIN = re.compile(r"\s*(?:(?:here::)?here|(?:base::)?file\.path|(?:base::)?paste0)\s*\((.*)\)\s*", re.S)


def literal_path(text: Optional[str]) -> Optional[str]:
    """The value of a path argument: a string literal, or here(), file.path() or paste0() of string literals; None
    for anything else"""
    if text is None:
        return None
    found = re.fullmatch(_STRING, text)
    if found:
        return found.group(1) if found.group(1) is not None else found.group(2)
    joined = _JOIN.fullmatch(text)
    if joined is None:
        return None
    parts = [literal_path(part) for part in joined.group(1).split(",")] if joined.group(1).strip() else []
    if not parts or any(part is None for part in parts):
        return None
    separator = "" if text.strip().startswith(("paste0", "base::paste0")) else "/"
    return separator.join(parts)


# (d) The artifacts r.artifacts places by default: these suffixes (any case) and these file names
ARTIFACT_SUFFIXES = (".rds", ".rdata", ".rda", ".csv", ".tsv", ".html", ".pdf", ".png", ".feather", ".parquet", ".qs")
ARTIFACT_NAMES = (".Rhistory",)
ARTIFACT_MESSAGE = "artifact '{path}' lies outside the allowed directories ({allowed})"


# A replacement assignment at statement start (.globals$options <- list(), registry[["a"]] <- f): in a package's R/
# an assignment like any other (the recognizer reads it as a use of the object)
_REPLACEMENT = re.compile(r"\s*[A-Za-z.][\w.]*(?:\s*[$@]\s*[\w.]+|\[\[[^\]\n]*\]\])+\s*(?:<<?-|=(?!=))")
_DOCUMENTED_OBJECT = re.compile(r"\s*(?:[A-Za-z.][\w.]*|`[^`]+`|\"[^\"]*\"|'[^']*')\s*")


def _documented_object(lines: List[str], line: int) -> bool:
    """Whether a statement line is a bare name or string literal right after a roxygen block (#' lines, plain #
    comment lines between them allowed, as usethis's ## namespace lines): what roxygen documents or re-exports
    (glimpse after @export, "band_members", "_PACKAGE", NULL)"""
    if not 1 < line <= len(lines) or not _DOCUMENTED_OBJECT.fullmatch(lines[line - 1]):
        return False
    before = line - 2
    while before >= 0 and lines[before].lstrip().startswith("#") and not lines[before].lstrip().startswith("#'"):
        before -= 1
    return before >= 0 and lines[before].lstrip().startswith("#'")


def _last_segment(name: str) -> str:
    """A called name without its pkg:: qualifier"""
    return name.rsplit("::", 1)[-1].rsplit(":::", 1)[-1]


def _matches(globs, rel: str) -> bool:
    return any(isinstance(pattern, str) and glob_match(pattern, rel) for pattern in globs or ())


class RStructureChecker:
    """The per-file R checks of design section 9 (see the module docstring); settings is the normalized r section"""

    def __init__(self, settings: Optional[Dict], project_root=None):
        self.settings = settings
        self.project_root = project_root
        # (the files list of the scan results, its length, the RPackageIndex over them), and the same for the
        # index of check (b)
        self._packages = None
        self._globals = None

    def _index(self, project_map: Optional[Dict], rel: str):
        """The RPackageIndex of the scan results (built once per files list), or of the manifests on disk above
        the checked file"""
        from ..r_packages import RPackageIndex, project_r_packages, r_package_model
        files = (project_map or {}).get("files") or []
        if files:
            cached = self._packages
            if cached is None or cached[0] is not files or cached[1] != len(files):
                index = RPackageIndex(project_r_packages(project_map, self.project_root), files)
                cached = self._packages = (files, len(files), index)
            return cached[2]
        model = r_package_model(self.project_root, [rel]) if self.project_root is not None else None
        return RPackageIndex(model, ())

    def check(self, rel: str, code: str, project_map: Optional[Dict] = None,
              notes: Optional[List[str]] = None, generated: bool = False) -> List[Violation]:
        """The findings of an R file under the r section, ordered by line; the notes of a check that stopped short
        are appended to notes. A generated file gets the entry-point rule only"""
        if self.settings is None:
            return []
        from ..r_symbols import r_symbols
        symbols = r_symbols(code, rel)
        if generated:
            return self._entry_point(rel, symbols)
        index = self._index(project_map, rel)
        package_code = index.is_package_code(rel)
        found: List[Violation] = []
        found += self._top_level(rel, symbols, package_code, code)
        found += self._targets_file(rel, symbols)
        found += self._numbered(rel)
        found += self._side_effects(rel, code, symbols)
        found += self._entry_point(rel, symbols)
        if self.settings["implicit_globals"].get("enabled") and not package_code and not is_test_path(rel) \
                and (project_map or {}).get("files"):
            found += self._implicit_globals(rel, code, project_map, index, notes)
        return sorted(found, key=lambda violation: violation.line)

    def _implicit_globals(self, rel: str, code: str, project_map: Dict, index, notes) -> List[Violation]:
        """(b) The implicit globals of a script (checkers/r_globals), over an index built once per files list"""
        from .r_globals import RGlobals, RGlobalsIndex
        files = project_map.get("files")
        cached = self._globals
        if cached is None or cached[0] is not files or cached[1] != len(files):
            cached = self._globals = (files, len(files), RGlobalsIndex(project_map, index, self._entry_files(files)))
        return RGlobals(self.settings["implicit_globals"], cached[2]).check(rel, code, index.subproject_of(rel),
                                                                             notes)

    def _entry_files(self, files) -> List[str]:
        """The entry files of check (b): the files r.entry_points names (project_paths.join_written; a backslash a
        separator), then with r.targets_file the scanned files named _targets.R"""
        named = (join_written("", str(path).replace("\\", "/")) for path in self.settings.get("entry_points") or ())
        found = [path for path in named if path]
        if self.settings.get("targets_file"):
            found += sorted(str(entry.get("path", "")) for entry in files if isinstance(entry, dict)
                            and posixpath.basename(str(entry.get("path", ""))) == TARGETS_FILE)
        return found

    def _entry_point(self, rel: str, symbols) -> List[Violation]:
        """r.entry_points: each source(), sys.source(), tar_source() or directory loader of an R script that is no
        entry point and no test file (an R Markdown or Quarto document, which an entry point renders, may source its
        helpers), at its line; it needs the file's own calls only (decisions Addendum 17). An entry is compared as it is
        written; an absolute one names no file of the project (project_paths.absolute_as_written)"""
        entries = [str(item) for item in self.settings.get("entry_points") or ()]
        if not entries or is_test_path(rel) or is_r_document(rel) or rel in entries and not absolute_as_written(rel):
            return []
        shown = entries[0] if len(entries) == 1 else ", ".join(entries[:-1]) + " and " + entries[-1]
        return [_project_finding(rel, SOURCE_MESSAGE.format(entries=shown), "r.entry_points",
                                 "define functions in this file and call them from the entry point", source.line)
                for source in symbols.sources]

    def _top_level(self, rel: str, symbols, package_code: bool, code: str) -> List[Violation]:
        """(a) The share of the top-level statements outside function definitions, against the first r.top_level
        entry whose paths match; documents and files below the entry's min_statements are not measured. A bare name
        or string right after a roxygen block (a re-export, a documented dataset, "_PACKAGE") is a definition, and in
        a package's R/ so is a replacement assignment (x$a <- value)"""
        if symbols.document:
            return []
        entry = next((item for item in self.settings["top_level"] if _matches(item.get("paths"), rel)), None)
        if entry is None or len(symbols.top_level) < entry.get("min_statements", 1) or not symbols.top_level:
            return []
        definitions = PACKAGE_DEFINITION_KINDS if package_code else DEFINITION_KINDS
        lines = code.split("\n")
        outside = [line for line, kind in symbols.top_level
                   if kind not in definitions and not (kind == "other" and (_documented_object(lines, line) or (
                       package_code and _REPLACEMENT.match(lines[line - 1] if line <= len(lines) else ""))))]
        total, limit = len(symbols.top_level), entry.get("max_ratio", 0.0)
        if not outside or len(outside) / total <= limit:
            return []
        message = (f"{rel} has {len(outside)} of {total} top-level statements outside function definitions "
                   f"({round(100 * len(outside) / total)} %, limit {round(100 * limit)} %)")
        return [ruled(Violation(type="script_structure", severity="warning", line=outside[0], file=rel, message=message,
                                suggestion="move the statements into functions and call them from an entry point"),
                      "r.top_level")]

    def _targets_file(self, rel: str, symbols) -> List[Violation]:
        """r.targets_file: the statements _targets.R may not hold (checkers/r_targets)"""
        if not self.settings["targets_file"] or posixpath.basename(rel) != TARGETS_FILE:
            return []
        from .r_targets import targets_file_findings
        return targets_file_findings(rel, symbols)

    def _numbered(self, rel: str) -> List[Violation]:
        """r.numbered_files: a file name with a numbered execution-order prefix in a listed directory"""
        from .naming_r import R_NUMBERED_PREFIX
        name = posixpath.basename(rel)
        stem = name[1:] if name.startswith("_") else name
        if not R_NUMBERED_PREFIX.match(stem) or not _matches(self.settings["numbered_files"], rel):
            return []
        return [ruled(Violation(type="naming", severity="info", file=rel, message=NUMBERED_MESSAGE.format(name=name),
                                suggestion="name the file after what it does, and call it from run.R or a target"),
                      "r.numbered_files")]

    # ---------- (c) side effects ----------

    def _side_effects(self, rel: str, code: str, symbols) -> List[Violation]:
        """(c) The side-effect calls of the first r.side_effects entry whose paths match (in code that runs when the
        file runs for scope top_level, anywhere for scope anywhere; the entry's calls, else the default list of its
        scope), and the writes into an r.read_only directory from any file (errors)"""
        from ..r_names import SIDE_EFFECT_CALLS
        entry = next((item for item in self.settings["side_effects"] if _matches(item.get("paths"), rel)), None)
        read_only = self.settings["read_only"]
        if entry is None and not read_only:
            return []
        scope = (entry or {}).get("scope") or "anywhere"
        calls = frozenset((entry or {}).get("calls") or SIDE_EFFECT_CALLS.get(scope, ()))
        arguments = _Arguments(code, rel)
        found = []
        for call in symbols.calls:
            name = _last_segment(call.name)
            if "$" in name or "@" in name:
                continue
            path = arguments.path(name, call.args_span)
            if (name in ("cat", "writeLines")) and (path is None or _CONSOLE.fullmatch(path)):
                continue
            if name == "sink" and path in (None, "NULL"):  # sink(), sink(NULL): the last diversion ends
                continue
            target = literal_path(path)
            folder = next((_folder(pattern) for pattern in read_only
                           if target is not None and glob_match(pattern, posixpath.normpath(target))), None)
            if folder is not None and name in SIDE_EFFECT_CALLS["top_level"] | calls and name not in SESSION_CALLS:
                found.append(ruled(Violation(type="side_effect", severity="error", line=call.line, file=rel,
                                             message=f"{name}() writes into {folder}, which this project keeps "
                                                     "read-only",
                                             suggestion=f"write outputs elsewhere (output/), and keep {folder} as it "
                                                        "was delivered"), "r.read_only"))
                continue
            if entry is None or name not in calls or (scope == "top_level" and not call.top_level):
                continue
            if self.settings["file_targets"] and call.enclosing_function and \
                    _returns_path(symbols, call.enclosing_function, path, arguments):
                continue
            what = "changes the session" if name in SESSION_CALLS else "writes a file"
            folder = _folder(next(iter(entry.get("paths") or ()), "")) or "these directories"
            found.append(ruled(Violation(type="side_effect", severity="warning", line=call.line, file=rel,
                                         message=f"{name}() {what} from {rel}; keep functions under {folder} free of "
                                                 "side effects and do I/O in the entry point or in a target",
                                         suggestion="return the data, and write it from the entry point or a target"),
                               "r.side_effects"))
        return found


def _folder(pattern: str) -> str:
    """The directory a glob names before its first wildcard (data/** gives data/)"""
    parts = []
    for part in str(pattern).split("/"):
        if any(char in part for char in "*?["):
            break
        parts.append(part)
    return "/".join(parts) + "/" if parts else ""


class _Arguments:
    """The argument texts of R calls, split at each call's own commas on the masked source"""

    def __init__(self, code: str, rel: str):
        from ..masking_r import mask_r_path
        from .dangerous_calls.common import _go_bracket_spans
        self.code = code
        self.masked = mask_r_path(code, rel)
        self.spans = _go_bracket_spans(self.masked)

    def split(self, args_span: Tuple[int, int]) -> Optional[List[Tuple[Optional[str], str]]]:
        """(name or None, original text) of each argument"""
        opening = args_span[0] - 1
        if opening not in self.spans:
            return None
        closing, commas = self.spans[opening]
        bounds = [opening] + commas + [closing]
        found = []
        for start, end in zip(bounds, bounds[1:]):
            masked = self.masked[start + 1:end]
            named = re.match(r"\s*([A-Za-z.][\w.]*)\s*=(?!=)", masked)
            text = self.code[start + 1:end]
            found.append((named.group(1), text[named.end():]) if named else (None, text))
        return [item for item in found if item[1].strip()]

    def path(self, name: str, args_span: Tuple[int, int]) -> Optional[str]:
        """The text of a write call's path argument (WRITE_PATHS: its own parameter by name, else one of PATH_NAMES
        by name, as readr's path =, else its position), None when absent"""
        arguments = self.split(args_span) or []
        parameter, position = WRITE_PATHS.get(name, (None, 0))
        for given, text in arguments:
            if given is not None and given == parameter:
                return text.strip()
        for given, text in arguments:
            if given in PATH_NAMES:
                return text.strip()
        positional = [text for given, text in arguments if given is None]
        if position is None or position >= len(positional):
            return None
        return positional[position].strip()


def _returned(text: str) -> str:
    """An expression without the invisible() and return() around it"""
    text = text.strip()
    for _ in range(4):
        found = _WRAPPED.fullmatch(text)
        if found is None:
            break
        text = found.group(1).strip()
    return text


def _returns_path(symbols, function: str, path: Optional[str], arguments: "_Arguments") -> bool:
    """Whether a function's last expression, or every return() in it, is the written path (the same name or the
    same literal; invisible() around it and a body joined with ; read through): the targets file-target idiom (a
    heuristic, design 9c)"""
    if path is None:
        return False
    record = next((item for item in symbols.functions if item.name == function), None)
    if record is None:
        return False
    lines = arguments.masked.split("\n")[record.line - 1:record.end_line]
    original = arguments.code.split("\n")[record.line - 1:record.end_line]
    returns = [match for line in original for match in re.findall(r"\breturn\s*\((.*)\)", line)]
    if returns:
        return all(_returned(item) == path for item in returns)
    body = [(line, masked) for line, masked in zip(original, lines) if masked.strip() not in ("", "}")]
    if not body:
        return False
    line, masked = body[-1]
    last = line[masked.rfind(";") + 1:].strip()
    if last.endswith("}") and masked.rstrip().endswith("}"):
        last = last[:-1].strip()
    return _returned(last) == path


# ---------- (d) artifact placement ----------

def misplaced_artifact(rel: str, artifacts) -> Optional[Violation]:
    """The finding of a project-relative path under r.artifacts ({allowed, suffixes}): an artifact (a configured
    suffix, else ARTIFACT_SUFFIXES or ARTIFACT_NAMES; any case) outside every allowed glob; None otherwise"""
    if not isinstance(artifacts, dict):
        return None
    name = posixpath.basename(rel)
    configured = artifacts.get("suffixes")
    suffixes = tuple(str(item).lower() for item in configured) if configured else ARTIFACT_SUFFIXES
    if not (name.lower().endswith(suffixes) or (not configured and name in ARTIFACT_NAMES)):
        return None
    allowed = [str(item) for item in artifacts.get("allowed") or ()]
    if _matches(allowed, rel):
        return None
    return ruled(Violation(type="artifact_placement", severity="warning", file=rel,
                           message=ARTIFACT_MESSAGE.format(path=rel, allowed=", ".join(allowed) or "none"),
                           suggestion="write it into an allowed directory, or ignore it in .gitignore"), "r.artifacts")


def artifact_findings(root, config: Optional[Dict], gitignore) -> List[Violation]:
    """(d) The misplaced artifacts of a project (misplaced_artifact) under the r section of config: one walk with the
    scan's skip rules, the files and directories the repository's .gitignore files ignore left out (gitignore, a
    GitignoreIndex; read from the root when None, whatever scan.gitignore says); empty without r.artifacts"""
    from ..config_r import r_settings
    settings = r_settings(config)
    if settings is None or not isinstance(settings["artifacts"], dict):
        return []
    from ..gitignore import GitignoreIndex
    from ..source_walk import walk_source_files
    index = gitignore if gitignore is not None else GitignoreIndex(root)
    found = (misplaced_artifact(rel, settings["artifacts"]) for rel in walk_source_files(root, None, gitignore=index))
    return [violation for violation in found if violation is not None]


# ---------- project findings ----------

RENV_MESSAGE = ("the project has no renv.lock at its root; record the package versions with renv::init() and "
                "renv::snapshot()")
GITIGNORED_MESSAGE = "{directory} is not ignored by .gitignore; add it, so that generated outputs stay out of the repository"
SOURCE_MESSAGE = "only {entries} may source() files; call functions instead"
MISSING_ENTRY_MESSAGE = "entry point {path} does not exist"
# The same two requirements when whether the file is there cannot be told (IT-1): the finding stays, the words say why
RENV_UNTOLD = "whether the project has a renv.lock at its root cannot be told: {reason}"
ENTRY_UNTOLD = "whether entry point {path} exists cannot be told: {reason}"


def _project_finding(path: str, message: str, rule: str, suggestion: str, line: int = 0) -> Violation:
    """A project requirement of the r section broken, named by the r key that asks for it (rule)"""
    return ruled(Violation(type="script_structure", severity="error", line=line, file=path, message=message,
                           suggestion=suggestion), rule)


def project_findings(project_map: Optional[Dict], config: Optional[Dict], root, gitignore) -> List[Violation]:
    """The project-level requirements of the r section of config (errors of type script_structure): r.require.renv_lock
    (a renv.lock at the root), r.require.gitignored (a probe file inside each listed directory is ignored, read with
    gitignore, a GitignoreIndex, or the root's .gitignore files when None), r.entry_points (each listed file exists;
    the source() calls of the other files are findings of each file's check, RStructureChecker._entry_point); empty
    without the section"""
    import os
    from ..config_r import r_settings
    settings = r_settings(config)
    if settings is None:
        return []
    found: List[Violation] = []
    require = settings["require"]
    if require.get("renv_lock") and not os.path.isfile(os.path.join(os.fspath(root), "renv.lock")):
        untold = _untold(root, "renv.lock")  # the finding stays (the stricter side); its words say the state
        found.append(_project_finding("renv.lock", RENV_UNTOLD.format(reason=untold) if untold else RENV_MESSAGE,
                                      "r.require", "run renv::init() at the project root"))
    if require.get("gitignored"):
        from ..gitignore import GitignoreIndex
        index = gitignore if gitignore is not None else GitignoreIndex(root)
        for directory in require["gitignored"]:
            probe = str(directory).strip("/") + "/x"
            if not index.ignores_path(probe):
                found.append(_project_finding(".gitignore", GITIGNORED_MESSAGE.format(directory=directory), "r.require",
                                              f"add {str(directory).strip('/')}/ to .gitignore"))
    found += _missing_entry_points(root, [str(item) for item in settings["entry_points"]])
    return found


def _missing_entry_points(root, entries: List[str]) -> List[Violation]:
    """r.entry_points: the listed entry points that do not exist: one that names no file of the project
    (project_paths.join_written: absolute as written, above the root, the root itself) or a name with a part this system
    reads as a drive (drive_on_this_host) among them, which is looked for nowhere. What separates is what this system
    reads as a separator, since the file is looked for on it: a backslash on Windows alone"""
    import os
    found: List[Violation] = []
    for path in entries:
        name = join_written("", path.replace(os.sep, "/"))
        if not name or drive_on_this_host(name):
            untold = None
        elif os.path.isfile(os.path.join(os.fspath(root), *name.split("/"))):
            continue
        else:
            untold = _untold(root, name)
        message = (ENTRY_UNTOLD.format(path=path, reason=untold) if untold
                   else MISSING_ENTRY_MESSAGE.format(path=path))
        found.append(_project_finding(path, message, "r.entry_points", f"create {path}, or change r.entry_points"))
    return found


def _untold(root, path: str):
    """The reason whether path (project-relative) is there cannot be told (unsearchable.presence), None when it can"""
    import os
    from ..unsearchable import CANNOT_TELL, presence
    told = presence(os.path.join(os.fspath(root), *path.split("/")), root)
    return told.reason if told.answer == CANNOT_TELL else None
