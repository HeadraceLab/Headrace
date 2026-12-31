"""
Config naming - the style keys of a naming section as the loader reads them (AZL-21; brief cfg of 2026-11-23, item 8)

A style key whose value is not a string, or a string with no style name the naming check knows (a name that is no
style, "|"), is dropped with a warning and takes its default (in family rules the level below, as config_keys.fallback
words it); a value with a known style name keeps it, and rules check warns about an unknown alternative beside it.
Split out of config_normalize, which calls it for every naming section.
"""

from typing import Dict

from .config_keys import NAMING_STYLE_KEYS, fallback, wrong

_DEFAULT = "using the default value"


def normalize_naming_styles(naming: Dict, warn) -> Dict:
    """naming (a mapping) with each style key that cannot be used dropped, each with a warning"""
    from .checkers.naming import STYLE_CHECKS, style_members  # the checker's style names
    result = dict(naming)
    for key in NAMING_STYLE_KEYS:
        value = result.get(key)
        if value is not None and not isinstance(value, str):
            warn(wrong(f"naming.{key} should be a naming style name (such as snake_case) or null, {fallback(_DEFAULT)}",
                       f"naming.{key}", value))
            del result[key]
        elif isinstance(value, str) and not any(member in STYLE_CHECKS for member in style_members(value)):
            if style_members(value):
                warn(wrong(f"naming.{key}: '{value}' is not a known style (known styles: {', '.join(STYLE_CHECKS)}), "
                           f"{fallback(_DEFAULT)}", f"naming.{key}", value,
                           right=f"a style the check knows ({', '.join(STYLE_CHECKS)})"))
            else:
                warn(wrong(f"naming.{key}: '{value}' names no style, {fallback(_DEFAULT)}", f"naming.{key}", value,
                           right=f"a style the check knows ({', '.join(STYLE_CHECKS)})"))
            del result[key]
    return result
