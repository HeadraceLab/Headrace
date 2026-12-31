"""
TeamCollaboration - team collaboration

Supports sharing team rules, versioning them and resolving rule conflicts, and records the authors of each
rule.

The data lives in the project's .headrace/team_rules.json and .headrace/rule_history.json.
Construction and read-only operations write no files; writes do not follow symlinks and replace atomically.
When the rules file or the history file cannot be read or its content is invalid, the instance is read-only
(load_error gives the reason), every write operation returns False and the original files stay unchanged.
A write either updates both files or leaves both as they were: if writing the history file fails, the rules
file is restored; if even the restore fails, the instance turns read-only so that later writes cannot overwrite
the rules already on disk with stale in-memory data.
"""

import copy
import errno
import json
import hashlib
import os
from pathlib import Path
from typing import Any, Dict, List, Optional
from datetime import datetime

from .safe_io import path_exists, path_is_dir
from .repository_files import FILE_KINDS, UNPARSED, as_text_mode, load_repository_file
from .utils import error_reason, safe_write_text, verified_dir, write_log, write_text_in_dir
from .team_records import (RuleVersion, TeamRule,  # noqa: F401  (re-exported: moved to team_records)
                           TeamDataError, _require, _is_str_list, _content_problem, _version_from_data, _rule_from_data,
                           _rule_to_data)
from . import team_records

RULES_FILE = ".headrace/team_rules.json"
HISTORY_FILE = ".headrace/rule_history.json"
# Bound by assignment, as before the split: TeamCollaboration._next_version calls VERSION_PATTERN.match(), and on
# Python 3.12 a method call on a name bound by an import compiles differently
VERSION_PATTERN = team_records.VERSION_PATTERN


def _discard_file(path: Path) -> None:
    """Delete the file just written by this operation (symlinks are not followed: os.unlink removes the link
    itself)"""
    os.unlink(path)


def _failure_reason(error: BaseException) -> str:
    return error_reason(error) if isinstance(error, OSError) else (str(error) or type(error).__name__)


def _utf8_text(data: bytes) -> str:
    """The model of a team data file read as text"""
    return data.decode("utf-8")


def _json_value(data: bytes) -> Any:
    """The model of a team data file: its JSON value"""
    return json.loads(data.decode("utf-8"))


def _json_text_value(data: bytes) -> Any:
    """The model of a file of rules to import: its JSON value, its text read as a text-mode open reads it"""
    return json.loads(as_text_mode(data))


class TeamCollaboration:
    """Team collaboration manager"""
    
    def __init__(self, project_path: str = "."):
        self.project_path = Path(project_path)
        if not path_is_dir(self.project_path):
            if path_exists(self.project_path):
                raise NotADirectoryError(errno.ENOTDIR, "project path is not a directory", str(project_path))
            raise FileNotFoundError(errno.ENOENT, "project directory does not exist", str(project_path))
        self.config_dir = self.project_path / ".headrace"
        self.rules_file = self.project_path / RULES_FILE
        self.history_file = self.project_path / HISTORY_FILE
        
        self._rules: Dict[str, TeamRule] = {}
        self._history: List[Dict] = []
        # Why reading the rules or history file failed; when not None the instance is read-only, so incomplete
        # data never overwrites the original files
        self.load_error: Optional[str] = None
        # Why the last export_rules was refused before it wrote (the second opinion closes its path, or the rules file
        # cannot be loaded: core_second_opinion_exports.export_refusal), None when it was not or before any: the caller
        # reads the reason beside the answer False (the designer's words of 2026-12-22, a closure says why)
        self.export_refusal: Optional[str] = None
        
        # Load the data (read-only, creates no files)
        errors = []
        for loader in (self._load_rules, self._load_history):
            try:
                loader()
            except TeamDataError as e:
                errors.append(str(e))
        if errors:
            self.load_error = "; ".join(errors)
            write_log(f"team rules data cannot be read, writes stopped so the original files are not overwritten: "
                      f"{self.load_error}", "warning")
    
    def _read_json(self, rel_path: str) -> Any:
        """Read a JSON file inside the project; return None if it does not exist; raise TeamDataError if it
        cannot be read (symlink, permissions) or cannot be made its JSON value (encoding, syntax, nesting): the one
        load, whose refusal is every exception of the parse"""
        loaded = load_repository_file(self.project_path, rel_path, FILE_KINDS["team_data"], _json_value, form="JSON")
        if loaded.refusal is None:
            return loaded.value
        if isinstance(loaded.refusal.error, FileNotFoundError):
            return None
        if loaded.refusal.kind == UNPARSED:
            raise TeamDataError(loaded.refusal.words())
        raise TeamDataError(f"cannot read {rel_path} ({_failure_reason(loaded.refusal.error)})")
    
    def _load_rules(self):
        """Load the rules"""
        data = self._read_json(RULES_FILE)
        if data is None:
            return
        try:
            _require(isinstance(data, dict), "top level must be an object")
            rules = {name: _rule_from_data(name, rule_data) for name, rule_data in data.items()}
        except TeamDataError as e:
            raise TeamDataError(f"{RULES_FILE} content is invalid: {e}") from None
        self._rules = rules
    
    def _load_history(self):
        """Load the history"""
        data = self._read_json(HISTORY_FILE)
        if data is None:
            return
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise TeamDataError(f"{HISTORY_FILE} content is invalid: must be an array of objects")
        self._history = data
    
    def _commit(self, rules: Dict[str, TeamRule], history: List[Dict]) -> bool:
        """Write the new rules and history to disk, and replace the in-memory data only after both succeed. An
        instance whose load failed refuses to write.

        The rules file is written first, then the history file; if the history file cannot be written, the
        rules file is restored to its content before the write (deleted if it did not exist), so both disk and
        memory stay as they were. If the restore fails too, the instance turns read-only (load_error) and never
        again overwrites the disk with stale in-memory data.
        """
        if self.load_error is not None:
            write_log(f"team rules data cannot be read, refusing to write: {self.load_error}", "warning")
            return False
        try:
            rules_text = json.dumps({name: _rule_to_data(rule) for name, rule in rules.items()},
                                    indent=2, ensure_ascii=False)
            history_text = json.dumps(history, indent=2, ensure_ascii=False)
        except (ValueError, TypeError) as e:
            write_log(f"team rules write failed: {_failure_reason(e)}", "warning")
            return False
        try:
            # The rules file content before the write, for restoring it if writing the history file fails; if it
            # cannot be read, do not write (otherwise a failure could not be undone)
            previous = self._read_text_or_none(RULES_FILE)
            safe_write_text(self.project_path, RULES_FILE, rules_text)
        except (OSError, ValueError) as e:
            write_log(f"team rules write failed: {_failure_reason(e)}", "warning")
            return False
        try:
            safe_write_text(self.project_path, HISTORY_FILE, history_text)
        except (OSError, ValueError) as e:
            reason = _failure_reason(e)
            problem = self._restore_rules_file(previous)
            if problem is None:
                write_log(f"team rules write failed: {HISTORY_FILE} cannot be written ({reason}), {RULES_FILE} restored", "warning")
            else:
                self.load_error = (f"{HISTORY_FILE} cannot be written ({reason}), and {RULES_FILE} cannot be restored "
                                   f"either ({problem}); the two files are inconsistent, writes stopped to avoid "
                                   "overwriting them")
                write_log(f"team rules write failed: {self.load_error}", "warning")
            return False
        self._rules, self._history = rules, history
        return True
    
    def _read_text_or_none(self, rel_path: str) -> Optional[str]:
        """Content of a text file inside the project (symlinks not followed); None if it does not exist; raises
        OSError / ValueError if it cannot be read (UnicodeDecodeError for one not UTF-8)"""
        loaded = load_repository_file(self.project_path, rel_path, FILE_KINDS["team_data"], _utf8_text,
                                      form="UTF-8 text")
        if loaded.refusal is None:
            return loaded.value
        if isinstance(loaded.refusal.error, FileNotFoundError):
            return None
        raise loaded.refusal.error
    
    def _restore_rules_file(self, previous: Optional[str]) -> Optional[str]:
        """Restore the rules file to its content before the write (if it did not exist, delete the file just
        written); return None on success, or the reason on failure"""
        try:
            if previous is None:
                _discard_file(verified_dir(self.project_path, self.config_dir) / Path(RULES_FILE).name)
            else:
                safe_write_text(self.project_path, RULES_FILE, previous)
        except (OSError, ValueError) as e:
            return _failure_reason(e)
        return None
    
    def _calculate_hash(self, content: Dict) -> str:
        """Compute the content hash"""
        content_str = json.dumps(content, sort_keys=True)
        return hashlib.sha256(content_str.encode()).hexdigest()[:16]
    
    @staticmethod
    def _valid_arguments(name, content, author, tags=None) -> bool:
        problem = _content_problem(content)
        if problem is None and not (isinstance(name, str) and name):
            problem = "rule name must be a non-empty string"
        if problem is None and not isinstance(author, str):
            problem = "author must be a string"
        if problem is None and tags is not None and not _is_str_list(tags):
            problem = "tags must be an array of strings"
        if problem is not None:
            write_log(f"invalid team rule arguments: {problem}", "warning")
            return False
        return True
    
    def _new_rule(self, name: str, description: str, content: Dict, author: str, tags: List[str]) -> TeamRule:
        version = RuleVersion(
            version="1.0.0",
            content=copy.deepcopy(content),
            author=author,
            timestamp=datetime.now().isoformat(),
            hash=self._calculate_hash(content),
            description="initial version",
        )
        return TeamRule(name=name, description=description, versions=[version], current_version="1.0.0",
                        authors=[author], tags=list(tags or []))
    
    @staticmethod
    def _history_entry(action: str, name: str, version: str, author: str) -> Dict:
        return {
            "action": action,
            "rule": name,
            "version": version,
            "author": author,
            "timestamp": datetime.now().isoformat(),
        }
    
    def create_rule(self, name: str, description: str, content: Dict, 
                    author: str, tags: List[str] = None) -> bool:
        """Create a rule
        
        Args:
            name: rule name
            description: rule description
            content: rule content (an object that can be serialized to JSON)
            author: author
            tags: tags
            
        Returns:
            Whether it succeeded (False if the rule already exists, an argument is invalid, the data is
            read-only or the write fails)
        """
        if not self._valid_arguments(name, content, author, tags) or not isinstance(description, str):
            return False
        if name in self._rules:
            return False
        rules = dict(self._rules)
        rules[name] = self._new_rule(name, description, content, author, tags)
        return self._commit(rules, self._history + [self._history_entry("create", name, "1.0.0", author)])
    
    @staticmethod
    def _next_version(rule: TeamRule) -> Optional[str]:
        """The next patch version after the current version, skipping version numbers already used; None when
        the current version is not of the form x.y.z"""
        match = VERSION_PATTERN.match(rule.current_version)
        if match is None:
            return None
        major, minor, patch = (int(part) for part in match.groups())
        used = {v.version for v in rule.versions}
        candidate = f"{major}.{minor}.{patch + 1}"
        while candidate in used:
            patch += 1
            candidate = f"{major}.{minor}.{patch + 1}"
        return candidate
    
    def update_rule(self, name: str, content: Dict, author: str, 
                    description: str = "") -> bool:
        """Update a rule
        
        Args:
            name: rule name
            content: new content (an object that can be serialized to JSON)
            author: author
            description: description of the update
            
        Returns:
            Whether it succeeded (False if the rule does not exist, an argument is invalid, the version number
            cannot be incremented, the data is read-only or the write fails)
        """
        if name not in self._rules or not self._valid_arguments(name, content, author):
            return False
        if not isinstance(description, str):
            return False
        
        rule = copy.deepcopy(self._rules[name])
        new_version = self._next_version(rule)
        if new_version is None:
            write_log(f"version number of rule {name} is not of the form x.y.z, cannot increment: {rule.current_version}", "warning")
            return False
        if VERSION_PATTERN.match(new_version) is None:  # the next read would refuse the file: never written (12-8)
            write_log(f"version number of rule {name} cannot be incremented: the next patch after "
                      f"{rule.current_version} is larger than a part of a version number may be "
                      f"(at most {team_records.VERSION_PART_LARGEST})", "warning")
            return False
        
        rule.versions.append(RuleVersion(
            version=new_version,
            content=copy.deepcopy(content),
            author=author,
            timestamp=datetime.now().isoformat(),
            hash=self._calculate_hash(content),
            description=description,
        ))
        rule.current_version = new_version
        if author not in rule.authors:
            rule.authors.append(author)
        
        rules = dict(self._rules)
        rules[name] = rule
        return self._commit(rules, self._history + [self._history_entry("update", name, new_version, author)])
    
    def get_rule(self, name: str) -> Optional[Dict]:
        """Get a rule"""
        if name not in self._rules:
            return None
        
        rule = self._rules[name]
        current_version = next(
            (v for v in rule.versions if v.version == rule.current_version),
            rule.versions[-1] if rule.versions else None
        )
        
        return {
            "name": rule.name,
            "description": rule.description,
            "current_version": rule.current_version,
            "content": copy.deepcopy(current_version.content) if current_version else {},
            "authors": list(rule.authors),
            "tags": list(rule.tags),
            "versions_count": len(rule.versions),
        }
    
    def list_rules(self, tag: Optional[str] = None) -> List[Dict]:
        """List the rules"""
        rules = []
        
        for name, rule in self._rules.items():
            if tag and tag not in rule.tags:
                continue
            
            rules.append({
                "name": rule.name,
                "description": rule.description,
                "current_version": rule.current_version,
                "authors": list(rule.authors),
                "tags": list(rule.tags),
                "versions_count": len(rule.versions),
            })
        
        return rules
    
    def get_history(self, rule_name: Optional[str] = None, 
                    limit: int = 50) -> List[Dict]:
        """Get history: the most recent limit entries (an empty list when limit is not greater than 0)"""
        if not isinstance(limit, int) or limit <= 0:
            return []
        history = self._history
        
        if rule_name:
            history = [h for h in history if h.get("rule") == rule_name]
        
        return [dict(h) for h in history[-limit:]]
    
    def resolve_conflict(self, name: str, version1: str, version2: str, 
                         resolution: str, author: str) -> bool:
        """Resolve a rule conflict
        
        Args:
            name: rule name
            version1: version 1
            version2: version 2
            resolution: resolution (accept1, accept2, merge)
            author: who resolves it
            
        Returns:
            Whether it succeeded
        """
        if name not in self._rules:
            return False
        
        rule = self._rules[name]
        
        # Find the two versions
        v1 = next((v for v in rule.versions if v.version == version1), None)
        v2 = next((v for v in rule.versions if v.version == version2), None)
        
        if not v1 or not v2:
            return False
        
        # Merge the content
        if resolution == "accept1":
            merged_content = v1.content
        elif resolution == "accept2":
            merged_content = v2.content
        elif resolution == "merge":
            if not isinstance(v1.content, dict) or not isinstance(v2.content, dict):
                return False
            # Simple merge: v2 overrides v1
            merged_content = {**v1.content, **v2.content}
        else:
            return False
        
        # Create a new version
        return self.update_rule(
            name, 
            merged_content, 
            author, 
            f"resolve conflict: {version1} + {version2}"
        )
    
    def export_rules(self, output_path: str) -> bool:
        """Export the rules to the location given by the caller (temporary file in the same directory + atomic
        replace; when the target is a symlink, the link itself is replaced). On a read-only instance (load_error
        set) this returns False like every other write operation, and the target file is neither created nor
        rewritten."""
        self.export_refusal = None
        if self.load_error is not None:
            write_log(f"team rules data cannot be read, refusing to export: {self.load_error}", "warning")
            return False
        from .core_second_opinion_exports import export_refusal  # it asks first, as every writer (invariant 3)
        self.export_refusal = export_refusal(self.project_path, output_path, "team rules export")
        if self.export_refusal is not None:
            return False
        try:
            data = {
                "rules": {
                    name: {
                        "description": rule.description,
                        "current_version": rule.current_version,
                        "content": next(
                            (v.content for v in rule.versions if v.version == rule.current_version),
                            {}
                        ),
                        "authors": rule.authors,
                        "tags": rule.tags,
                    }
                    for name, rule in self._rules.items()
                },
                "exported_at": datetime.now().isoformat(),
            }
            target = Path(output_path)
            write_text_in_dir(target.parent, target.name, json.dumps(data, indent=2, ensure_ascii=False))
            return True
        except (OSError, ValueError, TypeError) as e:
            reason = error_reason(e) if isinstance(e, OSError) else (str(e) or type(e).__name__)
            write_log(f"team rules export failed: {reason}", "warning")
            return False
    
    def import_rules(self, input_path: str, author: str) -> bool:
        """Import rules: import only if every rule in the file is valid (existing rules with the same name are not
        overwritten), in a single write"""
        if self.load_error is not None:
            write_log(f"team rules data cannot be read, refusing to import: {self.load_error}", "warning")
            return False
        loaded = load_repository_file(None, input_path, FILE_KINDS["named_input"], _json_text_value, form="JSON")
        if loaded.refusal is not None:
            write_log(f"team rules import failed: {_failure_reason(loaded.refusal.error)}", "warning")
            return False
        data = loaded.value
        
        entries = data.get("rules", {}) if isinstance(data, dict) else None
        if not isinstance(entries, dict):
            write_log("team rules import failed: rules must be an object", "warning")
            return False
        
        rules = dict(self._rules)
        history = list(self._history)
        for name, rule_data in entries.items():
            if not isinstance(rule_data, dict):
                write_log(f"team rules import failed: rule {name} must be an object", "warning")
                return False
            description = rule_data.get("description", "")
            content = rule_data.get("content", {})
            tags = rule_data.get("tags", [])
            if not isinstance(description, str) or not self._valid_arguments(name, content, author, tags):
                write_log(f"team rules import failed: rule {name} has invalid content", "warning")
                return False
            if name not in rules:
                rules[name] = self._new_rule(name, description, content, author, tags)
                history.append(self._history_entry("create", name, "1.0.0", author))
        
        if len(rules) == len(self._rules):
            return True
        return self._commit(rules, history)
