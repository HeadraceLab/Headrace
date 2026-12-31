"""The naming part of the core checker (a mixin of CoreChecker): the path of a check_naming call read as a language
name (Q6 ruling 2 of 2026-11-25: never refused, the extension choosing the language), the language its names are
checked in, and why none are checked (the notes of naming_skips and the not-checked mark of the check_naming tool)."""
import ntpath
import os
import posixpath
from typing import List, Optional, Tuple

from .checkers.base import file_extension, is_generated, strip_bom
from .core_findings import KIND
from .core_skips import not_checked_summary
from .core_unclosed import unclosed_naming_note
from .skip_notes import GENERATED_FILE_SKIPS


def lexical_rel(project_path, text: str) -> Optional[str]:
    """The project-relative POSIX path text (with / as its separator) names lexically, without looking at the file
    system: an absolute path under the project root (as given or resolved) made relative, a relative path normalised;
    "." for the root; None for a path that lies outside the root (.. above it, or absolute elsewhere)"""
    if posixpath.isabs(text) or ntpath.splitdrive(text)[0]:
        for base in dict.fromkeys((os.path.abspath(project_path), os.path.realpath(project_path))):
            base = base.replace("\\", "/").rstrip("/")
            if text == base or text.startswith(base + "/"):
                text = text[len(base):].lstrip("/") or "."
                break
        else:
            return None
    rel = posixpath.normpath(text)
    return None if rel == ".." or rel.startswith("../") else rel



class _CoreNaming:
    """The naming methods of CoreChecker: the reading of a check_naming path and the notes of its skipped check"""

    def _naming_path(self, file_path) -> Tuple[str, Optional[Tuple[str, str]], bool]:
        """(name, left_out, inside) of a check_naming path read as a language name (Q6 ruling 2 of 2026-11-25: never
        refused, no normalize_path and no _refused_name): the text with a backslash as a separator, relative to the
        project root when it lies under the root lexically (inside), else its file name (a directory outside the
        project means nothing to the checks, and an absolute path is not shown); left_out, (note, summary) when the
        project leaves the file out or exempts it from the naming check (_left_out, the naming exemption; AZL-30), for
        a path inside that names no directory (a directory gets naming_skips' answer, AZL-27); a path the file system
        cannot look up gets no note"""
        text = str(file_path).replace("\\", "/")
        rel = lexical_rel(self.project_path, text)
        if rel is None:
            return posixpath.basename(text), None, False
        try:
            if self._directory_target(text, rel) is not None:
                return rel, None, True
            left_out = self._said_left_out(rel)
            reason = None if left_out is not None else self.partly_exempt(rel).get(KIND.naming)
        except (OSError, ValueError):
            return rel, None, True
        if reason is not None:
            from .config_exemptions import exempt_notes
            note = exempt_notes({KIND.naming: reason}, [])[0]
            left_out = note, not_checked_summary(note, rel)
        return rel, left_out, True

    def naming_target(self, code: str, file_path: str = "") -> Tuple[str, Optional[str], Optional[Tuple[str, str]]]:
        """(name, language, mark) of a check_naming call: the name its checks see, the language this decides for it
        (None when it decides none: the project leaves the file out, _naming_path, or its extension names no language
        the project checks, _unchecked_note), and (note, summary) when no naming check runs: those two, or code that is
        generated, whose language is still given (its scan entry's verdict on a name too heavy to walk holds, as
        check_file takes it). The names are checked exactly when mark is None. A name with no extension that lies
        outside the project, blanks and no path take the project language"""
        rel, language = "", self.language
        if file_path is not None and str(file_path).strip():
            rel, left_out, inside = self._naming_path(file_path)
            if left_out is not None:
                return rel, None, left_out
            language = self.language_of(rel) or (None if inside or file_extension(rel) else self.language)
            if language is None:
                return rel, None, self._unchecked_mark(rel)
        if is_generated(strip_bom(code), language, rel):
            note = GENERATED_FILE_SKIPS[0]
            return rel, language, (note, not_checked_summary(note, rel) if rel else f"⏭️ not checked, {note}")
        return rel, language, None

    def naming_skips(self, code: str, file_path: str = "") -> List[str]:
        """The skipped_checks notes of a check_naming call with the same arguments (AZL-27): the note of naming_target's
        mark when no naming check runs (a file the project leaves out or exempts from naming, AZL-30; a path that names
        no language the project checks; generated code), the naming note of code whose brackets or quoting do not close
        (core_unclosed), and none when the names are checked"""
        rel, language, mark = self.naming_target(code, file_path)
        if mark is not None:
            return [mark[0]]
        return unclosed_naming_note(strip_bom(code), language, rel)  # code whose brackets or quoting do not close (AZL-31)
