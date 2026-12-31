"""The baseline part of the core checker (a mixin of CoreChecker): the baseline in effect, read from the working tree
at every check (its file's identity is compared, and the file is read again when it changed), and the marking of a
result's findings against it in make_result, the one place every gate builds its result."""
import os
import sys
from typing import Dict, List, Optional, Tuple

from .baseline import (MISSING, MISSING_NOTE, RULES_KEY, UNREAD, UNUSABLE_NOTE, Baseline, BaselineError,
                       SourceOwners, baseline_setting, clear_marks, fully_read, match_file, moved_candidate,
                       names_a_file, needs_owners, read_baseline, text_digest, untold_baseline)
from .language_table import OWN, language_row, read_by_ast
from .utils import error_reason

# The listing cap of duplicate bodies lifted (list_every_duplicate_body): more findings than any file holds
EVERY_BODY = sys.maxsize


def _looked_up(directory: str) -> bool:
    """Whether a directory can be looked up, its links followed: then a file not found in it is absent, as
    unsearchable.presence would answer (no directory on its way leads nowhere, loops or cannot be searched)"""
    try:
        os.stat(directory)
    except (OSError, ValueError):
        return False
    return True


class _CoreBaseline:
    """The baseline methods of CoreChecker"""

    # False: no baseline is read and every finding counts (headrace check --no-baseline, headrace baseline)
    baseline_enabled = True
    # (path, file identity, the baseline or None, the reason it cannot be used) of the last read
    _baseline_read: Optional[Tuple] = None
    # the path of the last answer "absent": while a look finds no file there and the directory that would hold it can
    # be looked up, the answer stands, so a check asks the one function once per run, not once per file (IT-3)
    _baseline_absent: Optional[str] = None
    # file -> the digest of its text as this checker read it (_record_digest), recorded only when a dict is set here:
    # headrace baseline writes them as the `files` of format 4; None at the gates
    text_digests: Optional[Dict[str, str]] = None

    def baseline_state(self) -> Optional[Tuple[str, Optional[Baseline], Optional[str]]]:
        """(shown path, baseline, None) for a usable baseline, (shown path, None, reason) for one that cannot be used,
        None when no baseline is in effect (no file, switched off with baseline.enabled false or by the caller)"""
        if not self.baseline_enabled:
            return None
        rel, problem = baseline_setting(self.config.get("baseline"))
        if problem is not None:
            return RULES_KEY, None, problem
        if rel is None:
            return None
        full = os.path.join(os.fspath(self.project_path), *rel.split("/"))
        try:
            info = os.lstat(full)
        except (OSError, ValueError) as e:
            if isinstance(e, FileNotFoundError) and self._baseline_absent == rel and _looked_up(os.path.dirname(full)):
                return self._missing(rel)  # absent, as presence answered it before (IT-3)
            from .unsearchable import ABSENT, CANNOT_TELL, presence  # not found is not "not there" (IT-1)
            told = presence(full, self.project_path)
            if told.answer == CANNOT_TELL:  # the directory on its way that cannot be searched or leads nowhere, named
                return rel, None, untold_baseline(told)  # as rules check gives it
            if not isinstance(e, (FileNotFoundError, NotADirectoryError)):
                return rel, None, f"cannot be read ({error_reason(e) if isinstance(e, OSError) else e})"
            self._baseline_absent = rel if told.answer == ABSENT and isinstance(e, FileNotFoundError) else None
            return self._missing(rel)
        identity = (rel, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if self._baseline_read is None or self._baseline_read[0] != identity:
            try:
                self._baseline_read = (identity, read_baseline(self.project_path, rel), None)
            except BaselineError as e:
                self._baseline_read = (identity, None, str(e))
        return rel, self._baseline_read[1], self._baseline_read[2]

    def _missing(self, rel: str) -> Optional[Tuple[str, None, str]]:
        """baseline_state of a baseline file that is not there: said for a named file (B3-8), None otherwise"""
        return (rel, None, MISSING) if names_a_file(self.config.get("baseline")) else None

    def _apply_baseline(self, file_path: str, violations: List, skipped: List[str], tree=None,
                        owners=None, text: Optional[str] = None) -> Optional[Dict]:
        """Mark the findings of the result of file_path against the baseline in effect and return the result's
        baseline counts {file, known, new, worsened, fixed}, with moved_from when the file was judged against the
        entries of a path that no longer exists (_judged_as); None, the findings unmarked, without a usable baseline
        (one that cannot be used adds its note to skipped: every finding counts, design ruling 8). owners: a callable
        that gives the methods' classes of another language (_source_owners), called only with a usable baseline;
        text: the file's text as the check read it, whose digest is asked only for a file with findings and no entry.
        A result that was not fully checked counts none of its entries as fixed (ruling 6 i of the identities)"""
        state = self.baseline_state()
        if state is None:
            return None
        shown, baseline, reason = state
        if baseline is None:
            clear_marks(violations)
            note = (MISSING_NOTE if reason == MISSING else UNUSABLE_NOTE).format(shown=shown, reason=reason)
            if note not in skipped:
                skipped.append(note)
            return None
        owners = owners() if callable(owners) else owners
        file = str(file_path)
        source = self._judged_as(baseline, file, violations, text)
        counts = {"file": shown, **match_file(baseline, file, violations, tree, owners, entries_of=source)}
        # The entries of the checks a partly exempt file is exempt from are not fixed (W19, ruling D8)
        exempt = self.partly_exempt(file_path)
        counts["fixed"] -= sum(len(entries) for (kind, _), entries in baseline.by_file.get(source or file, {}).items()
                               if kind in exempt)
        counts["fixed"] = max(counts["fixed"], 0) if fully_read(violations, skipped) else 0
        return counts

    def _judged_as(self, baseline: Baseline, file: str, violations: List, text: Optional[str]) -> Optional[str]:
        """The path whose entries a file without entries of its own is judged against (design of the identities,
        rule 2.2, ruling 2): the one recorded with the digest of the text the check read that no longer exists, among
        several the one of the same file name, else the first in path order (baseline.moved_candidate); None
        otherwise. The digest is asked only for a file with findings (not one that does not parse) and no entry"""
        if (text is None or not baseline.by_digest or file in baseline.by_file or not violations
                or any(v.type in UNREAD for v in violations)):
            return None
        return moved_candidate(baseline, file, text_digest(text), self._path_exists)

    def _path_exists(self, rel: str) -> bool:
        """Not gone (unsearchable.presence: a file that cannot be told to be gone is not; the second look's L4)"""
        from .unsearchable import ABSENT, presence
        root = os.fspath(self.project_path)
        return presence(os.path.join(root, *rel.split("/")), root).answer != ABSENT

    def _record_digest(self, file_path: str, text: Optional[str]) -> None:
        """Record the digest of the text the check read when text_digests is set (headrace baseline)"""
        if self.text_digests is not None and text is not None:
            self.text_digests[str(file_path)] = text_digest(text)

    def list_every_duplicate_body(self) -> None:
        """headrace baseline records every duplicate body of a file (ruling 7 of the identities): the listing cap
        duplication.content.max_findings is lifted for this checker's run, in the rules every checker is built from
        and in the checkers already built; the gates list as many as the cap says"""
        section = self.config.setdefault("duplication", {})
        section.setdefault("content", {})["max_findings"] = EVERY_BODY
        self.__dict__.pop("_rules_by_language", None)  # the effective rules of each language, worked out again
        self.__dict__.pop("_sources_by_language", None)  # and their sources
        for checker in [self.dup_checker, *(found[2] for found in self._other_language_checkers.values())]:
            checker.content["max_findings"] = EVERY_BODY

    @staticmethod
    def _source_owners(rel: str, code: str, language: str, violations: List) -> Optional["SourceOwners"]:
        """method_owners of a checked file of another language than Python whose findings hold a function size finding
        (ruling R2 iii); None otherwise"""
        return method_owners(code, language, rel) if not read_by_ast(language) and needs_owners(violations) else None


# The containers of each recognizer that are a class (or the language's equivalent: a Go receiver, a Rust impl or
# trait, a Swift extension, an R6 or Reference class, the class of an S4 method), for method_owners
_PHP_TYPES = ("class", "trait", "enum", "interface")
_SWIFT_TYPES = ("class", "struct", "enum", "actor", "protocol", "extension")
_RUST_TYPES = ("impl", "trait", "trait_impl")


def method_owners(code: str, language: str, path: Optional[str] = None) -> Optional[SourceOwners]:
    """(name, line) -> the name with its class, Class.name (C++: its container as written, n::A::run), of each method
    of a Go, Java, Kotlin, Rust, PHP, C#, Swift, C++ or R file whose recognizer knows its class (wishlist F13, ruling
    R2 iii), as python_owners gives Python's; None for any other language.

    The table of languages says who has a reader of owners: a language read by Headrace's own reader (its row's reader)
    whose recognizer records the class of each method (its row's records_method_classes) has its _owners_<language>
    below, given the path (a language's own: Java's and Kotlin's owners are read apart). Python (read by Python's ast),
    JS/TS (whose recognizer records no class) and a value outside the table have none"""
    row = language_row(language)
    if row is None or row.reader != OWN or not row.records_method_classes:
        return None
    return globals()[f"_owners_{row.name}"](code, path)


def _dotted(triples: List[Tuple[str, int, str]]) -> SourceOwners:
    """The owners of (name, line, owner) triples, Owner.name, for those with an owner"""
    return SourceOwners({(name, line): f"{owner}.{name}" for name, line, owner in triples if owner})


def _owners_go(code: str, path: Optional[str] = None) -> SourceOwners:
    """A Go method's receiver"""
    from .go_symbols import go_functions
    return _dotted([(f.name, f.line, f.receiver) for f in go_functions(code)])


def _owners_java(code: str, path: Optional[str] = None) -> SourceOwners:
    """A Java method's types, Outer.Inner"""
    return _dotted(_java_owners(code))


def _owners_kotlin(code: str, path: Optional[str] = None) -> SourceOwners:
    """A Kotlin function's classes, interfaces and objects"""
    return _dotted(_kotlin_owners(code))


def _owners_rust(code: str, path: Optional[str] = None) -> SourceOwners:
    """A Rust function's impl or trait"""
    from .rust_symbols import rust_symbols
    return _dotted([(f.name, f.line, f.owner if f.container in _RUST_TYPES else "") for f in rust_symbols(code).functions])


def _owners_php(code: str, path: Optional[str] = None) -> SourceOwners:
    """A PHP method's class, trait, enum or interface"""
    from .php_symbols import php_symbols
    return _dotted([(f.name, f.line, f.owner if f.container in _PHP_TYPES else "") for f in php_symbols(code).functions])


def _owners_csharp(code: str, path: Optional[str] = None) -> SourceOwners:
    """A C# method's nested types; no local function"""
    from .csharp_symbols import csharp_symbols
    symbols = csharp_symbols(code)
    paths = _nested_paths([(t.line, t.name, t.owner) for t in symbols.types])
    return _dotted([(f.name, f.line, paths(f.line, f.owner) if f.container != "function" else "")
                    for f in symbols.functions])


def _owners_swift(code: str, path: Optional[str] = None) -> SourceOwners:
    """A Swift function's class, struct, enum, actor, protocol or extension"""
    from .swift_symbols import swift_symbols
    return _dotted([(f.base, f.line, f.container if f.container_kind in _SWIFT_TYPES else "")
                    for f in swift_symbols(code).functions])


def _owners_cpp(code: str, path: Optional[str] = None) -> SourceOwners:
    """A C++ function's container as written, n::A::run, by its measured key"""
    from .cpp_symbols import cpp_symbols, measured_functions
    functions = cpp_symbols(code).functions
    containers = {f.line: f.container for f in functions if f.container}
    return SourceOwners({(measured_key, line): f"{containers[line]}::{measured_key}"
                         for measured_key, line, _ in measured_functions(functions) if line in containers})


def _owners_r(code: str, path: Optional[str] = None) -> SourceOwners:
    """An R method's R6 or Reference class, or an S4 method's class; a document (by path) is read in its R chunks"""
    from .r_symbols import r_symbols
    return _dotted([(f.name, f.line, f.container if f.kind in ("method", "s4") else "")
                    for f in r_symbols(code, path).functions])


def _kotlin_owners(code: str) -> List[Tuple[str, int, str]]:
    """(name, line, the innermost class, interface or object whose body holds it) of each Kotlin function; the body of
    a type is the brace that ends its header, as kotlin_symbols reads it for @Suppress"""
    from .jvm_symbols import jvm_functions
    from .kotlin_symbols import _KOTLIN_HEADER_STOP, _KOTLIN_TYPE, _closing_braces, _closing_parens
    from .source_masking import line_at, mask_source, newline_offsets
    masked = mask_source(code, "kotlin")
    parens, braces, newlines = _closing_parens(masked), _closing_braces(masked), newline_offsets(masked)
    bodies = []
    for m in _KOTLIN_TYPE.finditer(masked):
        name = (m.group("name") or "").strip("`") or ("Companion" if m.group("companion") else "")
        stop = _KOTLIN_HEADER_STOP.search(masked, m.end())
        while stop is not None and stop.group() == "(" and stop.start() in parens:
            stop = _KOTLIN_HEADER_STOP.search(masked, parens[stop.start()] + 1)
        if name and stop is not None and stop.start() in braces:
            start = stop.start()
            bodies.append((line_at(newlines, start), line_at(newlines, braces[start]), start, name))
    functions = jvm_functions(code, "kotlin", masked)
    return [(f.name, f.line, owner) for f, owner in zip(functions, _holders(bodies, [f.line for f in functions]))]


def _holders(bodies: List[Tuple[int, int, int, str]], lines: List[int]) -> List[str]:
    """For each line, the names of the bodies (first line, last line, start offset, name) that hold it, by their start,
    joined by dots: one sweep over the lines in order, a body entering at its first line and leaving after its last,
    so a function is not tested against every body of the file (finding C05b-14)"""
    import heapq
    entering = sorted(bodies)
    held: Dict[int, Tuple[int, str]] = {}  # index in entering -> (start, name)
    leaving: List[Tuple[int, int]] = []  # (last line, index)
    owners: Dict[int, str] = {}
    following = 0
    for line in sorted(set(lines)):
        while following < len(entering) and entering[following][0] <= line:
            held[following] = (entering[following][2], entering[following][3])
            heapq.heappush(leaving, (entering[following][1], following))
            following += 1
        while leaving and leaving[0][0] < line:
            held.pop(heapq.heappop(leaving)[1])
        owners[line] = ".".join(name for _, name in sorted(held.values()))
    return [owners[line] for line in lines]


def _java_owners(code: str) -> List[Tuple[str, int, str]]:
    """(name, line, the dotted path of the types that hold it, Outer.Inner) of each Java method, from the declaration
    walker's depths: a type at depth d is held by the last type seen at depth d - 1"""
    from .c_family import walk_c_family
    from .source_masking import line_at, mask_source, newline_offsets
    masked = mask_source(code, "java")
    newlines, walk, open_types = newline_offsets(masked), walk_c_family(code, "java", masked), {}
    found = []
    items = sorted([(t.position, 0, t) for t in walk.types] + [(f.position, 1, f) for f in walk.functions],
                   key=lambda entry: entry[:2])
    for _, function, item in items:
        if not function:
            outer = open_types.get(item.depth - 1, "") if item.depth else ""
            open_types[item.depth] = f"{outer}.{item.name}" if outer else item.name
        else:
            holder = open_types.get(item.depth - 1, "") if item.owner else ""
            found.append((item.name, line_at(newlines, max(item.position, 0)), holder))
    return found


def _nested_paths(types: List[Tuple[int, str, str]]):
    """For C#: the dotted path of a function's owner type, the last type of that name declared at or before the
    function's line, prefixed by the paths of the types that hold it (each type's owner, found the same way)"""
    import bisect
    by_name: Dict[str, List[Tuple[int, str]]] = {}
    for t_line, t_name, t_owner in sorted(types):
        by_name.setdefault(t_name, []).append((t_line, t_owner))
    lines_of = {name: [t_line for t_line, _ in held] for name, held in by_name.items()}  # once, not per look-up

    def path(line: int, owner: str, depth: int = 0) -> str:
        held = by_name.get(owner, ())
        index = bisect.bisect_right(lines_of.get(owner, ()), line) if owner and depth <= 64 else 0
        if not index:
            return owner
        t_line, t_owner = held[index - 1]
        outer = path(t_line, t_owner, depth + 1)
        return f"{outer}.{owner}" if outer else owner
    return path
