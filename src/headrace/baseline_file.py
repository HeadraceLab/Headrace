"""
The baseline file (.headrace/baseline.json): its formats, the entries as they are read, and the text headrace baseline
writes (split out of baseline.py, which re-exports these names)

Format 4 identifies a duplicate body by the function that has it (`function 'X'`) and records, per file with entries,
a digest of the file's text as the check read it when the command last wrote that file's entries (`files`), by which
a gate recognises the same file at another path. Format 3 (the methods of every language named with their class) and
format 2 (a method's bare name pairs) are still read: a duplicate-body subject of theirs, `function 'X' = 'Y' in P`,
reads as `function 'X'` (entry_key), and neither holds digests.
"""

import hashlib
import json
from typing import Dict, List, Optional, Tuple

from .core_findings import NOT_ACCEPTED, SAME_BODY, TEST_FILE, identity_of

BASELINE_VERSION = 4
READ_VERSIONS = (2, 3, 4)
DIGESTS_FROM = 4  # the first format that holds `files`
DEFAULT_BASELINE_FILE = ".headrace/baseline.json"
MAX_BASELINE_BYTES = 64 << 20  # a baseline file larger than this is not read (it cannot be used)
SEVERITY_RANK = {"info": 0, "warning": 1, "error": 2}
ENTRY_KEYS = ("file", "type", "subject", "measure", "severity")
DIGEST_LENGTH = 16  # hex digits of the SHA-256 kept (ruling 4 of the design of the identities)
# A test-file finding's subject (rework RW6): known by its file and type whatever its message (an earlier version's)
TEST_FILE_SUBJECT = "test file"
# A duplicate-body subject as formats 2 and 3 wrote it: the function, then the first other function of the body
# (`function 'X' = 'Y' in P`, see body_subject)
_FUNCTION_LEAD = "function '"
VERSIONS_READ = "format version {version}, this Headrace reads versions 2, 3 and 4"


def text_digest(text: str) -> str:
    """The digest of a file's text as the check read it: the first DIGEST_LENGTH hex digits of its SHA-256"""
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:DIGEST_LENGTH]


def body_subject(subject: str) -> str:
    """A duplicate-body subject by the rule of format 4: `function 'X' = 'Y' in P` reads as `function 'X'`, X, Y and
    P each at least one character of any kind: X ends at the first `' = '` after it, and the subject reads so when a
    `' in ` followed by something stands after Y. Two searches of the subject, where the regex
    (function '.+?') = '.+?' in .+ read the rest of the subject again at each `' = '` (finding C05b-1)"""
    if not subject.startswith(_FUNCTION_LEAD):
        return subject
    partner = subject.find("' = '", len(_FUNCTION_LEAD) + 1)
    if partner < 0:
        return subject
    place = subject.rfind("' in ", 0, len(subject) - 1)
    return subject[:partner + 1] if place >= partner + 6 else subject


def entry_key(entry: Dict) -> Tuple[str, str]:
    """(type, subject) by which an entry pairs: a test-file entry's subject reads as TEST_FILE_SUBJECT, a duplicate
    body's as the function that has it (body_subject)"""
    rule = identity_of(entry["type"])
    if rule == TEST_FILE:
        return entry["type"], TEST_FILE_SUBJECT
    return entry["type"], body_subject(entry["subject"]) if rule == SAME_BODY else entry["subject"]


# The kinds of a BaselineError (design K9 2.4, row N-4): set where the error is raised, asked by may_replace
UNUSABLE = "unusable"  # a baseline that cannot be used (another version, a malformed entry, a cut), empty, unreadable
# a file that holds no baseline: the baseline's own key appears nowhere in its bytes (JSON or not: strict JSON, JSON
# with a comment or a byte-order mark, no JSON at all), or it is valid JSON that is no object or has no such key
NOT_A_BASELINE = "not a baseline"
BASELINE_MARK = b'"headrace_baseline"'
TOO_LARGE = "too large"  # over MAX_BASELINE_BYTES: whether it is a baseline cannot be told
# What --update says of a file it cannot use, when --force replaces that file (force_advice)
TAKES_A_NEW_ONE = "headrace baseline --force takes a new one"
# headrace baseline --force over a file a rule names that it does not replace, by the kind of the error (may_replace);
# the part after the last "; " is the way on, which force_advice gives --update
NOT_REPLACED = {
    NOT_A_BASELINE: ("baseline.file names {file}, which is not a Headrace baseline; headrace baseline --force does not "
                     "replace it: remove it, or name another file"),
    TOO_LARGE: (f"baseline.file names {{file}}, which is larger than {MAX_BASELINE_BYTES >> 20} MiB, so whether it is a "
                "Headrace baseline cannot be told; headrace baseline --force does not replace it: remove it, or name "
                "another file"),
}


class BaselineError(ValueError):
    """The baseline file cannot be used; the message is the reason, kind what kind of reason it is (UNUSABLE,
    NOT_A_BASELINE, TOO_LARGE)"""

    def __init__(self, message: str, kind: str = UNUSABLE):
        super().__init__(message)
        self.kind = kind


class Baseline:
    """The entries of a baseline file, by file and fingerprint in the order they are written (the line order of the
    findings when the snapshot was taken), and the digests of the files (format 4)"""

    def __init__(self, entries: List[Dict], thresholds: Optional[Dict] = None, created: str = "",
                 tree_sitter: Optional[bool] = None, version: int = BASELINE_VERSION,
                 digests: Optional[Dict[str, str]] = None):
        self.entries = entries
        self.version = version  # the file's format (READ_VERSIONS)
        # Whether the tree-sitter extra was present when the baseline was taken (None: not recorded; rework B3-6)
        self.tree_sitter = tree_sitter
        self.thresholds = dict(thresholds or {})
        self.created = created
        self.by_file: Dict[str, Dict[Tuple[str, str], List[Dict]]] = {}
        for entry in (entry for entry in entries if entry["type"] not in NOT_ACCEPTED):  # the others match nothing
            self.by_file.setdefault(entry["file"], {}).setdefault(entry_key(entry), []).append(entry)
        self.digests: Dict[str, str] = dict(digests or {})  # file -> the digest of its text (`files`)
        # digest -> the files with entries recorded with it, in path order
        self.by_digest: Dict[str, List[str]] = {}
        for file in sorted(self.digests):
            if file in self.by_file:
                self.by_digest.setdefault(self.digests[file], []).append(file)

    @property
    def files(self) -> List[str]:
        return sorted(self.by_file)

    def summary(self) -> str:
        from .utils import count_noun
        return f"{count_noun(len(self.entries), 'finding')} in {count_noun(len(self.by_file), 'file')}"

    def with_paths(self, moves: Dict[str, str]) -> "Baseline":
        """The same baseline with the entries and the digest of each path of moves under its new path"""
        entries = [{**entry, "file": moves.get(entry["file"], entry["file"])} for entry in self.entries]
        digests = {moves.get(file, file): digest for file, digest in self.digests.items()}
        return Baseline(entries, self.thresholds, self.created, self.tree_sitter, self.version, digests)


def _entry_problem(entry) -> Optional[str]:
    if not isinstance(entry, dict):
        return "not an object"
    unknown = sorted(set(entry) - set(ENTRY_KEYS))
    if unknown:
        return f"unknown key '{unknown[0]}'"
    for key in ("file", "type", "subject"):
        if not isinstance(entry.get(key), str):
            return f"{key} should be a string"
    if not entry["file"] or not entry["type"]:
        return "file and type should not be empty"
    if not isinstance(entry.get("severity"), str) or entry["severity"] not in SEVERITY_RANK:
        return "severity should be info, warning or error"
    measure = entry.get("measure")
    if "measure" in entry and (isinstance(measure, bool) or not isinstance(measure, int) or measure < 0):
        return "measure should be a whole number"
    return None


def _digests(document: Dict, version: int) -> Dict[str, str]:
    """`files` of a format 4 document (absent: none); formats 2 and 3 hold none, whatever the document says"""
    if version < DIGESTS_FROM:
        return {}
    files = document.get("files", {})
    if not isinstance(files, dict) or not all(isinstance(value, str) for value in files.values()):
        raise BaselineError("files should be an object of strings")
    return files


def renamed_entries(findings: List[Dict]) -> List[Dict]:
    """The entries with an old kind name read as the new one (the designer's answer 32: a baseline written before the
    rename keeps its findings known); an entry that, renamed, pairs as an entry of the new name for its file already
    does (entry_key) is left out, so a file holding both names reads as one entry per finding, and headrace baseline
    writes the new name alone"""
    from .config_keys import RENAMED
    kept = {(entry["file"], *entry_key(entry)) for entry in findings if entry["type"] not in RENAMED}
    result = []
    for entry in findings:
        if entry["type"] in RENAMED:
            entry = {**entry, "type": RENAMED[entry["type"]]}
            if (entry["file"], *entry_key(entry)) in kept:
                continue
            kept.add((entry["file"], *entry_key(entry)))
        result.append(entry)
    return result


def parse_baseline(data: bytes) -> Baseline:
    """The baseline of the bytes of a baseline file; BaselineError with the reason when it cannot be used, of the kind
    NOT_A_BASELINE when the bytes hold no baseline at all (holds_no_baseline), whatever the reason"""
    try:
        return _parsed(data)
    except BaselineError as e:
        if holds_no_baseline(data):
            e.kind = NOT_A_BASELINE
        raise


def holds_no_baseline(data: bytes) -> bool:
    """Whether the bytes of a file hold no baseline: not empty, and the baseline's own key appears nowhere in them, so
    no baseline, whole, damaged by a merge or cut short after its first line, was ever written there. Decided on the
    bytes, not by a strict JSON parse, so a project's file with a comment or a byte-order mark is known for what it is
    (the look of 2026-12-22, k9c-2)"""
    return bool(data.strip()) and BASELINE_MARK not in data


def _parsed(data: bytes) -> Baseline:
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise BaselineError("not valid JSON") from None
    if not isinstance(document, dict) or "headrace_baseline" not in document:
        raise BaselineError("not a Headrace baseline (no headrace_baseline key)", NOT_A_BASELINE)
    version = document["headrace_baseline"]
    if version not in READ_VERSIONS or isinstance(version, bool):
        raise BaselineError(VERSIONS_READ.format(version=json.dumps(version)))
    findings, thresholds = document.get("findings"), document.get("thresholds", {})
    if not isinstance(findings, list):
        raise BaselineError("findings should be a list")
    if not isinstance(thresholds, dict):
        raise BaselineError("thresholds should be an object")
    # each family's limits, read by rules check (config_family): main (cf1dfff9) reads a by_family that is absent or
    # false (null, false, 0, "", []) as none and an object whatever its values; only a value that is true and no object
    # (a string, a list, a number) made it crash, so only that is refused (ledger row C05b-10; the designer's rule 1)
    families = thresholds.get("by_family")
    if families and not isinstance(families, dict):
        raise BaselineError("thresholds.by_family should be an object")
    for number, entry in enumerate(findings, 1):
        problem = _entry_problem(entry)
        if problem is not None:
            raise BaselineError(f"entry {number} is malformed ({problem})")
    findings = renamed_entries(findings)
    created, tree_sitter = document.get("created"), document.get("tree_sitter")
    if tree_sitter is not None and not isinstance(tree_sitter, bool):
        raise BaselineError("tree_sitter should be true or false")
    return Baseline(findings, thresholds, created if isinstance(created, str) else "", tree_sitter, version,
                    _digests(document, version))


def may_replace(project_path, rel: str, error: BaselineError) -> Optional[str]:
    """Why headrace baseline --force does not replace the file at the project-relative path rel that cannot be used
    as a baseline for error, or None when it replaces it (design K9 2.4, row N-4; the lead's ruling 3). The default
    file, DEFAULT_BASELINE_FILE, is replaced whatever it holds, as before, so a project that wrote no rule sees no
    difference: whether rel names it is asked of the one judge of two names being one file (project_place.same_file),
    so a name in another letter case reaches it where the disk does not tell case apart. A file a rule names is not
    replaced when it is valid JSON and no baseline (a project's package.json) or too large to tell, and is replaced,
    as before, for every other reason (not JSON, conflict markers, empty, cut short, another format, a bad entry)"""
    from pathlib import Path
    from .project_place import same_file
    sentence = NOT_REPLACED.get(error.kind)
    if sentence is None or rel == DEFAULT_BASELINE_FILE:
        return None
    if same_file(Path(project_path) / rel, Path(project_path) / DEFAULT_BASELINE_FILE):
        return None
    return sentence.format(file=rel)


def force_advice(project_path, rel: str, error: BaselineError) -> str:
    """What headrace baseline --force does with the file at rel that cannot be used for error, said as the way on:
    TAKES_A_NEW_ONE where it replaces it, else the way on of its refusal (may_replace), so the advice --update gives and
    the refusal --force gives come from one place (the look of 2026-12-22, k9c-1)"""
    refused = may_replace(project_path, rel, error)
    return TAKES_A_NEW_ONE if refused is None else refused.rsplit("; ", 1)[1]


def read_baseline(project_path, rel: str) -> Baseline:
    """Read and parse the baseline file at the project-relative path rel (no symlink is followed); BaselineError
    with the reason when it cannot be used"""
    from . import repository_files as files
    from .utils import error_reason
    # the one load, no link: the model is parse_baseline, whose BaselineError (or any other exception) is UNPARSED
    loaded = files.load_repository_file(project_path, rel, files.FILE_KINDS["baseline"], parse_baseline,
                                        form="a Headrace baseline")
    refusal = loaded.refusal
    if refusal is None:
        return loaded.value
    if refusal.kind == files.UNPARSED:  # the model's own reason, or the type of what else it raised
        raise refusal.error if isinstance(refusal.error, BaselineError) else BaselineError(refusal.reason) from None
    if refusal.kind == files.OUTSIDE:  # a path outside the project raises, as before the one reader
        raise refusal.error
    if refusal.kind == files.LINK:
        raise BaselineError("cannot be read (a symlink or a path through one)")
    if refusal.kind in (files.NOT_REGULAR, files.DIRECTORY) or isinstance(refusal.error, IsADirectoryError):
        raise BaselineError("cannot be read (not a regular file)")
    if refusal.kind == files.TOO_LARGE:
        raise BaselineError(f"cannot be read (larger than {MAX_BASELINE_BYTES >> 20} MiB)", TOO_LARGE)
    reason = error_reason(refusal.error) if isinstance(refusal.error, OSError) else refusal.reason
    raise BaselineError(f"cannot be read ({reason})")


def _files_text(entries: List[Dict], digests: Optional[Dict[str, str]]) -> str:
    """The `files` object of a format 4 file: the digest of each file with entries, one per line, sorted"""
    held = {entry["file"] for entry in entries}
    lines = [f"  {json.dumps(file, ensure_ascii=False)}: {json.dumps(digest)}"
             for file, digest in sorted((digests or {}).items()) if file in held]
    return ', "files": {' + ("\n" + ",\n".join(lines) + "\n" if lines else "") + "}"


def render(entries: List[Dict], thresholds: Dict, created: str, tree_sitter: Optional[bool] = None,
           version: int = BASELINE_VERSION, digests: Optional[Dict[str, str]] = None) -> str:
    """The text of a baseline file: one finding per line, sorted by file, type and subject (findings of the same
    fingerprint keep their order); tree_sitter: whether the extra was present (rework B3-6), the present one when None;
    version: the format written (a format 2 file stays format 2 under --update and a partial --force); digests: the
    digest of each file, written as `files` in format 4 for the files with entries (_files_text)"""
    from . import tree_sitter_parser
    ordered = sorted(entries, key=lambda entry: (entry["file"], entry["type"], entry["subject"]))
    present = tree_sitter_parser.TREE_SITTER_AVAILABLE if tree_sitter is None else tree_sitter
    head = json.dumps({"headrace_baseline": version, "created": created, "tree_sitter": bool(present),
                       "thresholds": thresholds}, ensure_ascii=False)
    lines = [json.dumps({key: entry[key] for key in ENTRY_KEYS if key in entry}, ensure_ascii=False)
             for entry in ordered]
    body = ",\n".join("  " + line for line in lines)
    files = _files_text(entries, digests) if version >= DIGESTS_FROM else ""
    return head[:-1] + files + ', "findings": [\n' + body + ("\n" if lines else "") + "]}\n"
