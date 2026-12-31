"""
Config version - the version key of the rules file: the integer version of the file's format, a key of the shared
rules file only (the designer's consolidated reply of 2026-11-24, Q7 a and c)

Missing, the file is read as format 1, silently, so no existing project sees a change. A version newer than the
program knows is a warning, and the file is read as the newest format it knows (config_keys.FORMAT_VERSION); a key of
the newer format that it does not know has no effect, and rules check names each as it names every unknown key. A
value that is no positive integer is an error, and the file is read as the current format. Neither stops a check: the
message goes where every other problem of the rules file goes (rules check's findings; the log elsewhere).
"""

from typing import Callable, Dict

from .config_enforcement import _is_positive_int
from .config_keys import FORMAT_VERSION

VERSION_KEY = "version"
# The value read where the key is not written: the first format
FIRST_FORMAT = 1
_NEWER = ("version {version} is newer than the newest format of the rules file this Headrace reads ({newest}); the file "
          "is read as version {newest}, and a key it does not know has no effect (headrace rules check names each)")
_WRONG = ("version should be a positive integer, the version of the format of the rules file; the file is read as "
          "version {newest}")


def format_version(config: Dict, warn: Callable[[str], None]) -> int:
    """The format version the rules file is read as (config: its normalized top-level mapping), after warning (warn)
    about a newer or a wrong version; a wrong one is dropped from config, as every wrong value is"""
    if VERSION_KEY not in config:
        return FIRST_FORMAT
    version = config[VERSION_KEY]
    if not _is_positive_int(version):
        warn(_WRONG.format(newest=FORMAT_VERSION))
        del config[VERSION_KEY]
        return FORMAT_VERSION
    if version > FORMAT_VERSION:
        from .log import said_as  # a warning of rules check (Q7)
        warn(said_as(_NEWER.format(version=version, newest=FORMAT_VERSION), "warning"))
        return FORMAT_VERSION
    return version
