"""
C# suppressions - the naming suppressions the C# walk (csharp_walk) attaches to each record

The ranges of lines on which a #pragma warning disable turns the naming rules off, and the [SuppressMessage] and
[GeneratedCode] attributes that cover an item and its members. Split out of csharp_walk, which re-exports every
name; it imports only source_masking and csharp_syntax.
"""
import bisect
import re
from typing import Iterable, List, Optional, Set, Tuple

from .source_masking import line_at
from .csharp_syntax import _GENERATED_ATTRIBUTE, _attribute_name

# The analyzer ids behind the naming rules, which #pragma warning disable and [SuppressMessage] turn off: IDE1006
# (naming rule violation), CA1707 (underscores), CA1715 (the I prefix of interfaces)
NAMING_SUPPRESSION_IDS = ("IDE1006", "CA1707", "CA1715")
_SUPPRESS_ATTRIBUTE = "SuppressMessage"
_PRAGMA_WARNING = re.compile(r"#\s*pragma\s+warning\s+(disable|restore)\b([^/]*)")
_WARNING_ID = re.compile(r"(?<![A-Za-z])[A-Za-z]+\d+")  # from the start of a run of letters only
_NAMING_ID = re.compile(r"\b(?:" + "|".join(NAMING_SUPPRESSION_IDS) + r")\b")


class _Suppressions:
    """The naming suppressions of a file read from its #pragma warning lines: the ranges of lines on which IDE1006,
    CA1707 or CA1715 (or every warning) is disabled, from a disable line up to the restore line that restores it
    (to the end of the file without one)"""

    def __init__(self, code: str, directives: Iterable[Tuple[int, int]], newlines: list):
        self.starts: List[int] = []
        self.ends: List[int] = []
        disabled: Set[str] = set()  # The naming ids disabled, "*" for every warning
        open_from: Optional[int] = None
        for start, end in directives:
            pragma = _PRAGMA_WARNING.match(code, start, end)
            if pragma is None:
                continue
            ids = set(_WARNING_ID.findall(pragma.group(2)))
            naming = {item for item in ids if item in NAMING_SUPPRESSION_IDS} if ids else {"*"}
            if pragma.group(1) == "disable":
                disabled |= naming
            elif ids:
                disabled -= naming
                if "*" in disabled and naming:  # A restore of one id after a disable of every warning
                    disabled = (disabled - {"*"}) | (set(NAMING_SUPPRESSION_IDS) - naming)
            else:
                disabled = set()
            line = line_at(newlines, start)
            if disabled and open_from is None:
                open_from = line
            elif not disabled and open_from is not None:
                self.starts.append(open_from)
                self.ends.append(line)
                open_from = None
        if open_from is not None:
            self.starts.append(open_from)
            self.ends.append(len(newlines) + 2)

    def allows(self, line: int) -> bool:
        """Whether a disabled range covers an item whose name is on line"""
        index = bisect.bisect_right(self.starts, line) - 1
        return index >= 0 and line < self.ends[index]


def _covers_naming(attributes: Iterable[str], code_texts: Iterable[str]) -> bool:
    """Whether an attribute is a [SuppressMessage] with a naming id (read from the unmasked attribute text) or a
    [GeneratedCode]"""
    for text, raw in zip(attributes, code_texts):
        name = _attribute_name(text)
        if name == _GENERATED_ATTRIBUTE or (name == _SUPPRESS_ATTRIBUTE and _NAMING_ID.search(raw)):
            return True
    return False
