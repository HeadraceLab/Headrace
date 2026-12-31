"""headrace init for C++ (design 2.12, D18, P18): gui and app join presentation, core and engine join services in a C++
project (not in the others, where app/ is the application root of Laravel and Rails and core/ holds every layer of a
.NET Clean Architecture solution); in a C++ project a layer directory below include/<project>/ gets the mirrored
pattern include/**/<dir>/**, which only accompanies a layer found outside include/; the directory directly below
include/ is never a layer (Addendum 9, R3).
"""
from pathlib import Path

from headrace.config import ConfigManager


def _write(root: Path, files) -> Path:
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return root


def test_the_new_layer_names():
    names = ConfigManager.CPP_LAYER_DIR_NAMES
    assert names == {"presentation": ("gui", "app"), "services": ("core", "engine")}
    assert "ui" in ConfigManager.LAYER_DIR_NAMES["presentation"]


def test_the_cpp_names_are_not_read_for_other_languages(tmp_path):
    root = _write(tmp_path, ["composer.json", "app/Http/Controllers/a.php", "app/Models/b.php", "src/core/c.php"])
    layers = {layer["name"]: layer["pattern"] for layer in ConfigManager(root, language="php").infer_layers(gitignore=None)}
    assert layers == {"presentation": "app/Http/Controllers/**", "models": "app/Models/**"}


def test_a_cpp_project_mirrors_its_include_directories(tmp_path):
    root = _write(tmp_path, ["CMakeLists.txt", "src/views/a.cc", "include/proj/views/a.h", "src/core/b.cc",
                             "include/proj/core/b.h", "gui/x.cc", "src/models/m.cc"])
    layers = {layer["name"]: layer["pattern"] for layer in ConfigManager(root, language="cpp").infer_layers(gitignore=None)}
    assert layers["presentation"] == "gui/**, include/**/views/**, src/views/**"
    assert layers["services"] == "include/**/core/**, src/core/**"
    assert layers["models"] == "src/models/**"


def test_other_languages_keep_the_exact_paths(tmp_path):
    root = _write(tmp_path, ["pyproject.toml", "include/proj/views/a.py", "pkg/core/b.py"])
    layers = {layer["name"]: layer["pattern"] for layer in ConfigManager(root, language="python").infer_layers(gitignore=None)}
    assert layers == {"presentation": "include/proj/views/**"}


def _layers(root):
    return {layer["name"]: layer["pattern"] for layer in ConfigManager(root, language="cpp").infer_layers(gitignore=None)}


def test_a_directory_directly_below_include_is_never_a_layer(tmp_path):
    """Addendum 9 (R3), behaviour-A finding 4: include/<project>/ is the project's directory, so include/app/,
    include/core/ and include/engine/ give no layer; the layers below it are mirrored. Mutant: considering the first
    level below include/ puts include/**/app/** into presentation"""
    root = _write(tmp_path, ["CMakeLists.txt", "include/app/views/v.h", "include/app/models/m.h", "src/views/v.cc",
                             "src/models/m.cc", "src/core/a.cc", "include/engine/x.h"])
    assert _layers(root) == {"presentation": "include/**/views/**, src/views/**",
                             "models": "include/**/models/**, src/models/**", "services": "src/core/**"}


def test_a_directory_below_include_alone_gives_no_layer(tmp_path):
    """The mirrored pattern only accompanies a layer found outside include/ (below src/, lib/ or the root). Mutant:
    mirroring every layer directory below include/ adds include/**/models/** as a layer of its own"""
    root = _write(tmp_path, ["CMakeLists.txt", "include/proj/models/m.h", "include/proj/views/v.h", "lib/views/v.cc",
                             "views/w.cc"])
    assert _layers(root) == {"presentation": "include/**/views/**, lib/views/**, views/**"}


def test_the_design_example_checks_includes_between_mirrored_layers(tmp_path):
    """Design 2.12's example (include/app/views/ beside src/views/): a header of the models layer included from
    services is allowed, a header of the presentation layer is not"""
    import yaml
    from headrace import Headrace
    root = _write(tmp_path, ["CMakeLists.txt", "include/app/views/v.h", "include/app/models/m.h", "src/views/v.cc",
                             "src/models/m.cc"])
    (root / "src/core").mkdir()
    (root / "src/core/a.h").write_text('#include "app/models/m.h"\n', encoding="utf-8")
    (root / "src/core/b.cc").write_text('#include "app/views/v.h"\n', encoding="utf-8")
    (root / ".headrace").mkdir()
    rules = {"layers": ConfigManager(root, language="cpp").infer_layers(gitignore=None), "test_presence": {"enabled": False}}
    (root / ".headrace/rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    guard = Headrace(str(root))
    assert guard.language == "cpp"
    assert [v.message for v in guard.check_file("src/core/a.h").violations if v.type == "dependency"] == []
    assert [v.message for v in guard.check_file("src/core/b.cc").violations if v.type == "dependency"] == [
        "dependency from the 'services' layer on the 'presentation' layer is forbidden (\"app/views/v.h\")"]
