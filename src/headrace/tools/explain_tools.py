"""
Explain Tools - explains violations
"""

from typing import Dict, Any
from .argument_resolver import Arguments, input_schema, takes_arguments
from .base import MCPTool
from ..core_findings import EXTRA_FIX, LANGUAGE_SHARING, OVERRIDE_BASES
from ..core_findings_texts import CLASS_FIX, CLASS_FIX_WORDS, EXPLANATIONS, NEUTRAL_SHARING_FIX
from ..checkers.base import NESTED_TOO_DEEP, TOO_COMPLEX  # noqa: F401  (still offered by explain_tools)
from ..utils import NO_PARSE_THREAD_PREFIX, PARSE_THREAD_DIED_PREFIX, SOURCE_TOO_LARGE_PREFIX  # noqa: F401  (still offered)
from ..guard import Headrace
from ..languages import EXTENSION_MAP


# The fix explain_violation adds for a function name finding (A9.16 of 2026-11-13): a method may carry a name its base
# class's API fixes, which naming.override_bases lets through
OVERRIDE_BASES_FIX = ("for a method whose name a base class's API fixes (an override of a Qt or Twisted method, for "
                      "example), list the base class in naming.override_bases (Python; CONFIG.md, section 3)")


# The fix explain_violation gives for a duplicate name, by the language of the files the message names (wo-21): Go,
# Rust and R have no inheritance; a message that names no file, or files of several of these groups, gets the neutral
# text
INHERITANCE_FIX = "use inheritance or composition"
NO_INHERITANCE_FIXES = {
    "go": "share the code through composition: embed a shared struct type, or accept an interface",
    "rust": "share the code through a trait with default methods, a generic function, or composition",
    "r": "share the code through one function that each script calls, kept in one file or package",
}
_SUFFIX_GROUP = {suffix: (language if language in NO_INHERITANCE_FIXES else "inheritance")
                 for language, suffixes in EXTENSION_MAP.items() for suffix in suffixes}
# The characters that end a file name in a duplicate-name message, and those of a suffix after its dot
_NAME_STOPS = frozenset(",:'\"()")
_SUFFIX_CHARACTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+")


def _file_suffixes(text: str) -> list:
    """The suffixes (.py, .c++) of the file names a message lists, in order: a run of characters up to a blank or one
    of , : ' " ( ) whose last dot has a character before it and only letters or + after it, and that ends at a blank,
    a comma, a ) or the end. One pass, where the regex [^\\s,:'"()]+(\\.[A-Za-z+]+)(?=[\\s,)]|$) read the rest of a
    long run again from each of its characters (finding C01-4)"""
    found, i, n = [], 0, len(text)
    while i < n:
        if text[i].isspace() or text[i] in _NAME_STOPS:
            i += 1
            continue
        j = i
        while j < n and not (text[j].isspace() or text[j] in _NAME_STOPS):
            j += 1
        if j == n or text[j].isspace() or text[j] in ",)":
            dot = text.rfind(".", i, j)
            if i < dot < j - 1 and all(char in _SUFFIX_CHARACTERS for char in text[dot + 1:j]):
                found.append(text[dot:j])
        i = j
    return found


def duplication_sharing_fix(message: str) -> str:
    """The sharing fix of a duplicate-name message: the advice of the language group of the files it names (the files
    after "other files:" when the message has them), else the neutral text"""
    listed = message.split("other files:", 1)[-1]
    groups = {_SUFFIX_GROUP.get(suffix) for suffix in _file_suffixes(listed)} - {None}
    if len(groups) != 1:
        return NEUTRAL_SHARING_FIX
    group = groups.pop()
    return INHERITANCE_FIX if group == "inheritance" else NO_INHERITANCE_FIXES[group]


def class_like_fix(fix: str, message: str) -> str:
    """The fix for a class over its methods limit, for a finding of a class-like type: its keyword in place of class,
    as the finding and its suggestion name it (the designer's answer 11b of 2026-12-07; checkers.size reads the
    keyword and words the sentence); every other fix as it is"""
    from ..checkers.size import class_finding_keyword, class_limit_suggestion
    keyword = class_finding_keyword(message)
    if keyword is None or keyword == "class" or fix != CLASS_FIX:
        return fix
    from ..visible import with_article
    return CLASS_FIX_WORDS.format(named=with_article(keyword), suggestion=class_limit_suggestion(keyword))


class ExplainViolationTool(MCPTool):
    """Explains a violation."""
    
    # Knowledge base of violation explanations: every violation type (Violation.type) that can appear in a check
    # result has an entry, the texts of the table of kinds (core_findings_texts)
    VIOLATION_EXPLANATIONS = EXPLANATIONS
    
    def get_tool_name(self) -> str:
        return "explain_violation"
    
    def get_tool_schema(self) -> Dict:
        return {
            "description": "Explains what a type of violation means and gives common ways to fix it",
            "inputSchema": input_schema(self.get_tool_name()),
        }
    
    @takes_arguments
    def execute_tool(self, guard: Headrace, arguments: Arguments) -> Any:
        from ..config_renamed import renamed_name  # an old kind name reads as the new one for one tag (answer 32)
        violation_type, message = renamed_name(arguments["violation_type"]), arguments["message"]
        explanation = self.VIOLATION_EXPLANATIONS.get(violation_type, {
            "description": "unknown violation type; known types: " + ", ".join(self.VIOLATION_EXPLANATIONS),
            "common_fixes": [],
        })
        
        fixes = explanation["common_fixes"]
        rule = EXTRA_FIX.get(violation_type)  # the fix the kind's row adds by the message (core_findings)
        if rule == OVERRIDE_BASES and str(message).startswith("function name "):
            fixes = fixes + [OVERRIDE_BASES_FIX]
        if rule == LANGUAGE_SHARING:
            sharing = duplication_sharing_fix(str(message))
            fixes = [sharing if fix == NEUTRAL_SHARING_FIX else fix for fix in fixes]
        fixes = [class_like_fix(fix, str(message)) for fix in fixes]  # the class fix is a size kind's alone
        return {
            "type": violation_type,
            "message": message,
            "explanation": explanation["description"],
            "fixes": fixes,
        }
