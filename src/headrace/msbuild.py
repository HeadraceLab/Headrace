"""
MSBuild reader - the facts of one C# project file or Directory.Build.props, read by expat as a stream

msbuild_facts reads the properties and items of an MSBuild file with expat (a streaming parser, no tree and no
recursion), and raises for a text that is no MSBuild project (not XML, a DOCTYPE or ENTITY declaration, a root other
than Project); the one load (repository_files.load_repository_file) makes that a file not used, and said, which
reads as an empty manifest. Nothing outside the file is ever fetched. _condition_holds evaluates the Condition attributes the project model
reads. Split out of csharp_projects, which re-exports every name; it imports only the logger from the package.
"""
import re
from typing import Dict, List, NamedTuple, Optional, Tuple
from xml.parsers import expat

from .repository_files import FILE_KINDS, TOO_LARGE, UNPARSED, Loaded, load_repository_file, the_bytes

# A project file is read up to this many bytes; a longer one reads as an empty manifest
_MAX_MANIFEST_BYTES = FILE_KINDS["msbuild"].cap
# The elements a property group or item group may lie in to be evaluated (never a Target, which runs at build time)
_EVALUATED = frozenset({"Choose", "When", "Otherwise"})
# The group elements: one nested directly in a group of its kind is descended into, never recorded
_GROUPS = frozenset({"ItemGroup", "PropertyGroup"})
# The condition an Otherwise branch stands for: it holds when no When does, which the reader never decides
_OTHERWISE = "<otherwise>"
_REFUSED = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)", re.IGNORECASE)
# $(MSBuildProjectName.EndsWith('X')), optionally negated: each run of blanks is one repetition's (two around an
# optional ! split a long run in every way: finding N-9)
_ENDS_WITH = re.compile(r"\s*(?:(!)\s*)?\$\(\s*MSBuildProjectName\s*\.\s*EndsWith\s*\(\s*'([^']*)'\s*\)\s*\)\s*")


class MsbuildFacts(NamedTuple):
    """What the reader takes from one MSBuild file: sdk (an SDK-style project), the properties as (name, value,
    conditions) and the items as (kind, attributes, conditions), in document order; conditions are the Condition
    attributes of the element and of the groups holding it, outermost first"""
    sdk: bool
    properties: List[Tuple[str, str, "Conditions | Tuple[()]"]]
    items: List[Tuple[str, Dict[str, str], "Conditions | Tuple[()]"]]


_EMPTY_FACTS = MsbuildFacts(True, [], [])


class DeclaresEntities(ValueError):
    """A DTD, an entity declaration or an external entity reference: the file is not read"""


_Refused = DeclaresEntities  # its name in csharp_projects' re-exports
_DECLARES = "it declares a DTD or entities"


class NotAProject(ValueError):
    """A text that is XML but no MSBuild project (its root is no Project element), or is too large to be one"""


def _refuse(*_args):
    """The handler of a DTD, an entity declaration or an external entity reference: the file is not read"""
    raise DeclaresEntities(_DECLARES)


class Conditions:
    """The conditions of an element, from the root down: its own and a link to those of the nearest conditioned
    element above it, so that nested groups keep each condition once (repair line R-E, 16-6: a tuple of every
    ancestor's conditions per item made d(d+1)/2 entries at depth d). It reads as the tuple of those conditions (len,
    iteration, indexing, equality with a tuple); holds(project_name) is memoised per element and project, so a
    project's items are evaluated in time linear in the elements"""
    __slots__ = ("own", "parent", "length", "_holds")

    def __init__(self, own: Tuple[str, ...], parent: Optional["Conditions"]):
        self.own, self.parent = own, parent
        self.length = len(own) + (parent.length if parent is not None else 0)
        self._holds: Optional[Dict[str, bool]] = None

    def _chain(self) -> List["Conditions"]:
        chain, place = [], self
        while place is not None:
            chain.append(place)
            place = place.parent
        chain.reverse()
        return chain

    def __iter__(self):
        return (condition for place in self._chain() for condition in place.own)

    def __len__(self) -> int:
        return self.length

    def __getitem__(self, index):
        return tuple(self)[index]

    def __eq__(self, other) -> bool:
        if isinstance(other, (tuple, Conditions)):
            return tuple(self) == tuple(other)
        return NotImplemented

    def __hash__(self) -> int:
        return hash(tuple(self))

    def __repr__(self) -> str:
        return repr(tuple(self))

    def holds(self, project_name: str) -> bool:
        """Whether every condition holds for the project named project_name (_condition_holds of each element's own)"""
        pending, place = [], self
        while place is not None and (place._holds is None or project_name not in place._holds):
            pending.append(place)
            place = place.parent
        held = place._holds[project_name] if place is not None else True
        for place in reversed(pending):
            held = held and _conditions_hold(place.own, project_name)
            if place._holds is None:
                place._holds = {}
            place._holds[project_name] = held
        return held


def _conditions(node: Optional[list]):
    """The conditions of a conditions node (see _Reader), from the root down (a Conditions; () for none), built once
    per conditioned element from the nearest built ancestor"""
    if node is None:
        return ()
    if node[2] is None:
        pending, place = [], node
        while place is not None and place[2] is None:
            pending.append(place)
            place = place[1]
        built = place[2] if place is not None else None
        for place in reversed(pending):
            built = place[2] = Conditions(place[0], built)
    return node[2]


class _Reader:
    """The expat handlers of msbuild_facts and what they collect. stack holds one frame per open element: (name, the
    number of its ancestors below the root that are not evaluated (see _EVALUATED), the conditions node). A
    conditions node is [this element's conditions, the parent's node, the conditions from the root down, built when
    first needed]; an element without a Condition (and no Otherwise) shares its parent's node, so a push costs
    constant time and the conditions of a frame are built once, from the nearest built ancestor, only when an item or
    property needs them"""
    __slots__ = ("stack", "properties", "items", "sdk", "root", "text")

    def __init__(self):
        self.stack: List[Tuple[str, int, Optional[list]]] = []
        self.properties: list = []
        self.items: list = []
        self.sdk, self.root, self.text = False, None, None

    def in_group(self, group: str) -> bool:
        """Whether the element on top of the stack lies directly in a group of that kind that is evaluated (every
        element between the root and the group is one of _EVALUATED)"""
        stack = self.stack
        return len(stack) >= 3 and stack[-2][0] == group and stack[-2][1] == 0

    def start(self, name, attributes):
        stack = self.stack
        if not stack:
            self.root = name
            self.sdk = "Sdk" in attributes
        elif len(stack) == 1 and (name == "Sdk" or (name == "Import" and "Sdk" in attributes)):
            self.sdk = True
        own = ((_OTHERWISE,) if name == "Otherwise" else ()) + \
            ((attributes["Condition"],) if attributes.get("Condition") is not None else ())
        parent = stack[-1] if stack else None
        node = parent[2] if parent is not None else None
        if own:
            node = [own, node, None]
        # A group nested directly in an evaluated group of its kind is descended into: what it holds is read as
        # the outer group's, and the nested group itself is no item or property
        nested = name in _GROUPS and parent is not None and parent[0] == name and parent[1] == 0 and len(stack) > 1
        unevaluated = 0 if parent is None else parent[1] + (len(stack) > 1 and parent[0] not in _EVALUATED
                                                            and not nested)
        stack.append((name, unevaluated, node))
        if nested:
            return
        if self.in_group("PropertyGroup"):
            self.text = (len(stack), [])
        elif self.in_group("ItemGroup"):
            self.items.append((name, {key: value for key, value in attributes.items() if key != "Condition"},
                               _conditions(node)))

    def characters(self, text):
        if self.text is not None and self.text[0] == len(self.stack):
            self.text[1].append(text)

    def end(self, _name):
        stack = self.stack
        if self.text is not None and self.text[0] == len(stack):
            self.properties.append((stack[-1][0], "".join(self.text[1]).strip(), _conditions(stack[-1][2])))
            self.text = None
        stack.pop()


def msbuild_facts(data: bytes) -> MsbuildFacts:
    """The facts of one MSBuild file (a .csproj or a Directory.Build.props), read by expat as a stream: the properties
    of the property groups and the items of the item groups that lie directly in the Project element or in its
    Choose/When/Otherwise elements (never inside a Target). Raises for a text that is no MSBuild project: NotAProject
    above the size cap or with a root other than Project, DeclaresEntities for a DOCTYPE or ENTITY declaration (refused
    before parsing, and by the parser's handlers for an encoding the byte check cannot see), and what expat raises for
    a text that is not XML (ExpatError, LookupError for an encoding that does not exist): the model of the one load,
    which has no except of its own. An empty file is the empty facts (no project read, nothing to say); no external
    resource is ever read"""
    if not data:
        return _EMPTY_FACTS
    if len(data) > _MAX_MANIFEST_BYTES:
        raise NotAProject(f"larger than {_MAX_MANIFEST_BYTES} bytes")
    if _REFUSED.search(data):
        raise DeclaresEntities(_DECLARES)
    parser = expat.ParserCreate()
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.buffer_text = True
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    reader = _Reader()
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.characters
    parser.Parse(bytes(data), True)
    if reader.root != "Project":
        raise NotAProject("its root element is not Project")
    return MsbuildFacts(reader.sdk, reader.properties, reader.items)


def _condition_holds(conditions, project_name: str) -> bool:
    """Whether every condition holds: true (quoted or not, any case), or $(MSBuildProjectName.EndsWith('X')),
    optionally negated with !, of the project file name; any other condition does not. conditions: a Conditions
    (memoised per element and project) or a tuple"""
    if isinstance(conditions, Conditions):
        return conditions.holds(project_name)
    return _conditions_hold(conditions, project_name)


def _conditions_hold(conditions, project_name: str) -> bool:
    """_condition_holds over the conditions given, one by one"""
    for condition in conditions:
        if condition.strip().strip("'\"").strip().lower() == "true":
            continue
        found = _ENDS_WITH.fullmatch(condition)
        if found is None or project_name.endswith(found.group(2)) == bool(found.group(1)):
            return False
    return True


def _load(root, rel: str) -> Loaded:
    """The facts of a project-relative MSBuild file by the one load: a refusal (too large, not XML, no project, ...)
    is said and named by the one reader, in its words"""
    return load_repository_file(root, rel, FILE_KINDS["msbuild"], msbuild_facts, form="an MSBuild project")


def _read_bytes(root, rel: str) -> Optional[bytes]:
    """The bytes of a project-relative file, None when there is none or it is refused (said by the one reader, with
    its project-relative path only); one above the size cap is read as empty"""
    loaded = load_repository_file(root, rel, FILE_KINDS["msbuild"], the_bytes, form="bytes")
    if loaded.refusal is not None:
        return b"" if loaded.refusal.kind == TOO_LARGE else None
    return loaded.value



def _read_facts(root, rel: str) -> Optional[MsbuildFacts]:
    """The facts of a project-relative MSBuild file: None when there is none (or it is refused before it is read: no
    regular file, unreadable), the empty facts (an SDK-style project with nothing set) for one too large or that is no
    MSBuild project (UNPARSED); each refusal is said by the one reader"""
    loaded = _load(root, rel)
    if loaded.refusal is None:
        return loaded.value
    return _EMPTY_FACTS if loaded.refusal.kind in (TOO_LARGE, UNPARSED) else None
