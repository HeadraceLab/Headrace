"""
Plain symbols - the one table of the symbols the text outputs of Headrace print and the ASCII form of each (G-27), and
its use: plain_text. The command line's plain mode (cli_plain) and the Git hooks (hooks) read it; nothing else lists a
symbol's plain form.
"""

from typing import Tuple

PLAIN_ENV = "HEADRACE_PLAIN"  # 1 turns the plain mode on (cli_plain)

# (symbol, plain form): each a symbol some text output prints (tests/test_cli_plain_outputs.py holds that every row is
# produced), with its variation selector where the program writes one
SYMBOLS: Tuple[Tuple[str, str], ...] = (
    ("✅", "[OK]"),
    ("❌", "[FAIL]"),
    ("⚠️", "[WARN]"),
    ("ℹ️", "[INFO]"),
    ("⏭️", "[SKIP]"),
    ("⛔", "[BLOCKED]"),
)
_LONGEST_FIRST = sorted(SYMBOLS, key=lambda item: -len(item[0]))


def plain_text(text: str) -> str:
    """text with each symbol of the table replaced by its plain form"""
    if text.isascii():
        return text
    for symbol, plain in _LONGEST_FIRST:
        text = text.replace(symbol, plain)
    return text


def sh_mark(symbol: str, variable: str = "headrace_mark") -> str:
    """The sh lines that set variable to symbol, or to its plain form when HEADRACE_PLAIN is 1 (the post-commit hook's
    wrapper)"""
    plain = dict(SYMBOLS)[symbol]
    return (f"{variable}='{symbol}'\n"
            f'if [ "${PLAIN_ENV}" = "1" ]; then {variable}=\'{plain}\'; fi\n')


def plain_table() -> str:
    """The table, the longer symbols first, as the Python source of a tuple, for a hook script that cannot import
    headrace"""
    return repr(tuple(_LONGEST_FIRST))
