"""
MCP overrides - the line of the MCP instructions that lists the naming overrides (the designer's answer 41;
design-rules-forms section 2, "What the outputs show"): after the line of size overrides, only when an entry of the
top-level overrides list writes a naming key; each of the first entries with the style keys it sets, in the form of
the size overrides line (mcp_sections.size_override_lines). A style is written as the style names the naming check
knows, joined by "|" (a member it does not know constrains nothing and is never repeated), through listed, the one rule
of every value of the rules file in the instructions (one line, cut at 48 characters; docs/GUIDE.md)
"""

from typing import Any, Callable, Dict, List, Sequence

from .config_keys import NAMING_STYLE_KEYS
from .config_overrides import naming_entries


def naming_override_lines(config: Dict, listed: Callable[[Sequence[Any], int], str], limit: int) -> List[str]:
    """The line of naming overrides, [] when no entry writes a naming key; listed as for size_override_lines"""
    entries = naming_entries(config)
    if not entries:
        return []
    clauses = [f"{listed([entry['pattern']], limit)} ({_styles(entry, listed) or 'no valid style'})"
               for entry in entries[:limit]]
    if len(entries) > limit:
        clauses.append(f"and {len(entries) - limit} more")
    return [f"Naming overrides (first match applies): {'; '.join(clauses)}."]


def _styles(entry: Dict, listed: Callable[[Sequence[Any], int], str]) -> str:
    """The style keys an entry sets, each with its style as known_styles gives it, through listed"""
    return ", ".join(f"{key} {listed([known_styles(entry[key])], 1)}" for key in NAMING_STYLE_KEYS if key in entry)


def known_styles(value: Any) -> str:
    """A style value as the instructions name it: its members the naming check knows, joined by "|" (the loader keeps
    a value with at least one, config_naming)"""
    from .checkers.naming import STYLE_CHECKS, style_members
    return "|".join(member for member in style_members(value) if member in STYLE_CHECKS)
