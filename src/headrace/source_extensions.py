"""
Source extensions - the extensions of source files, for the count of the files a scan walks past (follow-up ruling
S1): the extensions the languages of Headrace read, and a fixed list of other well-known source extensions. Written as
extensions only, lower case; a file's extension is compared lower-cased.
"""
from typing import Callable, Dict, Iterable, List

from .languages import EXTENSION_MAP, is_swift_manifest
from .source_walk import ignores_file
from .visible import count_noun

# Other well-known source extensions (compiled and scripting code, component files), beyond those of EXTENSION_MAP
OTHER_SOURCE_EXTENSIONS = frozenset({
    ".c", ".pyx", ".pxd", ".pxi",
    ".f", ".for", ".ftn", ".f77", ".f90", ".f95", ".f03", ".f08", ".fpp",
    ".m", ".mm", ".cu", ".cuh", ".s", ".asm",
    ".rb", ".pl", ".pm", ".lua", ".scala", ".groovy", ".dart", ".ex", ".exs", ".erl", ".hrl", ".hs", ".ml", ".mli",
    ".fs", ".fsi", ".fsx", ".vb", ".clj", ".cljs", ".cljc", ".jl", ".zig", ".nim", ".cr", ".pas", ".adb", ".ads",
    ".sol", ".vue", ".svelte",
})
# Every source extension: those the languages of Headrace read (lower-cased) and the other well-known ones
SOURCE_EXTENSIONS = frozenset({suffix.lower() for suffixes in EXTENSION_MAP.values() for suffix in suffixes}
                              | OTHER_SOURCE_EXTENSIONS)
# The extensions unread_sources lists by name, the rest summed as "other"; the extensions the text line names
MAX_LISTED = 20
MAX_NAMED = 5
UNREAD_LINE = "Not checked: {count} no language of this project reads ({extensions})"


def source_extension(name: str) -> str:
    """The lower-cased extension of a file name when it is a source extension (SOURCE_EXTENSIONS), else "": a hidden
    file without another dot and the Swift package manifests (Package.swift, which no source walk collects) have
    none"""
    dot = name.rfind(".")
    if dot <= 0:
        return ""
    extension = name[dot:].lower()
    if extension not in SOURCE_EXTENSIONS or (extension == ".swift" and is_swift_manifest(name)):
        return ""
    return extension


def unread_collector(found: List[str], gitignore) -> Callable:
    """The passed hook of source_walk.walk_source_files that appends to found the relative path of each file the walk
    passes over whose extension is a source extension (source_extension), unless the .gitignore index gitignore (or
    None) ignores it; only regular files"""
    def passed(rel: str, entry) -> None:
        if source_extension(entry.name) and not ignores_file(gitignore, rel.rpartition("/")[0], entry.name) \
                and entry.is_file():
            found.append(rel)
    return passed


def counts_by_extension(paths: Iterable[str]) -> Dict[str, int]:
    """The number of paths per source extension, largest first, ties by extension; each extension in the spelling
    most of its files have (the lower-case one on a tie; ruling RV6 of 2026-11-13: .Rmd, not .rmd)"""
    spellings: Dict[str, Dict[str, int]] = {}
    for path in paths:
        name = path.rpartition("/")[2]
        extension = source_extension(name)
        if extension:
            spelled = spellings.setdefault(extension, {})
            spelled[name[-len(extension):]] = spelled.get(name[-len(extension):], 0) + 1
    counts = {max(spelled, key=lambda spelling: (spelled[spelling], spelling == extension, spelling)):
              (sum(spelled.values()), extension) for extension, spelled in spellings.items()}
    ordered = sorted(counts.items(), key=lambda item: (-item[1][0], item[1][1]))
    return {spelling: count for spelling, (count, _) in ordered}


def unread_sources(paths: Iterable[str]) -> Dict:
    """The unread_sources object of the paths of files no language of the project reads: their total and their number
    per extension (counts_by_extension), at most MAX_LISTED extensions, the rest summed as "other\""""
    counts = counts_by_extension(paths)
    listed = dict(list(counts.items())[:MAX_LISTED])
    rest = sum(list(counts.values())[MAX_LISTED:])
    if rest:
        listed["other"] = rest
    return {"total": sum(counts.values()), "by_extension": listed}


def unread_line(paths: Iterable[str]) -> str:
    """The line of the directory results for the paths of unread_sources: "Not checked: <n> source files no language
    of this project reads (<.ext> <count>, ...)" (ruling RV6), at most MAX_NAMED extensions and "and <k> more
    extensions"; "" for none"""
    counts = counts_by_extension(paths)
    if not counts:
        return ""
    total = sum(counts.values())
    named = ", ".join(f"{extension} {count}" for extension, count in list(counts.items())[:MAX_NAMED])
    more = len(counts) - MAX_NAMED
    if more > 0:
        named += f" and {count_noun(more, 'more extension', plural='more extensions')}"
    return UNREAD_LINE.format(count=count_noun(total, "source file", plural="source files"), extensions=named)
