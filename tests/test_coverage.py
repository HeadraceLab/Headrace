"""Review round 2, W3-8: test files are found by stem, in test directories at any depth and next to the source; test directories are matched on whole path components."""
from pathlib import Path

import pytest

from headrace.checkers import coverage as coverage_module
from headrace.checkers.coverage import TestCoverageChecker as CoverageChecker

FILES = [
    "src/app.js", "tests/app.test.js",
    "src/util.ts", "src/util.test.ts",
    "src/widget.tsx", "__tests__/widget.spec.js",
    "src/page.jsx", "spec/page.spec.jsx",
    "src/users/service.py", "tests/users/test_service.py",
    "src/helper.py", "tests/helper_test.py",
    "src/colocated.py", "src/test_colocated.py",
    "pkg/deep/thing.py", "pkg/deep/tests/unit/test_thing.py",
    "src/inspector.py", "src/latest.py", "src/contest.py", "src/attestation.py",
    "src/lonely.ts", "node_modules/lib/tests/lonely.test.ts",
    "src/vendored.py", ".venv/lib/site-packages/tests/test_vendored.py",
]


@pytest.fixture
def project(tmp_path):
    for f in FILES:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".venv" / "pyvenv.cfg").write_text("home = /usr\n", encoding="utf-8")
    return tmp_path


def flagged(project, path, language="python"):
    return bool(CoverageChecker(project, language, gitignore=None).check(path))


@pytest.mark.parametrize("path, language", [
    ("src/app.js", "javascript"),
    ("src/util.ts", "typescript"),
    ("src/widget.tsx", "typescript"),
    ("src/page.jsx", "javascript"),
    ("src/users/service.py", "python"),
    ("src/helper.py", "python"),
    ("src/colocated.py", "python"),
    ("pkg/deep/thing.py", "python"),
])
def test_existing_tests_are_found(project, path, language):
    assert flagged(project, path, language) is False


@pytest.mark.parametrize("path", ["src/inspector.py", "src/latest.py", "src/contest.py", "src/attestation.py"])
def test_test_dir_detection_uses_whole_segments(project, path):
    assert flagged(project, path) is True


@pytest.mark.parametrize("path", ["src/lonely.ts", "src/vendored.py"])
def test_tests_in_skipped_directories_do_not_count(project, path):
    assert flagged(project, path, "typescript") is True


@pytest.mark.parametrize("path", [
    "tests/test_x.py", "tests/users/helpers.py", "src/foo_test.py", "src/test_foo.py",
    "src/util.test.ts", "src/app.spec.js", "__tests__/setup.js", "spec/support/helper.js",
    "src/__init__.py", "conftest.py", "src/types.d.ts", "README.md",
])
def test_test_files_and_non_sources_are_skipped(project, path):
    assert flagged(project, path, "typescript" if path.endswith((".ts", ".js")) else "python") is False


def test_violation_carries_file(project):
    violations = CoverageChecker(project, "python", gitignore=None).check("src\\inspector.py")
    assert violations[0].file == "src/inspector.py"


def test_index_is_built_once(project, monkeypatch):
    calls = []
    real_walk = coverage_module.os.walk

    def counting_walk(*args, **kwargs):
        calls.append(args)
        return real_walk(*args, **kwargs)

    monkeypatch.setattr(coverage_module.os, "walk", counting_walk)
    checker = CoverageChecker(project, "python", gitignore=None)
    for path in ["src/helper.py", "src/users/service.py", "src/inspector.py", "src/latest.py", "pkg/deep/thing.py"]:
        checker.check(path)
    assert len(calls) == 1


def test_new_test_file_is_seen_after_refresh(project):
    checker = CoverageChecker(project, "python", gitignore=None)
    assert checker.check("src/inspector.py")
    (project / "tests" / "test_inspector.py").write_text("def test_it():\n    pass\n", encoding="utf-8")
    checker.refresh()
    assert checker.check("src/inspector.py") == []


def test_guard_invalidate_cache_refreshes_test_index(project):
    from headrace import Headrace
    guard = Headrace(str(project))
    assert "test_presence" in [v.type for v in guard.check_file("src/latest.py").violations]
    (project / "tests" / "test_latest.py").write_text("def test_it():\n    pass\n", encoding="utf-8")
    guard.invalidate_cache()
    assert "test_presence" not in [v.type for v in guard.check_file("src/latest.py").violations]


# ---------- The example in the suggestion ----------

@pytest.mark.parametrize("source, example", [("src/routes.js", "routes.test.js"), ("web/app.tsx", "app.test.tsx"),
                                             ("lib/tool.mjs", "tool.test.mjs"), ("lib/conf.cjs", "conf.test.cjs"),
                                             ("src/service.py", "test_service.py"),
                                             ("src/zeta.py", "test_zeta.py")])
def test_the_suggested_test_file_keeps_the_source_extension(tmp_path, source, example):
    """Without test_presence.patterns, a JS/TS file is suggested <stem>.test.<its own extension>"""
    (tmp_path / source).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / source).write_text("x = 1\n", encoding="utf-8")
    language = "python" if source.endswith(".py") else "javascript"
    violations = CoverageChecker(tmp_path, language, gitignore=None).check(source)
    assert [v.suggestion for v in violations] == [f"consider adding a test file (for example {example}), or name the project's test files in test_presence.patterns"]


def test_config_section_6_gives_the_default_example():
    config = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    section = config[config.index("## 6. "):config.index("## 7. ")]
    assert ("Without `patterns`, the suggestion for a JS/TS file names `<stem>.test.<ext>` with the source file's own "
            "extension, for example `routes.test.js` for `routes.js`.") in section
