"""
Config proposal cover - from a set of marked files to the short list of globs a path proposal writes (the cover rule,
design-init-proposals.md, section 3, the cover rule; the refresh of 2026-11-29, sections 3 and 4)

1. the forms of the recogniser (config_proposal_globs: a language's test-name globs), each kept when every scanned file it matches is marked and it names a marked file no earlier
   entry names;
2. the outermost directories all of whose scanned files are marked and that make the mark themselves (`tests/**`:
   a test directory or a project's test location, the vendored directory itself; never a parent above it, nor a
   directory whose files are marked only by their names: the lead's ruling of 2026-11-30), those that share their
   last one or two components, or a test-directory form of the rule (`**/*Tests/**`), written once when that is
   exact and names two directories or more;
3. the marked files still unnamed that have a finding, each by itself, at most FILES_NAMED; the rest are counted
   (not_named);
4. an entry all of whose files an earlier entry matches is not written.

The directories (2) come before the forms (1), so that a test directory is named as a directory. The entries name the
marked set, with or without findings, so that two environments that measure differently write the same globs. A
name from the project is written as checkers.path_globs.literal_glob writes it, the one escape of a glob of the rules
file, so that every reader reads it as that path alone; a path no glob can name (a backslash) stays unnamed and is
counted.
"""
from fnmatch import fnmatchcase
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Sequence, Set, Tuple

from .checkers.path_globs import glob_match, literal_glob

# The most marked files with findings a proposal names one by one (step 3); the rest are counted
FILES_NAMED = 10


class Cover(NamedTuple):
    """The globs of a cover (in order), and how many marked files with a finding none of them names"""
    globs: Tuple[str, ...]
    not_named: int


def matched(glob: str, files: Iterable[str]) -> List[str]:
    """The files glob matches"""
    return [path for path in files if glob_match(glob, path)]


def _directories(files: Sequence[str], marked: Set[str], marking: Optional[Callable[[str], bool]] = None) -> List[str]:
    """The outermost directories (not the root) all of whose files are marked and that marking (None: every one)
    accepts as making the mark themselves"""
    total: Dict[str, int] = {}
    inside: Dict[str, int] = {}
    for path in files:
        parts = path.split("/")[:-1]
        for index in range(1, len(parts) + 1):
            directory = "/".join(parts[:index])
            total[directory] = total.get(directory, 0) + 1
            inside[directory] = inside.get(directory, 0) + (path in marked)
    full = {directory for directory, count in total.items()
            if inside[directory] == count and (marking is None or marking(directory))}
    return sorted(directory for directory in full
                  if not any("/".join(directory.split("/")[:i]) in full for i in range(1, directory.count("/") + 1)))


def _tail_globs(directory: str, forms: Sequence[str]) -> List[str]:
    """The globs that name directory by its last one or two components (none where no glob can name them,
    literal_glob), or by a directory form (**/<form>/**) its last components match"""
    parts = directory.split("/")
    tails = [literal_glob("/".join(parts[-count:]), at_start=False) for count in (1, 2)[:len(parts)]]
    found = [f"**/{tail}/**" for tail in tails if tail is not None]
    for form in forms:
        names = form[3:-3].split("/")
        if len(parts) >= len(names) and all(fnmatchcase(part, name) for part, name in zip(parts[-len(names):], names)):
            found.append(form)
    return found


def _exact(glob: str, files: Sequence[str], marked: Set[str]) -> List[str]:
    """The files glob matches when every one is marked and there is one; [] otherwise"""
    found = matched(glob, files)
    return found if found and all(path in marked for path in found) else []


def _directory_globs(files: Sequence[str], marked: Set[str], forms: Sequence[str],
                     marking: Optional[Callable[[str], bool]] = None) -> List[str]:
    """Step 2: the globs of the outermost marked directories, a shared tail or form written once (exact, two or more
    directories), sorted"""
    left = _directories(files, marked, marking)
    groups: Dict[str, Set[str]] = {}
    for directory in left:
        for glob in _tail_globs(directory, forms):
            groups.setdefault(glob, set()).add(directory)
    chosen = []
    for glob, directories in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        directories = directories & set(left)
        if len(directories) > 1 and _exact(glob, files, marked):
            chosen.append(glob)
            left = [directory for directory in left if directory not in directories]
    written = [literal_glob(directory) for directory in left]  # a directory no glob can name stays unnamed
    return sorted(chosen + [glob + "/**" for glob in written if glob is not None])


def _form_globs(files: Sequence[str], marked: Set[str], forms: Sequence[str], named: Set[str]) -> List[str]:
    """Step 1: the forms that are exact and name a marked file not named yet (named grows)"""
    chosen = []
    for glob in forms:
        found = _exact(glob, files, marked)
        if found and not set(found) <= named:
            chosen.append(glob)
            named.update(found)
    return chosen


def without_shadowed(globs: Sequence[str], files: Sequence[str]) -> List[str]:
    """Step 4: the globs left when each one all of whose files earlier ones match is dropped"""
    kept, named = [], set()
    for glob in globs:
        found = set(matched(glob, files))
        if found and not found <= named:
            kept.append(glob)
            named |= found
    return kept


def cover(files: Sequence[str], marked: Set[str], findings: Set[str], name_forms: Sequence[str],
          directory_forms: Sequence[str], marking: Optional[Callable[[str], bool]] = None) -> Cover:
    """The cover of the marked files (a subset of files, the scanned files) whose findings lie in findings (a subset
    of marked): the steps of this module's rule; marking (a directory -> whether the directory itself makes the mark
    of its files) limits step 2"""
    marked = set(marked)
    named: Set[str] = set()
    globs = _directory_globs(files, marked, directory_forms, marking)
    named.update(path for glob in globs for path in matched(glob, files))
    globs += _form_globs(files, marked, name_forms, named)
    named = {path for glob in globs for path in matched(glob, files)}
    unnamed = [path for path in sorted(findings) if path not in named]
    single = [glob for glob, path in ((literal_glob(path), path) for path in unnamed)
              if glob is not None and matched(glob, files) == [path]]
    globs = without_shadowed(globs + single[:FILES_NAMED], files)
    named = {path for glob in globs for path in matched(glob, files)}
    return Cover(tuple(globs), sum(1 for path in findings if path not in named))
