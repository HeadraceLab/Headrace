"""The scope part of the core checker (a mixin of CoreChecker): which files a check covers, the files it leaves out
(outside the scope, ignored, gitignored or exempt), and how a target path is normalised and judged usable."""
import errno
import os
import posixpath
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from .checkers.base import (Violation, directory_form, glob_match, ignore_pattern_matches, non_directory_parent,
                            listed_slashes, normalize_listed_path, normalize_rel_path, split_patterns)
from .config import path_in_scope
from .core_findings import KIND
from .languages import scan_extensions
from .result_notes import Cut
from .source_walk import _same_dir, is_configuration_name, skip_reason, switched_off_by_a_file, walk_source_files
from .unsearchable import unsearchable_directory
from .utils import PathOutsideProject, error_reason, link_name_in_project, to_project_relpath, write_log
from .skip_notes import GITIGNORED_FILE_NOTE


# Length limit of a single path component: 255 on ext4, APFS, NTFS, etc. (in bytes or UTF-16 units), so a component
# longer than 255 characters is always too long
MAX_NAME_CHARS = 255
# The one skipped_checks sentence of a file exempted from checks by the enforcement ignore_patterns (rework RN5 of
# 2026-11-12); its summary stays "⏭️ exempted from checks by ignore_patterns: <path>"
IGNORE_PATTERNS_NOTE = "file exempted by ignore_patterns"
# The skipped_checks note of a file outside the scope of the rules file, written here alone and read by
# core_not_checked's counts, the baseline's reasons and the SARIF log (A2 of the second look at answers-small)
OUTSIDE_SCOPE_NOTE = "file outside scope"
IGNORE_PATTERNS_SUMMARY = "⏭️ exempted from checks by ignore_patterns: {rel}"
# The skipped_checks sentence of a file under a directory the scan skips by default (ruling V4 of 2026-11-13); name
# is that directory's name
SKIPPED_DIRECTORY_NOTE = "file under a directory the scan skips ({name})"
# Its summary: shown is the directory's name, or, for a directory a file switched off, its path and that file (design
# K5, line L1: the single-file answer names the file and the directory it switches off)
SKIPPED_DIRECTORY_SUMMARY = "⏭️ not checked, under a directory the scan skips ({shown}): {rel}"
SWITCHED_OFF_SHOWN = "{covers}, marked by {source}"


def skipped_directory_mark(reason: Cut, rel: str) -> Tuple[str, str]:
    """(skipped_checks note, summary) of the file rel under the directory of reason (source_walk.skip_reason): the
    note names the directory by its name, as it always has (the designer's rule 4: keep the old tag); the summary names
    a directory a file switched off by its path, with that file (its sentence, the reason's note, is named beside the
    note by the sayer of the answer: core_skips' _said_left_out)"""
    name = posixpath.basename(reason.covers)
    shown = SWITCHED_OFF_SHOWN.format(covers=reason.covers, source=reason.source) if switched_off_by_a_file(reason) \
        else name
    return SKIPPED_DIRECTORY_NOTE.format(name=name), SKIPPED_DIRECTORY_SUMMARY.format(shown=shown, rel=rel)


def skip_list_names(parent: str, name: str, root) -> bool:
    """Whether the scan's skip list names the directory named name under parent (root: the project root): the
    dependency, cache, build-output and virtual environment rules of source_walk.should_skip_dir as they apply to that
    project, without the .gitignore files and without the rule that skips a directory only because its name begins
    with a dot (ruling RV1 of 2026-11-13: a single file under such a directory is checked)"""
    return skip_list_reason(parent, name, root, "") is not None


def skip_list_reason(parent: str, name: str, root, rel_dir: str, hidden: bool = False) -> Optional[Cut]:
    """The reason (source_walk.skip_reason) the scan's skip list gives the directory named name under parent, whose
    project-relative POSIX path is rel_dir, as skip_list_names judges it; None when it names it not. With hidden, a name that
    begins with a dot is a reason too, as it is for the scan"""
    return skip_reason(parent, name, _same_dir(parent, root), rel_dir=rel_dir, gitignore=None, hidden=hidden)


def skipped_directory(project_path, rel: str, hidden: bool = False) -> Optional[str]:
    """The name of the first directory on the way from the project root project_path down to rel that the scan's skip
    list names (skipped_directory_reason, which says what hidden adds), or None"""
    reason = skipped_directory_reason(project_path, rel, hidden)
    return None if reason is None else posixpath.basename(reason.covers)


def skipped_directory_reason(project_path, rel: str, hidden: bool = False) -> Optional[Cut]:
    """The reason (source_walk.skip_reason: the directory, and the file that switched it off when a file did) of the
    first directory on the way from the project root project_path down to rel (a project-relative path of a file)
    that the scan's skip list names (skip_list_reason: the project's hard-coded rules, the language-specific ones
    included; a directory whose name only begins with a dot is no such entry, ruling RV1 of 2026-11-13, except
    with hidden, for a caller that asks which directories the scan enters; the .gitignore verdict is is_gitignored's), or
    None when the list names none of them"""
    root = os.fspath(project_path)
    parent, rel_dir = root, ""
    for name in normalize_listed_path(rel, root).split("/")[:-1]:
        if name in ("", "."):
            continue
        reason = skip_list_reason(parent, name, root, rel_dir, hidden)
        if reason is not None:
            return reason
        parent, rel_dir = os.path.join(parent, name), rel_dir + "/" + name if rel_dir else name
    return None


# The suggestion of a path where code cannot be written or named on the file system (_unusable_target,
# core_skips._refused_name)
SHORTER_NAME = "make sure the file name is not too long and the parent path is an accessible directory"


def exempt_mark(rel: str, reason: str, check: Optional[str] = None) -> Tuple[str, str]:
    """(skipped_checks note, summary): the not-checked mark of a file exempt from every check, or with check of a file
    exempt from that check alone (its note in check_file's form, EXEMPT_CHECK_NOTE, so the mark never says more than is
    true), naming the exemption's reason (shown on one line: a reason with line breaks cannot start a line of its own in
    any output)"""
    reason = " ".join(reason.split())
    if check is None:
        return f"file exempt: {reason}", f"⏭️ exempt from checks: {rel} ({reason})"
    from .config_exemptions import EXEMPT_CHECK_NOTE
    return (EXEMPT_CHECK_NOTE.format(check=check, reason=reason),
            f"⏭️ exempt from the {check} check: {rel} ({reason})")


# Whether new code is judged under the name as written, a link at its last component not followed (12-4, K2 line 2):
# the second of the two names a write through a link is judged under (enforcement.safe_write); off otherwise
_AS_WRITTEN: ContextVar = ContextVar("headrace_names_as_written", default=False)


@contextmanager
def names_as_written():
    """Within it, the path of new code names the file as written (utils.link_name_in_project), not the place it reaches"""
    token = _AS_WRITTEN.set(True)
    try:
        yield
    finally:
        _AS_WRITTEN.reset(token)


class _CoreScope:
    """The scope methods of CoreChecker: the source files, the files left out, path normalisation and target checks"""

    def _source_files(self) -> List[str]:
        """Every source file of the project (relative POSIX paths, sorted), whatever the scope; walked each time"""
        return walk_source_files(self.project_path, scan_extensions(self.languages), gitignore=self.gitignore)

    def _should_ignore(self, file_path: str) -> bool:
        """Whether the file matches ignore_patterns: glob matching on the project-relative POSIX path (the same rule as
        layer patterns); a pattern without "/" is also matched against the file name itself (see
        checkers.base.name_matches: the verdict of fnmatch.fnmatchcase from 3.10 on, reached without regular
        expressions in time proportional to the pattern length times the name length). The rule
        is checkers.base.ignore_pattern_matches, which headrace rules check shares."""
        rel = normalize_rel_path(file_path)
        return any(ignore_pattern_matches(pattern, rel) for pattern in self.ignore_patterns)

    def in_scope(self, file_path: str) -> bool:
        """Whether the file (project-relative path) is inside the scope of the rules file; always True without a scope"""
        return path_in_scope(self.scope, normalize_rel_path(file_path))

    def is_gitignored(self, file_path: str) -> bool:
        """Whether the repository's .gitignore files ignore the file (a project-relative path): an ignored ancestor
        directory, or the file itself unless its name is a configuration name (source_walk.is_configuration_name),
        as the walks read them; always False with the .gitignore switch off. Reading stops at a symlinked
        ancestor"""
        if self.gitignore is None:
            return False
        rel = normalize_rel_path(file_path)
        if rel in ("", ".") or rel.startswith("../"):
            return False
        parent, _, name = rel.rpartition("/")
        if is_configuration_name(name):
            return bool(parent) and self.gitignore.ignores_path(parent, is_dir=True)
        return self.gitignore.ignores_path(rel)

    def _scan_listed(self, project_map: Dict) -> frozenset:
        """The paths of the files the scan results project_map list, worked out once per scan results (as
        _warn_unmatched_layers does: the files list and its length)"""
        files = (project_map or {}).get("files") or []
        held = getattr(self, "_listed_paths", None)
        if held is None or held[0] is not files or held[1] != len(files):
            held = self._listed_paths = (files, len(files), frozenset(
                entry.get("path") for entry in files if isinstance(entry, dict)))
        return held[2]

    def _not_checked(self, rel: str, listed: bool = False) -> Optional[Tuple[str, str]]:
        """(skipped_checks note, summary) when the file is left unchecked (_not_checked_and_reason); None otherwise"""
        return self._not_checked_and_reason(rel, listed)[0]

    def _not_checked_and_reason(self, rel: str, listed: bool = False) -> Tuple[Optional[Tuple[str, str]], Optional[Cut]]:
        """((skipped_checks note, summary), reason) when the file is left unchecked: outside the scope of the rules
        file, ignored by the repository's .gitignore files (GITIGNORED_FILE_NOTE), under a directory the scan skips
        (skipped_directory_mark, with the reason of that directory, source_walk.skip_reason), or exempt from every check
        (with the reason of config_exemptions.full_exemption_reason), in that order; (None, None) otherwise. The reason
        is given only for a directory the scan skips, whose answer names it when a file switched it off"""
        if not self.in_scope(rel):
            return (OUTSIDE_SCOPE_NOTE, f"⏭️ not checked, outside the scope of the rules file: {rel}"), None
        if self.is_gitignored(rel):
            return (GITIGNORED_FILE_NOTE, f"⏭️ not checked, ignored by .gitignore: {rel}"), None
        # A file the scan listed (listed) is never under a directory the scan skips (ruling RV9)
        skipped = None if listed else self._skipped_directory_reason(rel)
        if skipped is not None:
            return skipped_directory_mark(skipped, rel), skipped
        from .config_exemptions import full_exemption_reason
        reason = full_exemption_reason(self.exemptions, normalize_rel_path(rel),
                                       getattr(self, "second_opinion", None) is not None)
        return (None if reason is None else exempt_mark(rel, reason)), None

    def partly_exempt(self, rel) -> Dict[str, str]:
        """check name -> reason of the checks a file (project-relative path) is exempt from when it is exempt from some
        checks but not every one (config_exemptions.partial_exemption, W19); empty otherwise"""
        if not self.exemptions or not isinstance(rel, str):
            return {}
        from .config_exemptions import partial_exemption
        return partial_exemption(self.exemptions, normalize_rel_path(rel),
                                 getattr(self, "second_opinion", None) is not None)

    def exempt_from(self, rel: str, check: str) -> bool:
        """Whether the exemptions exempt a file (project-relative path) from the check of that name, alone or with
        every other (config_exemptions.exempt_checks); remembered per path"""
        held = self.__dict__.setdefault("_exempt_checks_held", {})
        if rel not in held:
            from .config_exemptions import exempt_checks
            held[rel] = exempt_checks(self.exemptions, normalize_rel_path(rel))
        return check in held[rel]

    def _exempting(self, checker):
        """A duplication checker that leaves the files exempt from its checks (ruling D5) and the files of the
        enforcement ignore_patterns (rework RW10) out of the comparison of other files, when there are any"""
        if self.exemptions or self.ignore_patterns:
            checker.exempt_from = self._no_partner
        return checker

    def _no_partner(self, rel: str, check: str) -> bool:
        """Whether a file takes no part in the duplicate check of that name: exempt from it, or left out of the checks
        by ignore_patterns"""
        return bool(self.exemptions) and self.exempt_from(rel, check) or self._should_ignore(rel)

    def _exempt_checks_dropped(self, file_path, violations: List[Violation], skipped_checks,
                               checked: Optional[str]) -> List[str]:
        """The gate of a file exempt from some checks (part of make_result, ruling D4): the findings of those checks
        are taken out of violations (in place), and the skipped_checks of a file the checks ran on (checked) get the
        exemption notes in place of those checks' own notes (config_exemptions.exempt_notes); returns skipped_checks
        as a new list"""
        skipped = list(skipped_checks or [])
        partial = self.partly_exempt(file_path)
        if not partial:
            return skipped
        from .config_exemptions import exempt_notes
        violations[:] = [violation for violation in violations if violation.type not in partial]
        return exempt_notes(partial, skipped) if checked is not None else skipped

    def _exempt_cuts_dropped(self, file_path, cuts) -> tuple:
        """The cuts (result_notes.Cut) a result of file_path names after the gate of a file exempt from some checks
        (CoreChecker.gated_cuts, which takes the note of each cut left out of skipped_checks with it): a cut every
        check of which the file is exempt from is left out, by the KIND names of its checks, never by the words of its
        note (config_exemptions.exempt_cut; design K3, its fourth commit), in every result of the file: the one its
        check makes and one made again (core_directory.shown_result) (finding k3road-2: one gate, whatever makes the
        result)"""
        partial = self.partly_exempt(file_path)  # whoever makes the result: the file's check, or a result made again
        if not partial:
            return tuple(cuts)
        from .config_exemptions import exempt_cut
        return tuple(record for record in cuts if not exempt_cut(partial, record))

    def exempt_kind(self, rel: str) -> Optional[str]:
        """The kind of exemption that leaves a scanned file (project-relative path) out of the checks or out of the size
        check, named as the counts of the files not checked name it: "exempt" (exemptions of the rules file, from every
        check or from size, ruling D7 of W19), then "ignore_patterns" (enforcement.ignore_patterns); None for a file
        the size check covers. A scanned file is in scope and not ignored by .gitignore, so these are the only kinds
        it can have. The size counts (suggest_refactoring's suggestions, analyze_architecture's suggestions, the
        trend's over-limit counts) leave such a file out and count it in left_out"""
        rel = normalize_rel_path(rel)
        if self.exemptions and self.exempt_from(rel, KIND.size):
            return "exempt"
        return "ignore_patterns" if self._should_ignore(rel) else None

    def left_out_mark(self, rel: str) -> Optional[Tuple[str, str]]:
        """(skipped_checks note, summary) of a file the checks leave out, as check_file gives them: the kinds of
        _left_out (those of _not_checked, a file exempted by ignore_patterns, minified JavaScript), then a file no
        language of the project reads (the note of _unchecked_note, S0 B-7); None for a file the checks cover.
        check_dependency's mark of its source"""
        found = self._left_out(rel)
        if found is None and self.language_of(rel) is None:
            found = self._unchecked_mark(rel)
        return found

    def _skipped_directory_reason(self, rel: str) -> Optional[Cut]:
        """The reason of the first directory on the way from the project root down to the file that the scan's skip
        list names (skipped_directory_reason), or None"""
        return skipped_directory_reason(self.project_path, rel)

    def _lies_outside_scope(self, name: str, scanned: List[str]) -> bool:
        """Whether layer name lies outside scope (always False without a scope): its pattern matches none of the
        scanned files (scanned: those in scope) but some source file outside scope. Such a layer matches no scanned
        file on purpose, and still classifies the files that imports reach; a layer whose pattern matches scanned
        files that all belong to an earlier layer does not lie outside scope, whatever it matches outside it."""
        if not self.scope:
            return False
        patterns = [pattern for layer in self.config.get("layers") or [] if layer.get("name") == name
                    for pattern in split_patterns(layer.get("pattern", ""))]
        if any(glob_match(pattern, path) for path in scanned for pattern in patterns):
            return False
        if self._files_outside_scope is None:
            self._files_outside_scope = [path for path in self._source_files() if not self.in_scope(path)]
        return any(glob_match(pattern, path) for path in self._files_outside_scope for pattern in patterns)

    # Whether the layers in effect are the built-in defaults (set by Headrace); the scan results whose files
    # _default_layers_unmatched last classified, with its answer: (files, their number, the answer)
    default_layers = False
    _default_layers_seen = None

    def _default_layers_unmatched(self, project_map) -> bool:
        """Whether the layers in effect are the built-in defaults and match none of the files of the scan results
        project_map (a dict, or a callable that gives it, read only when the layers are the defaults); False for
        results without files. Worked out from project_map alone, so a check and skipped_checks answer the same
        whatever an earlier call scanned (AZL-56); the files are classified once per scan results"""
        if not self.default_layers or not self.dep_checker.layers or project_map is None:
            return False
        files = ((project_map() if callable(project_map) else project_map) or {}).get("files")
        if not files:
            return False
        held = self._default_layers_seen
        if held is not None and held[0] is files and held[1] == len(files):
            return held[2]
        unmatched = all(self.dep_checker.layer_of(entry.get("path", "")) == "unknown"
                        for entry in files if isinstance(entry, dict))
        self._default_layers_seen = (files, len(files), unmatched)
        return unmatched

    def _warn_unmatched_layers(self, project_map: Dict):
        """Log a warning once when a configured layer matches none of the scanned files, or every scanned file it
        matches belongs to an earlier layer (most likely a mistyped pattern or a wrong layer order); a layer that lies
        outside scope is left out."""
        if not self.warn_unmatched_layers or not (project_map or {}).get("files"):
            return
        # Once per scan results (a scan snapshot holds one), not once per checked file: classifying every scanned
        # file on every check made the directory mode grow with the square of the number of files
        files = project_map["files"]
        done = self._layers_checked_for
        if done is not None and done[0] is files and done[1] == len(files):
            return
        self._layers_checked_for = (files, len(files))
        scanned = None
        for name in self.dep_checker.unmatched_layers(project_map):
            if name in self._warned_layers:
                continue
            self._warned_layers.add(name)
            if scanned is None:
                scanned = [f.get("path", "") for f in project_map["files"] if isinstance(f, dict)]
            if not self._lies_outside_scope(name, scanned):
                write_log(f"the pattern of layer '{name}' matches none of the scanned files; check rules.yaml",
                          "warning")

    def normalize_path(self, file_path, listed: bool = False) -> Tuple[Optional[str], Optional[Violation]]:
        """Entry path normalization (contract C1): returns (project-relative POSIX path, None) or (None, path-error violation).
        Accepts absolute paths, a ./ prefix, backslash separators, and case variants; a path outside the project
        directory does not raise. With listed (the path of an existing file: check_file), a backslash is a separator
        unless a file of exactly that name exists (listed_slashes, rulings V5 and V5b of 2026-11-13)"""
        if listed:
            text = listed_slashes(file_path, self.project_path)
        else:
            text = "" if file_path is None else str(file_path).replace("\\", "/")
        try:  # a link at the last component is the place it reaches (a file outside: the path finding, as main; N-99)
            named = link_name_in_project if _AS_WRITTEN.get() else to_project_relpath
            return named(self.project_path, text), None
        except PathOutsideProject as e:
            message = str(e)
        except (ValueError, OSError) as e:
            # Paths containing NUL, too long, etc.: a path the file system rejects is also a path error,
            # without raising (the reason carries no absolute path)
            message = f"invalid path: {error_reason(e)}"
        return None, Violation(type="path", severity="error", message=message, file=str(file_path or ""),
                               suggestion="only files inside the project directory are checked")

    def _unusable_target(self, rel: str, refused: Optional[OSError] = None, shown: str = "") -> Optional[Violation]:
        """Whether the path new code is to be written to is usable on the file system: not existing is fine (a new file or
        directory); a file name that is too long, a parent directory without permission, a parent path that is an
        existing file (a.py/x.py), etc. return an error-level path violation (such a file cannot be written).
        Independent of which checks are enabled. A path component longer than MAX_NAME_CHARS characters is too long on
        every common file system and is judged separately, without relying on how the platform reports errors; a parent
        that is a file is likewise judged level by level (see non_directory_parent). refused: the error of a name the
        file system refuses (core_skips._refused_name, AZL-34), its reason when none of the above holds, the violation
        then naming shown (the path as given)"""
        reason = None
        if any(len(part) > MAX_NAME_CHARS for part in rel.split("/")):
            reason = f"file name too long (a single path component exceeds {MAX_NAME_CHARS} characters)"
        else:
            parent = non_directory_parent(self.project_path, rel)
            if parent is not None:
                reason = f"parent path {parent} is a file, not a directory"
            else:
                try:
                    os.lstat(Path(self.project_path) / rel)
                except OSError as e:
                    if e.errno not in (errno.ENOENT, errno.ENOTDIR):  # the directory that cannot be searched, named
                        reason = unsearchable_directory(e, self.project_path) or error_reason(e)
                except ValueError as e:
                    reason = str(e) or type(e).__name__
        if reason is None and refused is not None:
            reason, rel = error_reason(refused), shown
        if reason is None:
            return None
        return Violation(type="path", severity="error", file=rel, message=f"invalid path: {reason}",
                         suggestion=SHORTER_NAME)

    def _directory_target(self, text: str, rel: str) -> Optional[Violation]:
        """New code can only be written into a file: when the path points to a directory (the project root, an existing
        directory, or a link to a directory), or literally denotes a directory (ends in /, /., or /..; see
        directory_form, e.g. a nonexistent newdir/., or ok.py/. which would be normalized to ok.py), return an
        error-level path violation; it must not get the go-ahead as a non-source file, nor as the normalized file
        (consistent with safe_write).
        text is the raw path the caller gave (backslashes already replaced with /); rel is the normalized
        project-relative path."""
        shown = rel if rel not in ("", ".") else "."
        try:
            is_directory = shown == "." or os.path.isdir(Path(self.project_path) / rel)
        except (OSError, ValueError):
            is_directory = False
        form = directory_form(text)
        if is_directory:
            message = f"path is a directory, not a file: {shown}"
        elif form is not None:
            message = f"path ends in {form}, which denotes a directory, not a file: {shown}"
        else:
            return None
        return Violation(type="path", severity="error", file=shown, message=message,
                         suggestion="file_path should be the path of the file the code is to be written to")
