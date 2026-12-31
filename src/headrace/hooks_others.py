"""
What the hooks directory holds beside this tool's hooks, as `headrace hooks status` names it: the hooks that are not
this tool's and the files ending in -backup, by name, or why the directory cannot be listed.

The designer's answer 11 of 2026-12-10: by name only, one line each, without recognizing whose they are; nothing shown
when there is nothing to show. Which entries count is decided here (a rule, not a list of git's hook names, so a hook
name git adds later is still named); `hooks install` and `hooks uninstall` never read it.
"""
from pathlib import Path

from .unsearchable import CANNOT_TELL, directory_presence, listing
from .visible import visible

# The lines of `hooks status` on what else the hooks directory holds, each by name only, without recognizing whose it
# is
OTHER_HOOK, BACKUP_FILE = "hook not of this tool: ", "backup file: "


def _no_directory(path: Path, base: Path) -> bool:
    """Whether the entry at path counts as no directory, as the one function tells it (unsearchable.directory_presence):
    a link is named, except one that leads to a directory, which counts as that directory; an entry it cannot classify,
    for whatever reason (gone since the listing, a full path longer than the system takes, any OSError), counts as a
    file, so that it is named and not taken for not there (the lead's rulings of 2026-12-10)"""
    try:
        return not directory_presence(path, base)[1]
    except OSError:
        return True


def others(hooks_dir: Path, base: Path, is_ours, unreadable) -> dict:
    """What hooks_dir holds beside this tool's hooks: "others", the hooks that are not this tool's (each entry directly
    in it that is no directory, whose name ends neither in .sample, git's examples, nor in -backup, for which is_ours
    is false and that is not among unreadable, which have their own line), "backups", the files whose name ends in
    -backup, whoever's; each sorted by name, a key only when not empty; "not_listed", the listing's reason (the
    directory named relative to base), for a hooks directory that can be searched but not listed"""
    told = listing(hooks_dir, base)
    if told.answer == CANNOT_TELL:
        return {"not_listed": told.reason}
    files = sorted(name for name in told.names if _no_directory(hooks_dir / name, base))
    found = {"others": [name for name in files if not name.endswith((".sample", "-backup"))
                        and name not in unreadable and not is_ours(hooks_dir / name)],
             "backups": [name for name in files if name.endswith("-backup")]}
    return {key: names for key, names in found.items() if names}


def lines(found: dict) -> list:
    """The lines of `hooks status` for what others found: one per hook, then one per backup file, each name as
    Headrace writes a name for a person (visible), then the reason the directory cannot be listed"""
    shown = [OTHER_HOOK + visible(name) for name in found.get("others", [])]
    shown += [BACKUP_FILE + visible(name) for name in found.get("backups", [])]
    return shown + ([found["not_listed"]] if "not_listed" in found else [])
