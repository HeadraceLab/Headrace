import ast
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
from .base import Violation, parse_python, ruled
from .path_globs import compile_path_glob, match_rel_path
from ..utils import count_noun
from ..config_keys import DEFAULT_RANGE_PERCENT, LEVELS as _LEVELS, children, range_end, size_default

# The kinds of size violation that size.severity can set one by one
SIZE_KINDS = ("file", "function", "class", "nesting")
# The size keys an entry of size.overrides can set for the files its pattern matches (config_size): every key of an
# entry but pattern and reason (the table of keys, config_keys)
OVERRIDE_SIZE_KEYS = tuple(name for name in children("size.overrides[]") if name not in ("pattern", "reason"))
# _LEVELS: the levels a size violation can have; size.container_severity is one of them (default info)
DEFAULT_CONTAINER_SEVERITY = "info"
# The advice on a file's length, in the designer's words (his answer 3 of 2026-12-05), written here only: the finding's
# suggestion at the early signal (warn_file_lines) and at the limit, which adds the way out, a recorded exception (the
# top-level overrides of the rules file, the key a person types); the large_file refactoring suggestion and
# explain_violation's fixes (core_report, core_findings_texts) take them from here
_WAY_OUT = "if it is one unit, say so in overrides with a reason"
FILE_SOFT_SUGGESTION = "look at whether the file holds more than one responsibility"
FILE_LIMIT_SUGGESTION = f"{FILE_SOFT_SUGGESTION}; {_WAY_OUT}"
# The advice on a function's length and on a class's methods, in his words too (his answers of 2026-12-06, section 1),
# written here only: a function at the early signal (warn_function_lines) and over its limit, a class over its
# methods limit (overrides carries each of the three limits: tests/test_size_suggestion_words.py). A container
# function gets the function's sentences (the lead's ruling of 2026-12-06 on his heading): for its own lines as a
# leaf for its lines, and for the note of a container longer than the limit in all, which an entry of overrides with
# max_function_lines takes off as well. The large_function refactoring suggestion and explain_violation's fixes take
# them from here
FUNCTION_SOFT_SUGGESTION = "look at whether the function does more than one thing"
FUNCTION_LIMIT_SUGGESTION = f"{FUNCTION_SOFT_SUGGESTION}; {_WAY_OUT}"
# A class-like type over its limit is named by its keyword in the suggestion as in the finding (his answer 11b of
# 2026-12-07: "with the keyword in place of 'class', so that the finding and its suggestion name the same thing. One
# placeholder, and 'class' stays for a class"): the keyword the class walk gives (ts_class_walk), class for Python's
_CLASS_LIMIT_WORDS = "look at whether the {keyword} holds more than one responsibility; " + _WAY_OUT


def class_limit_suggestion(keyword: str) -> str:
    """The suggestion of a class-like type over its methods limit, named by its declaration's keyword"""
    return _CLASS_LIMIT_WORDS.format(keyword=keyword)


CLASS_LIMIT_SUGGESTION = class_limit_suggestion("class")
# A methods-per-class finding as check_class_methods and check write it: the keyword (class for Python; the walk's for
# the seven: "struct", "anonymous class", a nameless C++ "union"), the name where there is one, the count. The one
# reader of it: the baseline's identity (keyword and name, the count its measure) and explain_violation's fix
CLASS_FINDING = re.compile(r"((?:[a-z]+ )*?[a-z]+)(?: '(.+?)')? exceeds \d+ methods? \((\d+) methods?\)")


def class_finding_keyword(message: str) -> Optional[str]:
    """The keyword of a methods-per-class finding's message (None for any other message)"""
    match = CLASS_FINDING.match(message or "")
    return match[1] if match else None
# The patterns of size.overrides a result's thresholds list at most; overrides_count gives the number beyond it
LISTED_OVERRIDES = 20
_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


class OverridesPattern(str):
    """The pattern of an entry of the top-level overrides list (config_overrides; the designer's answer 41): index, its
    position in the list (from 1), and groups, the groups of keys it writes ("size", "naming"), judged before any
    wrong value is dropped. A plain string is the pattern of an entry of size.overrides"""
    index: int = 0
    groups: frozenset = frozenset()


def entry_source(pattern: str) -> str:
    """The source string of an entry, as every output names it: overrides '<pattern>' for an entry of the top-level
    list, size.overrides '<pattern>' for one of size.overrides"""
    return f"{'overrides' if isinstance(pattern, OverridesPattern) else 'size.overrides'} '{pattern}'"
# The size keys each kind of size message is about: the limit or soft threshold it names and the severity it takes
# (and the range above a limit, which decides whether a count over it is within the range)
_FILE_LIMIT = ("max_file_lines", "severity", "range_percent")
_FILE_SOFT = ("warn_file_lines", "max_file_lines")
_FUNCTION_LIMIT = ("max_function_lines", "severity", "range_percent")
_FUNCTION_SOFT = ("warn_function_lines", "max_function_lines")
_CONTAINER = ("max_function_lines", "container_severity")
_CLASS_LIMIT = ("max_class_methods", "severity", "range_percent")
_NESTING_LIMIT = ("max_nesting", "severity")
# The findings always at info, by the kind whose level an entry's severity sets: under an entry that puts that kind at
# info they name the entry too (the design's oracle point 3: every size finding under a test-files entry names it)
_INFO_KINDS = {_FILE_SOFT: "file", _FUNCTION_SOFT: "function", _CONTAINER: "function"}
NESTING_SUGGESTION = "consider returning early, or moving the inner block into a function of its own"


Span = Tuple[int, int]


def nested_span_details(spans: Iterable[Tuple[Span, Span]]) -> Dict[Span, Tuple[int, int]]:
    """Function definitions given as (span, lines): span is (start, end) in any unit (lines, bytes) and tells nesting
    apart, as syntax tree nodes do (two spans either nest or do not overlap), and lines is the first and last line the
    definition covers. Returns span -> (the number of other spans inside it at any depth, the number of its own lines
    the spans inside it cover, each line counted once). Equal spans are one definition (a const holding a named
    function expression), covering the lines of all of them. Linear in the number of spans plus the nesting they
    hold."""
    lines: Dict[Span, Span] = {}
    for span, (first, last) in spans:
        if span in lines:
            first, last = min(first, lines[span][0]), max(last, lines[span][1])
        lines[span] = (first, last)
    unique = sorted(lines, key=lambda span: (span[0], -span[1]))
    counts = dict.fromkeys(unique, 0)
    children: Dict[Span, List[Span]] = {span: [] for span in unique}
    enclosing: List[Span] = []
    for span in unique:
        # The spans still open start at or before this one: each one that ends before it ends does not hold it
        while enclosing and enclosing[-1][1] < span[1]:
            enclosing.pop()
        for outer in enclosing:
            counts[outer] += 1
        if enclosing:
            children[enclosing[-1]].append(lines[span])
        enclosing.append(span)
    # The functions directly inside a function cover the lines of every deeper one
    return {span: (counts[span], _covered_lines(lines[span], children[span])) for span in unique}


def _covered_lines(extent: Span, line_spans: List[Span]) -> int:
    """The number of lines of extent (first, last) that the line spans cover, each line counted once"""
    covered, reached = 0, extent[0] - 1
    for first, last in sorted(line_spans):
        first, last = max(first, reached + 1), min(last, extent[1])
        if last >= first:
            covered += last - first + 1
            reached = last
    return covered


def nested_span_counts(spans: Iterable[Span]) -> Dict[Span, int]:
    """The spans (start, end) of function definitions, which either nest or do not overlap, as syntax tree nodes do:
    span -> the number of other spans inside it at any depth (see nested_span_details). Equal spans are one
    definition."""
    return {span: count for span, (count, _) in nested_span_details((span, span) for span in spans).items()}


def python_function_nesting(function_nodes: Iterable[ast.AST]) -> Dict[ast.AST, Tuple[int, int]]:
    """The Python function nodes (def / async def) of one syntax tree: node -> (the number of functions defined inside
    its body at any depth, its own lines). Nested functions are the functions of its body and the methods of classes
    defined in it; its own lines are its line count minus the lines its nested functions cover (each nested function
    with its decorators, each line counted once), so a leaf's own lines are its line count. A function defined inside
    another always starts on a later line and ends on or before its last line, and functions that do not nest do not
    share a line, so line spans tell nesting apart."""
    nodes = list(function_nodes)
    spans = {node: (node.lineno, getattr(node, "end_lineno", None) or node.lineno) for node in nodes}
    details = nested_span_details((span, (min([span[0]] + [d.lineno for d in node.decorator_list]), span[1]))
                                  for node, span in spans.items())
    return {node: (details[span][0], span[1] - span[0] + 1 - details[span][1]) for node, span in spans.items()}


def python_nested_functions(function_nodes: Iterable[ast.AST]) -> Dict[ast.AST, int]:
    """The Python function nodes of one syntax tree: node -> the number of functions defined inside its body at any
    depth (see python_function_nesting)"""
    return {node: nested for node, (nested, _) in python_function_nesting(function_nodes).items()}


def _soft_threshold(value: Any, limit: int) -> Optional[int]:
    """A soft threshold in effect: a positive integer below its limit; None otherwise (not set or not usable)"""
    if isinstance(value, int) and not isinstance(value, bool) and 0 < value < limit:
        return value
    return None


# A SizeChecker whose limit of methods per class is its settings' (not given by config_class_methods.sized)
_SETTINGS = object()
# The bounds of size.range_percent (ruling 4 of design A: an integer from 0 to 50)
RANGE_PERCENT_BOUNDS = (0, 50)
# The field an in-range finding carries (ruling 4: it keeps its type, rule_id and message form, is at info, and gains
# within_range true)
WITHIN_RANGE = "within_range"


def is_range_percent(value: Any) -> bool:
    """Whether value is a usable size.range_percent: an integer within RANGE_PERCENT_BOUNDS"""
    low, high = RANGE_PERCENT_BOUNDS
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def overlaid(config: Dict[str, Any], entry: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The size settings of a file: config (a size section) without its overrides, with the size keys of the entry of
    size.overrides that matches the file laid over it, key by key (a severity mapping replaces whole); the one
    overlay of the path level, for SizeChecker.for_path and config_path_rules.rules_for_path"""
    settings = {key: value for key, value in config.items() if key != "overrides"}
    settings.update((key, entry[key]) for key in OVERRIDE_SIZE_KEYS if key in (entry or {}))
    return settings


def in_effect(settings: Dict[str, Any], family: Optional[str] = None) -> Dict[str, Any]:
    """settings without a soft threshold that is not in effect (not below the limit it meets, the built-in one of the
    file's family where settings give none), as SizeChecker reads them (_soft_threshold)"""
    limits = {"warn_file_lines": "max_file_lines", "warn_function_lines": "max_function_lines"}
    return {key: value for key, value in settings.items() if key not in limits
            or _soft_threshold(value, settings.get(limits[key], size_default(limits[key], family))) is not None}


class SizeChecker:
    """Size checker. severity (error / warning / info, default warning) is the level of every size violation: file
    length, function length, methods per class and nesting depth; as a mapping of file / function / class / nesting to a level it sets each
    kind on its own (a kind left out is warning). warn_file_lines and warn_function_lines are optional soft
    thresholds below max_file_lines and max_function_lines: a file or function above the soft threshold but within
    the limit is an info-level violation (whatever severity says); above the limit only the limit's violation is
    recorded.

    Function length limits apply to the lines of a leaf function and to the own lines of a container function, one
    whose body defines named functions at any depth (a factory or registration function that holds its helpers): its
    line count minus the lines its nested functions cover. A container longer than max_function_lines in all also gets
    one note at the level of container_severity (error / warning / info, default info) that names how many functions
    it defines.

    A count above a limit (file, function, methods per class) and within its range (range_percent, default 10: up to
    floor(limit x (100 + range_percent) / 100)) is an info-level violation with within_range true, whatever severity
    says; above the range the violation takes its level. The range has no effect on max_nesting.

    family is the language family of the files the checker is for: a limit the settings do not give is the family's
    built-in one (config_keys.size_default; None: a file of no family).

    The checks of a SizeChecker ignore overrides (size.overrides, normalized by config_size): for_path gives the
    checker of a file, whose size violations name the pattern that set its limits."""
    
    def __init__(self, config: Dict, family: Optional[str] = None, class_limit: Any = _SETTINGS):
        self._config = config
        self.family = family
        overrides = config.get("overrides")
        self._overrides = [entry for entry in (overrides if isinstance(overrides, list) else [])
                           if isinstance(entry, dict) and isinstance(entry.get("pattern"), str)]
        # Each entry's pattern compiled once, here, not through the shared glob cache (rework R2-3 of 2026-11-13)
        self._compiled = [compile_path_glob(entry["pattern"]) for entry in self._overrides]
        self._override_checkers: Dict[int, "SizeChecker"] = {}
        # The pattern of the override this checker was made for (for_path), None for the top-level settings, and the
        # size keys that entry sets (a message names the pattern only when the entry sets what it is about)
        self.override: Optional[str] = None
        self.override_keys: frozenset = frozenset()
        self.severity = config.get("severity", "warning")
        if isinstance(self.severity, dict):
            self.severities = {kind: self.severity.get(kind, "warning") for kind in SIZE_KINDS}
        else:
            self.severities = {kind: self.severity for kind in SIZE_KINDS}
        self.max_file_lines = config.get("max_file_lines", size_default("max_file_lines", family))
        self.max_function_lines = config.get("max_function_lines", size_default("max_function_lines", family))
        # None where the family's methods-per-class check is off until a value is written; class_limit: the limit in
        # effect as the one answer gives it (config_class_methods.sized), else the settings' value over the built-in
        self.max_class_methods = (config.get("max_class_methods", size_default("max_class_methods", family))
                                  if class_limit is _SETTINGS else class_limit)
        percent = config.get("range_percent", DEFAULT_RANGE_PERCENT)
        self.range_percent = percent if is_range_percent(percent) else DEFAULT_RANGE_PERCENT
        # The nesting limit (the designer's answer 24): None where none is in effect, and then no depth is asked for
        nesting = config.get("max_nesting")
        self.max_nesting = nesting if isinstance(nesting, int) and not isinstance(nesting, bool) and nesting > 0 \
            else None
        self.warn_file_lines = _soft_threshold(config.get("warn_file_lines"), self.max_file_lines)
        self.warn_function_lines = _soft_threshold(config.get("warn_function_lines"), self.max_function_lines)
        container_severity = config.get("container_severity", DEFAULT_CONTAINER_SEVERITY)
        self.container_severity = container_severity if container_severity in _LEVELS else DEFAULT_CONTAINER_SEVERITY
    
    @property
    def override_patterns(self) -> List[str]:
        """The patterns of size.overrides in effect, in order"""
        return [entry["pattern"] for entry in self._overrides]

    def override_settings(self) -> List[Dict[str, Any]]:
        """The entries of size.overrides in effect, in order: each pattern with the size keys it sets"""
        return [{"pattern": entry["pattern"], **{key: entry[key] for key in OVERRIDE_SIZE_KEYS if key in entry}}
                for entry in self._overrides]

    def for_path(self, rel: str) -> Tuple["SizeChecker", Optional[str]]:
        """The checker of the file at the project-relative path rel and the pattern of the first entry of
        size.overrides that matches it (as glob_match does, with the pattern compiled when this checker was made): the
        top-level settings with the entry's size keys laid over them, key by key (a severity mapping replaces the
        top-level severity whole); (self, None) when no entry matches. One checker per entry, made on first need."""
        for index, (entry, compiled) in enumerate(zip(self._overrides, self._compiled)):
            if match_rel_path(compiled, rel):
                if index not in self._override_checkers:
                    # the entry's limit of methods per class where it writes one, else this level's (as overlaid)
                    checker = SizeChecker(overlaid(self._config, entry), self.family,
                                          entry["max_class_methods"] if "max_class_methods" in entry
                                          else self.max_class_methods)
                    checker.override = entry["pattern"]
                    checker.override_keys = frozenset(key for key in OVERRIDE_SIZE_KEYS if key in entry)
                    self._override_checkers[index] = checker
                return self._override_checkers[index], entry["pattern"]
        return self, None

    def override_entry(self, rel: str) -> Optional[Dict[str, Any]]:
        """The first entry of size.overrides whose pattern matches the project-relative path rel (as for_path finds
        it), None when none does"""
        return next((entry for entry, compiled in zip(self._overrides, self._compiled)
                     if match_rel_path(compiled, rel)), None)

    def _violation(self, message: str, about: Tuple[str, ...], **fields) -> Violation:
        """A size violation; under an override that sets one of the size keys about (the limit, soft threshold or
        severity the message is about), its message ends by naming the pattern (rework R2-4 of 2026-11-13)"""
        if self.override is not None and (self.override_keys.intersection(about)
                                          or self._at_info_by_entry(about, fields.get("severity"))):
            if isinstance(self.override, OverridesPattern):  # an entry of the top-level list (answer 41)
                message += f"; set by overrides '{self.override}'"
            else:
                message += f"; set by size.overrides '{self.override}'"
        return ruled(Violation(type="size", message=message, **fields), f"size.{about[0]}")

    def _over_limit(self, count: int, limit: int, kind: str, **fields) -> Violation:
        """The violation of a count over a limit of kind (file, function, class): within the range above the limit
        (range_end) at info with within_range true, above it at the level of kind"""
        within = count <= range_end(limit, self.range_percent)
        violation = self._violation(severity="info" if within else self.severities[kind], **fields)
        if within:
            violation.__dict__[WITHIN_RANGE] = True
        return violation

    def _at_info_by_entry(self, about: Tuple[str, ...], severity: Optional[str]) -> bool:
        """Whether a finding at info of a kind always at info (_INFO_KINDS; a container's at container_severity) is of
        a kind this override's severity puts at info"""
        kind = _INFO_KINDS.get(about)
        return (kind is not None and severity == "info" and "severity" in self.override_keys
                and self.severities[kind] == "info")

    def thresholds(self) -> Dict[str, Optional[int]]:
        """The limits and soft thresholds in effect (a soft threshold that is not set or not usable is None); the
        nesting limit only where one is in effect (ruling N6)"""
        nesting = {} if self.max_nesting is None else {"max_nesting": self.max_nesting}
        return {"max_file_lines": self.max_file_lines, "max_function_lines": self.max_function_lines,
                "max_class_methods": self.max_class_methods, **nesting, "warn_file_lines": self.warn_file_lines,
                "warn_function_lines": self.warn_function_lines, "range_percent": self.range_percent}

    def project_thresholds(self, source: str) -> Dict[str, Any]:
        """The thresholds every check result reports unless its file has its own (file_thresholds): thresholds(),
        source (where the rules come from), and overrides (the first LISTED_OVERRIDES patterns of size.overrides in
        order) when there are any, with overrides_count (their number) when there are more (follow-up tail T6)"""
        patterns = self.override_patterns
        listed = {"overrides": patterns[:LISTED_OVERRIDES]} if patterns else {}
        if len(patterns or ()) > LISTED_OVERRIDES:
            listed["overrides_count"] = len(patterns)
        return {**self.thresholds(), "source": source, **listed}

    def file_thresholds(self, rel: Optional[str], project: Dict[str, Any]) -> Dict[str, Any]:
        """The thresholds of the checked file at rel, a new dict with a list of its own: project (project_thresholds)
        with the limits of the file's override and its pattern (override) when one matches, project itself otherwise
        (and for rel None)"""
        checker, pattern = self.for_path(rel) if rel is not None else (self, None)
        copied = {key: list(value) if isinstance(value, list) else value for key, value in project.items()}
        return copied if pattern is None else {**copied, **checker.thresholds(), "override": pattern}
    
    def check_file_lines(self, code: str, file_path: str = "") -> List[Violation]:
        """File line count check (language-independent)"""
        line_count = len(code.splitlines())
        if line_count > self.max_file_lines:
            return [self._over_limit(line_count, self.max_file_lines, "file", file=file_path, about=_FILE_LIMIT,
                                     message=f"file exceeds {count_noun(self.max_file_lines, 'line')} ({count_noun(line_count, 'line')})", suggestion=FILE_LIMIT_SUGGESTION)]
        if self.warn_file_lines is not None and line_count > self.warn_file_lines:
            return [self._violation(severity="info", file=file_path, about=_FILE_SOFT,
                                    message=(f"file exceeds {count_noun(self.warn_file_lines, 'line')} "
                                             f"({count_noun(line_count, 'line')}); the limit is {self.max_file_lines}"),
                                    suggestion=FILE_SOFT_SUGGESTION)]
        return []
    
    def check_function_lengths(self, functions: Iterable[Tuple], file_path: str = "") -> List[Violation]:
        """Function length check for functions measured elsewhere (any language): functions are (name, line, length in
        lines), optionally followed by the number of nested functions, the function's own lines (its length minus
        the lines its nested functions cover) and its nesting depth (judged against max_nesting when set). A leaf (no nested functions) is judged by its length, a container by its
        own lines: longer than max_function_lines is a violation, and longer than warn_function_lines (when set) but
        within the limit an info-level violation. A container longer than max_function_lines in all also gets a note
        at the level of container_severity; a container given without its own lines gets that note only."""
        violations = []
        for name, line, length, *rest in functions:
            nested = rest[0] if rest else 0
            own = rest[1] if len(rest) > 1 else (None if nested else length)
            if own is not None:
                violations.extend(self._length_violation(name, line, length, nested, own, file_path))
            if self.max_nesting is not None and len(rest) > 2 and rest[2] > self.max_nesting:
                violations.append(self._violation(
                    severity=self.severities["nesting"], line=line, file=file_path, about=_NESTING_LIMIT,
                    message=(f"function '{name}' exceeds {count_noun(self.max_nesting, 'level')} of nesting "
                             f"({count_noun(rest[2], 'level')})"), suggestion=NESTING_SUGGESTION))
            if nested and length > self.max_function_lines:
                violations.append(self._violation(
                    severity=self.container_severity, line=line, file=file_path, about=_CONTAINER,
                    message=(f"container function '{name}' spans {count_noun(length, 'line')} "
                             f"and defines {count_noun(nested, 'nested function', plural='nested functions')}"),
                    suggestion=FUNCTION_LIMIT_SUGGESTION))
        return violations

    def _length_violation(self, name: str, line: int, length: int, nested: int, own: int,
                          file_path: str) -> List[Violation]:
        """The violation for a function whose own lines (a leaf's length) exceed max_function_lines or
        warn_function_lines, if any"""
        if own > self.max_function_lines:
            severity, threshold, tail, about = None, self.max_function_lines, "", _FUNCTION_LIMIT
            suggestion = FUNCTION_LIMIT_SUGGESTION
        elif self.warn_function_lines is not None and own > self.warn_function_lines:
            severity, threshold, tail, about = ("info", self.warn_function_lines,
                                                f"; the limit is {self.max_function_lines}", _FUNCTION_SOFT)
            suggestion = FUNCTION_SOFT_SUGGESTION
        else:
            return []
        if nested:
            message = (f"function '{name}' has {count_noun(own, 'line')} of its own ({count_noun(length, 'line')} "
                       f"in all, {count_noun(nested, 'nested function', plural='nested functions')}) and exceeds {count_noun(threshold, 'line')}")
        else:
            message = f"function '{name}' exceeds {count_noun(threshold, 'line')} ({count_noun(length, 'line')})"
        if severity is None:  # over the limit: within its range or above it
            return [self._over_limit(own, threshold, "function", line=line, file=file_path, message=message,
                                     about=about, suggestion=suggestion)]
        return [self._violation(severity=severity, line=line, file=file_path, message=message + tail, about=about,
                                suggestion=suggestion)]
    
    def check_class_methods(self, records: List[Dict[str, Any]], limit: int, file_path: str = "") -> List[Violation]:
        """The methods-per-class findings of the class records of a file of the seven languages beyond Python (the
        class walk's: keyword, name, line, members), one per record with more members than limit, in Python's words
        with the declaration's keyword ("struct 'S' exceeds ...", "anonymous class exceeds ..."), level and rule, and
        the suggestion with the same keyword (class_limit_suggestion; rule 3 of the designer's answer 13, his answer
        11b); each record on its own, never summed (entry 4)"""
        found = []
        for record in records:
            if record["members"] > limit:
                named = f"{record['keyword']} '{record['name']}'" if record["name"] else record["keyword"]
                found.append(self._over_limit(
                    record["members"], limit, "class", line=record["line"], file=file_path, about=_CLASS_LIMIT,
                    message=f"{named} exceeds {count_noun(limit, 'method')} ({count_noun(record['members'], 'method')})",
                    suggestion=class_limit_suggestion(record["keyword"])))
        return found

    def check(self, code: str, tree: Optional[ast.AST] = None, file_path: str = "") -> List[Violation]:
        """File line count, plus function line counts and class method counts for Python. tree is the already-parsed
        syntax tree (parsed here when not given)."""
        violations = self.check_file_lines(code, file_path)
        if tree is None:
            tree, error = parse_python(code, file_path)
            if error is not None:
                return violations + [error]
        # Functions and classes in walk order; whether a function is a container is known once all are collected
        nodes = [node for node in ast.walk(tree) if isinstance(node, _FUNCTION_NODES + (ast.ClassDef,))]
        nesting = python_function_nesting(node for node in nodes if isinstance(node, _FUNCTION_NODES))
        if self.max_nesting is not None:  # the depth only where a limit is in effect
            from .nesting import python_nesting_depth
            nesting = {node: details + (python_nesting_depth(node),) for node, details in nesting.items()}
        for node in nodes:
            if isinstance(node, _FUNCTION_NODES):
                func_lines = (getattr(node, "end_lineno", None) or node.lineno) - node.lineno + 1
                violations.extend(self.check_function_lengths([(node.name, node.lineno, func_lines) + nesting[node]],
                                                              file_path))
            else:
                # Count only methods defined directly in the class body (not nested functions or methods of inner
                # classes)
                method_count = sum(1 for n in node.body if isinstance(n, _FUNCTION_NODES))
                if self.max_class_methods is not None and method_count > self.max_class_methods:
                    violations.append(self._over_limit(method_count, self.max_class_methods, "class", line=node.lineno, file=file_path, about=_CLASS_LIMIT, message=f"class '{node.name}' exceeds {count_noun(self.max_class_methods, 'method')} ({count_noun(method_count, 'method')})", suggestion=CLASS_LIMIT_SUGGESTION))
        return violations
