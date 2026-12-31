"""
YAML reading - the one place the package reads a YAML document, with a bound on what its aliases expand it to (repair
line R-E, design-repair-re-20261212.md, its section on one YAML loader; the lead's ruling 1 of 2026-12-12)

PyYAML's safe loader hands an alias back as the very node (and object) its anchor names, so a short document may stand
for an enormous one: `[*L, *L, ...]` where L holds `*big`. Every reader that walks the loaded data then builds the
product. BoundedSafeLoader measures the composed document before any object is built: the weight of a node is 1 plus
the characters of a scalar's value, and a collection's weight is 1 plus its children's (a mapping's keys and values).
Two weights come out: the expanded one (an aliased node counted at every place it is reached) and the written one
(each node once). The document is refused (ExpansionError, a YAMLError) when an alias leads back into the node it
names (an endless document), or when the expanded weight is larger than both the limit of the loader's kind of file
(budgets.TABLE, "yaml aliases": its read cap) and the written weight: a document without aliases is never refused by
this rule, and one with aliases may expand to as much content as a file within the read cap could hold. Every reader already handles a
YAMLError as a document that cannot be parsed. load_yaml() is the one function that reads YAML
(tests/test_yaml_one_loader.py).
"""
from typing import Dict, Optional, Tuple, Type

import yaml
from yaml.composer import ComposerError
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from .budgets import limit, over_budget_words
from .repository_files import FILE_KINDS


class ExpansionError(ComposerError):
    """A YAML document refused because of what its aliases expand it to (endless False: over the bound), or because an
    alias leads back into the node it names (endless True)"""
    endless = False


class DuplicateKeyError(ComposerError):
    """A YAML document refused because one mapping holds a key twice (BoundedSafeLoader.unique_keys)"""


class EndlessAliasError(ExpansionError):
    """An alias leads back into the node it names: the document written out would never end"""
    endless = True


def _children(node: Node):
    if isinstance(node, SequenceNode):
        return node.value
    if isinstance(node, MappingNode):
        return [part for pair in node.value for part in pair]
    return ()


def alias_weights(root: Node) -> Tuple[int, int, Optional[Node], Optional[Node]]:
    """(expanded weight, written weight, the node an alias leads back into or None, the shared node that adds the
    most to the expansion or None) of a composed document; iterative, linear in the distinct nodes and their edges"""
    expanded: Dict[int, int] = {}
    on_path = set()
    references: Dict[int, int] = {}
    nodes: Dict[int, Node] = {}
    written = 0
    stack = [(root, False)]
    while stack:
        node, done = stack.pop()
        key = id(node)
        if done:
            on_path.discard(key)
            own = 1 + (len(node.value) if isinstance(node, ScalarNode) else 0)
            expanded[key] = own + sum(expanded[id(child)] for child in _children(node))
            continue
        references[key] = references.get(key, 0) + 1
        if key in on_path:
            return 0, 0, node, None
        if key in expanded:
            continue
        nodes[key] = node
        on_path.add(key)
        written += 1 + (len(node.value) if isinstance(node, ScalarNode) else 0)
        stack.append((node, True))
        for child in reversed(list(_children(node))):
            if id(child) in on_path:
                return 0, 0, child, None
            if id(child) in expanded:
                references[id(child)] = references.get(id(child), 0) + 1
            else:
                stack.append((child, False))
    shared = [key for key, count in references.items() if count > 1]
    heaviest = max(shared, key=lambda key: expanded[key] * references[key], default=None)
    return expanded[id(root)], written, None, nodes.get(heaviest) if heaviest is not None else None


class BoundedSafeLoader(yaml.SafeLoader):
    """yaml.SafeLoader that measures each document it composes before building it (see the module docstring);
    budget_kind: the kind of file it reads (budgets.TABLE, "yaml aliases"), and budget_cap: that kind's read cap, which
    the reader of the kind passes to the table (the rules files': FILE_KINDS["rules_file"].cap, line R-C's table); a subclass for
    another kind of file sets its own two. expansion_limit, when set, replaces the table's value: for tests
    only (no class of the package sets it; tests/test_yaml_one_loader.py)"""
    budget_kind, budget_cap = "rules file", FILE_KINDS["rules_file"].cap
    expansion_limit: Optional[int] = None
    # Whether a key written twice in one mapping refuses the document (DuplicateKeyError): the loader of the files
    # Headrace loads as settings sets it (design K1, C03-7: YAML says the keys of a mapping are unique)
    unique_keys = False

    def compose_document(self):
        node = super().compose_document()
        if node is not None:
            self._measured(node)
            if self.unique_keys:
                found = duplicate_key(node)
                if found is not None:
                    name, first, second, at = found
                    raise DuplicateKeyError(None, None, f"duplicate key '{name}' (lines {first} and {second}): a key "
                                            "is written once in a mapping, else the second replaces the first",
                                            at.start_mark)
        return node

    def _measured(self, node: Node) -> None:
        expanded, written, loop, heaviest = alias_weights(node)
        if loop is not None:
            raise EndlessAliasError(None, None, "an alias leads back into the part it names, so the file, each alias "
                                    "replaced by what it names, would never end: remove that alias", loop.start_mark)
        bound = self.expansion_limit if self.expansion_limit is not None else limit(
            "yaml aliases", self.budget_kind, held=self.budget_cap)
        if expanded > max(bound, written):
            # The row's words (they follow the file's name: "<file> cannot be loaded: "), and this reader's advice
            raise ExpansionError(None, None, over_budget_words("yaml aliases", self.budget_kind, held=bound)
                                 + ": use the aliases of a large part fewer times, or make that part smaller",
                                 heaviest.start_mark if heaviest is not None else None)


def load_yaml(text, loader: Type[BoundedSafeLoader] = BoundedSafeLoader):
    """The document text holds, read with loader (a BoundedSafeLoader: the rules loader, a manifest's loader)"""
    if not (isinstance(loader, type) and issubclass(loader, BoundedSafeLoader)):
        raise TypeError("yaml_reading.load_yaml reads with a BoundedSafeLoader only")
    return yaml.load(text, Loader=loader)


def duplicate_key(node: Node) -> Optional[Tuple[str, int, int, Node]]:
    """The first key written twice in one mapping of a composed document (its words, the line of its first and of its
    second place, counted from 1, and the second key's node), None when every mapping's keys are its own; a merge key
    (<<) is YAML's own way to repeat keys and is left alone. Iterative, each node once"""
    seen, stack = set(), [node]
    while stack:
        node = stack.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, MappingNode):
            first: Dict[str, Node] = {}
            for key, _value in node.value:
                if isinstance(key, ScalarNode) and key.tag != "tag:yaml.org,2002:merge":
                    if key.value in first:
                        return key.value, first[key.value].start_mark.line + 1, key.start_mark.line + 1, key
                    first[key.value] = key
        stack.extend(reversed(list(_children(node))))
    return None


def key_line(text: str, place, loader: Type["BoundedSafeLoader"] = None) -> Optional[int]:
    """The line (from 1) of the key at place in the document text holds: place is the parts of its path, a name for a
    key of a mapping and a position (from 0) for an item of a list; the line of the last key named, or of the item for a
    position; where a later part is not there (a key left out), the line of the last part that is. None when the text
    cannot be composed or holds none of the place. Composed once, with the bounded loader (the
    one reader of YAML; a JSON text is composed as YAML), for the line of a refusal (design K1, line A1)"""
    try:
        node = yaml.compose(text, Loader=loader or BoundedSafeLoader)
    except Exception:  # a text that cannot be composed has no line to give
        return None
    line = None
    for part in place:
        if isinstance(part, int) and isinstance(node, SequenceNode) and 0 <= part < len(node.value):
            node = node.value[part]
            line = node.start_mark.line + 1
        elif isinstance(node, MappingNode):
            found = next(((key, value) for key, value in node.value
                          if isinstance(key, ScalarNode) and key.value == str(part)), None)
            if found is None:
                return line
            line, node = found[0].start_mark.line + 1, found[1]
        else:
            return line
    return line


def duplicate_key_lines(text: str) -> Optional[Tuple[str, int, int]]:
    """(the key, the line of its first place, the line of its second) of the first key written twice in one mapping of
    the document text holds (duplicate_key), None when there is none or the text cannot be composed: the lines of a
    duplicate key a JSON reader found, which gives none of its own"""
    try:
        node = yaml.compose(text, Loader=BoundedSafeLoader)
    except Exception:  # a text that cannot be composed has no line to give
        return None
    found = duplicate_key(node) if node is not None else None
    return found[:3] if found is not None else None
