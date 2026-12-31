"""The size limits the product gives a file of a language family, and the end of the range above them (design A,
section 6.2): a test sizes its fixtures from here, so a change of a family's built-in value touches no test but the
table's own (tests/test_size_limits_by_family.py). Every value is asked of the product (config_keys.size_default,
config_keys.range_end); nothing here writes a number of the table."""
from headrace.config_keys import DEFAULT_RANGE_PERCENT, range_end, size_default

FILE, FUNCTION, CLASS = "max_file_lines", "max_function_lines", "max_class_methods"


def limit(family: str = "python", key: str = FILE) -> int:
    """The built-in limit key of a file of family"""
    return size_default(key, family)


def end(family: str = "python", key: str = FILE, percent: int = DEFAULT_RANGE_PERCENT) -> int:
    """The end of the range above the built-in limit: the largest count that is still an info finding"""
    return range_end(limit(family, key), percent)


def over(family: str = "python", key: str = FILE) -> int:
    """One past the end of the range: the smallest count that is a finding at its level (warning by default)"""
    return end(family, key) + 1


def size_sentence(family: str = "python", ranged: bool = True) -> str:
    """The size sentence of the MCP instructions for a project of family whose rules write no size and that reads no
    other family with limits of its own (design A, ruling 12): its long form, with the range above the limits, which
    is sent where it fits; ranged False: its plain form, without the range"""
    methods = limit(family, CLASS)
    limits = [f"{limit(family, FILE)} lines per file", f"{limit(family, FUNCTION)} lines per function"] + (
        [f"{methods} methods per class"] if methods is not None else [])
    above = f"; up to {DEFAULT_RANGE_PERCENT} % over a limit is an info finding" if ranged else ""
    return f"Size limits: {', '.join(limits)}{above}."


def thresholds_line(source: str, family: str = "python", **written) -> str:
    """The text output's Thresholds line of a file of family (or a project whose primary family it is) whose rules
    write the values given (file=, function=, methods=) and no other size key"""
    file, function = written.get("file", limit(family, FILE)), written.get("function", limit(family, FUNCTION))
    methods = written.get("methods", limit(family, CLASS))
    parts = [f"file {file} line{'s' if file != 1 else ''}", f"function {function} lines"] + (
        [f"class {methods} methods"] if methods is not None else [])
    return f"Thresholds: {', '.join(parts)}, range {DEFAULT_RANGE_PERCENT} % ({source})"


def recorded(family: str, **written) -> dict:
    """The limits a baseline (by_family) and a directory's thresholds give a family whose rules in effect write the
    size keys written: its limits over its own built-in values, those with an effect for it"""
    from headrace.checkers.size import SizeChecker
    from headrace.config_family import with_effect
    return with_effect(SizeChecker(written, family).thresholds(), family)
