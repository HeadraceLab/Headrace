"""
Xcode property lists - the literal reader of a project.pbxproj (the old-style property list Xcode writes): its tokens
and the objects dictionary, with the tables the target resolution shares

Moved out of swift_xcode, which re-exports every moved name and resolves the targets from what this reads. _objects
reads the entries of the innermost open dictionary and hands each bracket to _Brackets, which gives an opener its
role and turns a closed object into a record. It imports nothing from Headrace.
"""
import re
from typing import Dict, Iterator, List, Optional, Tuple

# Above any of these the project file reads as no targets (with _MAX_PBXPROJ_BYTES in swift_xcode)
_MAX_PBXPROJ_OBJECTS = 100_000
_MAX_PBXPROJ_DEPTH = 64

_GROUP = "PBXGroup"
_FILE_REFERENCE = "PBXFileReference"
_SYNCHRONIZED_GROUP = "PBXFileSystemSynchronizedRootGroup"
_EXCEPTION_SET = "PBXFileSystemSynchronizedBuildFileExceptionSet"
# The objects the resolution reads; every other object is passed over as it is read and costs nothing
_KEPT_KINDS = frozenset({"PBXProject", "PBXNativeTarget", "PBXSourcesBuildPhase", "PBXBuildFile", _FILE_REFERENCE,
                         _GROUP, _SYNCHRONIZED_GROUP, _EXCEPTION_SET, "PBXTargetDependency", "XCConfigurationList",
                         "XCBuildConfiguration"})
# The fields of an object that are read: scalars, and lists of scalars
_SCALAR_KEYS = frozenset({"isa", "name", "path", "sourceTree", "productType", "fileRef", "target", "mainGroup",
                          "projectDirPath", "buildConfigurationList"})
_LIST_KEYS = frozenset({"children", "files", "buildPhases", "targets", "exceptions", "membershipExceptions",
                        "explicitFolders", "fileSystemSynchronizedGroups", "dependencies", "buildConfigurations"})
# The build settings that are read, in the order they name the module
_MODULE_NAME, _PRODUCT_NAME = "PRODUCT_MODULE_NAME", "PRODUCT_NAME"

# One token: a comment opener, a quote, one punctuation character, or a run of other characters (a / is part of a
# run unless a comment opens with it). One + over single-character alternatives: no backtracking.
_PBX_TOKEN = re.compile(r'/\*|//|"|[{}()=;,]|(?:[^\s"{}()=;,/]|/(?![*/]))+')
_ESCAPE = re.compile(r"\\(U[0-9A-Fa-f]{4}|.)", re.S)
_ESCAPED = {"n": "\n", "t": "\t", "r": "\r"}
_SCALAR = "s"
_PUNCTUATION = {mark: (mark, None) for mark in "{}()=;,"}
_OPENER_OF = {"}": "{", ")": "("}

# What the values of an open bracket are read for
_ROOT, _OBJECTS, _OBJECT, _LIST, _SETTINGS, _SKIP = range(6)
# Where a dictionary stands in its key = value; entry: before the key, after it, after =, after the value, and
# passing over a malformed entry up to its ;
_KEY, _EQUALS, _VALUE, _END, _RESYNC = range(5)


def _unescape(match) -> str:
    escaped = match.group(1)
    if len(escaped) == 5:
        return chr(int(escaped[1:], 16))
    return _ESCAPED.get(escaped, escaped)


def _string_end(text: str, start: int) -> int:
    """The index of the quote closing the string whose text starts at start, -1 when none does. A quote behind an odd
    run of backslashes is escaped; the run is counted by walking back from the quote, which stops at the character
    before it, so each backslash is counted once in all."""
    position = start
    while True:
        quote = text.find('"', position)
        if quote < 0:
            return -1
        back = quote
        while back > start and text[back - 1] == "\\":
            back -= 1
        if (quote - back) % 2 == 0:
            return quote
        position = quote + 1


def _tokens(text: str) -> Iterator[Tuple[str, Optional[str]]]:
    """(punctuation, None) or (_SCALAR, the scalar's text, unescaped when quoted), in order; comments are passed over.
    A string or a comment left open ends the text. A generator: no token list is kept."""
    search = _PBX_TOKEN.search
    position = 0
    while True:
        match = search(text, position)
        if match is None:
            return
        token = match.group()
        end = match.end()
        if token == "/*":
            close = text.find("*/", end)
            if close < 0:
                return
            position = close + 2
        elif token == "//":
            close = text.find("\n", end)
            if close < 0:
                return
            position = close + 1
        elif token == '"':
            close = _string_end(text, end)
            if close < 0:
                return
            raw = text[end:close]
            yield _SCALAR, (_ESCAPE.sub(_unescape, raw) if "\\" in raw else raw)
            position = close + 1
        else:
            position = end
            yield _PUNCTUATION.get(token) or (_SCALAR, token)


class _Brackets:
    """The open brackets of one _objects walk and what closing them completes: the stack (each open bracket as
    [opener, role, place in the entry, key, the dict or list its values go to, object id]), the records of the
    objects closed so far, and how far the objects dictionary is"""
    __slots__ = ("stack", "records", "objects", "count", "root_seen")

    def __init__(self):
        self.stack: List[list] = []
        self.records: Dict[str, Dict] = {}
        self.objects = 0         # 0: not opened, 1: open, 2: closed
        self.count = 0
        self.root_seen = False

    def open(self, kind: str, top: Optional[list]) -> bool:
        """A { or ( after the bracket top (None at the top level): it goes on the stack with the role its place gives
        it (the root dictionary, its objects dictionary, an object, a list or the build settings that are read, else
        _SKIP). False when brackets nest deeper than _MAX_PBXPROJ_DEPTH or the objects are more than
        _MAX_PBXPROJ_OBJECTS"""
        if len(self.stack) >= _MAX_PBXPROJ_DEPTH:
            return False
        role, into, ident = _SKIP, None, None
        if top is None:
            if kind == "{" and not self.root_seen:
                role, self.root_seen = _ROOT, True
        elif top[0] == "{" and top[2] == _VALUE:
            parent, key = top[1], top[3]
            top[2] = _END
            if parent == _ROOT:
                if kind == "{" and key == "objects" and self.objects == 0:
                    role, self.objects = _OBJECTS, 1
            elif parent == _OBJECTS:
                if kind == "{":
                    self.count += 1
                    if self.count > _MAX_PBXPROJ_OBJECTS:
                        return False
                    role, into, ident = _OBJECT, {}, key
            elif parent == _OBJECT:
                if kind == "(" and key in _LIST_KEYS:
                    role, into = _LIST, []
                    top[4][key] = into
                elif kind == "{" and key == "buildSettings":
                    role, into = _SETTINGS, {}
                    top[4][key] = into
        elif top[0] == "{":
            top[2] = _RESYNC
        self.stack.append([kind, role, _KEY, None, into, ident])
        return True

    def close(self, kind: str) -> None:
        """A } or ): the innermost open bracket closes when it is of that kind (else the token is ignored); an object
        of a kind in _KEPT_KINDS becomes a record, and the objects dictionary is closed"""
        stack = self.stack
        if not stack or stack[-1][0] != _OPENER_OF[kind]:
            return
        frame = stack.pop()
        if frame[1] == _OBJECT:
            if frame[4].get("isa") in _KEPT_KINDS:
                self.records[frame[5]] = frame[4]
        elif frame[1] == _OBJECTS:
            self.objects = 2


def _objects(text: str) -> Optional[Tuple[Dict[str, Dict], Optional[str]]]:
    """({id: the read fields of each object of a kind in _KEPT_KINDS}, the root's rootObject), or None when the
    objects dictionary never opens or never closes, holds more than _MAX_PBXPROJ_OBJECTS objects, or brackets nest
    deeper than _MAX_PBXPROJ_DEPTH. One pass over the tokens with a stack of the open brackets; a closing bracket
    that does not match the innermost open one is ignored, and a token out of place ends its entry, the walk taking
    up again after the next ; of its dictionary."""
    brackets = _Brackets()
    stack = brackets.stack
    root_object = None
    for kind, value in _tokens(text):
        top = stack[-1] if stack else None
        if kind == _SCALAR:
            if top is None:
                continue
            if top[0] == "(":
                if top[1] == _LIST:
                    top[4].append(value)
                continue
            place = top[2]
            if place == _KEY:
                top[3], top[2] = value, _EQUALS
            elif place == _VALUE:
                top[2] = _END
                role, key = top[1], top[3]
                if role == _OBJECT:
                    if key in _SCALAR_KEYS:
                        top[4][key] = value
                elif role == _SETTINGS:
                    if key == _MODULE_NAME or key == _PRODUCT_NAME:
                        top[4][key] = value
                elif role == _ROOT and key == "rootObject":
                    root_object = value
            elif place != _RESYNC:
                top[2] = _RESYNC
        elif kind == "=":
            if top is not None and top[0] == "{":
                top[2] = _VALUE if top[2] == _EQUALS else _RESYNC
        elif kind == ";":
            if top is not None and top[0] == "{":
                top[2] = _KEY
        elif kind == "{" or kind == "(":
            if not brackets.open(kind, top):
                return None
        elif kind != ",":
            brackets.close(kind)
    if brackets.objects != 2:
        return None
    return brackets.records, root_object
