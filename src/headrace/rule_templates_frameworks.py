"""
The framework templates (design A10, section 3b and rulings 12-13): the layers headrace init --template and
generate_rules(template=) write over the inferred ones for a project of a common framework layout. Each writes layers
only: the naming stays as inferred (design H1) and the size limits as they are. Patterns are case-sensitive and the
first matching layer wins, so tests (with the migrations of a test suite) and migrations come first. Plain
data, and the markers plain headrace init recognises a framework by (framework_markers).
"""
import copy
import json
import os
import re
import stat
from typing import Dict, NamedTuple

_TESTS = "tests"


class TemplateCandidate(NamedTuple):
    """A candidate of a template (design-init-proposals.md, section 3 on templates, ruling 5; L10 of its refresh): a
    glob with a reason, known from the framework's layout and not from the project, for the proposal whose key it
    names, with the other values of the entry it is written as; no number. headrace init and generate_rules write it,
    verbatim, only where it matches a scanned file with a finding of what it takes away (config_proposals)"""
    key: str
    pattern: str
    reason: str
    values: Dict

    def entry(self) -> Dict:
        """The entry written under key, an object of its own each time"""
        return {"pattern": self.pattern, "reason": self.reason, **copy.deepcopy(self.values)}


def _no_test_file_expected(template: str, *patterns: str):
    """Exemptions from test_presence for files in which the framework expects no test file (the lead's ruling C1)"""
    return tuple(TemplateCandidate("exemptions", pattern, f"no test file expected ({template})",
                                   {"checks": ["test_presence"]}) for pattern in patterns)


# The candidates of the framework templates: Django's migrations and manage.py, Laravel's database/ and app/Providers/
FRAMEWORK_TEMPLATE_CANDIDATES = {
    "django": _no_test_file_expected("django", "**/migrations/**", "manage.py"),
    "laravel": _no_test_file_expected("laravel", "database/**", "app/Providers/**"),
}

FRAMEWORK_TEMPLATE_CONFIGS = (
    (
        "django",
        "Django project - per app: migrations, models, forms, serializers, views, admin and urls; models depend on "
        "none of the layers above them, views not on admin or urls",
        {
            "layers": [
                {"name": _TESTS, "pattern": ["**/tests/**", "**/tests.py", "**/test_*.py"]},
                {"name": "migrations", "pattern": ["**/migrations/**"],
                 "forbidden_dependencies": ["views", "forms", "serializers", "admin", "urls", _TESTS]},
                {"name": "models", "pattern": ["**/models.py", "**/models/**", "**/managers.py"],
                 "forbidden_dependencies": ["forms", "serializers", "views", "admin", "urls", _TESTS]},
                {"name": "forms", "pattern": ["**/forms.py", "**/forms/**"],
                 "forbidden_dependencies": ["views", "admin", "urls", _TESTS]},
                {"name": "serializers", "pattern": ["**/serializers.py", "**/serializers/**"],
                 "forbidden_dependencies": ["views", "admin", "urls", _TESTS]},
                {"name": "views", "pattern": ["**/views.py", "**/views/**", "**/viewsets.py"],
                 "forbidden_dependencies": ["admin", "urls", _TESTS]},
                {"name": "admin", "pattern": ["**/admin.py"], "forbidden_dependencies": [_TESTS]},
                {"name": "urls", "pattern": ["**/urls.py", "**/urls/**"], "forbidden_dependencies": [_TESTS]},
            ],
        },
    ),
    (
        "fastapi",
        # crud holds every services/ directory, business logic too (ruling T4 (d) of 2026-11-15)
        "FastAPI project - api routes; crud, the layer of the crud modules and of every services/ directory, business "
        "logic as well as data access; models or schemas; and core; models depend on neither api nor crud, crud and "
        "core not on api",
        {
            "layers": [
                {"name": _TESTS, "pattern": ["**/tests/**"]},
                {"name": "api", "pattern": ["**/api/**", "**/routes/**"], "forbidden_dependencies": [_TESTS]},
                {"name": "crud", "pattern": ["**/crud.py", "**/crud/**", "**/services/**"],
                 "forbidden_dependencies": ["api", _TESTS]},
                {"name": "models", "pattern": ["**/models.py", "**/models/**", "**/schemas/**"],
                 "forbidden_dependencies": ["api", "crud", _TESTS]},
                {"name": "core", "pattern": ["**/core/**"], "forbidden_dependencies": ["api", _TESTS]},
            ],
        },
    ),
    (
        "laravel",
        "Laravel application - app/Http, app/Console, app/Models, app/Providers, database, routes and tests; models "
        "depend on none of http, console, providers or routes, http and console not on each other",
        {
            "layers": [
                # The request-handling directories only: app/Http also holds other code, such as the outbound API
                # clients of app/Http/Integrations (follow-up tail T7); the Livewire 2 components and the response
                # classes kept there are request handling (ruling T2 of 2026-11-15)
                {"name": "http", "pattern": ["app/Http/Controllers/**", "app/Http/Livewire/**", "app/Http/Middleware/**",
                                             "app/Http/Requests/**", "app/Http/Resources/**", "app/Http/Responses/**",
                                             "app/Http/Kernel.php"],
                 "forbidden_dependencies": ["console", "routes", _TESTS]},
                {"name": "console", "pattern": ["app/Console/**"],
                 "forbidden_dependencies": ["http", "routes", _TESTS]},
                {"name": "models", "pattern": ["app/Models/**"],
                 "forbidden_dependencies": ["http", "console", "providers", "routes", _TESTS]},
                {"name": "providers", "pattern": ["app/Providers/**"], "forbidden_dependencies": [_TESTS]},
                {"name": "database", "pattern": ["database/**"],
                 "forbidden_dependencies": ["http", "console", "routes", _TESTS]},
                {"name": "routes", "pattern": ["routes/**"], "forbidden_dependencies": [_TESTS]},
                {"name": _TESTS, "pattern": ["tests/**"]},
            ],
        },
    ),
    (
        "clean_architecture",
        "Clean Architecture - domain, application, infrastructure and presentation (or Web, WebApi) directories in any "
        "language; each layer depends on none of the layers after it",
        {
            "layers": [
                {"name": "domain", "pattern": ["**/domain/**", "**/Domain/**"],
                 "forbidden_dependencies": ["application", "infrastructure", "presentation"]},
                {"name": "application", "pattern": ["**/application/**", "**/Application/**"],
                 "forbidden_dependencies": ["infrastructure", "presentation"]},
                {"name": "infrastructure", "pattern": ["**/infrastructure/**", "**/Infrastructure/**"],
                 "forbidden_dependencies": ["presentation"]},
                {"name": "presentation",
                 "pattern": ["**/presentation/**", "**/Presentation/**", "**/Web/**", "**/WebApi/**"]},
            ],
        },
    ),
    (
        "go_layout",
        "Go project layout - commands under cmd/, private packages under internal/, public packages under pkg/; "
        "neither internal nor pkg depends on cmd",
        {
            "layers": [
                {"name": "cmd", "pattern": ["cmd/**"]},
                {"name": "internal", "pattern": ["internal/**"], "forbidden_dependencies": ["cmd"]},
                {"name": "pkg", "pattern": ["pkg/**"], "forbidden_dependencies": ["cmd"]},
            ],
        },
    ),
)

# The names of the framework templates, in the order of RuleUI.TEMPLATES
FRAMEWORK_TEMPLATE_NAMES = tuple(name for name, _, _ in FRAMEWORK_TEMPLATE_CONFIGS)


# ---------- the markers plain headrace init recognises a framework by (design A10, section 3b, P3) ----------

# fastapi as a requirement: in a pyproject.toml a quoted requirement string (the name, then extras, a version
# specifier, a marker or the closing quote) or a Poetry dependency key; in a requirements*.txt a line that starts
# with the name
_FASTAPI = re.compile("fastapi", re.IGNORECASE)
# What may follow the name (and its extras) in a requirement: a quote, a version operator, a marker, a blank or the end
_SPEC_FOLLOWERS = frozenset("\"'=<>!~;,@")


def _names_fastapi(text: str, pyproject: bool) -> bool:
    """Whether a manifest names fastapi as a requirement: in a pyproject.toml a quoted requirement string ("fastapi",
    then optional [extras] up to the next ], then blanks and a quote, a version operator, a marker, a blank or the end)
    or a Poetry key (fastapi = at the start of a line); in a requirements*.txt a line that starts with the name, the
    same way. Each occurrence of the name is read once, and the next ] once for all of them: the regexes this replaces
    read the rest of the file again from each `"fastapi[` without a ], and from each line start of a run of blank
    lines (finding C06-5)"""
    close = [len(text) + 1, -1]  # (from where the next ] was looked for, where it is)

    def next_close(start: int) -> int:
        if not (close[0] <= start and (close[1] < 0 or close[1] >= start)):
            close[:] = [start, text.find("]", start)]
        return close[1]

    def ends_spec(at: int) -> bool:
        return at >= len(text) or text[at].isspace() or text[at] in _SPEC_FOLLOWERS

    def spec_after(at: int) -> bool:
        if at < len(text) and text[at] == "[":
            end = next_close(at + 1)
            return end >= 0 and ends_spec(end + 1)
        return ends_spec(at)

    for found in _FASTAPI.finditer(text):
        start, end = found.span()
        if pyproject and start and text[start - 1] in "\"'" and spec_after(end):
            return True
        blank = start
        while blank > 0 and text[blank - 1].isspace():
            blank -= 1
        if not (blank == 0 or "\n" in text[blank:start]):
            continue  # not at the start of a line
        if not pyproject and spec_after(end):
            return True
        if pyproject:
            after = end
            while after < len(text) and text[after].isspace():
                after += 1
            if after < len(text) and text[after] == "=":
                return True
    return False


def framework_layers(template) -> "list | None":
    """The layers of a framework layout template or of an R structure template (rule_templates_r, ruling T3 of
    2026-11-15: init leaves out their layers that match no file alike), None for any other template name"""
    from .rule_templates_r import R_TEMPLATE_CONFIGS
    return next((config["layers"] for name, _, config in FRAMEWORK_TEMPLATE_CONFIGS + R_TEMPLATE_CONFIGS
                 if name == template), None)


def layers_with_files(layers: list, counts: dict) -> list:
    """The layers of a framework layout template without those that match no file of the project (counts: the files
    per layer name), and without the forbidden_dependencies entries that name one of them (follow-up tail T5): a layer
    that matches nothing would only make every later command warn about its pattern. Copies; the template's own data
    stays as it is"""
    gone = {layer["name"] for layer in layers if not counts.get(layer["name"])}
    kept = []
    for layer in layers:
        if layer["name"] not in gone:
            layer = dict(layer)
            if "forbidden_dependencies" in layer:
                layer["forbidden_dependencies"] = [name for name in layer["forbidden_dependencies"] if name not in gone]
            kept.append(layer)
    return kept


def _regular_file(root: str, rel: str) -> bool:
    """Whether rel is a regular file (not a symlink) inside root, named exactly so; its directory is the root or one
    of _top_directories, never a symlink"""
    path = root
    for part in rel.split("/"):
        try:
            # The name as listed, so the match is case-sensitive on a case-insensitive file system too
            if part not in os.listdir(path):
                return False
            path = os.path.join(path, part)
            mode = os.lstat(path).st_mode
        except OSError:
            return False
    return stat.S_ISREG(mode)


def _marker_text(root: str, rel: str) -> str:
    """The text of the marker file rel ('' when it is no regular file inside root, too large, unreadable or not UTF-8)"""
    return _marker(root, rel, _utf8_text, "UTF-8 text") or ""


def _marker(root: str, rel: str, model, form: str):
    """The model of the marker file rel by the one load (None when it is no regular file inside root, too large,
    unreadable, or its model cannot be made of it: a marker not found). A refusal of the load (over the kind's cap of
    1 MB, unreadable, a model that cannot be made) is said by the one reader as a warning (framework_marker)"""
    from .repository_files import FILE_KINDS, load_repository_file
    if not _regular_file(root, rel):
        return None
    return load_repository_file(root, rel, FILE_KINDS["framework_marker"], model, form=form).value


def _utf8_text(data: bytes) -> str:
    return data.decode("utf-8")


def _json_value(data: bytes):
    return json.loads(data.decode("utf-8"))


def _top_directories(root: str) -> list:
    """The project's directories one level down, sorted: no symlink, no hidden directory, only printable names"""
    try:
        entries = list(os.scandir(root))
    except OSError:
        return []
    return sorted(entry.name for entry in entries if entry.is_dir(follow_symlinks=False)
                  and not entry.name.startswith(".") and entry.name.isprintable())


def _django(root: str, places: list):
    return next((rel for rel in (f"{place}manage.py" for place in places) if _regular_file(root, rel)), None)


def _fastapi(root: str, places: list):
    for place in places:
        try:
            names = sorted(os.listdir(os.path.join(root, place) if place else root))
        except OSError:
            continue
        for name in names:
            if name != "pyproject.toml" and not (name.startswith("requirements") and name.endswith(".txt")):
                continue
            rel = f"{place}{name}"
            if _names_fastapi(_marker_text(root, rel), name == "pyproject.toml"):
                return f"fastapi in {rel}"
    return None


def _laravel(root: str, places: list):
    if not _regular_file(root, "artisan"):
        return None
    manifest = _marker(root, "composer.json", _json_value, "JSON")
    require = manifest.get("require") if isinstance(manifest, dict) else None
    return ("artisan and composer.json requiring laravel/framework"
            if isinstance(require, dict) and "laravel/framework" in require else None)


def _clean_architecture(root: str, places: list):
    # The names as listed, so the match is case-sensitive on a case-insensitive file system too
    found = "src" in _top_directories(root) and {"Domain", "Application"} <= set(
        _top_directories(os.path.join(root, "src")))
    return "src/Domain and src/Application" if found else None


# template name, framework name, the function that returns the marker found (None when there is none); the
# go_layout template has no marker (design 3b names none)
_MARKERS = (
    ("django", "Django", _django),
    ("fastapi", "FastAPI", _fastapi),
    ("laravel", "Laravel", _laravel),
    ("clean_architecture", "Clean Architecture", _clean_architecture),
)


def framework_markers(root) -> list:
    """The frameworks plain headrace init recognises in root, in the order of the templates: (template, framework,
    marker found). Django: a manage.py at the root or one directory down; FastAPI: fastapi as a requirement of a
    pyproject.toml or requirements*.txt there; Laravel: artisan and a composer.json whose require names
    laravel/framework at the root; Clean Architecture: the directories src/Domain and src/Application. Nothing
    behind a symlink is read"""
    root = os.fspath(root)
    places = [""] + [f"{name}/" for name in _top_directories(root)]
    found = []
    for template, framework, marker in _MARKERS:
        evidence = marker(root, places)
        if evidence:
            found.append((template, framework, evidence))
    return found
