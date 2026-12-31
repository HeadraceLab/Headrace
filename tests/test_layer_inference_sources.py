"""Layer inference (generate_rules, headrace init): a directory becomes a layer only when it holds source files of the
project's languages (or nothing yet), and the singular Java/Kotlin package names are recognized. Directory names are
matched without regard to case (the PascalCase Controllers, Models and Services of ASP.NET and Laravel applications),
and the pattern keeps the directory as written."""
import sys
from pathlib import Path

import pytest

import _changelog
from headrace.cli import main
from headrace.config import ConfigManager
from _timing import fastest


def write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def layers_of(root: Path, language: str = "python"):
    return {layer["name"]: layer for layer in ConfigManager(root, language=language).infer_layers(gitignore=None)}


PETCLINIC_JAVA = "src/main/java/org/springframework/samples/petclinic"


def petclinic(root: Path) -> Path:
    write(root / "pom.xml", "<project/>\n")
    for package in ("owner", "vet", "system", "model"):
        write(root / PETCLINIC_JAVA / package / "Thing.java", f"package org.springframework.samples.petclinic.{package};\n")
    write(root / "src/main/resources/templates/owners/ownerDetails.html", "<html></html>\n")
    write(root / "src/main/resources/templates/welcome.html", "<html></html>\n")
    return root


def test_resource_directories_without_source_files_are_not_layers(tmp_path):
    root = petclinic(tmp_path)
    write(root / "src/main/resources/META-INF/services/org.example.Spi", "org.example.Impl\n")
    layers = layers_of(root, "java")
    assert "presentation" not in layers
    assert "services" not in layers


def test_singular_java_package_names_are_recognized(tmp_path):
    root = petclinic(tmp_path)
    layers = layers_of(root, "java")
    assert set(layers) == {"models"}
    assert layers["models"]["pattern"] == f"{PETCLINIC_JAVA}/model/**"


@pytest.mark.parametrize("directory, layer", [
    ("model", "models"), ("models", "models"), ("entity", "models"), ("entities", "models"), ("domain", "models"),
    ("service", "services"), ("services", "services"),
    ("repository", "repositories"), ("repositories", "repositories"), ("dao", "repositories"),
    ("controller", "presentation"), ("controllers", "presentation"), ("web", "presentation"),
    ("api", "presentation"), ("view", "presentation"), ("views", "presentation"), ("ui", "presentation"),
    ("presentation", "presentation"),
])
def test_each_recognized_name_maps_to_its_layer(tmp_path, directory, layer):
    write(tmp_path / "build.gradle.kts", "")
    write(tmp_path / "src/main/kotlin/com/example" / directory / "Thing.kt", "package com.example\n")
    layers = layers_of(tmp_path, "kotlin")
    assert set(layers) == {layer}
    assert layers[layer]["pattern"] == f"src/main/kotlin/com/example/{directory}/**"


@pytest.mark.parametrize("language, marker, files", [
    ("csharp", "App.csproj", {"src/Web/Controllers/HomeController.cs": "class HomeController {}\n",
                              "src/Core/Services/OrderService.cs": "class OrderService {}\n",
                              "src/Core/Entities/Order.cs": "class Order {}\n",
                              "src/Infrastructure/Data/Repositories/OrderRepository.cs": "class R {}\n"}),
    ("php", "composer.json", {"app/Http/Controllers/HomeController.php": "<?php\n",
                              "app/Services/OrderService.php": "<?php\n", "app/Models/Order.php": "<?php\n",
                              "app/Repositories/OrderRepository.php": "<?php\n"}),
])
def test_directory_names_are_matched_without_regard_to_case(tmp_path, language, marker, files):
    write(tmp_path / marker, "{}\n" if marker == "composer.json" else "<Project />\n")
    for rel, text in files.items():
        write(tmp_path / rel, text)
    layers = layers_of(tmp_path, language)
    patterns = {name: layer["pattern"] for name, layer in layers.items()}
    if language == "csharp":
        assert patterns == {"presentation": "src/Web/**, src/Web/Controllers/**", "services": "src/Core/Services/**",
                            "models": "src/Core/Entities/**",
                            "repositories": "src/Infrastructure/Data/Repositories/**"}
    else:
        assert patterns == {"presentation": "app/Http/Controllers/**", "services": "app/Services/**",
                            "models": "app/Models/**", "repositories": "app/Repositories/**"}
    assert layers["services"]["forbidden_dependencies"] == ["presentation"]


@pytest.mark.parametrize("directory", ["API", "UI", "DAL", "Dao", "VIEWS", "Domain"])
def test_upper_and_mixed_case_names_count(tmp_path, directory):
    write(tmp_path / "pkg" / directory / "thing.py", "x = 1\n")
    assert [layer["pattern"] for layer in layers_of(tmp_path).values()] == [f"pkg/{directory}/**"]


def test_source_files_in_subdirectories_count(tmp_path):
    write(tmp_path / "src/main/java/com/example/service/billing/Invoice.java", "package com.example.service.billing;\n")
    assert layers_of(tmp_path, "java")["services"]["pattern"] == "src/main/java/com/example/service/**"


def test_source_files_of_another_language_do_not_make_a_layer(tmp_path):
    """Kotlin scripts and documents are not source files of a Java project; Python and JS/TS files are scanned in
    every project and count"""
    write(tmp_path / "pom.xml", "<project/>\n")
    write(tmp_path / "gradle/service/setup.gradle.kts", "")
    write(tmp_path / "docs/model/README.md", "# Model\n")
    write(tmp_path / "web/app.js", "export const x = 1;\n")
    assert set(layers_of(tmp_path, "java")) == {"presentation"}
    assert layers_of(tmp_path, "java")["presentation"]["pattern"] == "web/**"


def test_python_templates_directory_with_only_templates_is_not_a_layer(tmp_path):
    write(tmp_path / "app/templates/index.html", "<html></html>\n")
    write(tmp_path / "app/views/page.py", "def show():\n    return 1\n")
    assert layers_of(tmp_path)["presentation"]["pattern"] == "app/views/**"


def test_empty_directories_still_count_as_a_new_project_skeleton(tmp_path):
    for directory in ("src/views", "src/services", "src/models"):
        (tmp_path / directory).mkdir(parents=True)
    write(tmp_path / "src/models/.gitkeep")
    assert set(layers_of(tmp_path)) == {"presentation", "services", "models"}


def test_headrace_init_writes_the_petclinic_layers(tmp_path, monkeypatch, capsys):
    import yaml
    from headrace.config import RulesYamlLoader
    root = petclinic(tmp_path / "petclinic")
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root)])
    assert main() == 0
    rules = yaml.load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), Loader=RulesYamlLoader)
    assert [(layer["name"], layer["pattern"]) for layer in rules["layers"]] == [("models", f"{PETCLINIC_JAVA}/model/**")]


def test_config_md_and_the_changelog_say_the_names_are_matched_without_regard_to_case():
    root = Path(__file__).resolve().parents[1]
    paragraph = next(p for p in (root / "CONFIG.md").read_text(encoding="utf-8").split("\n\n")
                     if p.startswith("The inferred `layers` come from directory names"))
    assert ("The names are matched without regard to case, so `Controllers`, `Models`, and `Services` directories "
            "make layers too, and each pattern keeps the directory as written.") in paragraph
    changelog = (root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert ("- Layer inference (`generate_rules`, `headrace init`) matches directory names without regard to case, in "
            "projects of every language") in changelog


def test_config_md_lists_every_recognized_directory_name():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    paragraph = next(p for p in text.split("\n\n") if p.startswith("The inferred `layers` come from directory names"))
    for layer, names in ConfigManager.LAYER_DIR_NAMES.items():
        for name in names:
            assert f"`{name}`" in paragraph, name
        assert f"layer `{layer}`" in paragraph, layer


def test_headrace_init_writes_the_layers_of_an_aspnet_application(tmp_path, monkeypatch, capsys):
    import yaml
    from headrace.config import RulesYamlLoader
    root = tmp_path / "shop"
    write(root / "eShop.sln", 'Project("{FAE04EC0}") = "Web", "src\\Web\\Web.csproj", "{1}"\nEndProject\n')
    write(root / "src/Web/Web.csproj", "<Project />\n")
    write(root / "src/Web/Controllers/OrderController.cs", "namespace Web.Controllers;\nclass OrderController {}\n")
    write(root / "src/ApplicationCore/Services/BasketService.cs", "namespace Core;\nclass BasketService {}\n")
    write(root / "src/ApplicationCore/Entities/Basket.cs", "namespace Core;\nclass Basket {}\n")
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root)])
    assert main() == 0
    capsys.readouterr()
    rules = yaml.load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), Loader=RulesYamlLoader)
    assert [(layer["name"], layer["pattern"]) for layer in rules["layers"]] == [
        ("presentation", "src/Web/**, src/Web/Controllers/**"), ("services", "src/ApplicationCore/Services/**"),
        ("models", "src/ApplicationCore/Entities/**")]
    assert rules["naming"] == {"classes": "PascalCase", "functions": "PascalCase", "constants": "PascalCase"}


# Follow-up item 7: (a) paths that the language's test-file rule matches do not count toward a layer; (b) an inferred
# pattern whose directory contains another inferred layer's directory is dropped (the more specific layer wins)
def eshop(root: Path) -> Path:
    files = {
        "src/Web/Web.csproj": "<Project />\n",
        "src/Web/Program.cs": "class Program {}\n",
        "src/Web/Controllers/OrderController.cs": "class OrderController {}\n",
        "src/Web/Controllers/Api/BasketController.cs": "class BasketController {}\n",
        "src/Web/Views/ViewModel.cs": "class ViewModel {}\n",
        "src/Web/Services/CatalogViewModelService.cs": "class CatalogViewModelService {}\n",
        "src/ApplicationCore/Services/BasketService.cs": "class BasketService {}\n",
        "src/ApplicationCore/Entities/Basket.cs": "class Basket {}\n",
        "src/Infrastructure/Data/CatalogContext.cs": "class CatalogContext {}\n",
        "tests/FunctionalTests/Web/Controllers/OrderControllerIndex.cs": "class OrderControllerIndex {}\n",
        "tests/UnitTests/Web/Extensions/CacheHelpersTests.cs": "class CacheHelpersTests {}\n",
        "tests/UnitTests/ApplicationCore/Services/BasketServiceTests/AddItem.cs": "class AddItem {}\n",
        "tests/UnitTests/ApplicationCore/Entities/BasketTests/BasketAddItem.cs": "class BasketAddItem {}\n",
        "tests/IntegrationTests/Repositories/OrderRepositoryTests/GetById.cs": "class GetById {}\n",
    }
    write(root / "eShopOnWeb.sln", "")
    for rel, text in files.items():
        write(root / rel, text)
    return root


def test_eshoponweb_layers_leave_out_the_test_projects_and_carve_services_out_of_the_web_project(tmp_path):
    """the carve-out (stream carve-out): src/Web holds files of its own (Program.cs) beside src/Web/Services, so its
    pattern stays and services is written before presentation"""
    layers = layers_of(eshop(tmp_path), "csharp")
    assert [(name, layer["pattern"]) for name, layer in layers.items()] == [
        ("services", "src/ApplicationCore/Services/**, src/Web/Services/**"),
        ("presentation", "src/Web/**, src/Web/Controllers/**, src/Web/Controllers/Api/**, src/Web/Views/**"),
        ("models", "src/ApplicationCore/Entities/**"),
    ]
    assert layers["presentation"]["forbidden_dependencies"] == []


def test_benchmarkdotnet_layers_leave_out_the_tests_and_keep_same_layer_nesting(tmp_path):
    write(tmp_path / "BenchmarkDotNet.sln", "")
    write(tmp_path / "src/BenchmarkDotNet/BenchmarkDotNet.csproj", "<Project />\n")
    write(tmp_path / "src/BenchmarkDotNet/Models/BdnRuntime.cs", "class BdnRuntime {}\n")
    write(tmp_path / "templates/BenchmarkDotNet.Templates.csproj", "<Project />\n")
    write(tmp_path / "templates/templates/CSharp/Program.cs", "class Program {}\n")
    write(tmp_path / "tests/BenchmarkDotNet.Tests/Models/ModelsCheck.cs", "class ModelsCheck {}\n")
    write(tmp_path / "tests/BenchmarkDotNet.IntegrationTests/Templates/TemplateRun.cs", "class TemplateRun {}\n")
    layers = layers_of(tmp_path, "csharp")
    assert {name: layer["pattern"] for name, layer in layers.items()} == {
        "presentation": "templates/**, templates/templates/**",
        "models": "src/BenchmarkDotNet/Models/**",
    }


def test_python_test_paths_do_not_count_toward_a_layer(tmp_path):
    write(tmp_path / "tests/views/test_index.py", "def test_index():\n    pass\n")
    write(tmp_path / "tests/views/helpers.py", "x = 1\n")
    write(tmp_path / "pkg/models/test_user.py", "def test_user():\n    pass\n")
    write(tmp_path / "pkg/services/billing.py", "x = 1\n")
    assert {name: layer["pattern"] for name, layer in layers_of(tmp_path).items()} == {
        "services": "pkg/services/**"}


def test_an_empty_directory_below_a_test_directory_is_no_layer(tmp_path):
    (tmp_path / "py/tests/services").mkdir(parents=True)
    (tmp_path / "py/src/views").mkdir(parents=True)
    assert set(layers_of(tmp_path / "py")) == {"presentation"}
    # The C# rule: a directory whose name ends in Tests is a test directory
    (tmp_path / "cs/src/UnitTests/Models").mkdir(parents=True)
    (tmp_path / "cs/src/Views").mkdir(parents=True)
    assert set(layers_of(tmp_path / "cs", "csharp")) == {"presentation"}


def test_a_pattern_containing_another_layers_directory_is_kept_after_it(tmp_path):
    """the carve-out (stream carve-out): a containing pattern with files of its own stays, written after the layer
    whose directory it holds"""
    write(tmp_path / "src/web/app.py", "x = 1\n")
    write(tmp_path / "src/web/views/index.py", "x = 1\n")
    write(tmp_path / "src/web/services/billing.py", "x = 1\n")
    write(tmp_path / "src/domain/order.py", "x = 1\n")
    write(tmp_path / "src/domain/repositories/orders.py", "x = 1\n")
    layers = layers_of(tmp_path)
    assert [(name, layer["pattern"]) for name, layer in layers.items()] == [
        ("services", "src/web/services/**"), ("presentation", "src/web/**, src/web/views/**"),
        ("repositories", "src/domain/repositories/**"), ("models", "src/domain/**")]
    assert layers["repositories"]["forbidden_dependencies"] == ["presentation", "services"]


def test_a_file_of_a_nested_directory_of_the_same_layer_is_a_file_of_the_containing_patterns_own(tmp_path):
    """a file below a nested directory of the same layer (src/web/views) is a file of the containing pattern's own"""
    write(tmp_path / "src/web/views/index.py", "x = 1\n")
    write(tmp_path / "src/web/services/billing.py", "x = 1\n")
    write(tmp_path / "src/domain/repositories/orders.py", "x = 1\n")
    layers = layers_of(tmp_path)
    assert [(name, layer["pattern"]) for name, layer in layers.items()] == [
        ("services", "src/web/services/**"), ("presentation", "src/web/**, src/web/views/**"),
        ("repositories", "src/domain/repositories/**")]


def test_a_sibling_whose_name_extends_a_layer_directory_contains_nothing(tmp_path):
    """Review round 1 M3: containment compares with the path separator, so src/Web is kept beside
    src/WebApi/Services. Mutant: the separator dropped (src/WebApi starts with src/Web) drops src/Web/**"""
    write(tmp_path / "src/Web/app.py", "x = 1\n")
    write(tmp_path / "src/WebApi/Services/billing.py", "x = 1\n")
    assert {name: layer["pattern"] for name, layer in layers_of(tmp_path).items()} == {
        "presentation": "src/Web/**", "services": "src/WebApi/Services/**"}


def _fastest_inference(root: Path) -> float:
    return fastest(layers_of, root)


def test_the_containment_drop_is_not_quadratic_in_the_layer_directories(tmp_path):
    """Review round 1 H4, the reviewer's shape: n modules each holding models/, services/ and controllers/ with one
    source file; 1,500 directories against 6,000, the fastest of five runs, a ratio of at most 8 with the baseline
    counted as at least 100 milliseconds (on 3e6c081 every pattern was compared with every directory: 4.7 s at
    6,000). Mutant: the pairwise comparison"""
    def make(root: Path, count: int) -> Path:
        for i in range(count):
            for name in ("models", "services", "controllers"):
                write(root / f"m{i}" / name / "a.py", "x = 1\n")
        return root

    small = _fastest_inference(make(tmp_path / "small", 500))
    large_root = make(tmp_path / "large", 2000)
    large = _fastest_inference(large_root)
    assert len(layers_of(large_root)["services"]["pattern"].split(", ")) == 2000
    assert large < 8 * max(small, 0.1), f"1,500 directories: {small:.3f}s, 6,000: {large:.3f}s"


def test_a_pattern_containing_a_directory_of_its_own_layer_is_kept(tmp_path):
    write(tmp_path / "src/web/app.py", "x = 1\n")
    write(tmp_path / "src/web/views/index.py", "x = 1\n")
    assert layers_of(tmp_path)["presentation"]["pattern"] == "src/web/**, src/web/views/**"


def test_a_layer_whose_every_pattern_is_dropped_leaves_the_forbidden_lists(tmp_path):
    """src/api holds no file of its own beside src/api/services: its pattern is dropped (the carve-out's exception)"""
    write(tmp_path / "src/api/services/billing.py", "x = 1\n")
    write(tmp_path / "src/repositories/orders.py", "x = 1\n")
    layers = layers_of(tmp_path)
    assert set(layers) == {"services", "repositories"}
    assert layers["services"]["forbidden_dependencies"] == []
    assert layers["repositories"]["forbidden_dependencies"] == ["services"]


CONFIG_ITEM_7 = ("Files that the language's test-file rule matches (section 6) do not count, so a test project such as "
                 "`tests/UnitTests/Services` makes no layer. When the directory of one layer contains the directory of "
                 "another layer, such as `src/Web` (`presentation`) holding `src/Web/Services` (`services`), both "
                 "patterns are kept and the inner layer is written before the containing one")
README_ITEM_7 = ("test code, as the test-file rule finds it, makes no layer, and the layer of a directory that holds "
                 "the directory of another layer is written after that layer")
CHANGELOG_ITEM_7 = ("- Layer inference and test code: layer inference (`generate_rules`, `headrace init`) leaves out the paths that the language's "
                    "test-file rule matches, and drops a pattern whose directory contains a directory of another "
                    "inferred layer, so the more specific layer wins (`src/Web/**` gives way to `src/Web/Services/**`")


def test_config_md_the_readme_and_the_changelog_describe_test_paths_and_containment():
    root = Path(__file__).resolve().parents[1]
    paragraph = next(p for p in (root / "CONFIG.md").read_text(encoding="utf-8").split("\n\n")
                     if p.startswith("The inferred `layers` come from directory names"))
    assert CONFIG_ITEM_7 in paragraph
    # review round 1, behaviour low 2: the effect on the containing directory's other files (the carve-out since)
    assert ("the files of `src/Web/Services` belong to `services` and the other files of `src/Web` to "
            "`presentation`") in paragraph
    row = next(line for line in (root / "docs/GUIDE.md").read_text(encoding="utf-8").splitlines()
               if line.startswith("| Rule inference |"))
    assert README_ITEM_7 in row
    unreleased = _changelog.since("internal 0.1.1")
    assert CHANGELOG_ITEM_7 in unreleased
