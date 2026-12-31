"""
Enforcement layer: a write gate on top of the MCP tools that keeps code written into the project up to standard.

    - Pre-write check (pre-write rules): blocks or warns when the risk reaches a threshold;
    - Post-write recheck (post-write rules): warns only, never blocks;
    - Rules come from .headrace/enforcement.json (or, when it does not exist, the enforcement section of
      .headrace/rules.yaml; both can only be edited by hand); the default rules apply when there is no valid rule;
    - When enabled from the same source is false, nothing is blocked on quality grounds (pre-write blocks become
      warnings); the path and write-safety policies are unaffected;
    - The go-ahead threshold (go_ahead of pre_flight_check) is read from the same source: the lowest threshold among
      the valid, blocking pre-write rules (config.go_ahead_threshold_of), so code that pre_flight_check lets through
      is never blocked by one of the rules here.
"""

import copy
import dataclasses
import os  # noqa: F401  (still offered by enforcement)
import weakref
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from dataclasses import asdict, dataclass, field

from .baseline import counted
from .checkers.base import directory_form, file_extension, is_code_file  # noqa: F401  (still offered by enforcement)
from .core_result_json import CUTS_BEFORE, OTHER_NAME, Listed, answer
from .core_findings import WRITE_TIME, cap_setting
from .core_second_opinion import absent_words, carrying, decides_words
from .core_score import DUPLICATION_MAX_SCORE, SIZE_MAX_SCORE, points_sum_text
from .core_not_checked import NOT_CHECKED_SAID as _NOT_CHECKED_SAID  # the block's sentence, shared with pre-commit
from .core_not_checked import not_asked_words
from .core_not_checked import passed_outside_the_rules
from .config import (
    _enforcement_warnings, enforcement_config_path, go_ahead_threshold_of, load_enforcement_config,
    load_enforcement_rules, rule_problem,
)
from .config import read_config_text  # noqa: F401  (still offered by enforcement)
from .config_files import rules_files
from pathlib import Path

from contextlib import nullcontext

from .core_scope import names_as_written
from .utils import safe_write_text, link_name_in_project
from .unsearchable import project_or_refused
from .utils import PathOutsideProject, resolve_in_project  # noqa: F401  (still offered by enforcement)
from .utils import MAX_CONFIG_BYTES, name_key, read_small_file  # noqa: F401  (still offered by enforcement)
from .git_config import (_MAX_CONFIG_BYTES, _MAX_INCLUDE_DEPTH,  # noqa: F401  (re-exported: moved to git_config)
                         _MAX_CONFIG_FILES, _read_small_file, _line_end, _is_key_char, _read_header, _ESCAPES,
                         _read_value, _git_config_entries, _include_target, _scan_git_configs, _listed_config, _unique)
from .git_state import (GIT_AREA, GUARD_AREA, CONFIG_AREA,  # noqa: F401  (re-exported: moved to git_state)
                        _GIT_ENV_NAMES, _keys, _is_hidden, _rel_parts,
                        _lexical_parts, _raw_parts, _run_git, _entries, _gitdir_from_file, _identity, _stat_key,
                        _signature, _git_env_key, _global_config_candidates, _Protected, _GitState, _collect_git_state,
                        _describe_write_error)
from .enforcement_policy import (GUARD_DIR_NAME,  # noqa: F401  (re-exported: moved to enforcement_policy)
                                 GUARD_RULE_FILES, ENFORCEMENT_CONFIG, GIT_STATE_TTL, _monotonic, _EXEC_BITS)
from .enforcement_policy import _EnforcementPolicy
from .config_enforcement_keys import DEFAULT_RULE_ENTRIES
from .enforcement_status import _EnforcementStatus


@dataclass
class EnforcementRule:
    """One enforcement rule"""
    name: str
    description: str
    check_type: str  # "pre-write" or "post-write"
    threshold: int = 60  # risk score threshold
    blocking: bool = True  # whether to block the operation
    auto_fix: bool = False  # whether to fix automatically


# Whether an enforcement rule is valid: shares config.rule_problem with the go-ahead threshold (both read the same
# configuration and accept the same rules)
_rule_problem = rule_problem


def _rule_from_config(entry: Any) -> Optional[EnforcementRule]:
    """One enforcement rule from the configuration; None when invalid (see _rule_problem for why). description may be
    omitted; unknown keys are ignored."""
    if _rule_problem(entry) is not None:
        return None
    return EnforcementRule(name=entry["name"], description=entry.get("description", ""),
                           check_type=entry["check_type"], threshold=entry.get("threshold", 60),
                           blocking=entry.get("blocking", True), auto_fix=entry.get("auto_fix", False))


@dataclass
class EnforcementResult:
    """Result of an enforcement check"""
    passed: bool
    message: str
    risk_score: int = 0
    violations: List[Dict] = field(default_factory=list)
    action_taken: str = ""  # "blocked", "warned", "passed", or "not_checked" for a file nothing looked at
    # The checks that did not run for the file, as the check result lists them
    skipped_checks: List[str] = field(default_factory=list)
    # The verdict of the check result the enforcement result came from, as check_file gives it
    go_ahead: Optional[bool] = None
    summary: str = ""
    risk_level: str = ""
    # The points each violation type adds to risk_score, as the check result gives them (core_score.score_points)
    score_points: Dict[str, int] = field(default_factory=dict)
    # Why the check result does not pass (its block_reason); None when it passes
    block_reason: Optional[str] = None
    # The file and the limits it was checked against, as the check result gives them (step 2 of the result design)
    file: str = ""
    thresholds: Dict[str, Any] = field(default_factory=dict)
    # How the check read the file (CheckResult.analysis_mode); None when no check ran for it
    analysis_mode: Optional[str] = None


# The attributes of the dataclass; a value of the layout that is none of them (the baseline counts, a slot added to the
# result's layout) is set as an attribute of its own
_DECLARED = {item.name for item in dataclasses.fields(EnforcementResult)}
# The status of a result no check ran for: its summary starts with this mark (not checked, exempt)
_NOT_CHECKED = "⏭️"


def _not_checked(result) -> bool:
    return (getattr(result, "summary", "") or "").startswith(_NOT_CHECKED)


# What the block or the warning of a rule adds when no check ran for the file: a rule whose threshold is 0 acts on
# every write, and "risk 0/100" must not read as a verdict there (the designer's note of 2026-11-29 on that reading)


def _said(result, message: str) -> str:
    """message, ending with _NOT_CHECKED_SAID when no check ran for the file of result, and with the words of a
    second opinion that decides the verdict (core_second_opinion.decides_words; the designer's answer 40)"""
    said = message + _NOT_CHECKED_SAID if _not_checked(result) else message
    said = said if decides_words(result) and decides_words(result) in said else said + decides_words(result)
    return said if absent_words(result) in said else said + absent_words(result)


def _outcome(result, layout: str, passed: bool, message: str, action_taken: str = "") -> EnforcementResult:
    """The enforcement result of a check result: the verdict (passed, message, action_taken) with the attributes the
    layout (core_result_layouts) takes from the check result; the baseline counts, when the layout gives them, as the
    attribute baseline (design ruling 6), and so every value the dataclass does not declare"""
    fields = answer(layout, result)
    extra = {key: fields.pop(key) for key in list(fields) if key not in _DECLARED}
    outcome = EnforcementResult(passed=passed, message=message, action_taken=action_taken, **fields)
    for key, value in extra.items():
        setattr(outcome, key, value)
    return outcome


def _blocked(pre_result: EnforcementResult, other: Optional[Dict[str, Listed]] = None) -> Dict:
    """Result of a write the pre-write check blocked (part of EnforcementLayer.safe_write); other: _other_name's"""
    return answer("api.safe_write:blocked", pre_result,
                  own={"success": False, "message": pre_result.message, "action": "blocked"},
                  context={"check": pre_result, **(other or {})})


class EnforcementLayer(_EnforcementPolicy, _EnforcementStatus):
    """Enforcement layer: checks against the rules before and after a file is written."""
    
    DEFAULT_RULES = [EnforcementRule(**entry) for entry in DEFAULT_RULE_ENTRIES]
    
    def __init__(self, project_path: str = ".", config_path: str = None, guard=None):
        self.project_path = project_or_refused(project_path)  # one whose contents cannot be told: refused (IT-2)
        # The file a caller named, else the one found now: the source of the layer's own read (_own); with a guard
        # that holds a configuration, config_path is the file of that configuration's read (the config_path property)
        self._config_path = config_path or self._find_config()
        # The record of the rules file a person named, which every reader of this configuration asks (the lead's ruling
        # 3 of w74): the guard's configuration when one is given; else this layer's own config_path when the caller
        # named one (rules_files records it as given); else none, as nobody named a file on that road
        manager = getattr(guard, "_config_manager", None)
        self._rules_files = manager.files_in_use if manager is not None else (
            rules_files(config_path, self.project_path) if config_path else None)
        # Record of enforcement configuration warnings (see config._warn_enforcement): this instance and the Headrace it
        # creates each read the same configuration, and each warning is logged only once
        self._enforcement_warned: set = set()
        # The rules and enabled (design K1, line A2, row 12-3): a fact of the guard's configuration (its
        # ConfigManager.enforcement_settings, the one read its go-ahead threshold comes from), so a guard given later
        # (get_enforcement, an MCP session's retry) brings its own; the layer's own read only where the caller named a
        # file (config_path, docs/API.md) or the guard holds no configuration (a stand-in). A value set in code (a list
        # or enabled assigned, or the read list changed in place) is kept for the layer's life: a gate set in code never
        # loosens when the guard changes (the lead's ruling on k1a2-2)
        self._named_config = config_path is not None
        self._own_settings: Optional[Dict[str, Any]] = None
        self._read_for: Any = None  # the configuration the held rules and enabled were taken from
        self._held: Optional[Tuple[List[EnforcementRule], bool]] = None
        self._taken: List[EnforcementRule] = []  # a copy of the rules as read, to tell a change made in place
        self._set_rules: Optional[List[EnforcementRule]] = None  # set in code: kept for the layer's life
        self._set_enabled: Optional[bool] = None
        if self._named_config:
            self._own()  # read now, as before: its warnings are logged at the making of the layer
        # When the caller (the MCP server) supplies guard, the enforcement layer and pre_flight_check share
        # the same configuration and language
        self._guard = guard
        self._external_guard = guard is not None
        self._git_state: Optional[_GitState] = None  # cache of git query results (see _git_state_for)
        self._callbacks: Dict[str, List[Callable]] = {
            "before_write": [],
            "after_write": [],
            "on_block": [],
            "on_warn": [],
        }
    
    @property
    def config_path(self) -> Optional[str]:
        """The file the rules and enabled in effect come from, from the same source as they (_settings_now, k1a2-1): the
        file a caller named; else the file the guard's configuration read its enforcement settings from
        (ConfigManager.enforcement_source), so a guard given later brings its own; else (a guard without a
        configuration) the file found when the layer was made"""
        manager = None if self._named_config else getattr(self.guard, "_config_manager", None)
        return manager.enforcement_source() if manager is not None else self._config_path

    def _find_config(self) -> Optional[str]:
        """Enforcement layer configuration file: .headrace/enforcement.json, otherwise .headrace/rules.yaml (the same source as
        the go-ahead threshold; see config.enforcement_config_path)"""
        path = enforcement_config_path(self.project_path)
        return str(path) if path is not None else None
    
    def _load_rules(self, entries: Optional[List[Dict]] = None) -> List[EnforcementRule]:
        """Enforcement rules: the valid enforcement.rules in the configuration file (enforcement.json or rules.yaml),
        read now when entries is not given.

        Reading and rule-by-rule validation are in config.load_enforcement_config (shared with the go-ahead threshold:
        non-blocking read, at most 1 MB, invalid rules skipped with a warning); the default rules apply when the file
        cannot be read, fails to parse, has the wrong format, or contains no valid rule.
        Each instance gets its own copy of the default rules: modifying one instance's rules in place affects neither
        the class attribute DEFAULT_RULES nor other instances.
        """
        if entries is None:
            entries = load_enforcement_rules(self._config_path, self._rules_files)
        rules = [_rule_from_config(entry) for entry in entries]
        return rules if rules else copy.deepcopy(self.DEFAULT_RULES)
    
    @property
    def go_ahead_threshold(self) -> float:
        """Go-ahead threshold: the lowest threshold among the valid, blocking pre-write rules in effect; the default 60 when
        there are none. Computed by the same function as ConfigManager.get_go_ahead_threshold (config.go_ahead_threshold_of)."""
        return go_ahead_threshold_of(asdict(rule) for rule in self.rules)
    
    def _own(self) -> Dict[str, Any]:
        """The settings of this layer's own config_path, read once (config.load_enforcement_config)"""
        if self._own_settings is None:
            with _enforcement_warnings(self._enforcement_warned):
                self._own_settings = load_enforcement_config(self._config_path, self._rules_files)
        return self._own_settings

    def _settings_now(self) -> Tuple[List[EnforcementRule], bool]:
        """(rules, enabled) in effect: taken again whenever the configuration they come from is another than the one
        they were taken from (the guard changed)"""
        manager = None if self._named_config else getattr(self.guard, "_config_manager", None)
        source = manager if manager is not None else self
        if self._held is None or self._read_for is not source:
            if self._held is not None and self._set_rules is None and self._held[0] != self._taken:
                self._set_rules = self._held[0]  # the read list was changed in place: a value set in code
            settings = manager.enforcement_settings() if manager is not None else self._own()
            rules = self._load_rules(settings["rules"])
            self._taken = copy.deepcopy(rules)
            self._held, self._read_for = (rules, settings["enabled"]), source
        rules, enabled = self._held
        return (rules if self._set_rules is None else self._set_rules,
                enabled if self._set_enabled is None else self._set_enabled)

    @property
    def rules(self) -> List[EnforcementRule]:
        """The enforcement rules in effect (see _settings_now); a list assigned here, or the list changed in place, is
        kept for the layer's life"""
        return self._settings_now()[0]

    @rules.setter
    def rules(self, value: List[EnforcementRule]) -> None:
        self._set_rules = value

    @property
    def enabled(self) -> bool:
        """enforcement.enabled in effect: when False, the pre-write check does not block on quality grounds (blocks
        become warnings and safe_write writes as usual); the path and write-safety policies (_write_policy, etc.)
        are unaffected. A value assigned here is kept for the layer's life"""
        return self._settings_now()[1]

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._set_enabled = value  # kept for the layer's life

    @property
    def guard(self):
        """The Headrace instance used for checks: the one the caller supplied, or one created lazily from the project's
        own configuration"""
        if self._guard is None:
            from .guard import Headrace
            with _enforcement_warnings(getattr(self, "_enforcement_warned", set())):
                self._guard = Headrace(str(self.project_path))
        return self._guard
    
    @guard.setter
    def guard(self, value):
        """Switch to another Headrace instance; None reverts to an instance created from the project's own configuration"""
        self._guard = value
        self._external_guard = value is not None
    
    def register_callback(self, event: str, callback: Callable):
        """Register a callback
        
        Args:
            event: event type (before_write, after_write, on_block, on_warn)
            callback: the callback function
        """
        if event in self._callbacks:
            self._callbacks[event].append(callback)
    
    def _emit(self, event: str, data: Dict):
        """Fire an event"""
        for callback in self._callbacks.get(event, []):
            try:
                callback(data)
            except Exception:
                pass
    
    def check_before_write(self, file_path: str, content: str) -> EnforcementResult:
        """Pre-write check: blocks when the check does not give the go-ahead or a blocking rule's threshold is reached; warns
        when a non-blocking rule's threshold is reached. When the enforcement layer is disabled (enabled is False), cases
        that would block become warnings (passed is True, action_taken is warned)."""
        result = self.guard.check_new_code(file_path, content)
        outcome = _outcome(result, "api.check_before_write", True, "")
        outcome.passed, outcome.message, outcome.action_taken = self._judge_before_write(file_path, result,
                                                                                         outcome.violations)
        return outcome

    def _judge_before_write(self, file_path: str, result, violations: List[Dict]) -> Tuple[bool, str, str]:
        """The pre-write verdict on the check result of the content (part of check_before_write): passed, the message
        and the action taken; violations are the answer's list, every finding with its baseline mark (the designer's
        answer 4 A), which the on_block data carries"""
        # No rule acts on a file outside the scope, alone as in its directory (the designer's answer Q6 B)
        pre_write_rules = [] if passed_outside_the_rules(result) else [r for r in self.rules
                                                                       if r.check_type == "pre-write"]
        warned_rules = [r for r in pre_write_rules if result.risk_score >= r.threshold and not r.blocking]
        
        block = self._block_reason(result, pre_write_rules)
        if block is not None:
            rule_name, reason = block
            if not getattr(self, "enabled", True):
                self._emit("on_warn", {"file": file_path, "risk_score": result.risk_score, "rule": rule_name})
                return True, f"enforcement layer disabled (enforcement.enabled is false), not blocking: {reason}", "warned"
            self._emit("on_block", {"file": file_path, "risk_score": result.risk_score, "rule": rule_name, "violations": violations})
            return False, reason, "blocked"
        
        if warned_rules:
            rule = warned_rules[0]
            self._emit("on_warn", {"file": file_path, "risk_score": result.risk_score, "rule": rule.name})
            return True, _said(result, f"code quality warning: risk {result.risk_score}/100 reaches the warning "
                                       f"threshold {rule.threshold} of rule {rule.name}"), "warned"
        
        # A result for which no check ran has a summary that starts with ⏭️ (not checked, exempt): it is the message
        # and the status is not_checked, so "passes" never stands for a file nothing looked at (decision D8, Part B 9)
        if _not_checked(result):
            return True, result.summary, "not_checked"
        return True, f"code quality passes: risk {result.risk_score}/100", "passed"
    
    @staticmethod
    def _block_reason(result, pre_write_rules: List[EnforcementRule]) -> Optional[Tuple[str, str]]:
        """Return (rule name, block reason) when the pre-write check should block, otherwise None.

        The check verdict (go_ahead and error-level violations) applies the same way at every gate; the go-ahead
        threshold is the lowest threshold among the blocking pre-write rules (config.go_ahead_threshold_of), so reaching
        a blocking rule's threshold also withholds the go-ahead, and the reason names that rule.
        The rule name go_ahead means the check did not give the go-ahead (an error-level violation, or a risk score not
        below the go-ahead threshold with no specific blocking rule)."""
        score = result.risk_score
        if any(getattr(v, "severity", None) == "error" and counted(v) for v in result.violations):
            return "go_ahead", _said(result, f"check does not pass (error-level violations exist): risk {score}/100")
        # The sum of the points the score is made of (ruling A6 of 2026-11-20)
        points = points_sum_text(dict(getattr(result, "score_points", None) or {}), result.violations)
        clause = f": {points}" if points else ""
        blocked_rules = [r for r in pre_write_rules if score >= r.threshold and r.blocking]
        if blocked_rules:
            rule = blocked_rules[0]
            detail = f" ({rule.description})" if rule.description else ""
            return rule.name, _said(result, f"code quality below standard: risk {score}/100 reaches the threshold "
                                            f"{rule.threshold} of rule {rule.name}{detail}{clause}")
        if not result.go_ahead:
            return "go_ahead", _said(result, "check does not pass (risk score not below the pass threshold): risk "
                                             f"{score}/100{clause}")
        return None
    
    def check_after_write(self, file_path: str) -> EnforcementResult:
        """Post-write recheck of the written file, made after every write (the designer's answer 3 A): warns (never
        blocks) when the check of the written file does not pass (AZL-28), and when a post-write rule's threshold is
        reached, which is how a file that passes also warns; passed is always True

        Args:
            file_path: path of the written file (relative to the project root)

        Returns:
            EnforcementResult
        """
        # Check the file as written; no rule acts on a file outside the scope (the designer's answer Q6 B)
        result = self.guard.check_file(file_path)
        post_write_rules = [] if passed_outside_the_rules(result) else [r for r in self.rules
                                                                        if r.check_type == "post-write"]
        
        # Whether any rule's threshold is reached (post-write never blocks)
        for rule in post_write_rules:
            if result.risk_score >= rule.threshold:
                return self._recheck_warned(file_path, result, rule.name, _said(
                    result, f"post-write recheck warning: risk {result.risk_score}/100 reaches the threshold "
                            f"{rule.threshold} of rule {rule.name}"))
        # Below every threshold, a file whose check does not pass is a warning, never "passed" (AZL-28): the rule is
        # the empty string, since no rule's threshold was reached
        reason = getattr(result, "block_reason", None)
        if reason:
            return self._recheck_warned(file_path, result, "", _said(
                result, f"post-write recheck warning: the check does not pass: {reason} (risk {result.risk_score}/100)"))

        # A file no check ran for is reported as such, never as passed (decision D8, rework RN4, Part B 9)
        if _not_checked(result):
            return _outcome(result, "api.check_after_write", True, f"post-write recheck: {result.summary}",
                            "not_checked")
        return _outcome(result, "api.check_after_write", True,
                        f"post-write recheck passed: risk {result.risk_score}/100", "passed")

    def _recheck_warned(self, file_path: str, result, rule_name: str, message: str) -> EnforcementResult:
        """The warning of the post-write recheck (part of check_after_write): on_warn emitted once, passed True"""
        self._emit("on_warn", {"file": file_path, "risk_score": result.risk_score, "rule": rule_name,
                               "phase": "post-write"})
        return _outcome(result, "api.check_after_write", True, message, "warned")

    def safe_write(self, file_path: str, content: str, 
                   force: bool = False) -> Dict:
        """Write a file safely (pre-write check, post-write recheck). Its skipped_checks and skips are those of the check in
        the answer, after the records only the check before the write named (_read_before_the_write); a write through a
        link is judged under two names (12-4), and the lines of the one the answer's check does not speak for stand with
        them, the name written first (12-11; _other_name)
        
        Args:
            file_path: file path (relative to the project root; backslashes are treated as /, as in the checks)
            content: the complete file content
            force: skip the pre-write quality check; path confinement and the allowlist write policy (_write_policy)
                still apply. When the enforcement layer is disabled (enabled is False), the pre-write check still
                runs but only warns and does not block on quality grounds
            
        Returns:
            the write result
        """
        # Treat backslashes as /, the same rule as check_new_code (CoreChecker.normalize_path): normalize before any
        # decision so the file checked is the file written (otherwise POSIX would get a file at the project
        # root whose name contains backslashes)
        file_path = file_path if file_path is None else str(file_path).replace("\\", "/")
        requested = file_path
        refusal, root, file_path = self._write_target(file_path)
        if refusal is not None:
            return refusal
        names = _names_of_the_write(root, requested, file_path)

        # The content must be encodable as UTF-8 (e.g. no lone surrogates); otherwise reject before checking
        # and leave the original file untouched; content that is not text at all (bytes, None) fails the same way
        if not isinstance(content, str):
            return self._write_failed(file_path, TypeError(f"content is not text but {type(content).__name__}"), None)
        try:
            content.encode("utf-8")
        except UnicodeError as e:
            return self._write_failed(file_path, e, None)
        
        # Pre-write check (none with force: a forced write is not checked, for new cycles neither)
        pre_result, judged = None, []
        if not force:
            # a write through a link inside the project is judged under both names, the name written (the one
            # importers see) and the place it reaches; a finding under either blocks (12-4, the lead's ruling)
            for name in names:
                with names_as_written() if name != file_path else nullcontext():
                    pre_result = self.check_before_write(name, content)
                judged.append(pre_result)
                if not pre_result.passed:
                    return _blocked(pre_result, _other_name(self.guard, names, name, content))
        
        # Write the file: encode, write a temporary file, then replace atomically; on failure the original
        # file is unchanged; existing permissions are kept
        try:
            safe_write_text(root, file_path, content)
        except (OSError, ValueError) as e:
            return self._write_failed(file_path, e, pre_result)
        
        return self._written(file_path, pre_result, judged, names, content)

    def _written(self, file_path: str, pre_result: Optional[EnforcementResult],
                 judged: Sequence[EnforcementResult] = (), names: Sequence[str] = (), content: str = "") -> Dict:
        """Result of a write that took place: the post-write recheck, the after_write event, the pre-write warning when
        there was one, and the cuts the pre-write checks named and neither the recheck nor the list for the other of
        names holds (judged: those checks, one for each of names; _read_before_the_write) (part of safe_write)"""
        # Post-write recheck, which carries the pre-write outcome of a second opinion (the content is the same)
        with carrying(self.guard, pre_result is not None):
            post_result = self.check_after_write(file_path)
        # asked before the carried records are chosen: a cut it names is true of the file as it stands, and not carried
        other = _other_name(self.guard, names, file_path, content)
        
        self._emit("after_write", {
            "file": file_path,
            "pre_check": pre_result.__dict__ if pre_result else None,
            "post_check": post_result.__dict__,
        })
        
        own = {"success": True, "message": f"file written: {file_path}{not_asked_words(self.guard, post_result)}",
               "action": "written",
               "post_check": post_result.message}
        # When the pre-write check only warned (a non-blocking rule hit, or the enforcement layer is
        # disabled and would have blocked), return the warning so the caller knows
        if pre_result is not None and pre_result.action_taken == "warned":
            own["pre_check"] = pre_result.message
        verdict = (self.guard.go_ahead_threshold, cap_setting(self.guard.config, DUPLICATION_MAX_SCORE),
                   cap_setting(self.guard.config, SIZE_MAX_SCORE, "size.max_score"))
        return answer("api.safe_write:written", post_result, own=own,
                      context={"pre": pre_result, "verdict": verdict, "check": post_result, **other,
                               CUTS_BEFORE: _read_before_the_write(judged, post_result, names, other)})
    
    @staticmethod
    def _write_failed(file_path: str, error: Exception, pre_result: Optional[EnforcementResult]) -> Dict:
        """Result of a failed write: the original file is unchanged"""
        message = f"write failed, original file unchanged: {file_path} ({_describe_write_error(error)})"
        return answer("api.safe_write:failed", pre_result,
                      own={"success": False, "error": message, "message": message, "action": "failed"},
                      context={"check": pre_result})
    
    def _guard_config_path(self) -> Optional[str]:
        """The rules file explicitly specified for the Headrace instance the caller supplied (e.g. HEADRACE_CONFIG)"""
        manager = getattr(self._guard, "_config_manager", None)
        config_path = getattr(manager, "config_path", None)
        return str(config_path) if config_path else None


# Global enforcement layer instance
_global_enforcement: Optional[EnforcementLayer] = None
# The layer each guard was given, weakly held: a guard gets its own layer back after another guard's was in use, so
# its enforcement file is read once, as with one guard (ruling W30: the MCP server alternates between worktrees)
_layers_of_guards: "weakref.WeakKeyDictionary" = weakref.WeakKeyDictionary()


def get_enforcement(project_path: str = ".", guard=None) -> EnforcementLayer:
    """Get the global enforcement layer instance.

    When guard is given, the enforcement layer uses it (the MCP server passes in its own Headrace instance, so
    configuration and language match); otherwise it uses an instance created from the project's own configuration and
    does not keep an instance some earlier caller supplied.
    Registered callbacks are kept when the instance changes for the same project.
    """
    global _global_enforcement
    req_path = project_or_refused(project_path).resolve()  # one whose contents cannot be told: refused (IT-2)
    layer = _layers_of_guards.get(guard, _global_enforcement) if guard is not None else _global_enforcement
    if layer is None or layer.project_path.resolve() != req_path:
        layer = EnforcementLayer(project_path, guard=guard)
    elif guard is not None:
        if layer._guard is not guard:
            layer.guard = guard
    elif layer._external_guard:
        layer.guard = None
    _global_enforcement = layer
    if guard is not None:
        _layers_of_guards[guard] = layer
    return layer


def _read_before_the_write(judged: Sequence[EnforcementResult], recheck: EnforcementResult,
                           names: Sequence[str], other: Dict[str, Listed]) -> List[Dict]:
    """The records of the cuts that the checks before a write (judged) named and neither the recheck of the written file
    nor the list for the other name of a write through a link (other: _other_name's) does, each once:
    what a step read that only a check of new code makes (the dependency cycle step compares the project before the
    write with the project after it, and the recheck has, as a rule, nothing left to compare; where it compares all the
    same, for a file changed again since the scan, it holds the record itself). Taken as those checks gave
    them: nothing is checked again. A record about the written file itself is left to the recheck, unless that step
    alone can give it (_is_the_recheck_s)"""
    held = {record["note"] for record in getattr(recheck, "skips", None) or ()}
    held |= {record.line() for listed in other.values() for record in listed.records}
    found: Dict[str, Dict] = {}
    for result in judged:
        for record in getattr(result, "skips", None) or ():
            if record["note"] not in held and not _is_the_recheck_s(record, names):
                found.setdefault(record["note"], record)
    return list(found.values())


def _is_the_recheck_s(record: Dict, names: Sequence[str]) -> bool:
    """Whether a record of a check before a write is the recheck's to say: it is about the written file itself (its source,
    else its file, is one of names, the names the write was judged under), of which the recheck speaks as it is now,
    whatever the record's kind (a budget, a refused manifest). Not one whose every check is one that no recheck makes,
    as a rule (WRITE_TIME, the dependency cycle step), of which the recheck cannot speak: the record of content the
    scan could not read, and, with neither source nor file, the one that counts the file's own cuts and the one of a
    search through Rust glob uses its own use started. Every name counts, not the place reached alone: a record can
    come from the scan before the write, which holds an entry for a link too"""
    only_before = bool(record["checks"]) and set(record["checks"]) <= set(WRITE_TIME)
    return (record["source"] or record["file"]) in names and not only_before


def _other_name(guard, names: Sequence[str], checked: str, content: str) -> Dict[str, Listed]:
    """{OTHER_NAME: what a check of content under the other of names (those the write is judged under) would not judge}, for
    the answer whose check speaks for the name checked: the guard's own list (Headrace._skipped_checks_and_skips), asked
    within names_as_written where it is the name written. {} for a write under one name, which its check speaks for whole, and for
    a guard that gives no list (a stand-in). The list is of a write also
    where the write was refused and the file on disk still holds its old bytes"""
    others = [name for name in names if name != checked]
    listing = getattr(guard, "_skipped_checks_and_skips", None)
    if not others or not callable(listing):
        return {}
    first = others[0] == names[0]  # the name written, its link not followed; else the place it reaches
    with names_as_written() if first else nullcontext():
        lines, records = listing(others[0], content)
    return {OTHER_NAME: Listed(lines, records, first)}


def _names_of_the_write(root: Path, requested: str, reached: str) -> List[str]:
    """The names a write is judged under: the name written, its last component not followed (link_name_in_project), then
    the project-relative place the write reaches (reached), when they differ"""
    try:
        written = link_name_in_project(root, requested)
    except (PathOutsideProject, ValueError, OSError):
        written = reached
    return [written, reached] if written != reached else [reached]


def safe_write_file(file_path: str, content: str, 
                    project_path: str = ".") -> Dict:
    """Write a file safely (convenience function): file_path relative to the project root project_path, content the
    complete file content; returns the write result"""
    enforcement = get_enforcement(project_path)
    return enforcement.safe_write(file_path, content)
