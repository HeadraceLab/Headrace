"""The table "Common conventions and what expresses them" of CONFIG.md section 6 (W14a, ruling C4 of 2026-11-20): one
row per convention, each true on a trial project here."""
from pathlib import Path

from headrace import Headrace

ROOT = Path(__file__).resolve().parent.parent

ROWS = [
    "| Tests in the app's own test directory, named after the file (Django) | `shop/tests/test_views.py` for "
    "`shop/views.py` | The default names |",
    "| A mirrored test tree with a suffix (Symfony) | `tests/Controller/HomeControllerTest.php` for "
    "`src/Controller/HomeController.php` | The default names |",
    "| A `__tests__` directory with `-test` names (React) | `src/__tests__/ReactHooks-test.js` for `src/ReactHooks.js` | "
    "`patterns: [\"{stem}-test.js\", \"{stem}.test.{ext}\"]` |",
    "| A Go test beside its file | `store_test.go` for `store.go` | The default names |",
    "| Tests organised by feature in the directory's own test directory | `shop/tests/test_item_behaviour.py` for "
    "`shop/models.py` | `patterns: [\"{dir}/tests/test_*.py\"]` |",
    "| Directories where no test file is expected | `shop/migrations/0001_initial.py` | An entry of `exemptions` "
    "that names the check (section 10), such as `pattern: \"**/migrations/**\"` with `checks: [test_presence]`; "
    "`headrace init --template django` and `--template laravel` write such entries, the candidates of the template "
    "(section 2) |",
]


def _section() -> str:
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("## 6. Test-file check (`test_presence`)")
    return text[start:text.index("\n## 7.", start)]


def test_config_md_section_6_holds_the_table():
    section = _section()
    assert "### Common conventions and what expresses them" in section
    table = section[section.index("### Common conventions and what expresses them"):]
    assert "| Convention | Example | What expresses it |\n|---|---|---|\n" + "\n".join(ROWS) + "\n" in table


def _project(root: Path, files, rules: str = "") -> Headrace:
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(files[rel], encoding="utf-8")
    if rules:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return Headrace(str(root))


def _missing(guard: Headrace, rel: str) -> bool:
    return any(v.type == "test_presence" for v in guard.check_file(rel).violations)


PY = "def f():\n    return 1\n"


def test_django_tests_named_after_the_file_need_no_rules(tmp_path):
    guard = _project(tmp_path, {"shop/views.py": PY, "shop/tests/test_views.py": PY, "shop/forms.py": PY})
    assert not _missing(guard, "shop/views.py")
    assert _missing(guard, "shop/forms.py")


def test_a_symfony_mirrored_tree_needs_no_rules(tmp_path):
    php = "<?php\nnamespace App\\Controller;\nclass HomeController { public function index() { return 1; } }\n"
    guard = _project(tmp_path, {"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}',
                                "src/Controller/HomeController.php": php,
                                "tests/Controller/HomeControllerTest.php": php.replace("HomeController {",
                                                                                       "HomeControllerTest {"),
                                "src/Service/Mailer.php": php.replace("HomeController", "Mailer")})
    assert not _missing(guard, "src/Controller/HomeController.php")
    assert _missing(guard, "src/Service/Mailer.php")


def test_react_test_names_need_the_two_patterns(tmp_path):
    js = "export function f() { return 1 }\n"
    files = {"package.json": "{}", "src/ReactHooks.js": js, "src/__tests__/ReactHooks-test.js": js,
             "src/util.js": js, "src/util.test.js": js}
    assert _missing(_project(tmp_path / "plain", files), "src/ReactHooks.js")
    guard = _project(tmp_path / "patterns", files, 'test_presence:\n  patterns: ["{stem}-test.js", "{stem}.test.{ext}"]\n')
    assert not _missing(guard, "src/ReactHooks.js")
    assert not _missing(guard, "src/util.js")


def test_a_go_test_beside_its_file_needs_no_rules(tmp_path):
    go = "package store\n\nfunc F() int { return 1 }\n"
    guard = _project(tmp_path, {"go.mod": "module example.com/x\n", "pkg/store/store.go": go,
                                "pkg/store/store_test.go": go, "pkg/store/put.go": go})
    assert not _missing(guard, "pkg/store/store.go")
    assert _missing(guard, "pkg/store/put.go")


def test_tests_organised_by_feature_need_the_dir_pattern(tmp_path):
    files = {"shop/models.py": PY, "shop/tests/test_item_behaviour.py": PY, "blog/models.py": PY,
             "blog/tests/__init__.py": ""}
    assert _missing(_project(tmp_path / "plain", files), "shop/models.py")
    guard = _project(tmp_path / "dir", files, 'test_presence:\n  patterns: ["{dir}/tests/test_*.py"]\n')
    assert not _missing(guard, "shop/models.py")
    assert _missing(guard, "blog/models.py")


def test_directories_without_tests_need_an_exemption(tmp_path):
    files = {"shop/migrations/0001_initial.py": PY, "shop/models.py": PY}
    assert _missing(_project(tmp_path / "plain", files), "shop/migrations/0001_initial.py")
    guard = _project(tmp_path / "exempt", files,
                     'exemptions:\n  - pattern: "**/migrations/**"\n    checks: [test_presence]\n'
                     '    reason: generated by Django\n')
    assert not _missing(guard, "shop/migrations/0001_initial.py")
    assert _missing(guard, "shop/models.py")
    # The entry names the check, so the file is still checked by the others and says which check it is exempt from
    result = guard.check_file("shop/migrations/0001_initial.py")
    assert result.risk_level != "not_checked"
    assert "test_presence (file exempt from this check: generated by Django)" in result.skipped_checks
