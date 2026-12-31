"""Guard G1 of repair line R-E (design-repair-re-20261212.md, its section on one YAML loader and ruling 11): only
headrace.yaml_reading calls a PyYAML load or compose function, and every YAML loader class of the package is a
BoundedSafeLoader, so a new reader of YAML cannot go around the bound on what aliases expand to."""
import ast
import importlib
import inspect
import pkgutil
from pathlib import Path

import pytest

import headrace

SRC = Path(headrace.__file__).parent
# The PyYAML functions that read a document (a scanner, a parser, a composer or a loader of the yaml module)
READERS = {"load", "safe_load", "full_load", "unsafe_load", "load_all", "safe_load_all", "full_load_all",
           "unsafe_load_all", "compose", "compose_all", "parse", "scan"}
# The modules of PyYAML that read, and its classes that read (every loader, a name ending in Loader, and the parts of
# one)
READING_MODULES = {"reader", "scanner", "parser", "composer", "loader", "cyaml"}
READING_CLASSES = {"Reader", "Scanner", "Parser", "Composer"}
# The methods of a loader object that read a document
LOADER_METHODS = {"get_single_data", "get_data", "get_single_node", "get_node", "check_data", "check_node",
                  "compose_document", "compose_node", "construct_document"}
THE_ONE = "yaml_reading.py"


def _reads(name: str) -> bool:
    """Whether a name of the yaml package reads a document: a reader function, a reading module or class, a loader"""
    return name in READERS or name in READING_MODULES or name in READING_CLASSES or name.endswith("Loader")


def _yaml_bindings(tree: ast.AST):
    """The names a module binds to the yaml package or one of its modules (import yaml, import yaml as y,
    import yaml.loader as l, from yaml import loader), and the names it imports from them, with what they are"""
    modules, imported = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "yaml" or alias.name.startswith("yaml."):
                    modules.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module \
                and (node.module == "yaml" or node.module.startswith("yaml.")):
            for alias in node.names:
                imported[alias.asname or alias.name] = alias.name
    return modules, imported


def _yaml_reads(path: Path):
    """(line, what) of every way the module at path reaches a PyYAML reader: an import of one from yaml (any alias),
    an attribute of a name bound to yaml that reads (yaml.safe_load, y.load, yaml.SafeLoader used as anything but the
    holder of an attribute it reads, such as a constructor), getattr on yaml, an import of yaml by name, and a call of
    a loader object's reading method"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules, imported = _yaml_bindings(tree)
    holders = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module \
                and (node.module == "yaml" or node.module.startswith("yaml.")):
            for alias in node.names:
                if _reads(alias.name) or alias.name == "*" or node.module.split(".")[-1] in READING_MODULES:
                    yield node.lineno, f"from {node.module} import {alias.name}"
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in modules:
            loader_attribute = node.attr.endswith("Loader") and id(node) in holders
            if _reads(node.attr) and not loader_attribute:
                yield node.lineno, f"{node.value.id}.{node.attr}"
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in imported \
                and _reads(imported[node.id]) and id(node) not in holders:
            yield node.lineno, node.id
        elif isinstance(node, ast.Call):
            func, args = node.func, node.args
            if isinstance(func, ast.Name) and func.id == "getattr" and args and isinstance(args[0], ast.Name) \
                    and (args[0].id in modules or args[0].id in imported):
                yield node.lineno, f"getattr({args[0].id}, ...)"
            if (getattr(func, "id", None) == "__import__" or getattr(func, "attr", None) == "import_module") \
                    and args and isinstance(args[0], ast.Constant) and str(args[0].value).split(".")[0] == "yaml":
                yield node.lineno, f"import of {args[0].value!r} by name"
            if isinstance(func, ast.Attribute) and func.attr in LOADER_METHODS:
                yield node.lineno, f".{func.attr}()"


def _loader_classes(path: Path):
    """(line, class) of every class defined in the module at path, at any depth (inside a function too), whose bases
    name a PyYAML loader (yaml.SafeLoader, an imported loader, any alias of them)"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules, imported = _yaml_bindings(tree)
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for base in node.bases:
            named = (isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name)
                     and base.value.id in modules and base.attr.endswith("Loader")) or \
                (isinstance(base, ast.Name) and imported.get(base.id, "").endswith("Loader"))
            if named:
                yield node.lineno, node.name


def test_only_yaml_reading_calls_a_yaml_reader():
    found = {str(path.relative_to(SRC)): list(_yaml_reads(path)) for path in sorted(SRC.rglob("*.py"))}
    found = {path: calls for path, calls in found.items() if calls}
    assert THE_ONE in found, "the extractor found no call in yaml_reading.py: it finds nothing"
    others = {path: calls for path, calls in found.items() if path != THE_ONE}
    assert not others, f"YAML read outside yaml_reading (each must go through yaml_reading.load_yaml): {others}"


def test_every_yaml_loader_class_of_the_package_is_bounded():
    import yaml
    try:
        bounded = importlib.import_module("headrace.yaml_reading").BoundedSafeLoader
    except ImportError:
        pytest.fail("no module headrace.yaml_reading: no bounded loader")
    loaders = []
    for info in pkgutil.walk_packages(headrace.__path__, "headrace."):
        if info.name.endswith(("__main__", "mcp_main")):
            continue
        module = importlib.import_module(info.name)
        for _, value in inspect.getmembers(module, inspect.isclass):
            if value.__module__ == info.name and issubclass(value, yaml.SafeLoader):
                loaders.append(value)
    assert loaders, "the extractor found no loader class: it finds nothing"
    unbounded = [f"{cls.__module__}.{cls.__qualname__}" for cls in loaders if not issubclass(cls, bounded)]
    assert not unbounded, f"YAML loader classes that do not measure what aliases expand to: {unbounded}"


def test_no_class_outside_yaml_reading_derives_from_a_pyyaml_loader():
    """A loader class defined anywhere, inside a function too (as js_workspaces defines its manifest loader), derives
    from yaml_reading.BoundedSafeLoader, never from a PyYAML loader itself"""
    found = {str(path.relative_to(SRC)): list(_loader_classes(path)) for path in sorted(SRC.rglob("*.py"))}
    found = {path: classes for path, classes in found.items() if classes}
    assert THE_ONE in found, "the extractor found no loader class in yaml_reading.py: it finds nothing"
    others = {path: classes for path, classes in found.items() if path != THE_ONE}
    assert not others, f"loader classes that do not measure what aliases expand to: {others}"


SHAPES = {
    "from yaml import safe_load": "from yaml import safe_load\nsafe_load('a: 1')\n",
    "an alias of the module": "import yaml as y\ny.load('a: 1', Loader=y.SafeLoader)\n",
    "an alias of a function": "from yaml import load as read\nread('a: 1')\n",
    "a submodule": "import yaml.loader\nyaml.loader.SafeLoader('a: 1').get_single_data()\n",
    "getattr": "import yaml\ngetattr(yaml, 'safe' + '_load')('a: 1')\n",
    "a reader kept in a name": "import yaml\nread = yaml.safe_load\n",
    "a loader object": "import yaml\nyaml.SafeLoader('a: 1').get_single_data()\n",
    "an import by name": "import importlib\nimportlib.import_module('yaml').safe_load('a: 1')\n",
}


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_the_guard_sees_every_way_to_a_yaml_reader(tmp_path, shape):
    path = tmp_path / "module.py"
    path.write_text(SHAPES[shape], encoding="utf-8")
    assert list(_yaml_reads(path)), f"the guard does not see {shape}"


def test_the_guard_lets_errors_dumps_and_constructors_through(tmp_path):
    path = tmp_path / "module.py"
    path.write_text("import yaml\nfrom yaml import YAMLError\nyaml.dump({})\nclass D(yaml.SafeDumper):\n    pass\n"
                    "f = yaml.SafeLoader.construct_yaml_str\nerror = yaml.constructor.ConstructorError\n",
                    encoding="utf-8")
    assert list(_yaml_reads(path)) == []


def test_no_loader_of_the_package_sets_a_number_of_its_own():
    """The lead's ruling on point 4 of the look of 2026-12-18: a loader names its kind of file (budget_kind), and the
    one table gives its limit; expansion_limit is for tests only"""
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef):
                for statement in node.body:
                    targets = statement.targets if isinstance(statement, ast.Assign) else (
                        [statement.target] if isinstance(statement, ast.AnnAssign) else [])
                    names = {ast.unparse(target) for target in targets}
                    assert "expansion_limit" not in names or path.name == "yaml_reading.py", (path.name, node.name)
