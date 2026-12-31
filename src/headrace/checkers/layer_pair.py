"""The finding of a layer rule with the pair of layers it is about (wish W8, ruling B1): the summary of a directory
check counts the layer findings per pair from it, and no output of the finding changes. The pair rides on the
message, a str that is equal to its text everywhere (as checkers.base.Unmeasured does for the skip notes), because the
enforcement answers hand on each violation's own attributes verbatim."""
from typing import List, Optional, Tuple

from ..language_table import read_by_ast
from .base import Violation, language_for_path, normalize_name, ruled


class LayerMessage(str):
    """The message of a layer-rule finding; layers is (source layer, target layer)"""
    layers: Tuple[str, str]

    def __new__(cls, text: str, layers: Tuple[str, str]):
        message = super().__new__(cls, text)
        message.layers = layers
        return message

    def __reduce__(self):
        return LayerMessage, (str(self), self.layers)


# The tail of a finding that rests on a directory above the importing file (started): its first words, and those of its way
# out. baseline.fingerprint leaves the tail out, by the two
STARTED, INSTALLED = "; started in ", " is an installed package, state installed_names: "


def started(start: str, does: str, path: str, name: str, with_roots: bool, why: str = "") -> str:
    """The tail of the message of an import that is judged by a directory above the importing file: the directory from which
    Python starts ("" for the project's top), what it finds there (does, one of dependency_context.Place, with the path), why the
    stated roots did not decide ("" with none stated), and the way out by the rules file, import_roots or the first name name
    in installed_names (with_roots: the name alone has no effect)"""
    where = f"{start}/" if start else "the project's top"
    return (f"{STARTED}{where}, Python {does.format(path)}{f' ({why})' if why else ''}. If Python starts elsewhere, state "
            f'import_roots; if {name}{INSTALLED}["{name}"]{" together with import_roots" if with_roots else ""}')


def tail_of_target(checker, source: str, choices: List[str], layer: str, project_map) -> str:
    """The tail for a dotted Python target that check_dependency is asked about (choices: its readings, target_choices), whose
    layer is that of a directory above the source (DependencyChecker.layers_of_import); "" where none gives it that layer, and
    for a source of another language. The caller hands the readings in: dependency.py, which makes them, reaches this module through dependency_classify.py, so an
    import of it here would close a circle"""
    source = normalize_name(source)
    if not read_by_ast(language_for_path(source, checker.languages) or checker.language):
        return ""
    ctx = checker._context(project_map, source)
    return next((checker._tail(ctx, source, choices[0], place)
                 for place in checker._places_above(ctx, source, choices, target=True) if place.layer == layer), "")


def layer_violation(file_path: str, line: int, current_layer: str, layer: str, module: str, tail: str = "") -> Violation:
    """The error of an import from the layer current_layer of a module (module, as written) in the layer layer, which
    current_layer forbids; tail: what started gives, for a place above the importing file"""
    text = f"dependency from the '{current_layer}' layer on the '{layer}' layer is forbidden ({module}){tail}"
    return ruled(Violation(type="dependency", severity="error", line=line, file=file_path,
                           message=LayerMessage(text, (current_layer, layer)),
                           suggestion="consider decoupling through an interface or dependency injection"),
                 "layers[].forbidden_dependencies[]", current_layer, layer)


def layer_pair(violation) -> Optional[Tuple[str, str]]:
    """(source layer, target layer) of a layer-rule finding; None for any other finding"""
    return getattr(getattr(violation, "message", None), "layers", None)
