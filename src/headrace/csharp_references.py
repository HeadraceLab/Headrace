"""
C# references - the type names a C# file uses outside its declarations, and the line of each first use

The distinct upper-case names a file reads outside its using directives and namespace declarations, which the scan
entry records as referenced_names, and the line where each is first used. Split out of csharp_symbols, which
re-exports every name; it imports only source_masking, csharp_syntax and csharp_walk.
"""
import re
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .source_masking import line_at, mask_source, newline_offsets
from .csharp_syntax import CsharpSymbols, _IDENTIFIER
from .csharp_walk import _declarations_blanked, csharp_symbols

# A file that uses more distinct upper-case names than this records none (see referenced_names)
MAX_REFERENCED_NAMES = 10000
_REFERENCED_NAME = re.compile(r"(?<![\w@])@?(" + _IDENTIFIER + r")")


def _name_uses(text: str, aliases: Set[str]) -> Iterable[Tuple[str, int]]:
    """(name, offset) of each identifier of text that may name a type: not one after a . (a member, x.Name), unless
    the identifier before the . is one of the file's aliases (using M = App.Models; M.Order); one after :: is kept
    (global::App). Each look back skips the whitespace before the identifier and reads the one before the ., so the
    cost stays linear"""
    for match in _REFERENCED_NAME.finditer(text):
        j = match.start() - 1
        while j >= 0 and text[j].isspace():
            j -= 1
        if j >= 0 and text[j] == "." and not (j > 0 and text[j - 1] == "."):
            k = j - 1
            while k >= 0 and text[k].isspace():
                k -= 1
            q = k
            while q >= 0 and (text[q].isalnum() or text[q] == "_"):
                q -= 1
            if text[q + 1:k + 1] not in aliases:
                continue
        yield match.group(1), match.start(1)


def _aliases(symbols: CsharpSymbols) -> Set[str]:
    return {using.alias for using in symbols.usings if using.alias}


def referenced_names(code: str, masked: Optional[str] = None, symbols: Optional[CsharpSymbols] = None
                     ) -> Optional[List[str]]:
    """The distinct names a C# file uses that may be type names, sorted: every identifier of the masked source
    (comments, strings and directives blanked) outside the using directives and namespace declarations (those
    csharp_symbols records; a using statement or declaration keeps its names) that starts with an upper-case letter,
    a verbatim identifier (@Name) without its @, an identifier after a . only when the identifier before the . is
    one of the file's aliases (M.Order for using M = App.Models; x.Name names a member), minus the types, functions and constants the file declares
    (symbols, read with csharp_symbols when not given). None when the file uses more than MAX_REFERENCED_NAMES such
    names (a bounded scan: the caller then links its usings to nothing). Linear in the length of the source."""
    masked = mask_source(code, "csharp") if masked is None else masked
    symbols = csharp_symbols(code, masked) if symbols is None else symbols
    declared = {item.name for item in symbols.types} | {item.name for item in symbols.functions} \
        | {item.name for item in symbols.constants}
    names: Set[str] = set()
    for name, _ in _name_uses(_declarations_blanked(masked, symbols), _aliases(symbols)):
        if name[0].isupper() and name not in declared:
            names.add(name)
            if len(names) > MAX_REFERENCED_NAMES:
                return None
    return sorted(names)


def reference_lines(masked: str, names: Iterable[str], symbols: Optional[CsharpSymbols] = None) -> Dict[str, int]:
    """The line of the first use of each of names in a masked C# source (mask_source(code, "csharp")), outside the
    using directives and namespace declarations, as referenced_names reads them (symbols, csharp_symbols of the
    source, read from the masked source when not given); a name never used is left out. One pass over the source"""
    wanted = set(names)
    found: Dict[str, int] = {}
    if not wanted:
        return found
    symbols = csharp_symbols(masked, masked) if symbols is None else symbols
    text = _declarations_blanked(masked, symbols)
    newlines = newline_offsets(text)
    for name, offset in _name_uses(text, _aliases(symbols)):
        if name in wanted and name not in found:
            found[name] = line_at(newlines, offset)
            if len(found) == len(wanted):
                break
    return found
