"""Tests for scanner module"""
from pathlib import Path
from headrace.scanner import ProjectScanner


class TestProjectScanner:
    def test_init(self):
        scanner = ProjectScanner(Path("."), "python", gitignore=None)
        assert scanner.language == "python"

    def test_scan(self, sample_project):
        scanner = ProjectScanner(sample_project, "python", gitignore=None)
        result = scanner.scan()
        assert "files" in result
        assert "functions" in result
        assert "imports" in result
        assert len(result["files"]) > 0

    def test_supported_extensions(self):
        scanner = ProjectScanner(Path("."), "python", gitignore=None)
        exts = scanner.supported_extensions
        assert ".py" in exts
