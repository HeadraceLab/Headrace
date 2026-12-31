"""config_lint_families, the view per family of rules check, moved out of the cli layer (the lead's ruling 1 of
2026-11-28); its behaviour is held by tests/test_cli_rules_families.py. The fallback line a test reads at the old place,
cli_rules_families, is the very object the lint prints."""
from headrace import cli_rules_families, config_lint_families
from headrace.cli_rules import lint_rules


def test_the_old_place_offers_the_fallback_line_of_the_lint():
    assert cli_rules_families.FALLBACK_LINE is config_lint_families.FALLBACK_LINE


def test_the_lint_gives_the_fallback_line_from_the_moved_module(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "util.js").write_text("export function run_app() {}\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("naming:\n  functions: snake_case\n", encoding="utf-8")
    assert config_lint_families.FALLBACK_LINE in [f["message"] for f in lint_rules(tmp_path)]


# Stream tail-3, item 6: one `headrace rules check` walked the project's source files with the scan's rules up to four
# times (the matches, the files the .gitignore files leave out, the fallback line, the view per family); the
# fallback line and the view read the walk of the matches, so two remain (the walk without the .gitignore files finds
# exactly what the other leaves out), and the findings are the same
def _lint_walks(monkeypatch, root, families):
    import inspect
    from headrace import config_lint, source_walk
    walks = []
    original = source_walk.walk_source_files

    def counted(*args, **kwargs):
        caller = inspect.stack()[1]
        if "config_lint" in caller.filename:
            walks.append((caller.function, kwargs.get("gitignore") is None))
        return original(*args, **kwargs)
    monkeypatch.setattr(source_walk, "walk_source_files", counted)
    monkeypatch.setattr(config_lint, "walk_source_files", counted)
    return lint_rules(root, families=families), walks


def test_the_lint_walks_the_source_files_twice_with_the_fallback_line_and_the_view(tmp_path, monkeypatch):
    test_the_lint_gives_the_fallback_line_from_the_moved_module(tmp_path)
    (tmp_path / "src" / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    findings, walks = _lint_walks(monkeypatch, tmp_path, True)
    assert config_lint_families.FALLBACK_LINE in [f["message"] for f in findings]
    assert sorted(walks) == [("_lint_matches", False), ("_lint_matches", True)]
