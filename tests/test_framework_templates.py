"""The framework templates of headrace init --template (rulings 12 and 13 of design A10, decisions "Batch 3, A10" point
7): django, fastapi, laravel, clean_architecture and go_layout are RuleTemplate entries of category framework that
write layers only (the naming stays as inferred, the size limits as they are); each has a fixture tree whose check
gives exactly the expected dependency findings.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import re
import sys
from pathlib import Path

import pytest


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, *argv):
    from headrace import cli
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


_PAIR = re.compile(r"dependency from the '([^']+)' layer on the '([^']+)' layer is forbidden")


def _dependency_findings(monkeypatch, capsys, root: Path, template: str):
    """The dependency findings of headrace check on root after headrace init --template template: (file, from layer, to
    layer), sorted"""
    code, _ = _run(monkeypatch, capsys, "init", "--no-enforcement", "--template", template, str(root))
    assert code == 0
    _, out = _run(monkeypatch, capsys, "check", str(root), "--format", "json")
    found = []
    for item in json.loads(out)["violations"]:
        if item["type"] == "dependency":
            match = _PAIR.match(item["message"])
            assert match, item["message"]
            found.append((item["file"], *match.groups()))
    return sorted(found)


def _layers(name):
    from headrace.rule_ui import RuleUI
    return next(item for item in RuleUI.TEMPLATES if item.name == name).config["layers"]


def _table(layers):
    """The layers as (name, patterns, forbidden) rows"""
    rows = []
    for layer in layers:
        pattern = layer["pattern"]
        rows.append((layer["name"], pattern if isinstance(pattern, list) else [pattern],
                     layer.get("forbidden_dependencies", [])))
    return rows


# ---------- the templates are listed, write layers only, and keep the inferred naming ----------

FRAMEWORK_PRESETS = ("django", "fastapi", "laravel", "clean_architecture", "go_layout")


def _listed():
    from headrace.rule_ui import RuleUI
    return {item.name: item for item in RuleUI.TEMPLATES}


@pytest.mark.parametrize("name", FRAMEWORK_PRESETS)
def test_a_preset_is_a_framework_template_of_layers_only(name):
    """A preset is a RuleTemplate of category framework whose config holds layers alone (no naming, no size; design
    3b). Mutant: a size section added to the template"""
    template = _listed().get(name)
    assert template is not None, f"{name} is not a template"
    assert template.category == "framework"
    assert list(template.config) == ["layers"]
    assert template.naming_language is None


# ---------- django ----------

DJANGO_LAYERS = [
    ("tests", ["**/tests/**", "**/tests.py", "**/test_*.py"], []),
    ("migrations", ["**/migrations/**"], ["views", "forms", "serializers", "admin", "urls", "tests"]),
    ("models", ["**/models.py", "**/models/**", "**/managers.py"],
     ["forms", "serializers", "views", "admin", "urls", "tests"]),
    ("forms", ["**/forms.py", "**/forms/**"], ["views", "admin", "urls", "tests"]),
    ("serializers", ["**/serializers.py", "**/serializers/**"], ["views", "admin", "urls", "tests"]),
    ("views", ["**/views.py", "**/views/**", "**/viewsets.py"], ["admin", "urls", "tests"]),
    ("admin", ["**/admin.py"], ["tests"]),
    ("urls", ["**/urls.py", "**/urls/**"], ["tests"]),
]

DJANGO_TREE = {
    "manage.py": "import sys\n",
    "blog/__init__.py": "",
    "blog/models.py": "from blog.urls import urlpatterns\n\n\nclass Post:\n    pass\n",
    "blog/managers.py": "from blog.models import Post\n",
    "blog/forms.py": "from blog.models import Post\nfrom blog.views import post_list\n",
    "blog/serializers.py": "from blog.models import Post\n",
    "blog/views.py": ("from blog.forms import PostForm\nfrom blog.models import Post\nfrom blog.serializers import "
                      "PostSerializer\nfrom blog.admin import PostAdmin\n\n\ndef post_list():\n    return Post\n"),
    "blog/admin.py": "from blog.models import Post\nfrom blog.views import post_list\n\n\nclass PostAdmin:\n    pass\n",
    "blog/urls.py": "from blog.views import post_list\n\nurlpatterns = [post_list]\n",
    "blog/migrations/__init__.py": "",
    "blog/migrations/0001_initial.py": "from blog.models import Post\nfrom blog.serializers import PostSerializer\n",
    "blog/tests.py": "from blog.views import post_list\nfrom blog.urls import urlpatterns\n",
    "shop/__init__.py": "",
    "shop/tests/__init__.py": "",
    "shop/tests/models.py": "from blog.urls import urlpatterns\n",
    "shop/tests/test_views.py": "from blog.admin import PostAdmin\n",
    "shop/models/__init__.py": "from shop.tests.models import urlpatterns\n",
    "shop/tests/migrations/__init__.py": "",
    "shop/tests/migrations/0001_initial.py": "from shop.tests.models import urlpatterns\n",
}


def test_django_has_the_layers_of_the_design():
    """The django template's layers, patterns and forbidden dependencies are those of design 3b, tests and
    migrations first (the first match wins), tests before migrations: the proof on Django's own tree found the test
    migrations under tests/migrations/ judged as migrations that depend on tests. Mutant: views no longer forbidden
    to depend on admin"""
    assert _table(_layers("django")) == DJANGO_LAYERS


def test_django_fixture_gives_exactly_the_expected_findings(tmp_path, monkeypatch, capsys):
    """The fixture: models -> urls, forms -> views, views -> admin, migrations -> serializers and a models package ->
    tests are forbidden; every allowed import, and a file under tests/ named models.py (tests come first), gives
    none, nor does a migration module of the tests (shop/tests/migrations/, tests come before migrations). Mutants:
    the tests layer moved after models (shop/tests/models.py becomes a models file); migrations before tests"""
    root = _write(tmp_path, DJANGO_TREE)
    assert _dependency_findings(monkeypatch, capsys, root, "django") == [
        ("blog/forms.py", "forms", "views"),
        ("blog/migrations/0001_initial.py", "migrations", "serializers"),
        ("blog/models.py", "models", "urls"),
        ("blog/views.py", "views", "admin"),
        ("shop/models/__init__.py", "models", "tests"),
    ]


# ---------- fastapi ----------

FASTAPI_LAYERS = [
    ("tests", ["**/tests/**"], []),
    ("api", ["**/api/**", "**/routes/**"], ["tests"]),
    ("crud", ["**/crud.py", "**/crud/**", "**/services/**"], ["api", "tests"]),
    ("models", ["**/models.py", "**/models/**", "**/schemas/**"], ["api", "crud", "tests"]),
    ("core", ["**/core/**"], ["api", "tests"]),
]

FASTAPI_TREE = {
    "pyproject.toml": "[project]\nname = 'demo'\ndependencies = ['fastapi[standard]>=0.110']\n",
    "app/__init__.py": "",
    "app/api/__init__.py": "",
    "app/api/deps.py": "from app.core.db import engine\nfrom app.models import Item\n",
    "app/api/routes/__init__.py": "",
    "app/api/routes/items.py": "from app import crud\nfrom app.api.deps import engine\nfrom app.models import Item\n",
    "app/crud.py": "from app.models import Item\nfrom app.core.config import settings\nfrom app.api.deps import engine\n",
    "app/models.py": "from app.crud import create_item\n\n\nclass Item:\n    pass\n",
    "app/core/__init__.py": "",
    "app/core/config.py": "from app.tests.utils import random_name\n\nsettings = {}\n",
    "app/core/db.py": "from app import crud\nfrom app.models import Item\nfrom app.api.routes.items import Item\n\nengine = 1\n",
    "app/tests/__init__.py": "",
    "app/tests/utils.py": "from app.api.deps import engine\n\n\ndef random_name():\n    return ''\n",
    "app/tests/api/__init__.py": "",
    "app/tests/api/test_items.py": "from app.api.routes.items import Item\nfrom app.core.db import engine\n",
}


def test_fastapi_has_the_layers_of_the_design():
    """The fastapi template's layers of design 3b, tests first. Mutant: core allowed to depend on api"""
    assert _table(_layers("fastapi")) == FASTAPI_LAYERS


def test_fastapi_fixture_gives_exactly_the_expected_findings(tmp_path, monkeypatch, capsys):
    """crud -> api, models -> crud, core -> api and core -> tests are forbidden; core -> crud and core -> models (the
    template's own core/db.py) and every import of a file under tests/api/ give none. Mutant: the crud layer forbidden
    nothing but tests"""
    root = _write(tmp_path, FASTAPI_TREE)
    assert _dependency_findings(monkeypatch, capsys, root, "fastapi") == [
        ("app/core/config.py", "core", "tests"),
        ("app/core/db.py", "core", "api"),
        ("app/crud.py", "crud", "api"),
        ("app/models.py", "models", "crud"),
    ]


def test_fastapi_description_says_what_its_crud_layer_holds():
    """Ruling T4 (d) of 2026-11-15 (review of batch 3 lens 2, L2-10): the crud layer holds every services/ directory,
    business logic such as a password-hashing helper too, so a finding on a services module names the layer crud;
    the template's sentence says so instead of offering "crud or services" as alternatives. Mutant: the old sentence"""
    from headrace.rule_ui import RuleUI
    description = next(t.description for t in RuleUI.TEMPLATES if t.name == "fastapi")
    assert description == ("FastAPI project - api routes; crud, the layer of the crud modules and of every services/ "
                           "directory, business logic as well as data access; models or schemas; and core; models "
                           "depend on neither api nor crud, crud and core not on api")


# ---------- laravel ----------

LARAVEL_LAYERS = [
    # Follow-up tail T7: the standard request-handling directories only, not all of app/Http (koel keeps outbound
    # API clients under app/Http/Integrations)
    # Ruling T2 of 2026-11-15 (RT-4): also the Livewire 2 components and the response classes kept under app/Http
    ("http", ["app/Http/Controllers/**", "app/Http/Livewire/**", "app/Http/Middleware/**", "app/Http/Requests/**",
              "app/Http/Resources/**", "app/Http/Responses/**", "app/Http/Kernel.php"], ["console", "routes", "tests"]),
    ("console", ["app/Console/**"], ["http", "routes", "tests"]),
    ("models", ["app/Models/**"], ["http", "console", "providers", "routes", "tests"]),
    ("providers", ["app/Providers/**"], ["tests"]),
    ("database", ["database/**"], ["http", "console", "routes", "tests"]),
    ("routes", ["routes/**"], ["tests"]),
    ("tests", ["tests/**"], []),
]


def _php(namespace, uses, body):
    return "<?php\n\nnamespace " + namespace + ";\n\n" + "".join(f"use {use};\n" for use in uses) + "\n" + body + "\n"


LARAVEL_TREE = {
    "artisan": "#!/usr/bin/env php\n<?php\n",
    "composer.json": json.dumps({"require": {"laravel/framework": "^12.0"}, "autoload": {"psr-4": {
        "App\\": "app/", "Database\\Factories\\": "database/factories/"}}, "autoload-dev": {"psr-4": {
            "Tests\\": "tests/"}}}),
    "app/Models/User.php": _php("App\\Models", ["App\\Http\\Controllers\\UserController"],
                                "class User\n{\n    public function c(): UserController { return new UserController(); }\n}"),
    "app/Models/Post.php": _php("App\\Models", ["Tests\\TestCase"],
                                "class Post\n{\n    public function t(): TestCase { return new TestCase(); }\n}"),
    "app/Http/Controllers/UserController.php": _php(
        "App\\Http\\Controllers", ["App\\Models\\User", "App\\Console\\Commands\\Prune"],
        "class UserController\n{\n    public function a(User $u, Prune $p) { return $u; }\n}"),
    "app/Console/Commands/Prune.php": _php("App\\Console\\Commands", ["App\\Models\\User"],
                                           "class Prune\n{\n    public function a(User $u) { return $u; }\n}"),
    "app/Providers/AppServiceProvider.php": _php(
        "App\\Providers", ["App\\Models\\User", "App\\Http\\Controllers\\UserController"],
        "class AppServiceProvider\n{\n    public function a(User $u, UserController $c) { return $u; }\n}"),
    "database/factories/UserFactory.php": _php(
        "Database\\Factories", ["App\\Models\\User", "App\\Http\\Controllers\\UserController"],
        "class UserFactory\n{\n    public function a(User $u, UserController $c) { return $u; }\n}"),
    "routes/web.php": "<?php\n\nuse App\\Http\\Controllers\\UserController;\n\n$c = UserController::class;\n",
    "tests/TestCase.php": _php("Tests", ["App\\Models\\User"], "class TestCase\n{\n    public function a(User $u) { return $u; }\n}"),
}


def test_laravel_has_the_layers_of_the_design():
    """The laravel template's layers of design 3b. Mutant: models allowed to depend on providers"""
    assert _table(_layers("laravel")) == LARAVEL_LAYERS


def test_laravel_fixture_gives_exactly_the_expected_findings(tmp_path, monkeypatch, capsys):
    """models -> http, http -> console and database -> http are forbidden; http, console, providers, database, routes
    and tests -> models and providers -> http give none. A class of app/ never resolves into the autoload-dev paths
    (tests/), so app/Models/Post.php's use of Tests\\TestCase gives no finding: Composer would not load it outside
    the tests. Mutant: the http layer's forbidden list emptied"""
    root = _write(tmp_path, LARAVEL_TREE)
    assert _dependency_findings(monkeypatch, capsys, root, "laravel") == [
        ("app/Http/Controllers/UserController.php", "http", "console"),
        ("app/Models/User.php", "models", "http"),
        ("database/factories/UserFactory.php", "database", "http"),
    ]


def test_laravel_outbound_clients_under_app_http_are_no_request_handling(tmp_path, monkeypatch, capsys):
    """Follow-up tail T7 (review round 3 lens 2, L2-5): a console command that uses an API connector under
    app/Http/Integrations gives no finding, and one that uses a middleware still does. Mutant: the http layer back to
    app/Http/**"""
    files = {**LARAVEL_TREE,
             "app/Http/Integrations/Lastfm/LastfmConnector.php": _php(
                 "App\\Http\\Integrations\\Lastfm", [], "class LastfmConnector\n{\n}"),
             "app/Http/Middleware/Authenticate.php": _php("App\\Http\\Middleware", [], "class Authenticate\n{\n}"),
             "app/Console/Commands/Doctor.php": _php(
                 "App\\Console\\Commands", ["App\\Http\\Integrations\\Lastfm\\LastfmConnector",
                                              "App\\Http\\Middleware\\Authenticate"],
                 "class Doctor\n{\n    public function a(LastfmConnector $c, Authenticate $m) { return $c; }\n}")}
    found = _dependency_findings(monkeypatch, capsys, _write(tmp_path, files), "laravel")
    assert ("app/Console/Commands/Doctor.php", "console", "http") in found
    assert len([item for item in found if item[0] == "app/Console/Commands/Doctor.php"]) == 1


def test_laravel_livewire_components_and_responses_are_request_handling(tmp_path, monkeypatch, capsys):
    """Ruling T2 of 2026-11-15 (RT-4): a Livewire 2 component under app/Http/Livewire and a response class under
    app/Http/Responses belong to the http layer, so a Livewire component that uses a console command, and a console
    command that uses a response class, each give a finding. Mutant: either pattern dropped from the http layer"""
    files = {**LARAVEL_TREE,
             "app/Http/Livewire/Counter.php": _php(
                 "App\\Http\\Livewire", ["App\\Console\\Commands\\Prune"],
                 "class Counter\n{\n    public function a(Prune $p) { return $p; }\n}"),
             "app/Http/Responses/StreamedFileResponse.php": _php(
                 "App\\Http\\Responses", [], "class StreamedFileResponse\n{\n}"),
             "app/Console/Commands/Stream.php": _php(
                 "App\\Console\\Commands", ["App\\Http\\Responses\\StreamedFileResponse"],
                 "class Stream\n{\n    public function a(StreamedFileResponse $r) { return $r; }\n}")}
    found = _dependency_findings(monkeypatch, capsys, _write(tmp_path, files), "laravel")
    assert ("app/Http/Livewire/Counter.php", "http", "console") in found
    assert ("app/Console/Commands/Stream.php", "console", "http") in found


# ---------- clean_architecture ----------

CLEAN_LAYERS = [
    ("domain", ["**/domain/**", "**/Domain/**"], ["application", "infrastructure", "presentation"]),
    ("application", ["**/application/**", "**/Application/**"], ["infrastructure", "presentation"]),
    ("infrastructure", ["**/infrastructure/**", "**/Infrastructure/**"], ["presentation"]),
    ("presentation", ["**/presentation/**", "**/Presentation/**", "**/Web/**", "**/WebApi/**"], []),
]


def _csproj(*references):
    items = "".join(f'    <ProjectReference Include="..\\{ref}\\{ref}.csproj" />\n' for ref in references)
    return ('<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup>\n    <TargetFramework>net9.0</TargetFramework>\n'
            "  </PropertyGroup>\n  <ItemGroup>\n" + items + "  </ItemGroup>\n</Project>\n")


def _cs(namespace, uses, body):
    return "".join(f"using {use};\n" for use in uses) + f"\nnamespace {namespace};\n\n{body}\n"


CLEAN_TREE = {
    "src/Domain/Domain.csproj": _csproj(),
    "src/Domain/Entities/TodoItem.cs": _cs("Demo.Domain.Entities", [], "public class TodoItem\n{\n}"),
    "src/Application/Application.csproj": _csproj("Domain", "Infrastructure"),
    "src/Application/Todos/CreateTodo.cs": _cs(
        "Demo.Application.Todos", ["Demo.Domain.Entities", "Demo.Infrastructure.Data"],
        "public class CreateTodo\n{\n    public TodoItem Item;\n    public AppDbContext Db;\n}"),
    "src/Infrastructure/Infrastructure.csproj": _csproj("Domain", "Application", "Web"),
    "src/Infrastructure/Data/AppDbContext.cs": _cs(
        "Demo.Infrastructure.Data", ["Demo.Domain.Entities", "Demo.Web.Endpoints"],
        "public class AppDbContext\n{\n    public TodoItem Item;\n    public TodoEndpoints Endpoints;\n}"),
    "src/Web/Web.csproj": _csproj("Domain", "Application", "Infrastructure"),
    "src/Web/Endpoints/TodoEndpoints.cs": _cs(
        "Demo.Web.Endpoints", ["Demo.Application.Todos", "Demo.Infrastructure.Data", "Demo.Domain.Entities"],
        "public class TodoEndpoints\n{\n    public CreateTodo Create;\n    public AppDbContext Db;\n"
        "    public TodoItem Item;\n}"),
}

CLEAN_TREE_LOWER = {
    "pyproject.toml": "[project]\nname = 'demo'\n",
    "demo/__init__.py": "",
    "demo/domain/__init__.py": "",
    "demo/domain/order.py": "from demo.infrastructure.db import session\n\n\nclass Order:\n    pass\n",
    "demo/application/__init__.py": "",
    "demo/application/place_order.py": "from demo.domain.order import Order\nfrom demo.presentation.api import app\n",
    "demo/infrastructure/__init__.py": "",
    "demo/infrastructure/db.py": "from demo.domain.order import Order\n\nsession = None\n",
    "demo/presentation/__init__.py": "",
    "demo/presentation/api.py": ("from demo.application.place_order import Order\nfrom demo.infrastructure.db import "
                                 "session\n\napp = None\n"),
}


def test_clean_architecture_has_the_layers_of_the_design():
    """The clean_architecture template's layers of design 3b: each layer is forbidden the ones after it. Mutant:
    application allowed to depend on infrastructure"""
    assert _table(_layers("clean_architecture")) == CLEAN_LAYERS


def test_clean_architecture_fixture_gives_exactly_the_expected_findings(tmp_path, monkeypatch, capsys):
    """C# projects src/Domain, src/Application, src/Infrastructure, src/Web: application -> infrastructure and
    infrastructure -> presentation (Web) are forbidden, every dependency inward gives none. Mutant: the Web pattern
    left out of presentation"""
    root = _write(tmp_path, CLEAN_TREE)
    assert _dependency_findings(monkeypatch, capsys, root, "clean_architecture") == [
        ("src/Application/Todos/CreateTodo.cs", "application", "infrastructure"),
        ("src/Infrastructure/Data/AppDbContext.cs", "infrastructure", "presentation"),
    ]


def test_clean_architecture_matches_lower_case_directories(tmp_path, monkeypatch, capsys):
    """The lower-case directories of a Python project: domain -> infrastructure and application -> presentation are
    forbidden. Mutant: the lower-case domain pattern left out"""
    root = _write(tmp_path, CLEAN_TREE_LOWER)
    assert _dependency_findings(monkeypatch, capsys, root, "clean_architecture") == [
        ("demo/application/place_order.py", "application", "presentation"),
        ("demo/domain/order.py", "domain", "infrastructure"),
    ]


# ---------- go_layout ----------

GO_LAYERS = [
    ("cmd", ["cmd/**"], []),
    ("internal", ["internal/**"], ["cmd"]),
    ("pkg", ["pkg/**"], ["cmd"]),
]

GO_TREE = {
    "go.mod": "module example.com/demo\n\ngo 1.22\n",
    "cmd/demo/main.go": ('package main\n\nimport (\n\t"example.com/demo/internal/store"\n\t"example.com/demo/pkg/api"\n)\n\n'
                         "func main() {\n\tstore.Open()\n\tapi.Serve()\n}\n"),
    "cmd/demo/flags.go": "package main\n\nvar Verbose bool\n",
    "internal/store/store.go": ('package store\n\nimport (\n\t"example.com/demo/cmd/demo"\n\t"example.com/demo/pkg/api"\n)\n\n'
                                "func Open() {\n\t_ = main.Verbose\n\tapi.Serve()\n}\n"),
    "pkg/api/api.go": ('package api\n\nimport (\n\t"example.com/demo/cmd/demo"\n\t"example.com/demo/internal/store"\n)\n\n'
                       "func Serve() {\n\t_ = main.Verbose\n\tstore.Open()\n}\n"),
}


def test_go_layout_has_the_layers_of_the_design():
    """The go_layout template's layers of design 3b. Mutant: pkg allowed to depend on cmd"""
    assert _table(_layers("go_layout")) == GO_LAYERS


def test_go_layout_fixture_gives_exactly_the_expected_findings(tmp_path, monkeypatch, capsys):
    """internal -> cmd and pkg -> cmd are forbidden; cmd -> internal, cmd -> pkg, internal -> pkg and pkg -> internal
    give none. Mutant: the internal layer's forbidden list emptied"""
    root = _write(tmp_path, GO_TREE)
    assert _dependency_findings(monkeypatch, capsys, root, "go_layout") == [
        ("internal/store/store.go", "internal", "cmd"),
        ("pkg/api/api.go", "pkg", "cmd"),
    ]
