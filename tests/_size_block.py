"""The line headrace init prints after writing a rules file since design D (the designer's ruling 1 and FINAL answer
of 2026-12-14): the fallback and the true ways to write a family's limits, in config_size_block's one wording. Tests
that list init's notes for another purpose leave it out with without_fallback; tests/test_size_defaults_at_init.py
holds the line itself."""
from headrace.config_size_block import FALLBACK, FALLBACK_NOTE

FALLBACK_LINE = f"note: {FALLBACK_NOTE}"


def without_fallback(lines):
    """lines (init's output) without the fallback's line"""
    return [line for line in lines if line != FALLBACK_LINE]


# The fallback sentence rules check says where a family's own rules write limits (the designer's later third version, section
# part 3: so that it survives a save that drops the comments); tests that list rules check's lines for another purpose
# leave it out with without_rules_check_fallback
RULES_CHECK_FALLBACK = f"{FALLBACK[0].upper()}{FALLBACK[1:]}"


def without_rules_check_fallback(lines):
    """lines of rules check (strings, "info: " lines or bare messages, or (level, message) pairs) without the fallback"""
    return [line for line in lines if (line[1] if isinstance(line, tuple) else line) not in (
        RULES_CHECK_FALLBACK, f"info: {RULES_CHECK_FALLBACK}")]
