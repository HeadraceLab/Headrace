"""
MCP switches - the one reader of the server's on/off environment variables

switch(name, default): 1, true, yes and on turn the variable on, 0, false, no and off turn it off, stripped and
case-folded; unset or empty gives the default; any other value gives the default too and is said once in this process,
as a start-up setting the server cannot use is said (a warning in the log: the variable, what is used instead, the
value as written). The server's switches: STRUCTURED_RESULTS (on by default: the result's schema and its data, read by
mcp_answer) and AUTO_SENSING (off by default: the sensing after each call, read by mcp_server).
"""
import os
import threading

STRUCTURED_RESULTS = "HEADRACE_STRUCTURED_RESULTS"
AUTO_SENSING = "HEADRACE_AUTO_SENSING"
ON_WORDS, OFF_WORDS = ("1", "true", "yes", "on"), ("0", "false", "no", "off")
UNKNOWN = "{name} should be one of {words}; using the default ({default}): {value}"

_lock = threading.Lock()
_warned: set = set()


def forget_said() -> None:
    """Forget the values said (the tests' isolation)"""
    with _lock:
        _warned.clear()


def switch(name: str, default: bool) -> bool:
    """Whether the switch name is on: its word, or the default (said once for a value of no word)"""
    raw = os.environ.get(name, "")
    word = raw.strip().casefold()
    if word in ON_WORDS:
        return True
    if word in OFF_WORDS:
        return False
    if word:
        with _lock:
            said = (name, raw) in _warned
            _warned.add((name, raw))
        if not said:
            from .log import write_log
            from .visible import shown_value  # a value as written, one escape where it is printed (class E)
            write_log(UNKNOWN.format(name=name, words=", ".join(ON_WORDS + OFF_WORDS),
                                     default="on" if default else "off", value=shown_value(raw)), "warning")
    return default
