"""
Enforcement policy - the write policy of the enforcement layer: which files safe_write may write (allowed extensions)
and which locations it never writes (the Git directory and config files, the hooks directories, .headrace)

The methods are those of EnforcementLayer (enforcement.py), which lists _EnforcementPolicy among its bases; they are
moved here unchanged, and _write_target is the path phase of safe_write, which returns its refusal instead of
returning from safe_write.
"""

import os
import json
import stat
import time
import unicodedata
from pathlib import Path
from typing import Dict, FrozenSet, Optional, Tuple

from .checkers.base import directory_form, file_extension, is_code_file
from .config import read_config_text
from .utils import PathOutsideProject, error_reason, name_key, resolve_in_project
from .safe_io import GIT_DIR_NAMES
from .git_state import (GIT_AREA, GUARD_AREA, CONFIG_AREA, _keys, _is_hidden, _rel_parts,
                        _lexical_parts, _raw_parts, _entries, _identity, _signature, _git_env_key, _Protected, _GitState, _collect_git_state)


# This tool's own configuration and cache: the guarded caller must not rewrite them
GUARD_DIR_NAME = ".headrace"
GUARD_RULE_FILES = ("rules.yaml", "enforcement.json")
# The area of the baseline file the rules key baseline names (protected wherever it lies)
BASELINE_AREA = "baseline"
ENFORCEMENT_CONFIG = "enforcement.json"
# How long (seconds) git rev-parse / git config results are cached; changes to .git/config, HEAD, the hooks
# directory, etc. invalidate them earlier
GIT_STATE_TTL = 3.0
_monotonic = time.monotonic
_EXEC_BITS = stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH


def link_chain(path: Path) -> list:
    """path, then each link it leads through and the end of the chain, also where the end does not exist (at most 40
    links, a loop ending it): every name by which a write reaches the file at path"""
    chain, current = [Path(path)], Path(os.path.abspath(path))
    for _ in range(40):
        try:
            target = os.readlink(current)
        except (OSError, ValueError):
            break
        current = Path(os.path.normpath(os.path.join(os.path.dirname(current), target)))
        if current in chain:
            break
        chain.append(current)
    return chain


class _EnforcementPolicy:
    """EnforcementLayer's write policy (see enforcement.EnforcementLayer)"""

    def _write_target(self, file_path: Optional[str]) -> Tuple[Optional[Dict], Optional[Path], Optional[str]]:
        """(refusal, project root, project-relative POSIX path) of a write to file_path (backslashes already read as
        /): the refusal (_rejected) of a path outside the project, of one that denotes a directory, or of one the
        write policy does not allow, and None with the root and the path otherwise (part of safe_write)"""
        # Path confinement and the allowlist write policy: even with force, nothing outside the project
        # directory and only plain code files (see _write_policy)
        root = self.project_path.resolve()
        try:
            full_path = resolve_in_project(root, file_path)
        except PathOutsideProject as e:
            return self._rejected(str(file_path), str(e), "path_confinement"), None, None
        except ValueError as e:  # a path the file system cannot use (a NUL character), named as check_file names it
            return self._rejected(str(file_path), f"invalid path: {error_reason(e)}", "path_confinement"), None, None
        requested = file_path
        file_path = full_path.relative_to(root).as_posix()
        from .unsearchable import CANNOT_TELL, presence  # a directory on its way that cannot be searched (IT-1)
        told = presence(full_path, root)
        if told.answer == CANNOT_TELL:  # named as the pre-write check names it, never "error-level violations exist"
            return self._rejected(file_path, f"invalid path: {told.reason}", "path_confinement"), None, None
        # A path that literally denotes a directory (x.py/, newdir/., ok.py/.) cannot be written as a file:
        # normalization strips the ending and the pre-write check sees the normalized path, so reject it here
        # as the caller gave it (as check_new_code does, force included)
        form = directory_form(requested)
        if form is not None:
            shown = file_path or "."
            return (self._rejected(shown, f"path ends in {form}, which denotes a directory, not a file: {shown}",
                                   "directory_path"), None, None)
        from .core_second_opinion_closed import closed_reason, closing_of  # as written and with links resolved (Q5)
        opinion = closing_of(getattr(self.guard, "_checker", None))  # the opinion, or a rules file not loaded
        if opinion is not None:  # a file the second opinion's command names (the lead's ruling of 2026-11-30)
            reason = closed_reason(opinion, root, (os.path.join(root, requested), full_path), file_path)
            if reason:
                return self._rejected(file_path, reason, "second_opinion_command"), None, None
        refusal = self._write_policy(root, full_path, requested)
        if refusal:
            return self._rejected(file_path, *refusal), None, None
        return None, root, file_path

    def _rejected(self, file_path: str, reason: str, rule: str) -> Dict:
        """Result of a refused write (not a quality block: the path is not allowed)"""
        self._emit("on_block", {"file": file_path, "rule": rule})
        from .core_result_json import answer
        return answer("api.safe_write:rejected", None,
                      own={"success": False, "error": reason, "message": reason, "action": "rejected"})

    def _write_policy(self, root_real: Path, full_path: Path, requested: str) -> Optional[Tuple[str, str]]:
        """Allowlist write policy: return (refusal reason, rule name) when the write is not allowed, otherwise None. A write is
        allowed only when all of the following hold (force included; d and e together form the protected-location check):

        a. The file name is a code file (checkers.base.is_code_file, the same rule as the checks); extensions can be
           added by hand under "safe_write": {"allow_extensions": [...]} in .headrace/enforcement.json;
        b. Neither the literal path the caller gave nor the resolved relative path has a component starting with .
           (.git, .headrace, .github, .husky, etc.);
        c. An existing target has no execute bit (git runs only hooks with an execute bit; this also covers hooks in
           nested repositories and in hooksPath);
        d. The target (or, when it does not exist, its nearest existing ancestor) is compared by file identity level by
           level up the ancestor chain and does not lie inside a protected directory;
        e. The listed protected locations are also compared by name (NFC + casefold), as defense in depth;
        f. Git said what it runs and reads, or there is no git program or no repository (git_state.GitUnanswered).
        """
        root_abs = Path(os.path.abspath(self.project_path))
        resolved = _rel_parts(full_path, (root_real,)) or ()
        lexical = _lexical_parts(root_abs, root_real, requested)
        shown = "/".join(lexical if lexical is not None else resolved) or "."
        if lexical is not None and _keys(lexical) != _keys(resolved):
            shown = f"{shown} (actual location {'/'.join(resolved) or '.'})"

        literal_forms = [resolved, _raw_parts(requested)] + ([lexical] if lexical is not None else [])
        if any(_is_hidden(part) for parts in literal_forms for part in parts):
            return (f"refusing to write to a hidden path: {shown} (files or directories whose names start with ., such "
                    f"as .git, {GUARD_DIR_NAME}, .github, and .husky, can only be changed by hand)", "hidden_path")

        forms = [unicodedata.normalize("NFC", "/".join(parts)) for parts in (resolved, lexical) if parts]
        names = [form.rsplit("/", 1)[-1] for form in forms]
        # The project's languages (a file of any of them is code) and the C++ roots of the .h rule
        languages = getattr(self.guard, "languages", None) or getattr(self.guard, "language", None) or "python"
        cpp_roots = getattr(self.guard, "cpp_roots", None)
        others = [name for name, form in zip(names, forms) if not is_code_file(form, languages, cpp_roots)]
        allowed = self._allowed_extensions() if others else frozenset()
        if not names or any(name_key(file_extension(name)) not in allowed for name in others):
            return (f"only code files can be written: {shown} is not a code file (determined by extension, the same rule "
                    "as the checks); to write other file types, a person must add the extensions to "
                    f"{GUARD_DIR_NAME}/{ENFORCEMENT_CONFIG}, for example "
                    '"safe_write": {"allow_extensions": [".md"]}', "file_type")

        try:
            st = os.stat(str(full_path))
        except (OSError, ValueError):
            st = None
        if st is not None and not stat.S_ISDIR(st.st_mode) and st.st_mode & _EXEC_BITS:
            return (f"refusing to overwrite an executable file: {shown} (a file with an execute bit may be run directly "
                    "by Git hooks and the like, and can only be changed by hand)", "executable")

        protected = self._protected(root_abs, root_real)
        reason = self._protected_reason(root_abs, root_real, full_path, resolved, lexical, shown, protected)
        if reason:
            return reason, "protected_path"
        # git did not say which files it runs or reads: this could be one (a place that is known keeps its reason)
        return (protected.unanswered.refusal(shown), "git_cannot_answer") if protected.unanswered else None

    def _allowed_extensions(self) -> FrozenSet[str]:
        """Extensions added by hand under safe_write.allow_extensions in .headrace/enforcement.json (in name_key form, with the
        leading dot).

        Only this one file is read (MCP callers cannot rewrite it), using the same reader as the other enforcement layer
        fields (config.read_config_text: a regular file of at most 1 MB, UTF-8, BOM allowed); nothing is added when it
        cannot be read, is not UTF-8, has the wrong format (including nesting too deep), or has invalid entries (the same
        cases in which the main read warns and refuses the file).
        Entries without an extension ("", ".") are invalid: files without an extension (such as Git hooks) can never be
        written through safe_write.
        """
        try:
            text = read_config_text(Path(os.path.abspath(self.project_path)) / GUARD_DIR_NAME / ENFORCEMENT_CONFIG,
                                    getattr(self, "_rules_files", None))
            config = json.loads(text)
        except (OSError, ValueError, RecursionError):  # RecursionError: JSON nested too deep
            config = None
        section = config.get("safe_write") if isinstance(config, dict) else None
        entries = section.get("allow_extensions") if isinstance(section, dict) else None
        allowed = set()
        for entry in entries if isinstance(entries, list) else ():
            if not isinstance(entry, str):
                continue
            ext = name_key(entry.strip())
            ext = ext if ext.startswith(".") else "." + ext
            body = ext[1:]
            if body and body == body.strip(". ") and not any(ch in body for ch in "./\\:"):
                allowed.add(ext)
        return frozenset(allowed)

    def _protected_reason(self, root_abs: Path, root_real: Path, full_path: Path, resolved: Tuple[str, ...],
                          lexical: Optional[Tuple[str, ...]], shown: str,
                          protected: Optional[_Protected] = None) -> Optional[str]:
        """Return the refusal reason when the target lies in a protected location, otherwise None.

        First by file identity (st_dev, st_ino): an existing target is compared itself; otherwise comparison runs level by
        level up the ancestor chain from the nearest existing ancestor directory, so case, Unicode normalization forms,
        and aliases cannot get around it. Then the listed protected locations are compared by name (once for the literal
        path and once for the resolved path). protected: the locations the caller holds already (asked for here otherwise).
        """
        protected = protected or self._protected(root_abs, root_real)
        path = full_path
        while True:
            identity = _identity(path)
            if identity is not None and identity in protected.identities:
                return self._area_message(protected.identities[identity], shown)
            parent = path.parent
            if parent == path:
                break
            path = parent

        forms = [_keys(resolved)] + ([_keys(lexical)] if lexical is not None else [])
        if self._family_sibling(root_abs, root_real, full_path, forms):
            return self._area_message(CONFIG_AREA, shown)
        for keys in forms:
            if any(key in GIT_DIR_NAMES for key in keys):
                return f"refusing to write to a Git repository directory: {shown} (Git runs the configuration and hooks in it)"
            if GUARD_DIR_NAME in keys:
                return (f"refusing to write to this tool's configuration and cache directory: {shown} "
                        f"({GUARD_DIR_NAME}/ can only be changed by hand)")
        for area_keys, area in protected.areas:
            if any(keys[:len(area_keys)] == area_keys for keys in forms):
                return self._area_message(area, shown)
        return None

    def _family_sibling(self, root_abs: Path, root_real: Path, full_path: Path, forms) -> bool:
        """Whether the target is a file rules.*.yaml (compared by name, NFC + casefold) in the directory of a rules file
        explicitly specified: the family files read beside it and every name that is not read today, so that a
        sibling written now cannot be read later (step D2 of rules per language; design 0.3, section 6, test 9).
        The directory is compared by file identity and by its project-relative components"""
        from .config_files import family_name
        named = [keys for keys in forms if keys and family_name(keys[-1]) is not None]
        if not named:
            return False
        bases = _Protected(root_abs, root_real)
        for config_path in (self._guard_config_path(), self.config_path):
            if not config_path:
                continue
            directory = Path(os.path.abspath(config_path)).parent
            identity = _identity(directory)
            if identity is not None and identity == _identity(full_path.parent) and forms[0] in named:
                return True
            bases.add(directory, CONFIG_AREA)
        return any(keys[:-1] == area for keys in named for area, _ in bases.areas)

    @staticmethod
    def _area_message(area: str, shown: str) -> str:
        if area == GIT_AREA:
            return f"refusing to write to a Git repository directory, hook, or Git config file: {shown} (Git reads or runs it)"
        if area == GUARD_AREA:
            return (f"refusing to write to this tool's configuration and cache directory: {shown} "
                    f"(the location {GUARD_DIR_NAME}/ points to can only be changed by hand)")
        if area == BASELINE_AREA:
            return f"refusing to write to the baseline this tool is using: {shown} (headrace baseline writes it)"
        return f"refusing to write to the rules file this tool is using: {shown} (can only be changed by hand)"

    def _protected(self, root_abs: Path, root_real: Path) -> _Protected:
        """Protected locations: the git part comes from the cached git query result (see _git_state_for); this tool's part is
        collected afresh each time: the .headrace directory, each of its entries, rules.yaml / enforcement.json, and the
        rules files explicitly specified for the Headrace instance and the enforcement layer."""
        protected = _Protected(root_abs, root_real)
        protected.extend(self._git_state_for(root_abs, root_real))
        guard_dir = root_abs / GUARD_DIR_NAME
        protected.add(guard_dir, GUARD_AREA)
        for entry in [*_entries(guard_dir), *(guard_dir / name for name in GUARD_RULE_FILES)]:
            for hop in link_chain(entry):  # each link on the way and the end, also one not there (invariant B)
                protected.add(hop, GUARD_AREA)
        for config_path in (self._guard_config_path(), self.config_path):
            if config_path:
                from .config_files import family_name
                beside = [entry for entry in _entries(Path(os.path.abspath(config_path)).parent)
                          if family_name(entry.name) is not None]  # the family files read beside it
                for entry in [Path(config_path), *beside]:
                    for hop in link_chain(entry):
                        protected.add(hop, CONFIG_AREA)
        # The baseline file the rules key baseline names, wherever it lies in the project (decisions "Batch 3, A10")
        from .baseline import baseline_setting
        baseline = baseline_setting((getattr(getattr(self, "guard", None), "config", None) or {}).get("baseline"))[0]
        if baseline:
            protected.add(root_abs / baseline, BASELINE_AREA)
        return protected

    def _git_state_for(self, root_abs: Path, root_real: Path) -> _Protected:
        """The locations of the git query, its answer cached per enforcement layer instance; one that git did not answer is
        never kept, so the write goes through as soon as git answers again.

        Re-queried when any of the following happens: the project path or a git-related environment variable changed;
        the state (inode, modification time, size) of .git, the repository directory, HEAD, the hooks directory, or a
        config file (including files pulled in via include and the possible locations of the user-level config)
        changed; more than GIT_STATE_TTL seconds have passed since the last query.
        """
        key = (str(root_abs), str(root_real), _git_env_key())
        now = _monotonic()
        state = getattr(self, "_git_state", None)
        if (state is not None and state.key == key and 0 <= now - state.created < GIT_STATE_TTL
                and _signature(state.watched) == state.signature):
            return state.protected
        protected, watched = _collect_git_state(root_abs, root_real)
        self._git_state = None if protected.unanswered else _GitState(
            key=key, created=now, watched=watched, signature=_signature(watched), protected=protected)
        return protected
